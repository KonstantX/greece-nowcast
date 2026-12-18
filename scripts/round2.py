"""Round 2: can anything beat DFM-14? Same real-time replay and first-release scoring as
scripts/dfm14_realtime.py (run that first: this reuses its grid and pools).

    python scripts/round2.py dfm       # DFM variants: estimation samples, sector blocks (resumes)
    python scripts/round2.py parts     # every single-indicator bridge and U-MIDAS forecast (resumes)
    python scripts/round2.py report    # real-time selection, bias correction, combinations

Outputs in results/round2/.
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from nowcast_model import backtest, config, data, dfm14, models  # noqa: E402
import dfm14_realtime as rt  # noqa: E402

OUT = ROOT / "results" / "round2"
WORKERS = int(os.environ.get("WORKERS", "4"))
P14 = dfm14.SERIES
REAL = ["ip", "retail", "exp_vol", "imp_goods", "elec_cons", "veh_pcars_new"]
SURVEY = ["conf_ind", "conf_serv", "conf_cons", "conf_retail", "conf_constr"]
LABOUR = ["unemp", "ergani_balance"]
TOUR = ["nights", "arrivals", "flights_gr"]


def sector_blocks():
    f = {}
    for name, group in (("real", REAL), ("survey", SURVEY), ("labour", LABOUR), ("tourism", TOUR)):
        for s in group:
            f[s] = ["global", name]
    f["gdp"] = ["global", "real", "survey", "labour", "tourism"]
    return f


DFM_SPECS = {
    "DFM-14 from 2008": dict(series=P14, factors=2, factor_order=1, est_start="2008Q1"),
    "DFM-14 rolling 10y": dict(series=P14, factors=2, factor_order=1, est_start="roll40"),
    "DFM-14 + flights from 2008": dict(series=P14 + ["flights_gr"], factors=2, factor_order=1,
                                       est_start="2008Q1"),
    "Sector-block DFM": dict(series=REAL + SURVEY + LABOUR + TOUR, factors=sector_blocks(),
                             factor_order=1),
}


def est_start_for(spec, v):
    s = spec.get("est_start")
    if s is None:
        return None
    if s == "roll40":
        return v.last_q - 40
    return pd.Period(s, "Q")


def dfm_date(date, names):
    v = data.vintage(date)
    tg = backtest.targets_for(date)
    rows = []
    for n in names:
        s = DFM_SPECS[n]
        try:
            pred, res = dfm14.predict(v, tg, series=s["series"], factors=s["factors"],
                                      factor_order=s["factor_order"],
                                      est_start=est_start_for(s, v))
            it = int(res.mle_retvals["iter"])
        except Exception as e:
            print(date.date(), n, repr(e), flush=True)
            pred, it = {t: np.nan for t in tg}, -1
        rows += [dict(model=n, as_of=str(date.date()), target=str(t), horizon=h,
                      forecast=pred[t], iterations=it) for t, h in tg.items()]
    return rows


def parts_date(date):
    v = data.vintage(date)
    tg = backtest.targets_for(date)
    rows = []
    for method, fn in (("bridge", models.bridge_pool), ("umidas", models.umidas_pool)):
        _, parts = fn(v, list(tg), return_parts=True)
        for t, h in tg.items():
            rows += [dict(as_of=str(date.date()), target=str(t), horizon=h,
                          model=f"{method}:{c}", forecast=f) for c, f in parts[t].items()]
    return rows


def resume_run(file, func, jobs):
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{len(jobs)} dates to fit", flush=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(func, *j) for j in jobs]
        for i, fu in enumerate(as_completed(futs), 1):
            pd.DataFrame(fu.result()).to_csv(file, mode="a", header=not file.exists(),
                                             index=False, float_format="%.6f")
            if i % 20 == 0:
                print(f"{i}/{len(jobs)}", flush=True)


def run_dfm():
    f = OUT / "dfm.csv"
    done = set(zip(*pd.read_csv(f)[["model", "as_of"]].T.values)) if f.exists() else set()
    jobs = [(d, [n for n in DFM_SPECS if (n, str(d.date())) not in done]) for d in rt.dates()]
    resume_run(f, dfm_date, [j for j in jobs if j[1]])


def run_parts():
    f = OUT / "parts.csv"
    done = set(pd.read_csv(f, usecols=["as_of"])["as_of"]) if f.exists() else set()
    resume_run(f, parts_date, [(d,) for d in rt.dates() if str(d.date()) not in done])


# ---------------------------------------------------------------------------- real-time tools


@lru_cache(maxsize=None)
def vintage_gdp(as_of: str) -> pd.Series:
    y = data.gdp_vintage(pd.Timestamp(as_of))
    y.index = y.index.astype(str)
    return y


def visible_errors(fc: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """Errors measurable on `as_of`: past forecasts of released, non-pandemic quarters, against
    the GDP estimate published by then."""
    d = pd.Timestamp(as_of)
    past = fc[(fc["as_of_ts"] < d) & (fc["release"] <= d) & ~fc["covid"]]
    y = vintage_gdp(as_of)
    e = past.assign(error=past["forecast"] - past["target"].map(y))
    return e.dropna(subset=["error"])


def prep(fc: pd.DataFrame) -> pd.DataFrame:
    fc = fc.copy()
    fc["as_of_ts"] = pd.to_datetime(fc["as_of"])
    tq = fc["target"].map(lambda s: pd.Period(s, "Q"))
    rel = {q: q.end_time.normalize() + pd.Timedelta(days=config.GDP_LAG_DAYS) for q in tq.unique()}
    fc["release"] = tq.map(rel)
    covid = {str(q) for q in config.COVID_EVAL}
    fc["covid"] = fc["target"].isin(covid)
    return fc


MIN_Q = 8


def topk(parts: pd.DataFrame, ks=(1, 3, 5, 10)) -> pd.DataFrame:
    """Average of the k single-indicator models with the lowest visible MSE at the same horizon
    (equal weight per quarter), chosen afresh on every date."""
    parts = prep(parts)
    rows = []
    for d in sorted(parts["as_of"].unique()):
        today = parts[parts["as_of"] == d]
        e = visible_errors(parts, d)
        if e["target"].nunique() < MIN_Q:
            continue
        mse = (e.assign(se=e["error"] ** 2).groupby(["model", "horizon", "target"])["se"].mean()
               .groupby(["model", "horizon"]).agg(["mean", "count"]))
        mse = mse[mse["count"] >= MIN_Q]["mean"]
        for (t, h), g in today.groupby(["target", "horizon"]):
            if h not in mse.index.get_level_values("horizon"):
                continue
            m = mse.xs(h, level="horizon").reindex(g["model"]).dropna().sort_values()
            f = g.set_index("model")["forecast"]
            for k in ks:
                best = m.index[:k]
                rows.append(dict(as_of=d, target=t, horizon=h, model=f"Top {k} indicators",
                                 forecast=f[best].mean(), picks=";".join(best)))
    return pd.DataFrame(rows)


def bias_corrected(fc: pd.DataFrame, models_: list[str], window=8, min_q=4, since="2015Q1"):
    """Subtract each model's mean visible error over its last `window` released quarters
    (targets from `since`, pandemic excluded), recomputed on every date."""
    fc = prep(fc[fc["model"].isin(models_)])
    fc = fc[fc["target"] >= "2011Q1"]
    rows = []
    for d in sorted(fc["as_of"].unique()):
        e = visible_errors(fc, d)
        e = e[e["target"] >= since]
        adj = (e.groupby(["model", "target"])["error"].mean().groupby("model")
               .apply(lambda s: s.sort_index().tail(window).mean() if len(s) >= min_q else 0.0))
        today = fc[fc["as_of"] == d]
        for _, r in today.iterrows():
            rows.append(dict(as_of=d, target=r["target"], horizon=r["horizon"],
                             model=r["model"] + ", bias-corrected",
                             forecast=r["forecast"] - adj.get(r["model"], 0.0)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------- report

PERIODS = rt.PERIODS


def score_table(fc: pd.DataFrame, order: list[str]) -> tuple[list[str], pd.DataFrame]:
    first = dfm14.first_release()
    h = fc[fc["as_of"] != rt.CURRENT].copy()
    h["tq"] = h["target"].map(lambda s: pd.Period(s, "Q"))
    h = h[~h["tq"].isin(config.COVID_EVAL)]
    h["error"] = h["forecast"] - h["tq"].map(first)
    piv = h.pivot_table(index=["as_of", "target"], columns="model", values="error")
    lines, summary = [], []
    for label, (a, b) in PERIODS.items():
        sel = piv[[a <= t <= b for t in piv.index.get_level_values("target")]]
        cols = [m for m in order if m in sel.columns]
        common = sel[cols].dropna()
        nq = common.index.get_level_values("target").nunique()
        ar = np.sqrt((common["AR(1)"] ** 2).mean())
        base_q = (common["DFM-14"] ** 2).groupby(level="target").mean()
        lines += [f"### {label} ({nq} quarters)", "",
                  "| Model | RMSE | vs AR(1) | vs DFM-14 | Bias | DM p vs DFM-14 |",
                  "|---|---:|---:|---:|---:|---:|"]
        dfm_rm = np.sqrt((common["DFM-14"] ** 2).mean())
        for m in cols:
            rm = np.sqrt((common[m] ** 2).mean())
            dq = (common[m] ** 2).groupby(level="target").mean() - base_q
            p = rt.dm_pvalue(dq) if m != "DFM-14" else np.nan
            lines.append(f"| {m} | {rm:.3f} | {rm / ar:.2f} | {rm / dfm_rm:.2f} | "
                         f"{common[m].mean():+.3f} | {'' if np.isnan(p) else f'{p:.2f}'} |")
            summary.append(dict(period=label, model=m, quarters=nq, rmse=rm, rel_ar=rm / ar,
                                rel_dfm14=rm / dfm_rm, bias=common[m].mean(), dm_p=p))
        lines.append("")
    # horizons, full window
    a, b = PERIODS["2015Q1-2026Q3 ex COVID"]
    sel = piv[[a <= t <= b for t in piv.index.get_level_values("target")]]
    common = sel[[m for m in order if m in sel.columns]].dropna()
    hz = h.set_index(["as_of", "target"]).loc[common.index].reset_index()
    byh = hz[hz["model"].isin(common.columns)].groupby(["model", "horizon"])["error"] \
        .apply(lambda e: np.sqrt((e ** 2).mean())).unstack("horizon")
    byh = byh.reindex([m for m in order if m in byh.index])
    names = ["Fcst m1", "Fcst m2", "Fcst m3", "Now m1", "Now m2", "Now m3", "Back m1", "Back m2"]
    lines += ["### RMSE by horizon, 2015Q1-2026Q3 ex COVID", "",
              "| Model | " + " | ".join(names) + " |", "|---|" + "---:|" * 8]
    for m, r in byh.iterrows():
        lines.append(f"| {m} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    return lines, pd.DataFrame(summary)


def report():
    base = pd.read_csv(rt.OUT / "forecasts.csv")
    base = base[base["model"].isin(["AR(1)", "Bridge pool", "U-MIDAS pool", "DFM-14",
                                    "14x2p1+tbfl"])]
    base["model"] = base["model"].replace({"14x2p1+tbfl": "DFM-14 + tourism factor"})
    d2 = pd.read_csv(OUT / "dfm.csv")[["as_of", "target", "horizon", "model", "forecast"]]
    parts = pd.read_csv(OUT / "parts.csv")
    tk = topk(parts)
    tk.to_csv(OUT / "topk.csv", index=False, float_format="%.6f")
    fc = pd.concat([base, d2, tk.drop(columns="picks")], ignore_index=True)

    # combinations of DFM-14 with the best indicators
    w = fc.pivot_table(index=["as_of", "target", "horizon"], columns="model", values="forecast")
    for k in (3, 5):
        c = w[["DFM-14", f"Top {k} indicators"]].mean(axis=1, skipna=False)
        fc = pd.concat([fc, c.rename("forecast").reset_index().assign(
            model=f"DFM-14 + top {k} indicators")], ignore_index=True)

    # bias correction, real time
    bc_models = ["AR(1)", "DFM-14", "Bridge pool", "Top 5 indicators", "DFM-14 + top 5 indicators",
                 "DFM-14 rolling 10y", "DFM-14 from 2008"]
    bc = bias_corrected(fc, bc_models)
    fc = pd.concat([fc, bc], ignore_index=True)
    w = fc.pivot_table(index=["as_of", "target", "horizon"], columns="model", values="forecast")
    c = w[["DFM-14, bias-corrected", "Top 5 indicators, bias-corrected"]].mean(axis=1, skipna=False)
    fc = pd.concat([fc, c.rename("forecast").reset_index().assign(
        model="DFM-14 + top 5, each bias-corrected")], ignore_index=True)
    fc.to_csv(OUT / "forecasts.csv", index=False, float_format="%.6f")

    order = ["AR(1)", "AR(1), bias-corrected", "Bridge pool", "U-MIDAS pool", "DFM-14",
             "DFM-14, bias-corrected", "DFM-14 from 2008", "DFM-14 from 2008, bias-corrected",
             "DFM-14 rolling 10y", "DFM-14 rolling 10y, bias-corrected",
             "DFM-14 + flights from 2008", "DFM-14 + tourism factor", "Sector-block DFM",
             "Top 1 indicators", "Top 3 indicators", "Top 5 indicators", "Top 10 indicators",
             "Top 5 indicators, bias-corrected", "DFM-14 + top 3 indicators",
             "DFM-14 + top 5 indicators", "DFM-14 + top 5 indicators, bias-corrected",
             "DFM-14 + top 5, each bias-corrected"]
    lines, summary = score_table(fc, order)
    summary.to_csv(OUT / "scores.csv", index=False, float_format="%.4f")

    # which indicators get picked
    p = tk[tk["model"] == "Top 5 indicators"]
    picks = p["picks"].str.split(";").explode().value_counts(normalize=False)
    share = (picks / len(p)).head(15)
    lines += ["", "### Indicators most often in the real-time top 5 (share of forecasts)", "",
              "| Indicator | Share |", "|---|---:|"]
    lines += [f"| {k} | {v:.0%} |" for k, v in share.items()]
    now = p[p["as_of"] == rt.CURRENT][["target", "horizon", "picks"]]
    lines += ["", f"Top 5 on {rt.CURRENT}: " + "; ".join(
        f"{r.target}: {r.picks.replace(';', ', ')}" for r in now.itertuples())]

    cur = fc[fc["as_of"] == rt.CURRENT].pivot_table(index="model", columns="target",
                                                     values="forecast")
    cur = cur.reindex([m for m in order if m in cur.index])
    cur.to_csv(OUT / "current.csv", float_format="%.4f")
    lines += ["", f"### Forecasts on {rt.CURRENT} (q/q %)", "",
              "| Model | " + " | ".join(cur.columns) + " |", "|---|" + "---:|" * len(cur.columns)]
    lines += [f"| {m} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |"
              for m, r in cur.iterrows()]
    (OUT / "tables.md").write_text("# Round 2 scores\n\nRMSE in pp against the first OECD "
                                   "release, equal weight per quarter and horizon.\n\n"
                                   + "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    {"dfm": run_dfm, "parts": run_parts, "report": report}[sys.argv[1]]()
