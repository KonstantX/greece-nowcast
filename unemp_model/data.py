"""Data for the unemployment models.

Target: monthly seasonally adjusted unemployment rate (15-74, % of labour force), ELSTAT monthly
LFS as published by Eurostat (une_rt_m) and the OECD. Real-time vintages come from the OECD
short-term statistics revisions database (one edition per month; monthly Greek data in every
edition from 2012-06). An edition dated YYYYMM is taken as available from the 15th of that month.

Indicators: pseudo-real-time. Today's values, each series cut at the last month that its
publication lag allows on the forecast date (lags from nowcast_model.data.lags, which reads the
series registry). Revisions to the indicators are ignored (ERGANI is never revised; surveys
barely; Google Trends is re-normalised on every download, a known caveat).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from nowcast_data import paths
from nowcast_model import data as gdp_data

FIRST_EDITION = pd.Period("2012-06", "M")
EDITION_DAY = 15

# COVID: months dropped from estimation (as in the GDP work) and target months left out of scores
COVID_FIT = pd.period_range("2020-03", "2021-06", freq="M")
COVID_EVAL = pd.period_range("2020-03", "2021-12", freq="M")

# EC survey series used directly from the DG ECFIN file (balances, SA); lag -2 days
ECFIN = {
    "emp_exp_ind": "INDU.EL.TOT.7.BS.M",      # industry: employment expectations
    "emp_exp_serv": "SERV.EL.TOT.5.BS.M",     # services: employment expectations
    "emp_exp_ret": "RETA.EL.TOT.5.BS.M",      # retail: employment expectations
    "emp_exp_constr": "BUIL.EL.TOT.4.BS.M",   # construction: employment expectations
    "cons_unemp_exp": "CONS.EL.TOT.7.BS.M",   # consumers: unemployment expectations
}

# indicator id -> (panel column, transform). Transforms favour year-on-year measures.
#   bal12: 12-month sum (thousand jobs), yoy3: log y/y of the 3-month average (%), level
PANEL = {
    "erg_bal12": ("ergani_balance", "bal12"),
    "erg_hires_yoy": ("ergani_hires", "yoy3"),
    "erg_exits_yoy": ("ergani_exits", "yoy3"),
    "eei": ("eei", "level"),
    "esi": ("esi", "level"),
    "conf_cons": ("conf_cons", "level"),
    "gt_unemployment": ("gt_unemployment", "yoy3"),
    "gt_unemp_benefit": ("gt_unemp_benefit", "yoy3"),
    "gt_jobs": ("gt_jobs", "yoy3"),
    "ip_yoy": ("ip", "yoy3"),
    "retail_yoy": ("retail", "yoy3"),
    "nights_yoy": ("nights", "yoy3"),
}

GROUPS = {
    "ergani": ["erg_bal12", "erg_hires_yoy", "erg_exits_yoy"],
    "surveys": ["eei", "cons_unemp_exp", "emp_exp_ind", "emp_exp_serv", "emp_exp_ret",
                "emp_exp_constr"],
    "trends": ["gt_unemployment", "gt_unemp_benefit", "gt_jobs"],
    "activity": ["ip_yoy", "retail_yoy", "nights_yoy"],
}


# ---------------------------------------------------------------------------- target


@lru_cache(maxsize=1)
def editions() -> pd.DataFrame:
    """Unemployment rate, rows = reference month, columns = OECD edition (Period M)."""
    d = pd.read_csv(paths.PROCESSED / "oecd_realtime_long.csv.gz")
    u = d[d["series"] == "unemp"]
    w = u.pivot_table(index="period", columns="edition", values="value")
    w.index = pd.PeriodIndex(w.index, freq="M")
    w.columns = [pd.Period(f"{str(c)[:4]}-{str(c)[4:]}", "M") for c in w.columns]
    return w[[c for c in w.columns if c >= FIRST_EDITION]].sort_index()


def edition_at(as_of) -> pd.Period:
    as_of = pd.Timestamp(as_of)
    eds = [e for e in editions().columns if e.start_time + pd.Timedelta(days=EDITION_DAY - 1) <= as_of]
    return eds[-1]


def u_vintage(as_of) -> pd.Series:
    """Unemployment rate as published on `as_of`."""
    return editions()[edition_at(as_of)].dropna()


@lru_cache(maxsize=1)
def outturns() -> pd.DataFrame:
    """first: first published value; m12: value in the edition 12 months after the first;
    latest: latest edition."""
    w = editions()
    first, first_ed, m12 = {}, {}, {}
    for p, row in w.iterrows():
        r = row.dropna()
        if r.empty:
            continue
        e0 = r.index[0]
        first[p], first_ed[p] = r.iloc[0], e0
        e12 = e0 + 12
        m12[p] = row[e12] if e12 in row.index else np.nan
    out = pd.DataFrame({"first": first, "m12": m12, "first_edition": first_ed})
    out["latest"] = w.iloc[:, -1]
    return out


# ---------------------------------------------------------------------------- indicators


@lru_cache(maxsize=1)
def indicator_levels() -> pd.DataFrame:
    """Transformed indicators on the full (today's) history, monthly PeriodIndex."""
    lv = gdp_data.monthly_levels()
    out = {}
    for k, (col, tf) in PANEL.items():
        x = lv[col].astype(float)
        if tf == "bal12":
            y = x.rolling(12).sum() / 1000.0
        elif tf == "yoy3":
            y = 100 * np.log(x.where(x > 0).rolling(3).mean()).diff(12)
        else:
            y = x
        out[k] = y
    b = pd.read_csv(paths.PROCESSED / "ecfin_bcs_monthly.csv", parse_dates=["date"], index_col="date")
    b.index = b.index.to_period("M")
    for k, col in ECFIN.items():
        out[k] = b[col].astype(float).reindex(lv.index)
    return pd.DataFrame(out).replace([np.inf, -np.inf], np.nan)


@lru_cache(maxsize=1)
def indicator_lags() -> pd.Series:
    lg = gdp_data.lags()
    out = {k: lg.get(col, 30.0) for k, (col, _) in PANEL.items()}
    out.update({k: -2.0 for k in ECFIN})
    return pd.Series(out)


def indicators_at(as_of) -> pd.DataFrame:
    """Indicators as available on `as_of` (ragged edge)."""
    as_of = pd.Timestamp(as_of)
    x = indicator_levels()
    lag = indicator_lags().reindex(x.columns)
    ends = x.index.end_time.normalize()
    avail = np.add.outer(ends.values, pd.to_timedelta(lag.values, unit="D").values) <= as_of.to_datetime64()
    x = x.where(avail)
    return x.loc[: as_of.to_period("M")]


def mean_revision(as_of, window: int = 36, after: int = 12) -> float:
    """Average revision from first release to the value `after` months later, over the last
    `window` reference months whose later value was already published on `as_of` (COVID months
    left out). Real-time estimate of the first-release bias."""
    w = editions()
    ed = edition_at(as_of)
    revs = []
    for p, row in w.iterrows():
        if p in COVID_EVAL:
            continue
        r = row.dropna()
        if r.empty:
            continue
        e0 = r.index[0]
        if e0 + after <= ed and (e0 + after) in row.index and pd.notna(row[e0 + after]):
            revs.append(row[e0 + after] - r.iloc[0])
    revs = revs[-window:]
    return float(np.mean(revs)) if len(revs) >= 12 else 0.0
