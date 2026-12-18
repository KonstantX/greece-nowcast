"""Run the pseudo-real-time backtest and write results/backtest/forecasts.csv.

    python scripts/run_backtest.py               # all models, 15th of every month since Oct 2011
    python scripts/run_backtest.py --models ar dfm --workers 2
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import backtest  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--until", help="last information date (default today)")
    a = ap.parse_args()
    dates = backtest.asof_dates(last_date=a.until)
    fc = backtest.run(dates, a.models, a.workers)
    out = ROOT / "results" / "backtest"
    out.mkdir(parents=True, exist_ok=True)
    fc.to_csv(out / "forecasts.csv", index=False, float_format="%.4f")
    print(f"{len(fc)} forecasts -> {out / 'forecasts.csv'}")


if __name__ == "__main__":
    main()
