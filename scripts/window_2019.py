"""Focus on 2019-2026: re-rank every replayed model on 2019Q1-2026Q3 (pandemic excluded) and
2022Q1-2026Q3, and test DFM-14 estimated on shorter samples (from 2013 and from 2017).

    python scripts/window_2019.py fit      # DFM-14 with later estimation starts (resumes)
    python scripts/window_2019.py report

Reads results/dfm14/forecasts.csv and realtime_grid.csv, results/round2/forecasts.csv and
results/bias/forecasts.csv. Outputs in results/window_2019/.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from nowcast_model import backtest, config, data, dfm14  # noqa: E402
import dfm14_realtime as rt  # noqa: E402

OUT = ROOT / "results" / "window_2019"
STARTS = {"DFM-14 from 2013": "2013Q1", "DFM-14 from 2017": "2017Q1"}
FIRST_DATE = pd.Timestamp("2018-10-15")       # first forecast date for 2019Q1 targets
COVID = {str(q) for q in config.COVID_EVAL}
PERIODS = {"2019Q1-2026Q3 ex COVID": ("2019Q1", "2026Q3"), "2022Q1-2026Q3": ("2022Q1", "2026Q3"),
           "2024Q1-2026Q3": ("2024Q1", "2026Q3")}


def fit_date(date):
    v = data.vintage(date)
    tg = backtest.targets_for(date)
    rows = []
    for name, start in STARTS.items():
        try:
            pred, res = dfm14.predict(v, tg, est_start=pd.Period(start, "Q"))
            ok = res.model.k_endog_M == len(dfm14.SERIES)   # all 14 inputs need 36 observations
        except Exception as e:
            print(date.date(), name, repr(e), flush=True)
            pred, ok = {t: np.nan for t in tg}, False
        rows += [dict(model=name, as_of=str(date.date()), target=str(t), horizon=h,
                      forecast=pred[t] if ok else np.nan) for t, h in tg.items()]
    return rows


def run_fit():
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "dfm_starts.csv"
    done = set(pd.read_csv(f)["as_of"]) if f.exists() else set()
    ds = [d for d in rt.dates() if d >= FIRST_DATE and str(d.date()) not in done]
    with ProcessPoolExecutor(4) as ex:
        for fu in as_completed([ex.submit(fit_date, d) for d in ds]):
            pd.DataFrame(fu.result()).to_csv(f, mode="a", header=not f.exists(), index=False,
                                             float_format="%.6f")


def load() -> pd.DataFrame:
    cols = ["model", "as_of", "target", "horizon", "forecast"]
    a = pd.read_csv(rt.OUT / "forecasts.csv")[cols]
    g = pd.read_csv(rt.OUT / "realtime_grid.csv")
    g = g[g["model"].isin(rt.GRID)][cols]
    g["model"] = "grid " + g["model"]
    r2 = pd.read_csv(ROOT / "results" / "round2" / "forecasts.csv")[cols]
    r2 = r2[~r2["model"].isin(a["model"].unique())]
    b = pd.read_csv(ROOT / "results" / "bias" / "forecasts.csv")
    b = b[b["variant"] != "none"]
    b["model"] = b["model"] + " | " + b["variant"]
    s = pd.read_csv(OUT / "dfm_starts.csv")[cols]
    return pd.concat([a, g, r2, b[cols], s], ignore_index=True)


def report():
    fc = load()
    fc = fc[(fc["as_of"] != rt.CURRENT) & ~fc["target"].isin(COVID)]
    first = {str(q): v for q, v in dfm14.first_release().items()}
    fc["error"] = fc["forecast"] - fc["target"].map(first)
    piv = fc.pivot_table(index=["as_of", "target"], columns="model", values="error")
    lines = ["# Re-ranking on 2019-2026", "",
             "RMSE in pp against the first OECD release, equal weight per quarter and horizon. "
             "DM p compares with DFM-14 on squared errors averaged per quarter (two-sided). "
             "With this many comparisons, about 1 in 10 models will show p < 0.10 by chance.", ""]
    rows = []
    for label, (a, b) in PERIODS.items():
        sel = piv[[a <= t <= b for t in piv.index.get_level_values("target")]]
        sel = sel.loc[:, sel.notna().mean() > 0.99].dropna()
        nq = sel.index.get_level_values("target").nunique()
        base_q = (sel["DFM-14"] ** 2).groupby(level="target").mean()
        ar = np.sqrt((sel["AR(1)"] ** 2).mean())
        for m in sel.columns:
            rm = np.sqrt((sel[m] ** 2).mean())
            dq = (sel[m] ** 2).groupby(level="target").mean() - base_q
            wins = int((dq < 0).sum())
            rows.append(dict(period=label, model=m, quarters=nq, forecasts=len(sel), rmse=rm,
                             rel_ar=rm / ar, rel_dfm14=rm / np.sqrt((sel["DFM-14"] ** 2).mean()),
                             bias=sel[m].mean(), quarters_better=wins,
                             dm_p=rt.dm_pvalue(dq) if m != "DFM-14" else np.nan))
    sc = pd.DataFrame(rows)
    sc.to_csv(OUT / "scores.csv", index=False, float_format="%.4f")
    for label in PERIODS:
        s = sc[sc["period"] == label].sort_values("rmse")
        nq = int(s["quarters"].iloc[0])
        lines += [f"## {label}: {nq} quarters, {len(s)} models (top 20, plus AR and DFM-14)", "",
                  "| Rank | Model | RMSE | vs DFM-14 | vs AR(1) | Bias | Quarters better than DFM-14 | DM p |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|"]
        s = s.reset_index(drop=True)
        show = s[(s.index < 20) | s["model"].isin(["AR(1)", "DFM-14"])]
        for i, r in show.iterrows():
            p = "" if np.isnan(r.dm_p) else f"{r.dm_p:.2f}"
            lines.append(f"| {i + 1} | {r.model} | {r.rmse:.3f} | {r.rel_dfm14:.2f} | {r.rel_ar:.2f} | "
                         f"{r.bias:+.3f} | {r.quarters_better}/{nq} | {p} |")
        lines.append("")
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    {"fit": run_fit, "report": report}[sys.argv[1]]()
