"""Run the pseudo-real-time backtest and write results/backtest/forecasts.csv.

    python scripts/run_backtest.py               # all models, 15th of every month since Oct 2011
    python scripts/run_backtest.py --models ar dfm --workers 2
    NOWCAST_DROP_NEW=1 python scripts/run_backtest.py --out results/backtest/forecasts_base.csv
"""
import argparse
import os
import sys
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(v, "1")   # one BLAS thread per worker: the DFM can stall when oversubscribed

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import backtest  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--until", help="last information date (default today)")
    ap.add_argument("--out", help="output file (default results/backtest/forecasts.csv)")
    a = ap.parse_args()
    dates = backtest.asof_dates(last_date=a.until)
    fc = backtest.run(dates, a.models, a.workers)
    out = Path(a.out) if a.out else ROOT / "results" / "backtest" / "forecasts.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fc.to_csv(out, index=False, float_format="%.4f")
    print(f"{len(fc)} forecasts -> {out}")


if __name__ == "__main__":
    main()
