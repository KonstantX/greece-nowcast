"""Daily flights at Greek airports from EUROCONTROL's Aviation Intelligence Portal.

Dataset "Airport traffic" (APT-FLT): daily IFR arrivals and departures by airport, January 2016
to the end of the last complete month, one CSV per year:
https://www.eurocontrol.int/performance/data/download/csv/airport_traffic_<YYYY>.csv
(listed at https://aiu-portal.netlify.app/csv/). The file is refreshed once a month, early in
the month, so the usable lag is about 1-3 weeks after the month ends, against about 60 days for
tourist nights and 90 for Eurostat air passengers. Reuse is free with credit to EUROCONTROL.

Thirteen Greek airports are covered throughout: Athens (LGAV), Thessaloniki (LGTS) and the
island and regional airports Heraklion, Rhodes, Kos, Corfu, Chania, Zakynthos, Kefalonia,
Mykonos, Santorini, Skiathos, Preveza. FLT_TOT_1 (network manager count of arrivals plus
departures) is used; the airport-operator count (FLT_TOT_IFR_2) is only filled for some.

Panel columns (monthly sums of daily flights; only complete months):
    flights_gr        all 13 Greek airports
    flights_athens    Athens
    flights_islands   the 11 island and regional tourist airports (all but Athens and Thessaloniki)

Storage: data/raw/eurocontrol/airport_traffic_<YYYY>.csv.gz holds the Greek rows of each yearly
file as downloaded (rewritten only when they change; committed). Daily totals in
data/processed/eurocontrol_daily.csv.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io

import pandas as pd

from . import paths
from .sources import _get

URL = "https://www.eurocontrol.int/performance/data/download/csv/airport_traffic_{year}.csv"
FIRST_YEAR = 2016
RAW = paths.RAW / "eurocontrol"
STATE = "Greece"
NOT_TOURIST = {"LGAV", "LGTS"}
LAG = 15


def _path(year: int):
    return RAW / f"airport_traffic_{year}.csv.gz"


def update(years: list[int] | None = None, log=print) -> int:
    """Download the given years (default: those not stored yet, plus the current year and, in
    January, the previous one). Returns the number of files that changed."""
    today = dt.date.today()
    if years is None:
        years = [y for y in range(FIRST_YEAR, today.year + 1) if not _path(y).exists()]
        years += [today.year] + ([today.year - 1] if today.month == 1 else [])
    RAW.mkdir(parents=True, exist_ok=True)
    changed = 0
    for y in sorted(set(years)):
        try:
            raw = _get(URL.format(year=y), timeout=300).content
        except Exception as e:
            log(f"  eurocontrol {y}: failed ({str(e)[:120]})")
            continue
        df = pd.read_csv(io.BytesIO(raw), dtype=str)
        gr = df[df["STATE_NAME"] == STATE].sort_values(["FLT_DATE", "APT_ICAO"])
        data = gr.to_csv(index=False).encode()
        f = _path(y)
        if f.exists() and gzip.decompress(f.read_bytes()) == data:
            log(f"  eurocontrol {y}: unchanged ({len(gr)} rows)")
            continue
        f.write_bytes(gzip.compress(data, mtime=0))
        changed += 1
        log(f"  eurocontrol {y}: {len(gr)} rows to {gr['FLT_DATE'].max()}")
    return changed


def daily() -> pd.DataFrame | None:
    files = sorted(RAW.glob("airport_traffic_*.csv.gz"))
    if not files:
        return None
    df = pd.concat([pd.read_csv(f, dtype={"APT_ICAO": str}) for f in files], ignore_index=True)
    df["date"] = pd.to_datetime(df["FLT_DATE"].str[:10])
    df["flights"] = pd.to_numeric(df["FLT_TOT_1"], errors="coerce")
    w = df.pivot_table(index="date", columns="APT_ICAO", values="flights", aggfunc="sum")
    out = pd.DataFrame({
        "flights_gr": w.sum(axis=1, min_count=1),
        "flights_athens": w.get("LGAV"),
        "flights_islands": w[[c for c in w.columns if c not in NOT_TOURIST]].sum(axis=1, min_count=1),
    })
    out.index.name = "date"
    return out


def processed(log=print) -> pd.DataFrame | None:
    d = daily()
    if d is None:
        return None
    d.to_csv(paths.PROCESSED / "eurocontrol_daily.csv", float_format="%.0f")
    m = d.resample("MS").sum(min_count=1)
    days = d.resample("MS").size()
    full = days == days.index.days_in_month
    m = m[full]
    log(f"  eurocontrol: {m.shape[1]} series, {m.index.min():%Y-%m} to {m.index.max():%Y-%m}")
    return m
