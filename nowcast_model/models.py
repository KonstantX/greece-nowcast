"""Nowcasting models. Each takes a pseudo-real-time Vintage and target quarters and returns
point forecasts of real GDP q/q growth (%) for those quarters.

All regression models are 'direct': the specification depends on where each indicator's
ragged edge sits relative to the target quarter, and on how many quarters separate the target
from the last published GDP figure, so no model ever uses data it would not have had.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from . import config, data

# ---------------------------------------------------------------------------- helpers


def winsorize(x: pd.DataFrame, k: float = 5.0) -> pd.DataFrame:
    """Clip each column at median +/- k robust standard deviations (computed on the vintage)."""
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    mad = mad.where(mad > 0, x.std())
    return x.clip(med - k * mad, med + k * mad, axis=1)


def train_index(v: data.Vintage) -> pd.PeriodIndex:
    q = pd.period_range(config.EST_START, v.last_q, freq="Q")
    return q[~q.isin(config.COVID_Q)]


def _ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    X1 = np.column_stack([np.ones(len(X)), X])
    beta, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return beta


def _ols_predict(beta: np.ndarray, x: np.ndarray) -> float:
    return float(beta[0] + np.dot(beta[1:], x))


def gdp_lag_feature(v: data.Vintage, quarters: pd.PeriodIndex, j: int) -> pd.Series:
    """GDP growth j quarters before each quarter (j = gap between target and last release)."""
    y = v.y.copy()
    y[y.index.isin(config.COVID_Q)] = np.nan
    return pd.Series([y.get(q - j, np.nan) for q in quarters], index=quarters)


def midas_block(s: pd.Series, quarters: pd.PeriodIndex, k: int, n: int = 3) -> pd.DataFrame:
    """For each quarter t, the monthly values at (last month of t) - k, -k-1, ... (n of them)."""
    ends = quarters.asfreq("M", how="end")
    cols = {}
    for lag in range(n):
        idx = ends - (k + lag)
        cols[f"m{lag}"] = s.reindex(idx).to_numpy()
    return pd.DataFrame(cols, index=quarters)


def edge_offset(s: pd.Series, target: pd.Period) -> int | None:
    """Months between the target quarter's last month and the series' last observation."""
    last = s.last_valid_index()
    if last is None:
        return None
    return max(0, (target.asfreq("M", how="end") - last).n)


# ---------------------------------------------------------------------------- benchmarks


def ar1(v: data.Vintage, targets: list[pd.Period]) -> dict:
    """AR(1) on GDP growth, iterated to each target; COVID quarters dropped."""
    y = v.y[v.y.index >= config.EST_START]
    idx = train_index(v)
    yt = y.reindex(idx)
    ylag = pd.Series([y.get(q - 1, np.nan) for q in idx], index=idx)
    ok = yt.notna() & ylag.notna() & ~ylag.index.map(lambda q: (q - 1) in config.COVID_Q)
    beta = _ols(ylag[ok].to_numpy()[:, None], yt[ok].to_numpy())
    out = {}
    for t in targets:
        f = float(v.y.iloc[-1])
        for _ in range((t - v.last_q).n):
            f = beta[0] + beta[1] * f
        out[t] = f
    return out


def random_walk(v: data.Vintage, targets: list[pd.Period]) -> dict:
    return {t: float(v.y.iloc[-1]) for t in targets}


# ---------------------------------------------------------------------------- pooled U-MIDAS


def umidas_single(v: data.Vintage, col: str, target: pd.Period, xw: pd.DataFrame,
                  min_obs: int = 24) -> float | None:
    s = xw[col]
    k = edge_offset(s, target)
    if k is None or k > 8:
        return None
    j = (target - v.last_q).n
    idx = train_index(v)
    X = midas_block(s, idx, k)
    X["ylag"] = gdp_lag_feature(v, idx, j)
    y = v.y.reindex(idx)
    ok = X.notna().all(axis=1) & y.notna()
    if ok.sum() < min_obs:
        return None
    beta = _ols(X[ok].to_numpy(), y[ok].to_numpy())
    xT = midas_block(s, pd.PeriodIndex([target]), k).iloc[0].to_numpy()
    yl = gdp_lag_feature(v, pd.PeriodIndex([target]), j).iloc[0]
    if np.isnan(xT).any():
        return None
    if np.isnan(yl):
        yl = float(v.y[~v.y.index.isin(config.COVID_Q)].iloc[-1])
    return _ols_predict(beta, np.append(xT, yl))


def umidas_pool(v: data.Vintage, targets: list[pd.Period], cols: list[str] | None = None,
                return_parts: bool = False) -> dict:
    xw = winsorize(v.x)
    cols = cols or list(xw.columns)
    out, parts = {}, {}
    for t in targets:
        f = {c: umidas_single(v, c, t, xw) for c in cols}
        f = {c: val for c, val in f.items() if val is not None and np.isfinite(val)}
        parts[t] = f
        out[t] = float(np.mean(list(f.values()))) if f else np.nan
    return (out, parts) if return_parts else out


# ---------------------------------------------------------------------------- pooled bridge


def ar_fill(s: pd.Series, until: pd.Period, p: int = 2, window: int = 180) -> pd.Series:
    """Extend a monthly series to `until` with an AR(p) fitted on its last `window` months."""
    s = s.dropna()
    if s.empty:
        return s
    last = s.index.max()
    if last >= until:
        return s
    h = s.iloc[-window:].to_numpy()
    if len(h) < 3 * p + 10:
        return s
    Y = h[p:]
    X = np.column_stack([h[p - i - 1:len(h) - i - 1] for i in range(p)])
    beta = _ols(X, Y)
    vals = list(h[-p:])
    new = []
    for _ in range((until - last).n):
        nxt = beta[0] + np.dot(beta[1:], vals[::-1][:p])
        new.append(nxt)
        vals.append(nxt)
    ext = pd.Series(new, index=pd.period_range(last + 1, until, freq="M"))
    return pd.concat([s, ext])


MM_WEIGHTS = np.array([1, 2, 3, 2, 1]) / 3.0  # quarterly growth from monthly growth (Mariano-Murasawa)


def quarterly_aggregate(s: pd.Series, quarters: pd.PeriodIndex, tf: str) -> pd.Series:
    ends = quarters.asfreq("M", how="end")
    vals = []
    for e in ends:
        if tf == "dlog":
            w = s.reindex(pd.period_range(e - 4, e, freq="M")).to_numpy()
            vals.append(np.dot(MM_WEIGHTS, w) if not np.isnan(w).any() else np.nan)
        else:
            w = s.reindex(pd.period_range(e - 2, e, freq="M")).to_numpy()
            vals.append(w.mean() if not np.isnan(w).any() else np.nan)
    return pd.Series(vals, index=quarters)


def bridge_single(v: data.Vintage, col: str, target: pd.Period, xw: pd.DataFrame,
                  min_obs: int = 24) -> float | None:
    s = xw[col]
    k = edge_offset(s, target)
    if k is None or k > 8:
        return None
    sf = ar_fill(s, target.asfreq("M", how="end"))
    tf = data.transform_of(col) or "level"
    j = (target - v.last_q).n
    idx = train_index(v)
    X = pd.DataFrame({"x": quarterly_aggregate(s, idx, tf), "ylag": gdp_lag_feature(v, idx, j)})
    y = v.y.reindex(idx)
    ok = X.notna().all(axis=1) & y.notna()
    if ok.sum() < min_obs:
        return None
    beta = _ols(X[ok].to_numpy(), y[ok].to_numpy())
    xT = quarterly_aggregate(sf, pd.PeriodIndex([target]), tf).iloc[0]
    yl = gdp_lag_feature(v, pd.PeriodIndex([target]), j).iloc[0]
    if np.isnan(xT):
        return None
    if np.isnan(yl):
        yl = float(v.y[~v.y.index.isin(config.COVID_Q)].iloc[-1])
    return _ols_predict(beta, np.array([xT, yl]))


def bridge_pool(v: data.Vintage, targets: list[pd.Period], cols: list[str] | None = None,
                return_parts: bool = False) -> dict:
    xw = winsorize(v.x)
    cols = cols or list(xw.columns)
    out, parts = {}, {}
    for t in targets:
        f = {c: bridge_single(v, c, t, xw) for c in cols}
        f = {c: val for c, val in f.items() if val is not None and np.isfinite(val)}
        parts[t] = f
        out[t] = float(np.mean(list(f.values()))) if f else np.nan
    return (out, parts) if return_parts else out


# ---------------------------------------------------------------------------- machine learning


def wide_columns() -> list[str]:
    x = data.monthly_transformed()
    first = x.apply(lambda c: c.first_valid_index())
    return [c for c in x.columns if first[c] is not None and first[c] <= pd.Period(config.WIDE_START, "M")]


def feature_matrix(v: data.Vintage, target: pd.Period, xw: pd.DataFrame):
    """U-MIDAS features of every long-history indicator plus two GDP lags."""
    j = (target - v.last_q).n
    idx = train_index(v)
    idx = idx[idx >= pd.Period(config.WIDE_START, "M").asfreq("Q") + 1]
    allq = idx.append(pd.PeriodIndex([target]))
    blocks = []
    for c in wide_columns():
        if c not in xw:
            continue
        k = edge_offset(xw[c], target)
        if k is None or k > 8:
            continue
        b = midas_block(xw[c], allq, k)
        b.columns = [f"{c}_{n}" for n in b.columns]
        blocks.append(b)
    F = pd.concat(blocks, axis=1)
    F["ylag1"] = gdp_lag_feature(v, allq, j)
    F["ylag2"] = gdp_lag_feature(v, allq, j + 1)
    F = F.loc[:, F.iloc[-1].notna() | F.columns.str.startswith("ylag")]
    F["ylag1"] = F["ylag1"].fillna(F["ylag1"].iloc[:-1].mean())
    F["ylag2"] = F["ylag2"].fillna(F["ylag2"].iloc[:-1].mean())
    y = v.y.reindex(idx)
    train = F.iloc[:-1]
    ok = train.notna().all(axis=1) & y.notna()
    return train[ok], y[ok], F.iloc[[-1]]


def elastic_net(v: data.Vintage, targets: list[pd.Period]) -> dict:
    from sklearn.linear_model import ElasticNetCV
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    xw = winsorize(v.x)
    out = {}
    for t in targets:
        X, y, xT = feature_matrix(v, t, xw)
        if len(y) < 30:
            out[t] = np.nan
            continue
        m = make_pipeline(StandardScaler(), ElasticNetCV(l1_ratio=[0.5, 0.9], cv=TimeSeriesSplit(5),
                                                          alphas=30, max_iter=5000))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m.fit(X.to_numpy(), y.to_numpy())
        out[t] = float(m.predict(xT.to_numpy())[0])
    return out


def boosting(v: data.Vintage, targets: list[pd.Period], seed: int = 0) -> dict:
    from sklearn.ensemble import GradientBoostingRegressor

    xw = winsorize(v.x)
    out = {}
    for t in targets:
        X, y, xT = feature_matrix(v, t, xw)
        if len(y) < 30:
            out[t] = np.nan
            continue
        m = GradientBoostingRegressor(n_estimators=300, learning_rate=0.03, max_depth=2,
                                      subsample=0.7, min_samples_leaf=4, random_state=seed)
        m.fit(X.to_numpy(), y.to_numpy())
        out[t] = float(m.predict(xT.to_numpy())[0])
    return out


# ---------------------------------------------------------------------------- dynamic factor model


def dfm_inputs(v: data.Vintage, series: list[str] | None = None,
               est_start: pd.Period | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly and quarterly data exactly as the dynamic factor model sees them: winsorised
    indicators from EST_START, COVID months/quarters set to missing, series with fewer than 36
    observations dropped, GDP cut at the end of the monthly sample."""
    series = [c for c in (series or config.DFM_SERIES) if c in v.x.columns]
    est_start = est_start or config.EST_START
    start = est_start.asfreq("M", how="start")
    xm = winsorize(v.x[series]).loc[start:]
    xm = xm.reindex(pd.period_range(start, xm.index.max(), freq="M"))
    xm.loc[xm.index.isin(config.COVID_M)] = np.nan
    xm = xm.loc[:, xm.notna().sum() >= 36]
    yq = v.y.loc[est_start:].copy()
    yq[yq.index.isin(config.COVID_Q)] = np.nan
    yq = yq.to_frame("gdp")
    # quarterly data must not extend past the monthly sample
    yq = yq[yq.index.asfreq("M", how="end") <= xm.index.max()]
    return xm, yq


def dfm(v: data.Vintage, targets: list[pd.Period], series: list[str] | None = None,
        factors=1, factor_order=2, maxiter: int = 200, return_results: bool = False,
        factor_multiplicities=None, est_start: pd.Period | None = None):
    """Mixed-frequency dynamic factor model (statsmodels DynamicFactorMQ, EM estimation).
    Monthly indicators load on common factor(s); quarterly GDP growth is linked to the monthly
    factor through the Mariano-Murasawa restriction. COVID months/quarters are set to missing.
    `factors` may be a number of global factors or a {series: [factor names]} block structure
    (series without an entry are dropped from it by statsmodels, so list every input and gdp)."""
    from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ

    xm, yq = dfm_inputs(v, series, est_start)
    if isinstance(factors, dict):
        factors = {k: f for k, f in factors.items() if k in xm.columns or k == "gdp"}
    end = max(t.asfreq("M", how="end") for t in targets)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mod = DynamicFactorMQ(xm, endog_quarterly=yq, factors=factors, factor_orders=factor_order,
                              factor_multiplicities=factor_multiplicities,
                              idiosyncratic_ar1=True, standardize=True)
        res = mod.fit(disp=False, maxiter=maxiter, tolerance=1e-6)
        horizon = (end - xm.index.max()).n
        pred = res.predict(start=xm.index[0], end=xm.index.max() + max(horizon, 0)) \
            if horizon > 0 else res.predict()
    g = pred["gdp"]
    out = {t: float(g.get(t.asfreq("M", how="end"), np.nan)) for t in targets}
    return (out, res) if return_results else out


# ---------------------------------------------------------------------------- registry

MODELS = {
    "rw": random_walk,
    "ar": ar1,
    "bridge": bridge_pool,
    "umidas": umidas_pool,
    "enet": elastic_net,
    "gbm": boosting,
    "dfm": dfm,
}
POOL = ["bridge", "umidas", "dfm"]  # equal-weight combination, as in pooled nowcasting practice
