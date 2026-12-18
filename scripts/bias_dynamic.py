"""Dynamic (real-time) bias correction for the nowcasts in results/round2/forecasts.csv.

    python scripts/bias_dynamic.py

On every forecast date the correction uses only quarters whose GDP was already released:
each released quarter's error is the mean of its forecasts (8 horizons) minus the reference
GDP figure, and the correction is a weighted mean of those quarter errors. Variants:

    window      last 4, 8 or 12 released quarters, or all of them (expanding)
    decay       exponential weights with a half-life of 2, 4 or 8 quarters
    shrink      a fraction (0.5) of the estimated bias
    horizon     errors of the same horizon only, instead of the mean over horizons
    reference   first release (known once released) or the GDP estimate current on the date
    reset       only quarters from 2022 for targets from 2022 (the DFM-14 live rule)

Pandemic quarters (2020Q1-2021Q4) never enter the error history. At least 4 quarters are
needed; with fewer the correction is zero. Outputs in results/bias/.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from nowcast_model import config, data, dfm14  # noqa: E402
import dfm14_realtime as rt  # noqa: E402

OUT = ROOT / "results" / "bias"
MODELS = ["AR(1)", "DFM-14", "Bridge pool", "DFM-14 + top 5 indicators"]
MIN_Q = 4
COVID = {str(q) for q in config.COVID_EVAL}

VARIANTS = {
    "none": None,
    "window 4": dict(window=4),
    "window 8": dict(window=8),
    "window 12": dict(window=12),
    "expanding": dict(window=None),
    "decay, half-life 2q": dict(halflife=2),
    "decay, half-life 4q": dict(halflife=4),
    "decay, half-life 8q": dict(halflife=8),
    "window 8, half the bias": dict(window=8, shrink=0.5),
    "decay 4q, half the bias": dict(halflife=4, shrink=0.5),
    "window 8, same horizon": dict(window=8, by_horizon=True),
    "decay 4q, same horizon": dict(halflife=4, by_horizon=True),
    "window 8, vs current GDP": dict(window=8, reference="vintage"),
    "decay 4q, vs current GDP": dict(halflife=4, reference="vintage"),
    "window 8, from 2022 (live rule)": dict(window=8, reset=True),
}


@lru_cache(maxsize=None)
def vintage_gdp(as_of: str) -> dict:
    y = data.gdp_vintage(pd.Timestamp(as_of))
    return {str(q): v for q, v in y.items()}


def release_date(q: str) -> pd.Timestamp:
    p = pd.Period(q, "Q")
    return p.end_time.normalize() + pd.Timedelta(days=config.GDP_LAG_DAYS)


def correction(history: pd.Series, spec: dict) -> float:
    """history: quarter errors indexed by target, oldest first."""
    if len(history) < MIN_Q:
        return 0.0
    e = history.to_numpy()
    if spec.get("halflife"):
        age = np.arange(len(e))[::-1]
        w = 0.5 ** (age / spec["halflife"])
        b = float(np.sum(w * e) / np.sum(w))
    else:
        win = spec.get("window")
        b = float(np.mean(e[-win:] if win else e))
    return b * spec.get("shrink", 1.0)


def run_model(fc: pd.DataFrame, first: dict) -> pd.DataFrame:
    fc = fc.copy()
    fc["release"] = fc["target"].map(release_date)
    fc["as_of_ts"] = pd.to_datetime(fc["as_of"])
    fc["first"] = fc["target"].map(first)
    eligible = fc[~fc["target"].isin(COVID)]
    # first-release errors, per quarter (mean over horizons) and per quarter and horizon
    e_all = (eligible["forecast"] - eligible["first"]).groupby(eligible["target"]).mean()
    e_h = (eligible["forecast"] - eligible["first"]).groupby([eligible["target"],
                                                              eligible["horizon"]]).mean()
    mean_fc = eligible.groupby("target")["forecast"].mean()
    mean_fc_h = eligible.groupby(["target", "horizon"])["forecast"].mean()
    rels = {q: release_date(q) for q in e_all.index}
    out = []
    for d, today in fc.groupby("as_of"):
        ts = pd.Timestamp(d)
        seen = sorted(q for q, r in rels.items() if r <= ts)
        for name, spec in VARIANTS.items():
            for r in today.itertuples():
                if spec is None:
                    adj = 0.0
                else:
                    qs = [q for q in seen if q >= "2022Q1"] if spec.get("reset") and r.target >= "2022Q1" else seen
                    if spec.get("reference") == "vintage":
                        y = vintage_gdp(d)
                        src = (mean_fc_h.xs(r.horizon, level="horizon") if spec.get("by_horizon")
                               else mean_fc)
                        hist = pd.Series({q: src.get(q, np.nan) - y.get(q, np.nan) for q in qs}).dropna()
                    elif spec.get("by_horizon"):
                        hh = e_h.xs(r.horizon, level="horizon")
                        hist = hh.reindex(qs).dropna()
                    else:
                        hist = e_all.reindex(qs).dropna()
                    adj = correction(hist, spec)
                out.append(dict(as_of=d, target=r.target, horizon=r.horizon, variant=name,
                                adjustment=adj, forecast=r.forecast - adj))
    return pd.DataFrame(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fc = pd.read_csv(ROOT / "results" / "round2" / "forecasts.csv")
    first = {str(q): v for q, v in dfm14.first_release().items()}
    rows = []
    for m in MODELS:
        r = run_model(fc[fc["model"] == m][["as_of", "target", "horizon", "forecast"]], first)
        r.insert(0, "model", m)
        rows.append(r)
        print(m, "done", flush=True)
    allf = pd.concat(rows, ignore_index=True)
    allf.to_csv(OUT / "forecasts.csv", index=False, float_format="%.5f")

    h = allf[(allf["as_of"] != rt.CURRENT) & ~allf["target"].isin(COVID)].copy()
    h["error"] = h["forecast"] - h["target"].map(first)
    h = h.dropna(subset=["error"])
    base = h[(h["model"] == "DFM-14") & (h["variant"] == "none")].set_index(["as_of", "target"])["error"]
    lines = ["# Dynamic bias correction", "",
             "RMSE in pp against the first OECD release (equal weight per quarter and horizon). "
             "DM p-values compare with uncorrected DFM-14 on squared errors averaged per quarter.", ""]
    summary = []
    for label, (a, b) in rt.PERIODS.items():
        sel = h[(h["target"] >= a) & (h["target"] <= b)]
        nq = sel["target"].nunique()
        lines += [f"## {label} ({nq} quarters)", "",
                  "| Correction | " + " | ".join(MODELS) + " |", "|---|" + "---:|" * len(MODELS)]
        bq = (base ** 2).groupby(level="target").mean()
        for v in VARIANTS:
            cells = []
            for m in MODELS:
                s = sel[(sel["model"] == m) & (sel["variant"] == v)].set_index(["as_of", "target"])["error"]
                rm = float(np.sqrt((s ** 2).mean()))
                dq = ((s ** 2).groupby(level="target").mean() - bq).dropna()
                p = rt.dm_pvalue(dq) if not (m == "DFM-14" and v == "none") else np.nan
                star = "**" if p < 0.05 else "*" if p < 0.10 else ""
                cells.append(f"{rm:.3f}{star}")
                summary.append(dict(period=label, model=m, variant=v, quarters=nq, rmse=rm,
                                    bias=float(s.mean()), dm_p_vs_dfm14=p))
            lines.append(f"| {v} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["\\* / \\*\\* Diebold-Mariano p < 0.10 / 0.05 against uncorrected DFM-14.", ""]
    sm = pd.DataFrame(summary)
    sm.to_csv(OUT / "scores.csv", index=False, float_format="%.4f")

    # by horizon, full window, for a few variants
    a, b = rt.PERIODS["2015Q1-2026Q3 ex COVID"]
    sel = h[(h["target"] >= a) & (h["target"] <= b)]
    names = ["Fcst m1", "Fcst m2", "Fcst m3", "Now m1", "Now m2", "Now m3", "Back m1", "Back m2"]
    lines += ["## RMSE by horizon, 2015Q1-2026Q3 ex COVID", "",
              "| Model, correction | " + " | ".join(names) + " |", "|---|" + "---:|" * 8]
    for m in MODELS:
        for v in ["none", "decay, half-life 4q", "decay 4q, half the bias", "decay 4q, same horizon"]:
            s = sel[(sel["model"] == m) & (sel["variant"] == v)]
            r = s.groupby("horizon")["error"].apply(lambda e: np.sqrt((e ** 2).mean()))
            lines.append(f"| {m}, {v} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    lines.append("")

    cur = allf[allf["as_of"] == rt.CURRENT]
    cur = cur[cur["variant"].isin(["none", "window 8", "decay, half-life 4q", "decay 4q, half the bias",
                                   "window 8, from 2022 (live rule)"])]
    piv = cur.pivot_table(index=["model", "variant"], columns="target", values="forecast")
    piv.to_csv(OUT / "current.csv", float_format="%.4f")
    lines += [f"## Forecasts on {rt.CURRENT} (q/q %)", "",
              "| Model | Correction | " + " | ".join(piv.columns) + " |",
              "|---|---|" + "---:|" * len(piv.columns)]
    for (m, v), r in piv.iterrows():
        lines.append(f"| {m} | {v} | " + " | ".join(f"{x:.2f}" for x in r.values) + " |")
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
