"""Record a real-time unemployment-rate forecast whenever its inputs change.

    python scripts/live_unemp.py            # today's information set; no-op if inputs unchanged
    python scripts/live_unemp.py --force    # log even if the inputs are the same as last time

Writes, under results/live/unemployment/:
  latest.csv   today's path: headline forecast (damped ERGANI block, first-release bias
               corrected) with 50/80/90% bands, the uncorrected forecast and no-change
  log.csv      one row per logged run and target month, same columns plus the run date, the last
               published month and a hash of the inputs

The unemployment rate is today's published vintage (Eurostat, as in the monthly panel); the
indicators are today's values. Bands come from the headline model's own errors in the real-time
backtest (results/unemployment/forecasts.csv.gz), as in unemp_model.realtime.bands.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import sys
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(key, "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import data as gdp_data  # noqa: E402
from unemp_model import data, models, realtime  # noqa: E402

OUT = ROOT / "results" / "live" / "unemployment"
BACKTEST = ROOT / "results" / "unemployment" / "forecasts.csv.gz"
HEADLINE_BASE = "grp_ergani_d97"
COLS = ["as_of", "last_published", "inputs_hash", "target", "k", "forecast", "q05", "q10", "q25",
        "q75", "q90", "q95", "uncorrected", "no_change", "bias_adj"]


def live_context(as_of: pd.Timestamp) -> models.Context:
    u = gdp_data.monthly_levels()["unemp"].dropna().astype(float)
    u = u[u.index >= pd.Period("1998-04", "M")]
    return models.Context(as_of, u, u.index.max(), data.indicators_at(as_of))


def inputs_hash(c: models.Context) -> str:
    cols = data.GROUPS["ergani"]
    x = c.x[cols].dropna(how="all").tail(24).round(6).to_csv()
    return hashlib.sha256((c.u.tail(36).round(3).to_csv() + x).encode()).hexdigest()[:12]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    as_of = pd.Timestamp(dt.date.today())
    c = live_context(as_of)
    key = inputs_hash(c)
    log_path = OUT / "log.csv"
    if log_path.exists() and not a.force:
        old = pd.read_csv(log_path)
        if not old.empty and old["inputs_hash"].iloc[-1] == key:
            print(f"Unemployment: inputs unchanged ({key}); nothing logged.")
            return
    raw = models.MODELS[HEADLINE_BASE](c)
    adj = data.mean_revision(as_of)
    M = as_of.to_period("M")
    today = pd.DataFrame({"as_of": str(as_of.date()), "last": str(c.L),
                          "target": [str(t) for t in raw.index], "h": [(t - c.L).n for t in raw.index],
                          "k": [(t - M).n for t in raw.index], "model": f"{HEADLINE_BASE}_bc",
                          "forecast": raw.to_numpy() + adj})
    past = pd.read_csv(BACKTEST)
    past = past[(past["model"] == f"{HEADLINE_BASE}_bc") & (past["as_of"] < str(as_of.date()))]
    fc = pd.concat([past, today], ignore_index=True)
    b = realtime.bands(fc, f"{HEADLINE_BASE}_bc")
    b = b[b["as_of"].astype(str) == str(as_of.date())].set_index("target")
    out = today.set_index("target")[["k", "forecast"]].copy()
    for q in ["q05", "q10", "q25", "q75", "q90", "q95"]:
        out[q] = b[q].reindex(out.index) if not b.empty else np.nan
    out["uncorrected"] = raw.to_numpy()
    out["no_change"] = c.u[c.L]
    out["bias_adj"] = adj
    out.insert(0, "inputs_hash", key)
    out.insert(0, "last_published", str(c.L))
    out.insert(0, "as_of", str(as_of.date()))
    out = out.reset_index()[COLS]
    OUT.mkdir(parents=True, exist_ok=True)
    out.round(3).to_csv(OUT / "latest.csv", index=False)
    log = pd.concat([pd.read_csv(log_path), out], ignore_index=True) if log_path.exists() else out
    log.round(3).to_csv(log_path, index=False)
    y = out.set_index("target")["forecast"]
    print(f"Unemployment ({key}): last published {c.L} {c.u[c.L]:.1f}%; "
          f"{y.index[0]} {y.iloc[0]:.1f}%, {y.index[11]} {y.iloc[11]:.1f}%, {y.index[-1]} {y.iloc[-1]:.1f}%")


if __name__ == "__main__":
    main()
