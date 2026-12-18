"""Current nowcast: every model on today's information set, the pooled figure, y/y growth,
and the daily path of the pooled nowcast through the quarter."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest, data, models


def yoy_from_qoq(target: pd.Period, qoq: dict[pd.Period, float]) -> float:
    """Y/Y growth (%) of the target quarter, chaining published levels with forecast q/q."""
    lvl = data.gdp_level_latest().copy()
    for q in sorted(qoq):
        if q not in lvl.index:
            lvl[q] = lvl[q - 1] * (1 + qoq[q] / 100)
    return 100 * (lvl[target] / lvl[target - 4] - 1)


def run(as_of=None, model_names=None) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of) if as_of else pd.Timestamp.today().normalize()
    rows = backtest.run_date(as_of, model_names)
    fc = backtest.add_pool(pd.DataFrame(rows))
    out = []
    for m, g in fc.groupby("model", sort=False):
        qoq = {pd.Period(t, "Q"): f for t, f in zip(g["target"], g["forecast"])}
        for t, f in qoq.items():
            out.append(dict(as_of=as_of.date(), model=m, target=str(t),
                            horizon=int(g.loc[g["target"] == str(t), "horizon"].iloc[0]),
                            qoq=f, yoy=yoy_from_qoq(t, qoq) if np.isfinite(f) else np.nan))
    return pd.DataFrame(out)


def path(target: pd.Period, start, end, freq: str = "7D", model_names=("bridge", "umidas", "dfm")):
    """Pooled nowcast of `target` re-run on a grid of dates (pseudo-real-time data flow)."""
    dates = list(pd.date_range(start, end, freq=freq))
    if pd.Timestamp(end) not in dates:
        dates.append(pd.Timestamp(end))
    rows = []
    for d in dates:
        v = data.vintage(d)
        f = {m: models.MODELS[m](v, [target])[target] for m in model_names}
        rows.append(dict(as_of=d.date(), **f, pool=float(np.nanmean(list(f.values())))))
    return pd.DataFrame(rows)
