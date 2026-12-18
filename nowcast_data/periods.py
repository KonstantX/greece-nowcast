"""Period helpers: Eurostat/OECD period strings to dates."""
from __future__ import annotations

import pandas as pd


def period_to_timestamp(p: pd.Series, how: str = "start") -> pd.Series:
    """'2026-10' / '2026-Q3' / '2026' -> period start (or end) date."""
    s = p.astype(str).str.replace("-Q", "Q", regex=False)
    out = pd.Series(pd.NaT, index=p.index, dtype="datetime64[ns]")
    q = s.str.contains("Q")
    m = s.str.match(r"^\d{4}-\d{2}$")
    a = s.str.match(r"^\d{4}$")
    for mask, freq in ((q, "Q"), (m, "M"), (a, "Y")):
        if mask.any():
            per = pd.PeriodIndex(s[mask], freq=freq)
            ts = per.start_time if how == "start" else per.end_time.normalize()
            out[mask] = ts
    return out
