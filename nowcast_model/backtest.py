"""Pseudo-real-time backtest: on the 15th of every month, rebuild the information set,
re-estimate every model and forecast the quarters whose GDP is not yet published
(previous quarter before the flash, current quarter, next quarter)."""
from __future__ import annotations

import time
import traceback
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from . import config, data, models


def targets_for(as_of: pd.Timestamp) -> dict[pd.Period, int]:
    """Target quarters on `as_of` with their horizon (months from quarter start)."""
    cur = as_of.to_period("Q")
    out = {}
    for t in (cur - 1, cur, cur + 1):
        h = (as_of.to_period("M") - t.asfreq("M", how="start")).n
        if h in config.HORIZONS and not data.gdp_released(t, as_of):
            out[t] = h
    return out


def run_date(as_of, model_names=None) -> list[dict]:
    as_of = pd.Timestamp(as_of)
    v = data.vintage(as_of)
    tg = targets_for(as_of)
    rows = []
    for name in model_names or list(models.MODELS):
        t0 = time.time()
        try:
            f = models.MODELS[name](v, list(tg))
        except Exception:  # keep the backtest going; record the failure
            traceback.print_exc()
            f = {t: np.nan for t in tg}
        for t, h in tg.items():
            rows.append(dict(as_of=as_of.date(), target=str(t), horizon=h, model=name,
                             forecast=f.get(t, np.nan), seconds=round(time.time() - t0, 2)))
    return rows


def asof_dates(first_target=config.BACKTEST_FIRST_TARGET, last_date=None) -> list[pd.Timestamp]:
    start = first_target.asfreq("M", how="start") - 3
    end = pd.Timestamp(last_date) if last_date else pd.Timestamp.today()
    months = pd.period_range(start, end.to_period("M"), freq="M")
    ds = [m.start_time + pd.Timedelta(days=config.ASOF_DAY - 1) for m in months]
    return [d for d in ds if d <= end]


def run(dates=None, model_names=None, workers: int = 4) -> pd.DataFrame:
    dates = dates or asof_dates()
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(run_date, dates, [model_names] * len(dates))):
            rows.extend(r)
            if i % 12 == 0:
                print(f"{dates[i].date()} done", flush=True)
    fc = pd.DataFrame(rows)
    return add_pool(fc)


def add_pool(fc: pd.DataFrame) -> pd.DataFrame:
    fc = fc[fc["model"] != "pool"]
    w = fc[fc["model"].isin(models.POOL)].pivot_table(index=["as_of", "target", "horizon"],
                                                       columns="model", values="forecast")
    pool = w.mean(axis=1, skipna=True).rename("forecast").reset_index()
    pool["model"] = "pool"
    pool["seconds"] = np.nan
    return pd.concat([fc, pool], ignore_index=True)
