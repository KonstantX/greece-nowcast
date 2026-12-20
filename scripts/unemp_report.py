"""Tables and charts for the unemployment backtest (called by unemp_backtest.py report)."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from unemp_model import backtest, data, models  # noqa: E402

KS = [-2, -1, 0, 1, 3, 6, 12, 18, 24]
WINDOWS = {
    "2017-19": ("2017-01", "2019-12"),
    "2022-26": ("2022-01", "2026-10"),
    "2017-26 ex COVID": ("2017-01", "2026-10"),
}


def base_models(fc):
    return [m for m in fc["model"].unique() if m not in models.EXPLORATORY]


def revisions() -> pd.DataFrame:
    w = data.editions()
    rows = []
    for p, row in w.iterrows():
        r = row.dropna()
        if r.empty or p < pd.Period("2012-03", "M") or p in data.COVID_EVAL:
            continue
        e0 = r.index[0]
        rec = {"period": p, "lag_months": (e0 - p).n}
        for a in (1, 3, 6, 12):
            rec[f"after {a}m"] = row.get(e0 + a, np.nan) - r.iloc[0]
        rec["to latest"] = w.iloc[:, -1][p] - r.iloc[0]
        rows.append(rec)
    R = pd.DataFrame(rows).set_index("period")
    out = []
    for lab, (a, b) in {"2012-19": ("2012-03", "2019-12"), "2022-26": ("2022-01", "2026-10")}.items():
        s = R.loc[pd.Period(a, "M"): pd.Period(b, "M")]
        for stat, f in {"mean": np.mean, "RMS": lambda x: np.sqrt(np.mean(x ** 2))}.items():
            row = {"window": lab, "stat": stat, "publication lag (months)": s["lag_months"].median()}
            row.update({c: f(s[c].dropna()) for c in s.columns if c != "lag_months"})
            out.append(row)
    return pd.DataFrame(out)


def wide(fc, truth, window, covid=False):
    a, b = window
    s = backtest.scores(fc, truth=truth, first=a, last=b, ks=KS, covid=covid, common=base_models(fc))
    rmse = s.pivot(index="model", columns="k", values="rmse")
    rel = s.pivot(index="model", columns="k", values="rel")
    p = s.pivot(index="model", columns="k", values="p")
    return rmse, rel, p


def fmt_rel(rel, p, rmse_rw):
    t = rel.round(2).astype(str)
    star = (p < 0.05) & (rel < 1)
    t = t.where(~star, t + "*")
    t.loc["rw (RMSE, pp)"] = rmse_rw.round(2).astype(str)
    return t


def bias_table(fc, truth, window):
    a, b = window
    s = backtest.scores(fc, truth=truth, first=a, last=b, ks=KS, common=base_models(fc))
    return s.pivot(index="model", columns="k", values="bias"), s.pivot(index="model", columns="k", values="n")


def quarterly(fc, truth, window):
    """Quarterly-average rate, horizon in quarters from the forecast date's quarter."""
    f = backtest.attach(fc)
    f = f[f[truth].notna() & ~f["covid"]]
    t = pd.PeriodIndex(f["target"], freq="M")
    f["tq"] = t.asfreq("Q")
    f["oq"] = pd.PeriodIndex(pd.to_datetime(f["as_of"]), freq="Q")
    g = f.groupby(["as_of", "oq", "tq", "model"]).agg(fc_=("forecast", "mean"), y=(truth, "mean"),
                                                    n=("forecast", "size")).reset_index()
    g = g[(g["n"] == 3) & g["model"].isin(base_models(fc))]
    g["q"] = [(a - b).n for a, b in zip(g["tq"], g["oq"])]
    a, b = window
    g = g[(g["tq"] >= pd.Period(a, "M").asfreq("Q")) & (g["tq"] <= pd.Period(b, "M").asfreq("Q"))]
    # one forecast per quarter-horizon: the middle month of the origin quarter
    g = g[pd.to_datetime(g["as_of"]).dt.month.isin([2, 5, 8, 11])]
    g["e2"] = (g["fc_"] - g["y"]) ** 2
    r = g.groupby(["q", "model"])["e2"].mean().pow(0.5).unstack(0)
    r = r[[q for q in range(0, 9) if q in r.columns]]
    return (r / r.loc["rw"]).round(2), r.loc["rw"].round(2)


def report(fc: pd.DataFrame, out: Path) -> None:
    lines = ["# Unemployment backtest tables", ""]
    rev = revisions()
    rev.to_csv(out / "revisions.csv", index=False, float_format="%.3f")
    lines += ["## Revisions to the unemployment rate (pp, first release to later editions)", "",
              rev.round(2).to_markdown(index=False), ""]
    for truth in ("first", "latest"):
        for lab, win in WINDOWS.items():
            rmse, rel, p = wide(fc, truth, win)
            rmse.round(3).to_csv(out / f"rmse_{truth}_{lab.replace(' ', '_')}.csv")
            if truth == "first":
                rel, p = rel.drop(index=[i for i in rel.index if i.endswith("_bc")]), p
            order = rel[12].sort_values().index
            t = fmt_rel(rel.loc[order], p.loc[order], rmse.loc["rw"])
            bias, n = bias_table(fc, truth, win)
            lines += [f"## RMSE relative to no-change, truth = {truth}, targets {lab}", "",
                      "Columns: k = target month minus forecast month. * = DM p<0.05 better than no-change. "
                      "Common sample across models; n per horizon: "
                      + ", ".join(f"k={k}: {int(v)}" for k, v in n.loc["rw"].items()), "",
                      t.to_markdown(), "",
                      f"Mean error (pp, forecast minus {truth}), selected models:", "",
                      bias.loc[[m for m in ["rw", "rw3", "ar0", "dar", "grp_ergani", "combo_erg", "rw_bc",
                                            "grp_ergani_bc", "combo_erg_bc"] if m in bias.index]].round(2).to_markdown(), ""]
    rmse, rel, p = wide(fc, "latest", ("2020-03", "2021-12"), covid=True)
    lines += ["## COVID targets (Mar 2020 - Dec 2021), truth = latest, RMSE pp", "",
              rmse.round(2).sort_values(by=12).to_markdown(), ""]
    for lab, win in {"2017-19": WINDOWS["2017-19"], "2022-26": WINDOWS["2022-26"]}.items():
        rq, rw = quarterly(fc, "latest", win)
        rq.loc["rw (RMSE, pp)"] = rw
        lines += [f"## Quarterly average rate, quarters ahead (0 = current), truth = latest, {lab}", "",
                  "Relative RMSE vs no-change (last published month carried forward).", "",
                  rq.sort_values(by=4).to_markdown(), ""]
    bpath = out / "bands.csv.gz"
    if bpath.exists():
        b = pd.read_csv(bpath)
        lines += density_tables(b)
        fan_chart(b, out)
    (out / "tables.md").write_text("\n".join(lines), encoding="utf-8")
    chart(fc, out)


def chart(fc, out):
    show = ["rw", "uc", "ar0", "grp_surveys", "dfm", "grp_ergani", "combo_erg_bc", "rt_weighted",
            "grp_ergani_d97_bc"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, (lab, win) in zip(axes, [("2017-19", WINDOWS["2017-19"]), ("2022-26", WINDOWS["2022-26"])]):
        s = backtest.scores(fc[fc["model"].isin(show)], truth="latest", first=win[0], last=win[1],
                            common=show)
        s = s[(s["k"] <= 24) & (s["n"] >= 12)]
        for m in show:
            g = s[s["model"] == m].sort_values("k")
            ax.plot(g["k"], g["rmse"], label=m, lw=2.2 if m in ("rw", "grp_ergani_d97_bc") else 1)
        ax.set_title(f"Targets {lab}, truth = latest")
        ax.set_xlabel("months ahead of forecast date")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("RMSE, pp")
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "rmse_by_horizon.png", dpi=110)
    plt.close(fig)


KGROUPS = {"backcast/now (k<=0)": range(-4, 1), "1-6 months": range(1, 7), "7-12 months": range(7, 13),
           "13-24 months": range(13, 25)}


def density_tables(b: pd.DataFrame) -> list[str]:
    """Coverage of the real-time error bands of the headline model."""
    f = backtest.attach(b.rename(columns={}))
    f = f[~f["covid"]]
    t = pd.PeriodIndex(f["target"], freq="M")
    lines = [f"## Forecast bands of the headline model ({b['model'].iloc[0]}): coverage", "",
             "Bands = point forecast minus quantiles of the model's own past errors at the same horizon "
             "(last 60 months of forecasts, scored against the vintage known at the time). Share of "
             "outturns inside each band; nominal 50%, 80%, 90%.", ""]
    rows = []
    for truth in ("first", "latest"):
        for lab, (a, z) in [("2017-26 ex COVID", ("2017-01", "2026-10")), ("2022-26", ("2022-01", "2026-10"))]:
            g0 = f[(t >= pd.Period(a, "M")) & (t <= pd.Period(z, "M")) & f[truth].notna()]
            for kl, ks in KGROUPS.items():
                g = g0[g0["k"].isin(list(ks))]
                if len(g) < 20:
                    continue
                y = g[truth]
                rows.append({"truth": truth, "targets": lab, "horizon": kl, "n": len(g),
                             "50%": ((y >= g["q25"]) & (y <= g["q75"])).mean(),
                             "80%": ((y >= g["q10"]) & (y <= g["q90"])).mean(),
                             "90%": ((y >= g["q05"]) & (y <= g["q95"])).mean(),
                             "80% width (pp)": (g["q90"] - g["q10"]).mean()})
    lines += [pd.DataFrame(rows).round(2).to_markdown(index=False), ""]
    return lines


def fan_chart(b: pd.DataFrame, out: Path) -> None:
    last = b["as_of"].max()
    g = b[b["as_of"] == last].copy()
    g["t"] = pd.PeriodIndex(g["target"], freq="M").to_timestamp()
    u = data.u_vintage(pd.Timestamp(last))
    u = u[u.index >= pd.Period("2019-01", "M")]
    q = pd.read_csv(Path(data.paths.PROCESSED) / "panel_quarterly.csv", parse_dates=["date"], index_col="date")
    lfs = q["unemp_q"].dropna() if "unemp_q" in q else None
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(u.index.to_timestamp(), u.values, color="0.3", lw=1.2, label="monthly rate (published)")
    if lfs is not None:
        lfs = lfs[lfs.index >= "2019-01-01"]
        ax.step(lfs.index, lfs.values, where="post", color="0.6", lw=1,
                label="quarterly LFS")
    ax.fill_between(g["t"], g["q05"], g["q95"], color="#9ecae1", alpha=0.5, label="90% band")
    ax.fill_between(g["t"], g["q25"], g["q75"], color="#3182bd", alpha=0.5, label="50% band")
    ax.plot(g["t"], g["forecast"], color="#08519c", lw=2, label="forecast")
    ax.set_ylabel("% of labour force")
    ax.set_title(f"Unemployment rate forecast, {last}")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(out / "fan_chart.png", dpi=110)
    plt.close(fig)
