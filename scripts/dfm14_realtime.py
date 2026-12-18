"""DFM-14 out of sample: the 16-specification grid replayed 2012-2026, specification selection
repeated at every forecast date with only the information available then, accuracy-weighted
combinations with the bridge and U-MIDAS pools, and a tourism block.

    python scripts/dfm14_realtime.py grid      # ~35 min on 4 cores, resumes
    python scripts/dfm14_realtime.py pools     # AR(1), bridge, U-MIDAS on the same dates, resumes
    python scripts/dfm14_realtime.py report    # selection, combinations, scores, tables

Outputs in results/dfm14/. Forecast dates are the 15th of each month from October 2011, plus
the current date; targets and horizons follow nowcast_model/backtest.py. Monthly data are today's
revised values cut at their publication lags (pseudo-real-time); GDP is the OECD edition
available on each date. COVID months are masked as in the other models.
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

from nowcast_model import backtest, config, data, dfm14, models  # noqa: E402

OUT = ROOT / "results" / "dfm14"
CURRENT = "2026-12-18"
WORKERS = int(os.environ.get("WORKERS", "4"))

# ---------------------------------------------------------------------------- specifications

P14 = dfm14.SERIES
P19 = P14 + ["exp_goods", "imp_vol_cap", "bop_serv_exp", "bop_goods_exp", "bop_ca"]
TOURISM = ["nights", "arrivals"]


def tourism_blocks(series):
    f = {s: ["global"] for s in series}
    for s in series:
        if s in TOURISM or s.startswith("flights_"):
            f[s] = ["global", "tourism"]
    f["gdp"] = ["global", "tourism"]
    return f


SPECS = {f"{n}x{f}p{p}": dict(series=panel, factors=f, factor_order=p)
         for n, panel in ((14, P14), (19, P19)) for f in (1, 2) for p in (1, 2, 3, 4)}
GRID = list(SPECS)  # the 16 specifications searched for DFM-14
EXTRA = {
    # flights added to the two global factors
    "14x2p1+fl": dict(series=P14 + ["flights_gr"], factors=2, factor_order=1),
    # two global factors plus a tourism factor on nights and arrivals (and GDP)
    "14x2p1+tb": dict(series=P14 + ["arrivals"], factors=tourism_blocks(P14 + ["arrivals"]),
                      factor_order=1, factor_multiplicities={"global": 2}),
    # the same tourism factor with flights
    "14x2p1+tbfl": dict(series=P14 + ["arrivals", "flights_gr"],
                        factors=tourism_blocks(P14 + ["arrivals", "flights_gr"]),
                        factor_order=1, factor_multiplicities={"global": 2}),
}
SPECS.update(EXTRA)
FROZEN = "14x2p1"


def dates() -> list[pd.Timestamp]:
    ds = backtest.asof_dates(config.BACKTEST_FIRST_TARGET, "2026-12-15")
    return ds + [pd.Timestamp(CURRENT)]


# ---------------------------------------------------------------------------- grid


def fit_date(date: pd.Timestamp, names: list[str]) -> list[dict]:
    v = data.vintage(date)
    tg = backtest.targets_for(date)
    rows = []
    for name in names:
        s = SPECS[name]
        try:
            pred, res = dfm14.predict(v, tg, series=s["series"], factors=s["factors"],
                                      factor_order=s["factor_order"],
                                      factor_multiplicities=s.get("factor_multiplicities"))
            it, k = int(res.mle_retvals["iter"]), int(res.model.k_endog_M)
        except Exception as e:  # keep going; record the failure
            print(date.date(), name, repr(e), flush=True)
            pred, it, k = {t: np.nan for t in tg}, -1, 0
        rows += [dict(model=name, as_of=str(date.date()), target=str(t), horizon=h,
                      forecast=pred[t], inputs=k, iterations=it) for t, h in tg.items()]
    return rows


def run_grid():
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "realtime_grid.csv"
    done = set()
    if f.exists():
        old = pd.read_csv(f)
        done = set(zip(old["model"], old["as_of"]))
    jobs = []
    for d in dates():
        todo = [n for n in SPECS if (n, str(d.date())) not in done]
        if todo:
            jobs.append((d, todo))
    print(f"{len(jobs)} dates to fit", flush=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(fit_date, d, n) for d, n in jobs]
        for i, fu in enumerate(as_completed(futs), 1):
            r = pd.DataFrame(fu.result())
            r.to_csv(f, mode="a", header=not f.exists(), index=False, float_format="%.6f")
            if i % 10 == 0:
                print(f"{i}/{len(jobs)}", flush=True)
    g = pd.read_csv(f).drop_duplicates(["model", "as_of", "target"], keep="last")
    g.sort_values(["model", "as_of", "target"]).to_csv(f, index=False, float_format="%.6f")


def pools_date(date):
    return backtest.run_date(date, ["ar", "bridge", "umidas"])


def run_pools():
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "realtime_pools.csv"
    done = set(pd.read_csv(f)["as_of"].astype(str)) if f.exists() else set()
    todo = [d for d in dates() if str(d.date()) not in done]
    print(f"{len(todo)} dates to fit", flush=True)
    with ProcessPoolExecutor(WORKERS) as ex:
        futs = [ex.submit(pools_date, d) for d in todo]
        for i, fu in enumerate(as_completed(futs), 1):
            pd.DataFrame(fu.result()).drop(columns="seconds").to_csv(
                f, mode="a", header=not f.exists(), index=False, float_format="%.6f")
            if i % 10 == 0:
                print(f"{i}/{len(todo)}", flush=True)


# ---------------------------------------------------------------------------- real-time scoring


def known_errors(fc: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Errors of past forecasts as they could be measured on `as_of`: only target quarters
    already released, against the GDP estimate published by then (the OECD edition available
    on `as_of`), pandemic quarters left out."""
    y = data.gdp_vintage(as_of)
    past = fc[(pd.to_datetime(fc["as_of"]) < as_of)].copy()
    past["tq"] = past["target"].map(lambda s: pd.Period(s, "Q"))
    keep = [data.gdp_released(q, as_of) and q not in config.COVID_EVAL for q in past["tq"]]
    past = past[np.array(keep, dtype=bool)]
    past["error"] = past["forecast"] - past["tq"].map(y)
    return past.dropna(subset=["error"])


def mse_by_quarter(e: pd.DataFrame, by=("model",)) -> pd.Series:
    """Mean squared error with equal weight per target quarter."""
    q = e.groupby(list(by) + ["tq"])["error"].apply(lambda s: (s ** 2).mean())
    return q.groupby(level=list(range(len(by)))).mean()


MIN_Q = 8      # quarters of track record before a real-time choice is made
WINDOW = 12    # trailing quarters for the rolling variants


def realtime_choices(grid: pd.DataFrame, pools: pd.DataFrame) -> pd.DataFrame:
    """For each forecast date, the specification and combination weights an analyst could have
    chosen with the errors visible on that date."""
    grid16 = grid[grid["model"].isin(GRID)]
    comb = pd.concat([grid[grid["model"] == FROZEN],
                      pools[pools["model"].isin(["bridge", "umidas"])]], ignore_index=True)
    out = []
    for d in sorted(grid["as_of"].unique()):
        ts = pd.Timestamp(d)
        today = grid16[grid16["as_of"] == d]
        e = known_errors(grid16, ts)
        nq = e["tq"].nunique()
        row = dict(as_of=d, track_quarters=nq)
        if nq >= MIN_Q:
            m = mse_by_quarter(e)
            row["select_expanding"] = m.idxmin()
            recent = e[e["tq"].isin(sorted(e["tq"].unique())[-WINDOW:])]
            row["select_rolling"] = mse_by_quarter(recent).idxmin()
            # per-horizon choice: the specification with the lowest MSE at each horizon
            mh = mse_by_quarter(e, by=("model", "horizon")).unstack("model")
            for h in today["horizon"].unique():
                row[f"select_h{h}"] = mh.loc[h].idxmin() if h in mh.index else m.idxmin()
        ce = known_errors(comb, ts)
        if ce["tq"].nunique() >= MIN_Q:
            mh = mse_by_quarter(ce, by=("model", "horizon")).unstack("model")
            for h in today["horizon"].unique():
                inv = 1 / mh.loc[h] if h in mh.index else 1 / mse_by_quarter(ce)
                w = inv / inv.sum()
                for k, val in w.items():
                    row[f"w_{k}_h{h}"] = val
        out.append(row)
    return pd.DataFrame(out)


def assemble(grid: pd.DataFrame, pools: pd.DataFrame, ch: pd.DataFrame) -> pd.DataFrame:
    """Every competing forecast in one long table (model, as_of, target, horizon, forecast)."""
    wide = grid.pivot_table(index=["as_of", "target", "horizon"], columns="model",
                            values="forecast").reset_index()
    pw = pools.pivot_table(index=["as_of", "target", "horizon"], columns="model",
                           values="forecast").reset_index()
    wide = wide.merge(pw, on=["as_of", "target", "horizon"], how="left")
    wide = wide.merge(ch, on="as_of", how="left")
    rows = []
    for _, r in wide.iterrows():
        base = dict(as_of=r["as_of"], target=r["target"], horizon=int(r["horizon"]))
        add = lambda m, f: rows.append(dict(base, model=m, forecast=f))  # noqa: E731
        add("AR(1)", r["ar"])
        add("Bridge pool", r["bridge"])
        add("U-MIDAS pool", r["umidas"])
        add("DFM-14", r[FROZEN])
        for n in EXTRA:
            add(n, r[n])
        if isinstance(r.get("select_expanding"), str):
            add("Selected, expanding", r[r["select_expanding"]])
            add("Selected, rolling 12q", r[r["select_rolling"]])
            hk = f"select_h{int(r['horizon'])}"
            add("Selected, by horizon", r[r[hk]] if isinstance(r.get(hk), str) else np.nan)
        else:
            for m in ("Selected, expanding", "Selected, rolling 12q", "Selected, by horizon"):
                add(m, np.nan)
        add("Equal: DFM-14, bridge, U-MIDAS", np.nanmean([r[FROZEN], r["bridge"], r["umidas"]]))
        ws = {k: r.get(f"w_{k}_h{int(r['horizon'])}") for k in (FROZEN, "bridge", "umidas")}
        if all(pd.notna(w) for w in ws.values()):
            add("Weighted: DFM-14, bridge, U-MIDAS", sum(ws[k] * r[k] for k in ws))
        else:
            add("Weighted: DFM-14, bridge, U-MIDAS", np.nan)
    out = pd.DataFrame(rows)
    return out


# ---------------------------------------------------------------------------- reporting

PERIODS = {
    "2015Q1-2026Q3 ex COVID": ("2015Q1", "2026Q3"),
    "2015Q1-2019Q4": ("2015Q1", "2019Q4"),
    "2022Q1-2026Q3": ("2022Q1", "2026Q3"),
    "2024Q1-2026Q3": ("2024Q1", "2026Q3"),
}
ORDER = ["AR(1)", "Bridge pool", "U-MIDAS pool", "DFM-14", "Selected, expanding",
         "Selected, rolling 12q", "Selected, by horizon", "Equal: DFM-14, bridge, U-MIDAS",
         "Weighted: DFM-14, bridge, U-MIDAS", "14x2p1+fl", "14x2p1+tb", "14x2p1+tbfl"]
LABEL = {"14x2p1+fl": "DFM-14 + flights", "14x2p1+tb": "DFM-14 + tourism factor",
         "14x2p1+tbfl": "DFM-14 + tourism factor with flights"}


def dm_pvalue(d: pd.Series) -> float:
    """Diebold-Mariano test on loss differences averaged per target quarter (quarters treated
    as independent; overlapping horizons are averaged first), two-sided normal p-value."""
    from scipy import stats
    d = d.dropna()
    if len(d) < 6 or d.std() == 0:
        return np.nan
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return float(2 * (1 - stats.t.cdf(abs(t), len(d) - 1)))


def report():
    grid = pd.read_csv(OUT / "realtime_grid.csv")
    pools = pd.read_csv(OUT / "realtime_pools.csv")
    ch = realtime_choices(grid[grid["as_of"] != CURRENT], pools)
    # choices for the current date use every released quarter, like any other date
    ch_now = realtime_choices(grid, pools).query("as_of == @CURRENT")
    ch = pd.concat([ch, ch_now], ignore_index=True)
    ch.to_csv(OUT / "realtime_choices.csv", index=False, float_format="%.4f")
    fc = assemble(grid, pools, ch)
    fc.to_csv(OUT / "forecasts.csv", index=False, float_format="%.6f")

    first = dfm14.first_release()
    hist = fc[fc["as_of"] != CURRENT].copy()
    hist["tq"] = hist["target"].map(lambda s: pd.Period(s, "Q"))
    hist = hist[~hist["tq"].isin(config.COVID_EVAL)]
    hist["error"] = hist["forecast"] - hist["tq"].map(first)
    hist = hist.dropna(subset=["error"])
    # compare all models on the same forecasts: where every model has one
    ok = hist.pivot_table(index=["as_of", "target"], columns="model", values="error")
    hist.to_csv(OUT / "errors.csv", index=False, float_format="%.6f")

    lines = ["# DFM-14 out of sample: real-time selection, combinations and tourism block", ""]
    lines += ["RMSE in percentage points against the first OECD release, equal weight per "
              "target quarter and horizon (Fcst m1 to Back m2). Ratio to AR(1) in brackets. "
              "DM p-values compare each model with DFM-14 on squared errors averaged per quarter.",
              ""]
    summary = []
    for label, (a, b) in PERIODS.items():
        sel = ok[[a <= t <= b for t in ok.index.get_level_values("target")]]
        cols = [m for m in ORDER if m in sel.columns]
        common = sel[cols].dropna()
        nq = common.index.get_level_values("target").nunique()
        lines += [f"## {label} ({nq} quarters, {len(common)} forecasts)", "",
                  "| Model | RMSE | vs AR(1) | Bias | DM p vs DFM-14 |", "|---|---:|---:|---:|---:|"]
        ar = np.sqrt((common["AR(1)"] ** 2).mean())
        base_q = (common["DFM-14"] ** 2).groupby(level="target").mean()
        for m in cols:
            rm = np.sqrt((common[m] ** 2).mean())
            dq = (common[m] ** 2).groupby(level="target").mean() - base_q
            p = dm_pvalue(dq) if m != "DFM-14" else np.nan
            lines.append(f"| {LABEL.get(m, m)} | {rm:.3f} | {rm / ar:.2f} | "
                         f"{common[m].mean():+.3f} | {'' if np.isnan(p) else f'{p:.2f}'} |")
            summary.append(dict(period=label, model=m, quarters=nq, n=len(common), rmse=rm,
                                rel_ar=rm / ar, bias=common[m].mean(), dm_p_vs_dfm14=p))
        lines.append("")
    pd.DataFrame(summary).to_csv(OUT / "scores.csv", index=False, float_format="%.4f")

    # by horizon, full window
    a, b = PERIODS["2015Q1-2026Q3 ex COVID"]
    h = hist[(hist["target"] >= a) & (hist["target"] <= b)]
    keys = h.pivot_table(index=["as_of", "target"], columns="model", values="error")
    keys = keys[[m for m in ORDER if m in keys.columns]].dropna().index
    h = h.set_index(["as_of", "target"]).loc[keys].reset_index()
    byh = h.groupby(["model", "horizon"])["error"].apply(lambda e: np.sqrt((e ** 2).mean())) \
        .unstack("horizon").reindex([m for m in ORDER if m in h["model"].unique()])
    byh.to_csv(OUT / "scores_by_horizon.csv", float_format="%.4f")
    names = ["Fcst m1", "Fcst m2", "Fcst m3", "Now m1", "Now m2", "Now m3", "Back m1", "Back m2"]
    lines += ["## RMSE by horizon, 2015Q1-2026Q3 ex COVID", "",
              "| Model | " + " | ".join(names) + " |", "|---|" + "---:|" * 8]
    for m, r in byh.iterrows():
        lines.append(f"| {LABEL.get(m, m)} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    lines.append("")

    # how often each specification was chosen
    c = ch.dropna(subset=["select_expanding"])
    lines += ["## Specification chosen in real time", "",
              f"Selection starts once {MIN_Q} released quarters can be scored "
              f"({c['as_of'].min()}). Share of forecast dates:", "",
              "| Specification | Expanding | Rolling 12q |", "|---|---:|---:|"]
    se = c["select_expanding"].value_counts(normalize=True)
    sr = c["select_rolling"].value_counts(normalize=True)
    for k in sorted(set(se.index) | set(sr.index), key=lambda k: -se.get(k, 0)):
        lines.append(f"| {k} | {se.get(k, 0):.0%} | {sr.get(k, 0):.0%} |")
    last = ch.iloc[-1]
    lines += ["", f"On {CURRENT}: expanding choice {last['select_expanding']}, rolling choice "
              f"{last['select_rolling']}.", ""]

    # combination weights now
    wcols = [k for k in ch.columns if k.startswith("w_")]
    if wcols:
        lines += ["## Accuracy weights on " + CURRENT, "",
                  "Inverse MSE per horizon over every released quarter (pandemic excluded).", "",
                  "| Horizon | DFM-14 | Bridge | U-MIDAS |", "|---|---:|---:|---:|"]
        for hh in sorted({int(k.rsplit("_h", 1)[1]) for k in wcols}):
            vals = [last.get(f"w_{k}_h{hh}") for k in (FROZEN, "bridge", "umidas")]
            if all(pd.notna(x) for x in vals):
                lines.append(f"| {hh} | " + " | ".join(f"{x:.2f}" for x in vals) + " |")
        lines.append("")

    # current nowcast
    cur = fc[fc["as_of"] == CURRENT]
    cur = cur.pivot_table(index="model", columns="target", values="forecast")
    cur = cur.reindex([m for m in ORDER if m in cur.index])
    cur.to_csv(OUT / "current.csv", float_format="%.4f")
    lines += [f"## Forecasts on {CURRENT} (q/q %)", "",
              "| Model | " + " | ".join(cur.columns) + " |", "|---|" + "---:|" * len(cur.columns)]
    for m, r in cur.iterrows():
        lines.append(f"| {LABEL.get(m, m)} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    {"grid": run_grid, "pools": run_pools, "report": report}[sys.argv[1]]()
