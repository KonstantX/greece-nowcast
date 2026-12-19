"""Does DFM-14 improve with government spending and inventory indicators?

    python -m scripts.gov_inventory run --workers 4     # replay (about 640 fits)
    python -m scripts.gov_inventory report

Internal experiment. Same replay as scripts/evaluate_dfm14_vintages.py ("expanded": archived
first releases where available, lagged latest data otherwise, GDP from OECD editions), with
extra inputs added:

  gov_cons   state wage bill + purchases of goods and services (MoF budget bulletins, cash)
  gov_inv    public investment: PDE + RRF spending (MoF budget bulletins, cash)
             both as 100 * 12-month log change of 3-month sums, each month as first published:
             the most recent bulletin out by the forecast date (preliminary ~15 days after
             month-end, final ~25 days), monthly = difference of year-to-date figures
             (two missing PDE year-to-date figures in Aug-Sep 2020 interpolated)
  stk_ind    industry: stocks of finished products, balance (EC survey INDU.EL.TOT.4), sign
             reversed so that higher = lower stocks; latest values, published 2 days before
             month-end (no archive of first releases; survey balances are barely revised)
  stk_ret    retail: volume of stocks, balance (RETA.EL.TOT.2), sign reversed, same timing

The budget series start in 2019 and COVID months are masked, so they are allowed into the
model with at least MIN_SHORT observations instead of 36. Nothing here touches the live log.
"""
from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(k, "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nowcast_model import config, dfm14, models  # noqa: E402
from scripts import evaluate_dfm14_vintages as ev  # noqa: E402

OUT = Path("results/gov_inventory")
GOV = ["gov_cons", "gov_inv"]
STK = ["stk_ind", "stk_ret"]
SHORT = set(GOV)
MIN_SHORT = 18
VARIANTS = {
    "base": [],
    "gov": GOV,
    "stocks": STK,
    "gov_stocks": GOV + STK,
    "gov_inv_only": ["gov_inv"],
}
GOV_PARTS = {"gov_cons": ["exp_wages", "exp_purchases"], "gov_inv": ["exp_pib", "exp_rrf"]}


# ------------------------------------------------------------------ inputs
@lru_cache(None)
def budget_rows() -> pd.DataFrame:
    d = pd.read_csv("data/raw/mof_budget/releases_long.csv")
    d["period"] = pd.PeriodIndex(d["period"], freq="M")
    bull = d.groupby("file")["period"].max().rename("bulletin")
    d = d.join(bull, on="file")
    days = np.where(d["kind"] == "prosorino", 15, 25)
    d["date"] = d["bulletin"].dt.end_time.dt.normalize() + pd.to_timedelta(days, unit="D")
    return d.sort_values(["date", "kind"])


def gov_inputs(as_of: pd.Timestamp) -> pd.DataFrame:
    """Budget spending as known on as_of, transformed."""
    d = budget_rows()
    d = d[d["date"] <= as_of].drop_duplicates(["variable", "period"], keep="last")
    ytd = d.pivot(index="period", columns="variable", values="ytd").sort_index()
    if ytd.empty:
        return pd.DataFrame(columns=GOV, dtype=float)
    ytd = ytd.reindex(pd.period_range(ytd.index.min(), ytd.index.max(), freq="M"))
    # two bulletins (Aug-Sep 2020) lack the PDE line: interpolate year-to-date within the year
    ytd = ytd.groupby(ytd.index.year).transform(lambda c: c.interpolate(limit_area="inside"))
    m = ytd.groupby(ytd.index.year).diff()
    jan = ytd.index.month == 1
    m[jan] = ytd[jan]
    out = pd.DataFrame(index=m.index)
    for name, parts in GOV_PARTS.items():
        s = m.reindex(columns=parts).fillna(0.0).sum(axis=1).where(m[parts[0]].notna())
        s3 = s.rolling(3).sum()
        out[name] = 100 * np.log(s3.where(s3 > 0)).diff(12)
    return out


@lru_cache(None)
def survey() -> pd.DataFrame:
    s = pd.read_csv("data/processed/ecfin_bcs_monthly.csv", parse_dates=["date"], index_col="date")
    s.index = s.index.to_period("M")
    return pd.DataFrame({"stk_ind": -s["INDU.EL.TOT.4.BS.M"], "stk_ret": -s["RETA.EL.TOT.2.BS.M"]})


def stock_inputs(as_of: pd.Timestamp) -> pd.DataFrame:
    s = survey()
    avail = s.index.end_time.normalize() - pd.Timedelta(days=2) <= as_of
    return s[avail]


def vintage(d: pd.Timestamp, extra: list[str]):
    v = ev.panel(d, "expanded")
    x = v.x.copy()
    if extra:
        add = pd.concat([gov_inputs(d), stock_inputs(d)], axis=1)
        for c in extra:
            x[c] = add[c].reindex(x.index).astype(float)
    v.x = x
    return v


# ------------------------------------------------------------------ model
_orig_inputs = models.dfm_inputs


def _dfm_inputs(v, series=None, est_start=None):
    """As models.dfm_inputs, but short budget series need only MIN_SHORT observations."""
    series = [c for c in (series or config.DFM_SERIES) if c in v.x.columns]
    start = (est_start or config.EST_START).asfreq("M", how="start")
    xm = models.winsorize(v.x[series]).loc[start:]
    xm = xm.reindex(pd.period_range(start, xm.index.max(), freq="M"))
    xm.loc[xm.index.isin(config.COVID_M)] = np.nan
    n = xm.notna().sum()
    keep = [c for c in xm.columns if n[c] >= (MIN_SHORT if c in SHORT else 36)]
    xm = xm[keep]
    yq = v.y.loc[(est_start or config.EST_START):].copy()
    yq[yq.index.isin(config.COVID_Q)] = np.nan
    yq = yq.to_frame("gdp")
    yq = yq[yq.index.asfreq("M", how="end") <= xm.index.max()]
    return xm, yq


models.dfm_inputs = _dfm_inputs


def task(job):
    d, qs, name = job
    v = vintage(d, VARIANTS[name])
    f, r = dfm14.predict(v, qs, series=list(v.x))
    used = r.model.endog_names
    return [dict(as_of=d, target=str(q), horizon=h, model=name, forecast=f[q],
                 inputs=r.model.k_endog_M, extra=";".join(c for c in VARIANTS[name] if c in used),
                 iterations=r.mle_retvals["iter"]) for q, h in qs.items()]


def run(workers: int, names: list[str]):
    p = ev.base()
    jobs = []
    for d, g in reversed(list(p.groupby("as_of"))):
        qs = {pd.Period(t): h for t, h in zip(g.target, g.horizon)}
        jobs += [(d, qs, n) for n in names]
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for i, rs in enumerate(pool.map(task, jobs), 1):
            rows += rs
            if i % 20 == 0:
                print(i, len(jobs), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    f = pd.DataFrame(rows)
    old = OUT / "fits.csv"
    if old.exists():
        o = pd.read_csv(old, parse_dates=["as_of"])
        f = pd.concat([o[~o.model.isin(names)], f], ignore_index=True)
    f.to_csv(old, index=False, float_format="%.8f")


# ------------------------------------------------------------------ report
PERIODS = {
    "2015-26 ex COVID": lambda y: y > 0,
    "2015-19": lambda y: y <= 2019,
    "2022-26": lambda y: y >= 2022,
    "2023": lambda y: y == 2023,
    "2024-26": lambda y: y >= 2024,
}


def forecasts() -> pd.DataFrame:
    p = ev.base()
    f = pd.read_csv(OUT / "fits.csv", parse_dates=["as_of"])
    for n in f.model.unique():
        z = f[f.model == n][["as_of", "target", "horizon", "forecast"]].rename(
            columns={"forecast": n})
        p = p.merge(z, on=["as_of", "target", "horizon"], validate="1:1")
        p[n + "_bc"] = ev.corrections(p, p[n])
    return p


def block_ci(d: pd.Series, q: pd.Series, rng, draws=5000):
    """Paired RMSE-difference interval resampling whole quarters (blocks of 4 quarters)."""
    by_q = d.groupby(q).mean()
    n = len(by_q)
    if n < 4:
        return np.nan, np.nan
    v = by_q.to_numpy()
    starts = rng.integers(0, n, size=(draws, int(np.ceil(n / 4))))
    idx = (starts[:, :, None] + np.arange(4)) % n
    m = v[idx.reshape(draws, -1)[:, :n]].mean(axis=1)
    return np.percentile(m, 2.5), np.percentile(m, 97.5)


def report():
    p = forecasts()
    names = [c for c in VARIANTS if c in p.columns]
    cols = [c for n in names for c in (n, n + "_bc")]
    rng = np.random.default_rng(907)
    yr = p.target.str[:4].astype(int)
    rows = []
    for truth in ["actual", "year"]:
        for per, f in PERIODS.items():
            g = p[f(yr) & p[truth].notna()]
            for c in cols:
                ref = "base_bc" if c.endswith("_bc") else "base"
                e, e0 = g[c] - g[truth], g[ref] - g[truth]
                lo, hi = block_ci(e ** 2 - e0 ** 2, g.target, rng)
                rows.append(dict(truth=truth, period=per, model=c, quarters=g.target.nunique(),
                                 rmse=np.sqrt((e ** 2).mean()), bias=e.mean(),
                                 msediff_lo=lo, msediff_hi=hi))
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "scores.csv", index=False, float_format="%.4f")
    q23 = p[yr == 2023].groupby("target")[["actual", "year"] + cols].mean()
    q23.to_csv(OUT / "quarters_2023.csv", float_format="%.3f")
    # by horizon for 2023
    h23 = p[yr == 2023].pivot_table(index=["target", "horizon"], values=["actual"] + cols)
    h23.to_csv(OUT / "horizons_2023.csv", float_format="%.3f")
    t = s.pivot_table(index=["truth", "model"], columns="period", values="rmse")
    print(t.round(3).to_string())
    print(q23.round(2).T.to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["run", "report"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--models", default=",".join(VARIANTS))
    a = ap.parse_args()
    if a.stage == "run":
        run(a.workers, a.models.split(","))
    else:
        report()
