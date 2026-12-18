"""Google Trends search-interest indices for Greece.

Google has no official public API for Trends; this uses the `pytrends` package, which calls the
same endpoints as the website. It works from GitHub's runners and most machines but gets rate
limited (HTTP 429) when called often, so it runs once a month, a few terms per request, with
pauses. Indices are 0-100 within each request and Google samples the underlying searches, so
two downloads of the same term differ a little: each monthly download is kept as a vintage.

Frequency: with timeframe 2004-01-01 to today Google returns MONTHLY values; the current month
is partial and is flagged. Lag: none (the month is visible as it happens).

Terms are grouped by what they should track. Greek terms use geo=GR; tourism-demand terms
use worldwide searches (geo="") for travel to Greece.

Reuse: Google allows citing and publishing Trends data with credit ("Source: Google Trends").
"""
from __future__ import annotations

import datetime as dt
import time

import pandas as pd

from . import paths

RAW = paths.RAW / "gtrends"

# id -> (search term, geo, block)
TERMS = {
    "gt_unemployment": ("ανεργία", "GR", "labour"),
    "gt_unemp_benefit": ("επίδομα ανεργίας", "GR", "labour"),
    "gt_jobs": ("αγγελίες εργασίας", "GR", "labour"),
    "gt_cars": ("αυτοκίνητα", "GR", "consumption"),
    "gt_mortgage": ("στεγαστικό δάνειο", "GR", "consumption"),
    "gt_loan": ("δάνειο", "GR", "consumption"),
    "gt_eshop": ("προσφορές", "GR", "consumption"),
    "gt_greece_hotels": ("Greece hotels", "", "tourism"),
    "gt_flights_athens": ("flights to Athens", "", "tourism"),
    "gt_greek_islands": ("Greek islands", "", "tourism"),
}
START = "2004-01-01"


def fetch(vintage: str, log=print, pause: float = 20.0) -> pd.DataFrame | None:
    """Download all terms (one request per term, so each index is scaled on its own)."""
    try:
        from pytrends.request import TrendReq
    except ImportError:
        log("  gtrends: pytrends not installed (pip install pytrends); skipped")
        return None
    py = TrendReq(hl="el-GR", tz=-120)
    frames = []
    for sid, (term, geo, _) in TERMS.items():
        try:
            py.build_payload([term], geo=geo, timeframe=f"{START} {dt.date.today():%Y-%m-%d}")
            df = py.interest_over_time()
        except Exception as e:
            log(f"  gtrends {sid}: failed ({str(e)[:80]})")
            time.sleep(pause * 3)
            continue
        if df.empty:
            continue
        frames.append(pd.DataFrame({"series": sid, "date": df.index.strftime("%Y-%m-%d"),
                                    "value": df[term].values,
                                    "partial": df.get("isPartial", False).values}))
        time.sleep(pause)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True)
    RAW.mkdir(parents=True, exist_ok=True)
    out.to_csv(RAW / f"{vintage}.csv", index=False)
    log(f"  gtrends: {out['series'].nunique()} terms stored as {vintage}")
    return out


def processed(log=print) -> pd.DataFrame | None:
    """Latest vintage, monthly, complete months only."""
    files = sorted(RAW.glob("*.csv"))
    if not files:
        return None
    d = pd.read_csv(files[-1])
    d = d[~d["partial"].astype(str).str.lower().eq("true")]
    w = d.pivot(index="date", columns="series", values="value")
    w.index = pd.to_datetime(w.index)
    w = w[[s for s in TERMS if s in w.columns]]
    log(f"  gtrends: {w.shape[1]} terms, {w.index.min():%Y-%m} to {w.index.max():%Y-%m} ({files[-1].stem})")
    return w
