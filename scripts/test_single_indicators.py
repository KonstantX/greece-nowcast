"""Single-indicator test: how well does each indicator nowcast GDP on its own?

    python scripts/test_single_indicators.py            # information dates from 2018-10 to today
    python scripts/test_single_indicators.py --min-obs 16 --workers 2

For every information date (15th of each month) and target quarter, fits the bridge and the
U-MIDAS regression of GDP growth on one indicator (plus lagged GDP) and records the forecast,
next to the AR(1) benchmark. Indicators with short histories (flights from 2016) need a lower
`--min-obs` (quarters of training data) than the production pools use (24).

Writes results/indicator_tests/single_indicator_forecasts.csv and single_indicator_scores.csv
(RMSE against the first GDP release, relative to AR(1) on the same information dates).
"""
import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, "1")          # one thread per worker, or the pool oversubscribes

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nowcast_model import backtest, config, data, evaluate, models  # noqa: E402

OUT = ROOT / "results" / "indicator_tests"
BENCH = ["ip", "retail", "nights", "air_pass", "esi", "ergani_hires", "bop_serv_exp", "elec_load_net"]
HORIZONS = {"fcst (-3..-1)": [-3, -2, -1], "now (0-2)": [0, 1, 2], "back (3-4)": [3, 4]}


def run_date(args):
    d, cols, min_obs = args
    v = data.vintage(d)
    xw = models.winsorize(v.x)
    rows = []
    for t, h in backtest.targets_for(d).items():
        rows.append(dict(as_of=d.date(), target=str(t), horizon=h, series="AR", model="ar",
                         forecast=models.ar1(v, [t])[t]))
        for c in cols:
            if c not in xw:
                continue
            for name, fn in (("bridge", models.bridge_single), ("umidas", models.umidas_single)):
                rows.append(dict(as_of=d.date(), target=str(t), horizon=h, series=c, model=name,
                                 forecast=fn(v, c, t, xw, min_obs=min_obs)))
    return rows


def score(fc: pd.DataFrame) -> pd.DataFrame:
    fc = evaluate.attach(fc)
    fc = fc[~fc["covid"] & fc["first"].notna()].copy()
    fc["err"] = fc["forecast"] - fc["first"]
    ar = fc[fc["model"] == "ar"].set_index(["as_of", "target"])["err"].dropna()
    out = []
    for (s, m), g in fc[fc["model"] != "ar"].groupby(["series", "model"]):
        g = g.dropna(subset=["err"]).set_index(["as_of", "target"])
        for label, hs in HORIZONS.items():
            gg = g[g["horizon"].isin(hs)]
            common = gg.index.intersection(ar.index)
            if len(common) < 20:
                continue
            e, b = gg.loc[common, "err"], ar.loc[common]
            out.append(dict(series=s, model=m, horizon=label, n=len(common),
                            quarters=common.get_level_values("target").nunique(),
                            rmse=np.sqrt((e ** 2).mean()), rmse_ar=np.sqrt((b ** 2).mean()),
                            rel_ar=np.sqrt((e ** 2).mean()) / np.sqrt((b ** 2).mean())))
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--first-target", default="2019Q1")
    ap.add_argument("--until")
    ap.add_argument("--min-obs", type=int, default=16)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    cols = config.NEW_SERIES + BENCH
    dates = backtest.asof_dates(pd.Period(a.first_target, "Q"), a.until)
    with ProcessPoolExecutor(a.workers) as ex:
        rows = [r for rs in ex.map(run_date, [(d, cols, a.min_obs) for d in dates]) for r in rs]
    OUT.mkdir(parents=True, exist_ok=True)
    fc = pd.DataFrame(rows)
    fc.to_csv(OUT / "single_indicator_forecasts.csv", index=False, float_format="%.4f")
    sc = score(fc)
    sc.to_csv(OUT / "single_indicator_scores.csv", index=False, float_format="%.4f")
    print(sc.pivot_table(index="series", columns=["model", "horizon"], values="rel_ar").round(2).to_string())


if __name__ == "__main__":
    main()
