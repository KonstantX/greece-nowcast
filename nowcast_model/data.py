"""Data layer for the models: transformed monthly indicators, publication lags,
pseudo-real-time information sets and real-time GDP.

Information set at date `as_of`:
- monthly indicators: today's values, each series cut where period_end + lag > as_of
  (pseudo-real-time: ragged edge is realistic, revisions to hard data are ignored)
- GDP: the OECD revisions-database edition available at `as_of` (true real-time), extended with
  today's values for quarters that edition lacks although they were already published
  (only matters for the 2011-2014 gap in the OECD editions)
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from nowcast_data import paths

from . import config


@lru_cache(maxsize=1)
def registry() -> pd.DataFrame:
    return pd.read_csv(paths.PROCESSED / "series_registry.csv")


@lru_cache(maxsize=1)
def monthly_levels() -> pd.DataFrame:
    m = pd.read_csv(paths.PROCESSED / "panel_monthly.csv", parse_dates=["date"], index_col="date")
    m.index = m.index.to_period("M")
    return m


def transform_of(col: str) -> str | None:
    if col.startswith("bcs_"):
        return "level"
    return config.TRANSFORMS.get(col)


def publishable_columns() -> list[str]:
    """Monthly panel columns whose registry entry says publishable == yes."""
    reg = registry().set_index("id")
    out = []
    for c in monthly_levels().columns:
        key = c if c in reg.index else ("ergani_*" if c.startswith("ergani_") else None)
        if key is None:
            # rows not in the registry by name (e.g. veh_cars_new): take the family's flag
            fam = [i for i in reg.index if i.split("_")[0] == c.split("_")[0]]
            key = fam[0] if fam else None
        if key is not None and str(reg.loc[key, "publishable"]).strip() == "yes":
            out.append(c)
    if config.DROP_NEW:
        out = [c for c in out if c not in config.NEW_SERIES]
    return out


@lru_cache(maxsize=1)
def monthly_transformed() -> pd.DataFrame:
    """Stationary transforms of every usable, publishable monthly indicator."""
    lv = monthly_levels()
    out = {}
    for c in publishable_columns():
        tf = transform_of(c)
        if tf is None:
            continue
        x = lv[c].astype(float)
        if tf == "dlog":
            y = 100 * np.log(x.where(x > 0)).diff()
        elif tf == "yoy":
            y = 100 * np.log(x.where(x > 0)).diff(12)
        elif tf == "d12":
            y = x.diff(12)
        elif tf == "diff":
            y = x.diff()
        else:
            y = x
        out[c] = y
    return pd.DataFrame(out).replace([np.inf, -np.inf], np.nan)


@lru_cache(maxsize=1)
def lags(reference_date: str | None = None) -> pd.Series:
    """Publication lag in days per monthly column: the registry value, raised where today's data
    show it is too optimistic (next month already due but not yet in the panel)."""
    reg = registry().set_index("id")["lag_days"]
    lv = monthly_levels()
    today = pd.Timestamp(reference_date) if reference_date else pd.Timestamp.today().normalize()
    out = {}
    for c in lv.columns:
        if c in reg.index:
            lag = reg[c]
        elif c.startswith("ergani_"):
            lag = reg.get("ergani_*", 45)
        else:
            fam = [i for i in reg.index if i.split("_")[0] == c.split("_")[0]]
            lag = reg[fam[0]] if fam else 30
        lag = 30.0 if pd.isna(lag) else float(lag)
        last = lv[c].last_valid_index()
        if last is not None:
            next_end = (last + 1).end_time.normalize()
            if next_end + pd.Timedelta(days=lag) <= today:
                lag = float((today - next_end).days + 1)
        out[c] = max(lag, -2.0)
    return pd.Series(out)


def monthly_vintage(as_of) -> pd.DataFrame:
    """Transformed monthly panel as it would have looked on `as_of`."""
    as_of = pd.Timestamp(as_of)
    x = monthly_transformed()
    lag = lags().reindex(x.columns).fillna(30)
    ends = x.index.end_time.normalize()
    avail = np.add.outer(ends.values, pd.to_timedelta(lag.values, unit="D").values) <= as_of.to_datetime64()
    x = x.where(avail)
    q = [c for c in config.QUARTERLY_IN_MONTHLY if c in x.columns]
    if q:
        x[q] = x[q].ffill(limit=2)
    return x


# ---------------------------------------------------------------------------- GDP


@lru_cache(maxsize=1)
def gdp_latest() -> pd.Series:
    """Real GDP q/q growth (%), latest vintage, SCA."""
    q = pd.read_csv(paths.PROCESSED / "panel_quarterly.csv", parse_dates=["date"], index_col="date")
    g = q["gdp"].astype(float)
    g.index = g.index.to_period("Q")
    return (100 * g.pct_change()).dropna()


@lru_cache(maxsize=1)
def gdp_level_latest() -> pd.Series:
    q = pd.read_csv(paths.PROCESSED / "panel_quarterly.csv", parse_dates=["date"], index_col="date")
    g = q["gdp"].astype(float)
    g.index = g.index.to_period("Q")
    return g.dropna()


@lru_cache(maxsize=1)
def gdp_triangle() -> pd.DataFrame:
    t = pd.read_csv(paths.PROCESSED / "oecd_gdp_growth_triangle.csv", index_col=0)
    t.index = pd.PeriodIndex(t.index.str.replace("-Q", "Q"), freq="Q")
    t.columns = [pd.Period(f"{c[:4]}-{c[4:]}", "M") for c in t.columns]
    return t


@lru_cache(maxsize=1)
def gdp_first_release() -> pd.DataFrame:
    f = pd.read_csv(paths.PROCESSED / "oecd_gdp_first_release.csv")
    f.index = pd.PeriodIndex(f["period"].str.replace("-Q", "Q"), freq="Q")
    return f


def gdp_released(q: pd.Period, as_of) -> bool:
    return q.end_time.normalize() + pd.Timedelta(days=config.GDP_LAG_DAYS) <= pd.Timestamp(as_of)


def gdp_vintage(as_of) -> pd.Series:
    """Real GDP q/q growth (%) as known on `as_of` (OECD edition, gaps filled from latest)."""
    as_of = pd.Timestamp(as_of)
    t = gdp_triangle()
    # editions dated YYYYMM are taken as available from the 15th of that month
    eds = [e for e in t.columns if e.start_time + pd.Timedelta(days=14) <= as_of]
    s = t[eds[-1]].dropna() if eds else pd.Series(dtype=float)
    lat = gdp_latest()
    extra = lat[[q for q in lat.index if gdp_released(q, as_of) and (s.empty or q > s.index.max())]]
    return pd.concat([s, extra]).sort_index()


def last_released_quarter(as_of) -> pd.Period:
    q = pd.Timestamp(as_of).to_period("Q")
    while not gdp_released(q, as_of):
        q -= 1
    return q


@dataclass
class Vintage:
    as_of: pd.Timestamp
    x: pd.DataFrame       # transformed monthly indicators, ragged edge
    y: pd.Series          # GDP q/q growth known at as_of
    last_q: pd.Period     # last quarter with published GDP


def vintage(as_of, columns: list[str] | None = None) -> Vintage:
    as_of = pd.Timestamp(as_of)
    x = monthly_vintage(as_of)
    if columns is not None:
        x = x[[c for c in columns if c in x.columns]]
    x = x.loc[: as_of.to_period("M")]
    y = gdp_vintage(as_of)
    y = y[y.index <= last_released_quarter(as_of)]
    return Vintage(as_of, x, y, y.index.max())
