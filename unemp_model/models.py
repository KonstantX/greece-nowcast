"""Unemployment forecasting models.

Every model takes a Context (what was known on the forecast date) and returns forecasts of the
unemployment rate level for months L+1 .. L+H, where L is the last published month.

Direct models (one regression per horizon h) align each indicator at its own ragged edge:
indicator k, last available d_k months after L, enters a training row dated t with its value at
t + d_k. Targets are u(t+h) - u(t), from the vintage published on the forecast date.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import data

H = 28                     # horizons from L (covers 24 months past the forecast month)
FIT_START = pd.Period("2001-01", "M")


@dataclass
class Context:
    as_of: pd.Timestamp
    u: pd.Series            # unemployment rate vintage
    L: pd.Period            # last published month
    x: pd.DataFrame         # indicators, ragged edge


def context(as_of) -> Context:
    as_of = pd.Timestamp(as_of)
    u = data.u_vintage(as_of)
    u = u[u.index >= pd.Period("1998-04", "M")]
    return Context(as_of, u, u.index.max(), data.indicators_at(as_of))


def _covid_mask(idx: pd.PeriodIndex) -> np.ndarray:
    return np.asarray(idx.isin(data.COVID_FIT))


def _months(L: pd.Period) -> pd.PeriodIndex:
    return pd.period_range(L + 1, L + H, freq="M")


# ---------------------------------------------------------------------------- benchmarks


def rw(c: Context) -> pd.Series:
    return pd.Series(c.u[c.L], index=_months(c.L))


def rw3(c: Context) -> pd.Series:
    """No change from the average of the last three published months (filters monthly noise)."""
    return pd.Series(c.u.iloc[-3:].mean(), index=_months(c.L))


def _ar_fit(du: pd.Series, p: int, const: bool):
    y = du.to_numpy()
    rows = [np.r_[[1.0] if const else [], y[t - p:t][::-1]] for t in range(p, len(y))]
    X, Y = np.array(rows), y[p:]
    beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
    resid = Y - X @ beta
    n, k = len(Y), X.shape[1]
    bic = n * np.log(resid @ resid / n) + k * np.log(n)
    return beta, bic


def _ar_iter(c: Context, const: bool) -> pd.Series:
    du = c.u.diff()
    du = du[(du.index >= FIT_START)]
    du = du.where(~_covid_mask(du.index)).dropna()   # COVID months dropped (gap ignored)
    best = min((_ar_fit(du, p, const) + (p,) for p in range(1, 7)), key=lambda r: r[1])
    beta, _, p = best
    hist = list(c.u.diff().dropna().to_numpy()[-p:])
    level, out = c.u[c.L], []
    for _ in range(H):
        x = np.r_[[1.0] if const else [], hist[::-1][:p]]
        d = float(x @ beta)
        hist.append(d)
        level += d
        out.append(level)
    return pd.Series(out, index=_months(c.L))


def ar(c: Context) -> pd.Series:
    """AR(p) on monthly changes with drift, BIC p<=6, iterated."""
    return _ar_iter(c, True)


def ar0(c: Context) -> pd.Series:
    """AR(p) on monthly changes without drift (no long-run trend), iterated."""
    return _ar_iter(c, False)


# ---------------------------------------------------------------------------- direct regressions


def _ar_terms(u: pd.Series, level: bool = False) -> pd.DataFrame:
    out = pd.DataFrame({"du3": u.diff(3), "du12": u.diff(12)})
    if level:
        out["u"] = u          # error-correction: pull towards the sample's equilibrium
    return out


def _aligned(c: Context, cols: list[str]) -> pd.DataFrame:
    """Indicators shifted so that row t holds the value at t + d_k."""
    out = {}
    for k in cols:
        if k not in c.x:
            continue
        s = c.x[k].dropna()
        if s.empty:
            continue
        d = (s.index.max() - c.L).n
        out[k] = s.shift(-d, freq="M") if d else s
    return pd.DataFrame(out)


def _direct(c: Context, cols: list[str], ridge: float = 0.0, ar_terms: bool = True,
            level: bool = False, const: bool = True, window: int | None = None) -> pd.Series:
    """const=False: no intercept and no centring, so predicted change is zero when every
    regressor is at zero (y/y growth of hires and exits, recent changes in the rate): the
    forecast no longer inherits the sample's average fall in unemployment.
    window: estimate on the last `window` months only."""
    start = FIT_START if window is None else max(FIT_START, c.L - window)
    idx = pd.period_range(start, c.L, freq="M")
    X = _aligned(c, cols).reindex(idx)
    if ar_terms:
        X = pd.concat([_ar_terms(c.u, level).reindex(idx), X], axis=1)
    if X.shape[1] == 0:
        return pd.Series(np.nan, index=_months(c.L))
    u = c.u.reindex(idx)
    x_now = X.loc[c.L]
    if x_now.isna().any():
        X = X.loc[:, x_now.notna()]
        x_now = x_now[x_now.notna()]
    out = []
    for h in range(1, H + 1):
        y = u.shift(-h) - u
        bad = _covid_mask(idx) | _covid_mask(idx + h)
        df = pd.concat([y.rename("y"), X], axis=1)[~bad].dropna()
        if len(df) < 36:
            out.append(np.nan)
            continue
        Z, Y = df.drop(columns="y"), df["y"].to_numpy()
        mu, sd = (Z.mean() if const else Z.mean() * 0), Z.std().replace(0, 1)
        Zs = ((Z - mu) / sd).to_numpy()
        z = ((x_now - mu) / sd).to_numpy()
        if const:
            Zs, z = np.c_[np.ones(len(Zs)), Zs], np.r_[1.0, z]
        pen = ridge * len(Y) * np.eye(Zs.shape[1])
        if const:
            pen[0, 0] = 0
        beta = np.linalg.solve(Zs.T @ Zs + pen, Zs.T @ Y)
        out.append(c.u[c.L] + float(z @ beta))
    return pd.Series(out, index=_months(c.L))


def dar(c: Context) -> pd.Series:
    """Direct AR benchmark: u(t+h)-u(t) on 3- and 12-month changes."""
    return _direct(c, [])


def dar_ec(c: Context) -> pd.Series:
    """Direct AR with the unemployment level (error correction)."""
    return _direct(c, [], level=True)


# ---------------------------------------------------------------------------- long-run anchors


def dar_nc(c: Context) -> pd.Series:
    return _direct(c, [], const=False)


def grp_ergani_nc(c: Context) -> pd.Series:
    """ERGANI hires/exits y/y and recent changes, no intercept (no built-in trend)."""
    return _direct(c, ["erg_hires_yoy", "erg_exits_yoy"], ridge=0.05, const=False)


def grp_ergani_w96(c: Context) -> pd.Series:
    """ERGANI block estimated on the last 8 years only."""
    return _direct(c, data.GROUPS["ergani"], ridge=0.05, window=96)


def damp(f, phi: float):
    """Damp the monthly increments of a forecast path by phi**h."""
    def g(c: Context) -> pd.Series:
        p = f(c)
        inc = p.diff()
        inc.iloc[0] = p.iloc[0] - c.u[c.L]
        w = phi ** np.arange(1, len(p) + 1)
        return c.u[c.L] + (inc * w).cumsum()
    g.__name__ = f"{f.__name__}_d{int(phi * 100)}"
    return g


# ---------------------------------------------------------------------------- denoising


def _uc_level(c: Context) -> float:
    """Filtered level of a local-level model (signal plus noise) on the last 10 years of the
    vintage; COVID months treated as missing."""
    if "_uc" in c.__dict__:
        return c.__dict__["_uc"]
    from statsmodels.tsa.statespace.structural import UnobservedComponents
    y = c.u[c.u.index >= c.L - 120].copy()
    y[y.index.isin(data.COVID_FIT)] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = UnobservedComponents(y.to_numpy(), level="llevel").fit(disp=False)
    c.__dict__["_uc"] = float(res.filtered_state[0, -1])
    return c.__dict__["_uc"]


def uc(c: Context) -> pd.Series:
    """No change from the denoised current level."""
    return pd.Series(_uc_level(c), index=_months(c.L))


def erg_uc(c: Context) -> pd.Series:
    """ERGANI no-intercept changes added to the denoised level."""
    return grp_ergani_nc(c) - c.u[c.L] + _uc_level(c)


def arx(k: str):
    def f(c: Context) -> pd.Series:
        if k not in c.x or c.x[k].notna().sum() < 36:
            return pd.Series(np.nan, index=_months(c.L))
        return _direct(c, [k])
    f.__name__ = f"arx_{k}"
    return f


def group(name: str, level: bool = False):
    def f(c: Context) -> pd.Series:
        return _direct(c, data.GROUPS[name], ridge=0.05, level=level)
    f.__name__ = f"grp_{name}" + ("_ec" if level else "")
    return f


def ridge_all(c: Context) -> pd.Series:
    cols = [k for g, ks in data.GROUPS.items() if g != "trends" for k in ks]
    return _direct(c, cols, ridge=0.2)


# ---------------------------------------------------------------------------- dynamic factor model


DFM_SERIES = ["erg_bal12", "erg_hires_yoy", "eei", "esi", "cons_unemp_exp", "emp_exp_ind",
              "emp_exp_serv", "emp_exp_ret", "emp_exp_constr", "retail_yoy", "ip_yoy"]


def dfm(c: Context) -> pd.Series:
    """One-factor model (AR(2) factor) on monthly unemployment changes and the y/y indicators;
    COVID months masked; forecasts of the monthly change are cumulated."""
    from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ

    end = max(c.as_of.to_period("M"), c.L + H)
    idx = pd.period_range(FIT_START, end, freq="M")
    x = c.x[DFM_SERIES].reindex(idx)
    x["erg_bal12"] = x["erg_bal12"].diff(12)          # y/y change of the 12-month flow
    du = c.u.diff().reindex(idx).rename("du")
    endog = pd.concat([du, x], axis=1)
    endog.loc[_covid_mask(idx)] = np.nan
    endog.index = pd.DatetimeIndex(idx.to_timestamp(how="end").normalize(), freq="ME")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mod = DynamicFactorMQ(endog, factors=1, factor_orders=2, idiosyncratic_ar1=True,
                              standardize=True)
        res = mod.fit(disp=False, maxiter=200)
        fc = res.get_prediction(information_set="smoothed").predicted_mean
    path = fc["du"].copy()
    path.index = path.index.to_period("M")
    path = path.loc[c.L + 1: c.L + H]
    return pd.Series(c.u[c.L] + path.cumsum().to_numpy(), index=_months(c.L))


MODELS = {"rw": rw, "rw3": rw3, "ar": ar, "ar0": ar0, "dar": dar, "dar_ec": dar_ec}
for _k in [k for g in data.GROUPS.values() for k in g]:
    MODELS[f"arx_{_k}"] = arx(_k)
for _g in data.GROUPS:
    MODELS[f"grp_{_g}"] = group(_g)
MODELS["grp_ergani_ec"] = group("ergani", level=True)
MODELS["grp_surveys_ec"] = group("surveys", level=True)
MODELS["ridge_all"] = ridge_all
MODELS["arx_dypa_reg_yoy"] = arx("dypa_reg_yoy")
MODELS["arx_dypa_benefit_yoy"] = arx("dypa_benefit_yoy")
MODELS["dar_nc"] = dar_nc
MODELS["grp_ergani_nc"] = grp_ergani_nc
MODELS["grp_ergani_w96"] = grp_ergani_w96
MODELS["grp_ergani_d97"] = damp(group("ergani"), 0.97)
MODELS["grp_ergani_d94"] = damp(group("ergani"), 0.94)
MODELS["grp_erg_vac_d97"] = damp(lambda c: _direct(c, data.GROUPS["ergani"] + ["vacancy_rate"], ridge=0.05), 0.97)
MODELS["uc"] = uc
MODELS["erg_uc"] = erg_uc
MODELS["dfm"] = dfm

ARX_POOL = [f"arx_{k}" for g, ks in data.GROUPS.items() if g != "trends" for k in ks]
COMBOS = {
    "pool_arx": ARX_POOL,
    "pool_lab": ["arx_erg_bal12", "arx_eei", "arx_cons_unemp_exp", "arx_emp_exp_serv"],
    "combo": ["dar", "grp_ergani", "grp_surveys", "dfm"],
    "combo_erg": ["grp_ergani", "arx_erg_hires_yoy", "arx_erg_exits_yoy", "ar0"],
    "combo_anchor": ["grp_ergani_d97", "grp_ergani_d94", "combo_erg", "uc"],
}
# exploratory: too short a history for a fair comparison (Google Trends terms from 2012/2017)
EXPLORATORY = ["arx_gt_unemployment", "arx_gt_unemp_benefit", "arx_gt_jobs", "grp_trends",
               "ridge_all", "arx_dypa_reg_yoy", "arx_dypa_benefit_yoy", "arx_vacancy_rate",
               "grp_vacancies"]
# models that also get a first-release bias-corrected version (suffix _bc)
BIAS_CORRECTED = ["rw", "rw3", "ar0", "dar", "grp_ergani", "combo_erg", "combo", "uc",
                  "grp_ergani_nc", "erg_uc", "grp_ergani_d97", "grp_ergani_d94", "combo_anchor", "grp_erg_vac_d97"]
