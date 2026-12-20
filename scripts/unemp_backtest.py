"""Unemployment rate forecasts: real-time backtest and report.

    python scripts/unemp_backtest.py run       # all origins 2014-01..today (~5 min, 4 cores)
    python scripts/unemp_backtest.py report    # tables and charts in results/unemployment/
    python scripts/unemp_backtest.py now       # today's forecasts
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from unemp_model import backtest, realtime  # noqa: E402

OUT = ROOT / "results" / "unemployment"


HEADLINE = "grp_ergani_d97_bc"   # damped ERGANI block, first-release bias corrected


def add_realtime(fc: pd.DataFrame) -> pd.DataFrame:
    """Append the real-time accuracy-weighted combination and write bands for the headline."""
    fc = fc[fc["model"] != "rt_weighted"]
    errs = realtime.past_errors(fc, sorted(set(realtime.CANDIDATES) | {HEADLINE}))
    w = realtime.weighted_combo(fc, errs=errs)
    w["as_of"] = w["as_of"].astype(str)
    fc = pd.concat([fc, w], ignore_index=True)
    b = realtime.bands(fc, HEADLINE, errs=errs)
    b.to_csv(OUT / "bands.csv.gz", index=False, float_format="%.4f")
    return fc


def main(cmd: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if cmd == "run":
        fc = backtest.run()
        fc = add_realtime(fc)
        fc.to_csv(OUT / "forecasts.csv.gz", index=False, float_format="%.4f")
    elif cmd == "now":
        rows = backtest.run_origin(pd.Timestamp.today().normalize())
        fc = backtest.add_combos(pd.DataFrame(rows))
        fc.to_csv(OUT / "latest_forecast.csv", index=False, float_format="%.3f")
        print(fc.pivot_table(index="target", columns="model", values="forecast").round(2).to_string())
    elif cmd == "realtime":
        fc = add_realtime(pd.read_csv(OUT / "forecasts.csv.gz"))
        fc.to_csv(OUT / "forecasts.csv.gz", index=False, float_format="%.4f")
    elif cmd == "report":
        import unemp_report
        unemp_report.report(pd.read_csv(OUT / "forecasts.csv.gz"), OUT)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "run")
