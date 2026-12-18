"""Nowcast of the current quarter and forecast of the next one on today's data.

    python scripts/run_nowcast.py                 # writes results/nowcast/latest.csv
    python scripts/run_nowcast.py --path          # also the weekly path through the quarter
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import data, nowcast  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--path", action="store_true")
    a = ap.parse_args()
    as_of = pd.Timestamp(a.as_of) if a.as_of else pd.Timestamp.today().normalize()
    out = ROOT / "results" / "nowcast"
    out.mkdir(parents=True, exist_ok=True)
    res = nowcast.run(as_of)
    res.to_csv(out / "latest.csv", index=False, float_format="%.3f")
    print(res.pivot_table(index="model", columns="target", values=["qoq", "yoy"]).round(2))
    if a.path:
        cur = as_of.to_period("Q")
        if data.gdp_released(cur - 1, as_of):
            tgt = cur
        else:
            tgt = cur - 1
        p = nowcast.path(tgt, tgt.start_time, as_of)
        p.insert(0, "target", str(tgt))
        p.to_csv(out / f"path_{tgt}.csv", index=False, float_format="%.3f")
        print(p.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
