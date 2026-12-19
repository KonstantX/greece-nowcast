"""Record a real-time DFM-14 nowcast whenever its inputs change.

    python scripts/live_dfm14.py            # today's information set; no-op if inputs unchanged
    python scripts/live_dfm14.py --force    # log even if the inputs are the same as last time

Writes, under results/live/dfm14/:
  latest.csv       the current nowcast: bias-corrected q/q and y/y (the headline), raw next to it
  log.csv          one row per run and target quarter: bias-corrected q/q and y/y, the correction,
                   raw q/q and y/y, the data commit and a hash of the exact model inputs
  releases.csv     every input value as received (series, date first seen, period, level), on
                   every run, including runs whose model inputs are unchanged. GDP is in levels.
  news.csv         what moved each target since the previous logged run: parameter re-estimation,
                   revisions to data already seen, and the news in each new observation
                   (statsmodels DynamicFactorMQ news decomposition at today's parameters)
  inputs/DATE.csv.gz   the model inputs of that run, so any run can be re-created or compared

The specification is frozen in nowcast_model/dfm14.py. The headline is the bias-corrected
forecast (raw minus the mean first-release error of the last eight released quarters from 2022,
nowcast_model.dfm14.bias_adjustment). The raw forecast is logged next to it so both can be scored.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(key, "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import backtest, data, dfm14, models, nowcast  # noqa: E402

OUT = ROOT / "results" / "live" / "dfm14"
REPLAY = ROOT / "results" / "dfm14" / "realtime_grid.csv"
REPLAY_SPEC = "14x2p1"
LOG_COLUMNS = ["as_of", "run_utc", "data_commit", "inputs_hash", "last_gdp", "last_obs",
               "em_iterations", "target", "horizon", "adj_qoq", "adj_yoy", "bias_adj",
               "raw_qoq", "raw_yoy"]


def record_releases(as_of: pd.Timestamp, path: Path) -> int:
    """Append each input level that is new or changed since the last recorded value.

    Values come from the processed panels as they stand now, so this is only meaningful for
    today's run: it is how the archive of what we received, and when, builds up."""
    m = data.monthly_levels()[dfm14.SERIES]
    long = m.stack().dropna().rename("value").reset_index()
    long.columns = ["period", "series", "value"]
    long["period"] = long["period"].astype(str)
    g = data.gdp_level_latest().rename("value").reset_index()
    g.columns = ["period", "value"]
    g["period"] = g["period"].astype(str)
    g["series"] = "gdp"
    now = pd.concat([long, g[["period", "series", "value"]]], ignore_index=True)
    now["value"] = now["value"].astype(float).round(6)
    old = pd.read_csv(path, dtype={"period": str}) if path.exists() else pd.DataFrame()
    if not old.empty:
        last = old.drop_duplicates(["series", "period"], keep="last").set_index(
            ["series", "period"])["value"]
        prev = now.set_index(["series", "period"]).index.map(last.to_dict().get)
        prev = pd.to_numeric(pd.Series(prev, index=now.index), errors="coerce")
        now = now[prev.isna() | ((now["value"] - prev).abs() > 1e-6)]
    if now.empty:
        return 0
    now = now.assign(date=str(as_of.date()), seeded=old.empty)
    now = now[["series", "date", "period", "value", "seeded"]].sort_values(["series", "period"])
    pd.concat([old, now], ignore_index=True).to_csv(path, index=False)
    return len(now)


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT,
                                       text=True).strip()
    except Exception:
        return ""


def pack(xm: pd.DataFrame, yq: pd.DataFrame) -> pd.DataFrame:
    """Monthly inputs with GDP placed at the last month of each quarter."""
    out = xm.copy()
    g = yq["gdp"].copy()
    g.index = g.index.asfreq("M", how="end")
    out["gdp"] = g.reindex(out.index)
    out.index = out.index.astype(str)
    out.index.name = "month"
    return out


def unpack(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = df.copy()
    df.index = pd.PeriodIndex(df.index, freq="M")
    g = df.pop("gdp")
    g = g[g.index.month % 3 == 0]
    g.index = g.index.asfreq("Q")
    return df, g.dropna().to_frame("gdp")


def inputs_hash(packed: pd.DataFrame) -> str:
    txt = packed.round(6).to_csv(float_format="%.6f")
    return hashlib.sha256(txt.encode()).hexdigest()[:16]


def past_errors(log: pd.DataFrame) -> pd.DataFrame:
    """Signed errors vs first release: the pseudo-real-time replay up to its last target, then
    the live log."""
    rows = []
    if REPLAY.exists():
        r = pd.read_csv(REPLAY)
        r = r[r["model"] == REPLAY_SPEC][["target", "forecast"]]
        rows.append(r)
    if not log.empty:
        last_replay = rows[0]["target"].max() if rows else ""
        rows.append(log[log["target"] > last_replay][["target", "raw_qoq"]]
                    .rename(columns={"raw_qoq": "forecast"}))
    if not rows:
        return pd.DataFrame(columns=["target", "error"])
    e = pd.concat(rows, ignore_index=True)
    e["target"] = e["target"].map(lambda s: pd.Period(s, "Q"))
    first = dfm14.first_release()
    e["error"] = e["forecast"] - e["target"].map(first)
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    as_of = pd.Timestamp(a.as_of) if a.as_of else pd.Timestamp.today().normalize()
    (OUT / "inputs").mkdir(parents=True, exist_ok=True)
    log_file, news_file = OUT / "log.csv", OUT / "news.csv"
    log = pd.read_csv(log_file) if log_file.exists() else pd.DataFrame()
    if as_of == pd.Timestamp.today().normalize():
        n = record_releases(as_of, OUT / "releases.csv")
        print(f"{n} new or revised input values recorded in releases.csv")

    v = data.vintage(as_of)
    targets = backtest.targets_for(as_of)
    xm, yq = models.dfm_inputs(v, dfm14.SERIES)
    if list(xm.columns) != dfm14.SERIES:
        raise SystemExit(f"DFM-14 needs all 14 inputs, got {list(xm.columns)}")
    packed = pack(xm, yq)
    h = inputs_hash(packed)
    if not log.empty and not a.force and log["inputs_hash"].iloc[-1] == h:
        print(f"DFM-14 inputs unchanged since {log['as_of'].iloc[-1]} ({h}); nothing logged.")
        return

    pred, res = dfm14.predict(v, targets)
    adj = dfm14.bias_adjustment(past_errors(log), as_of)
    yoy_raw = {t: nowcast.yoy_from_qoq(t, pred) for t in pred}
    adj_q = {t: f - adj for t, f in pred.items()}
    yoy_adj = {t: nowcast.yoy_from_qoq(t, adj_q) for t in adj_q}
    last_obs = ";".join(f"{c}:{xm[c].last_valid_index()}" for c in xm.columns)
    run = dict(as_of=as_of.date(), run_utc=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M"),
               data_commit=git_commit(), inputs_hash=h, last_gdp=str(v.last_q),
               last_obs=last_obs, em_iterations=int(res.mle_retvals["iter"]))
    rows = [dict(run, target=str(t), horizon=targets[t], raw_qoq=pred[t], bias_adj=adj,
                 adj_qoq=adj_q[t], raw_yoy=yoy_raw[t], adj_yoy=yoy_adj[t]) for t in pred]

    # News since the previous logged run, at today's parameters
    news_rows = []
    if not log.empty:
        prev = log[log["as_of"] == log["as_of"].iloc[-1]]
        prev_file = OUT / "inputs" / f"{prev['as_of'].iloc[0]}.csv.gz"
        if prev_file.exists():
            px, py = unpack(pd.read_csv(prev_file, index_col="month"))
            for t in pred:
                p = prev[prev["target"] == str(t)]
                if p.empty:
                    continue
                n = res.news(px, endog_quarterly=py, comparison_type="previous",
                             impact_date=t.asfreq("M", how="end"), impacted_variable="gdp")
                old_at_new = float(n.prev_impacted_forecasts["gdp"].iloc[0])
                new_val = float(n.post_impacted_forecasts["gdp"].iloc[0])
                base = dict(as_of=as_of.date(), previous=p["as_of"].iloc[0], target=str(t))
                news_rows.append(dict(base, kind="reestimation", series="", period="",
                                      expected=np.nan, observed=np.nan,
                                      impact=old_at_new - float(p["raw_qoq"].iloc[0])))
                rev = n.revision_impacts
                if rev is not None and len(rev) and "gdp" in rev:
                    news_rows.append(dict(base, kind="revisions", series="", period="",
                                          expected=np.nan, observed=np.nan,
                                          impact=float(np.nansum(rev["gdp"].to_numpy()))))
                for idx, r in n.details_by_impact.iterrows():
                    news_rows.append(dict(base, kind="news", series=idx[3], period=str(idx[2]),
                                          expected=r["forecast (prev)"], observed=r["observed"],
                                          impact=r["impact"]))
                # convention break between filtered forecast and smoothed backcast at h >= 3
                gap = pred[t] - new_val
                if abs(gap) > 1e-9:
                    news_rows.append(dict(base, kind="smoothing", series="", period="",
                                          expected=np.nan, observed=np.nan, impact=gap))

    packed.to_csv(OUT / "inputs" / f"{as_of.date()}.csv.gz", float_format="%.6f")
    new_log = pd.concat([log, pd.DataFrame(rows)], ignore_index=True)[LOG_COLUMNS]
    new_log.to_csv(log_file, index=False, float_format="%.4f")
    latest = pd.DataFrame(rows)[["as_of", "target", "horizon", "adj_qoq", "adj_yoy", "bias_adj",
                                 "raw_qoq", "raw_yoy", "last_gdp"]]
    latest.to_csv(OUT / "latest.csv", index=False, float_format="%.4f")
    if news_rows:
        nw = pd.DataFrame(news_rows)
        old = pd.read_csv(news_file) if news_file.exists() else pd.DataFrame()
        pd.concat([old, nw], ignore_index=True).to_csv(news_file, index=False, float_format="%.5f")
        print(nw.groupby(["target", "kind"])["impact"].sum().round(3).to_string())
    print(pd.DataFrame(rows)[["target", "horizon", "adj_qoq", "adj_yoy", "raw_qoq", "raw_yoy"]]
          .round(2).to_string(index=False))


if __name__ == "__main__":
    main()
