"""Build the information set available on a given date.

Three ways, from best to most approximate:
1. `from_own_vintages(as_of)`  - the snapshot this project actually downloaded on/before as_of.
   Exact, but only exists from the first run of the pipeline onwards.
2. `oecd_as_of(series, as_of)` - OECD revisions database edition published on/before as_of
   (monthly editions since 1999/2004 for GDP, IP, retail, CPI, unemployment, trade, employment).
3. `pseudo_realtime(long, as_of)` - today's data, with each series cut at its publication lag.
   Ignores revisions; fine for surveys, prices, tourism, energy; optimistic for GDP and IP.
"""
from __future__ import annotations

import pandas as pd

from . import catalog, panel, vintages

LAGS = {s["id"]: s["lag"] for s in catalog.SERIES}


def pseudo_realtime(long: pd.DataFrame, as_of, lags: dict | None = None) -> pd.DataFrame:
    lags = lags or LAGS
    as_of = pd.Timestamp(as_of)
    lag = long["series"].map(lags).fillna(0)
    available = long["period_end"] + pd.to_timedelta(lag, unit="D") <= as_of
    return long[available]


def from_own_vintages(as_of) -> pd.DataFrame:
    return panel.series_long(as_of=as_of)


def oecd_as_of(oecd_long: pd.DataFrame, series: str, as_of) -> pd.Series:
    """Series as published in the last OECD edition on/before `as_of` (editions are YYYYMM,
    taken as available from the 1st of that month)."""
    sub = oecd_long[oecd_long["series"] == series]
    ed_dates = pd.to_datetime(sub["edition"].astype(str), format="%Y%m")
    ok = sub[ed_dates <= pd.Timestamp(as_of)]
    if ok.empty:
        return pd.Series(dtype=float)
    last = ok["edition"].max()
    return ok[ok["edition"] == last].set_index("period")["value"].sort_index()


def wide(long: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(monthly, quarterly) wide panels from a long frame."""
    return panel.to_wide(long, "M"), panel.to_wide(long, "Q")


def empirical_lags(min_obs: int = 3) -> pd.DataFrame:
    """Measured publication lags from the release log (ignores seeded history)."""
    from . import paths
    from .periods import period_to_timestamp
    rl = pd.read_csv(paths.RELEASE_LOG, dtype={"seeded": str})
    rl = rl[rl["seeded"].str.lower() != "true"].copy()
    if rl.empty:
        return pd.DataFrame(columns=["series", "n", "lag_median", "lag_min", "lag_max"])
    rl["lag"] = (pd.to_datetime(rl["first_seen"].str[:10])
                 - period_to_timestamp(rl["period"], "end")).dt.days
    g = rl.groupby("series")["lag"]
    out = pd.DataFrame({"n": g.size(), "lag_median": g.median(), "lag_min": g.min(), "lag_max": g.max()})
    return out[out["n"] >= min_obs].reset_index()
