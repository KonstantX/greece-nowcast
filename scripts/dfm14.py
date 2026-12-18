"""Replay the frozen DFM-14 benchmark with python -m scripts.dfm14."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from nowcast_model import data, models

SERIES = [
    "ip", "retail", "exp_vol", "imp_goods", "unemp", "conf_ind", "conf_serv",
    "conf_cons", "conf_retail", "conf_constr", "nights", "elec_cons",
    "ergani_balance", "veh_pcars_new",
]
REFERENCE = "2026-12-18"


def estimate(job):
    date, targets = job
    # Freeze the stale-series lag adjustment at the data snapshot date.
    x = data.monthly_transformed()[SERIES].loc[:date.to_period("M")].copy()
    for col, lag in data.lags(REFERENCE).loc[SERIES].items():
        x.loc[x.index.end_time.normalize() + pd.Timedelta(days=lag) > date, col] = float("nan")
    y = data.gdp_vintage(date).loc[:data.last_released_quarter(date)]
    if min(targets) <= y.index.max():
        raise ValueError(f"GDP already available at {date}")
    vintage = data.Vintage(date, x, y, y.index.max())
    pred, fit = models.dfm(vintage, list(targets), series=SERIES, factors=2,
                           factor_order=1, return_results=True)
    if fit.model.k_endog_M != len(SERIES):
        raise ValueError(f"Incomplete panel at {date}")
    smoothed = fit.predict(information_set="smoothed").gdp
    return [(q, smoothed[q.asfreq("M")] if h >= 3 else pred[q]) for q, h in targets.items()]


def main():
    jobs = defaultdict(dict)
    for q in pd.period_range("2024Q1", "2026Q3", freq="Q"):
        for h in range(-3, 5):
            date = (q.asfreq("M", how="start") + h).start_time + pd.Timedelta(days=14)
            jobs[date][q] = h
    actual = data.gdp_first_release().growth_first
    with ProcessPoolExecutor(4) as pool:
        errors = pd.Series([p - actual.loc[q] for rows in pool.map(estimate, jobs.items())
                            for q, p in rows])
    if len(errors) != 88 or errors.isna().any():
        raise ValueError("Incomplete evaluation")
    print(f"RMSE {(errors ** 2).mean() ** 0.5:.4f}  MAE {errors.abs().mean():.4f}  "
          f"Bias {errors.mean():+.4f}")


if __name__ == "__main__":
    main()
