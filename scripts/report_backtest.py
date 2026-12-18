"""Score the backtest and write the results summary (tables + charts).

    python scripts/report_backtest.py
Reads results/backtest/forecasts.csv (and results/nowcast/*.csv if present), writes
results/backtest/scores_*.csv, docs/img/*.png and docs/model_results.md tables.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nowcast_model import config, evaluate  # noqa: E402

OUT = ROOT / "results" / "backtest"
IMG = ROOT / "docs" / "img"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
COLORS = {"pool": "#257de0", "dfm": "#f47230", "umidas": "#00b894", "bridge": "#f2a600"}
OTHER = "#a6a6a6"
NAMES = {"rw": "Random walk", "ar": "AR(1)", "bridge": "Bridge (pooled)", "umidas": "U-MIDAS (pooled)",
         "enet": "Elastic net", "gbm": "Gradient boosting", "dfm": "Dynamic factor model",
         "pool": "Pool (bridge, U-MIDAS, DFM)"}
ORDER = ["rw", "ar", "bridge", "umidas", "enet", "gbm", "dfm", "pool"]
HLAB = {-3: "Fcst m1", -2: "Fcst m2", -1: "Fcst m3", 0: "Now m1", 1: "Now m2", 2: "Now m3",
        3: "Back m1", 4: "Back m2"}


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def table(sc: pd.DataFrame, value: str, fmt: str = "{:.2f}") -> str:
    w = sc.pivot(index="model", columns="horizon", values=value).reindex(ORDER)
    head = "| Model | " + " | ".join(HLAB[h] for h in w.columns) + " |"
    sep = "|---|" + "---:|" * len(w.columns)
    lines = [head, sep]
    for m, r in w.iterrows():
        cells = []
        for h, val in r.items():
            c = fmt.format(val) if pd.notna(val) else ""
            if value == "rel_rmse" and m != "ar":
                p = sc[(sc.model == m) & (sc.horizon == h)]["dm_p"].iloc[0]
                c += "**" if pd.notna(p) and p < 0.05 else ("*" if pd.notna(p) and p < 0.10 else "")
            cells.append(c)
        lines.append(f"| {NAMES[m]} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    fc = pd.read_csv(OUT / "forecasts.csv")
    IMG.mkdir(parents=True, exist_ok=True)
    res = {}
    for truth in ("first", "latest"):
        for label, first in (("2012", config.BACKTEST_FIRST_TARGET), ("2015", config.CLEAN_FIRST_TARGET)):
            sc = evaluate.scores(fc, truth=truth, first_target=first)
            sc.to_csv(OUT / f"scores_{truth}_{label}.csv", index=False, float_format="%.4f")
            res[(truth, label)] = sc
    # COVID quarters, separately
    a = evaluate.attach(fc)
    cov = a[a["covid"] & a["first"].notna()].assign(err=lambda d: d["forecast"] - d["first"])
    cov_rmse = cov.groupby(["model", "horizon"])["err"].apply(lambda e: (e ** 2).mean() ** 0.5).unstack()
    cov_rmse.to_csv(OUT / "rmse_covid_quarters.csv", float_format="%.4f")

    # Chart 1: relative RMSE by horizon
    sc = res[("first", "2012")]
    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=110)
    style(ax)
    ax.axhline(1, color=MUTED, lw=1, ls="--")
    ax.text(4.1, 1.0, "AR(1) = 1", color=MUTED, fontsize=8, va="bottom", ha="right")
    for m in ["enet", "gbm", "bridge", "umidas", "dfm", "pool"]:
        d = sc[sc.model == m].sort_values("horizon")
        c = COLORS.get(m, OTHER)
        ax.plot(d.horizon, d.rel_rmse, color=c, lw=2.6 if m == "pool" else 1.8,
                marker="o", ms=4.5, label=NAMES[m], zorder=3 if m in COLORS else 2,
                ls="--" if m == "gbm" else "-")
    ax.set_xticks(config.HORIZONS, [HLAB[h] for h in config.HORIZONS])
    ax.set_ylabel("RMSE relative to AR(1)", color=MUTED, fontsize=9)
    ax.set_title("Backtest accuracy by information date, 2012Q1-2026Q3 ex COVID, vs first release",
                 color=TEXT, fontsize=10, loc="left")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(IMG / "backtest_rel_rmse.png")
    plt.close(fig)

    # Chart 2: pooled nowcast in the last month of the quarter vs first release
    a2 = a[(a.model == "pool") & (a.horizon == 2)].copy()
    a2["q"] = pd.PeriodIndex(a2["target"], freq="Q").to_timestamp()
    ar = a[(a.model == "ar") & (a.horizon == 2)].copy()
    ar["q"] = pd.PeriodIndex(ar["target"], freq="Q").to_timestamp()
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=110)
    style(ax)
    ax.axvspan(pd.Timestamp("2020-01-01"), pd.Timestamp("2021-10-01"), color="#f3f3f3", zorder=0)
    ax.text(pd.Timestamp("2020-02-01"), 0.03, "COVID (not scored)", transform=ax.get_xaxis_transform(),
            color=MUTED, fontsize=8, va="bottom")
    ax.plot(a2.q, a2["first"], color=TEXT, lw=1.8, label="GDP q/q, first release")
    ax.plot(ar.q, ar.forecast, color=OTHER, lw=1.5, label="AR(1)")
    ax.plot(a2.q, a2.forecast, color=COLORS["pool"], lw=2.2, label="Pooled nowcast, month 3")
    ax.set_ylim(-4, 4)
    ax.set_ylabel("% q/q (clipped at +/-4)", color=MUTED, fontsize=9)
    ax.set_title("Real-time nowcast in the last month of the quarter", color=TEXT, fontsize=10, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(IMG / "backtest_nowcast_vs_first.png")
    plt.close(fig)

    # Chart 3: path of the current nowcast, if computed
    paths = sorted((ROOT / "results" / "nowcast").glob("path_*.csv"))
    if paths:
        p = pd.read_csv(paths[-1], parse_dates=["as_of"])
        tgt = p["target"].iloc[0]
        fig, ax = plt.subplots(figsize=(8, 3.8), dpi=110)
        style(ax)
        for m in ["bridge", "umidas", "dfm"]:
            ax.plot(p.as_of, p[m], color=COLORS[m], lw=1.5, label=NAMES[m])
        ax.plot(p.as_of, p["pool"], color=COLORS["pool"], lw=2.6, label=NAMES["pool"])
        last = p.iloc[-1]
        ax.annotate(f"{last['pool']:.2f}%", (last.as_of, last["pool"]), xytext=(6, 0),
                    textcoords="offset points", color=TEXT, fontsize=9, va="center")
        ax.set_ylabel("% q/q", color=MUTED, fontsize=9)
        ax.set_title(f"Nowcast of {tgt} real GDP as data arrived", color=TEXT, fontsize=10, loc="left")
        ax.legend(frameon=False, fontsize=8, ncol=2, loc="best")
        fig.tight_layout()
        fig.savefig(IMG / f"nowcast_path_{tgt}.png")
        plt.close(fig)

    md = ["### RMSE relative to AR(1), vs first release, 2012Q1-2026Q3 ex COVID",
          "(* / ** Diebold-Mariano p < 0.10 / 0.05 against AR(1))", "", table(sc, "rel_rmse"), "",
          "### RMSE (pp), vs first release, 2012Q1-2026Q3 ex COVID", "", table(sc, "rmse"), "",
          "### RMSE relative to AR(1), vs first release, 2015Q1-2026Q3 ex COVID", "",
          table(res[("first", "2015")], "rel_rmse"), "",
          "### RMSE relative to AR(1), vs latest vintage, 2012Q1-2026Q3 ex COVID", "",
          table(res[("latest", "2012")], "rel_rmse"), "",
          "### RMSE (pp) in the COVID quarters 2020Q1-2021Q4 (not in the tables above)", "",
          cov_rmse.reindex(ORDER).rename(index=NAMES, columns=HLAB).round(2).to_markdown()]
    (OUT / "tables.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
