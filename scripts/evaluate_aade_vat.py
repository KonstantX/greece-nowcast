"""Test delayed AADE VAT releases without changing production inputs or the DFM."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from nowcast_model import config, data, dfm14
from scripts import evaluate_dfm14_vintages as study

OUT = Path("results/aade_vat")
GROUPS = {"office": ["office"], "customs": ["customs"], "both": ["office", "customs"]}


def signals():
    a = pd.read_csv("data/processed/aade_vat.csv")
    a.index = pd.PeriodIndex(a.period, freq="M")
    assert a.index.equals(pd.period_range("2019-01", "2026-05", freq="M"))
    for c in GROUPS["both"]:
        a[c] = 100 * np.log(a[c] / a[c + "_previous_year"])
    a["available"] = (
        pd.PeriodIndex(a.upload_month, freq="M").to_timestamp(how="end").normalize()
    )
    return a


def estimate(job):
    d, targets, values = job
    base = study.panel(d, "expanded")
    assert min(targets) > base.last_q
    out = []
    for name, cols in GROUPS.items():
        x = base.x.join(values[cols])
        v = data.Vintage(d, x, base.y, base.last_q)
        pred, res = dfm14.predict(v, targets, series=list(x))
        out.extend(
            (d, str(q), name, pred[q], res.mle_retvals["iter"], res.model.k_endog_M)
            for q in targets
        )
    return out


def main():
    a = signals()
    p = study.base()
    ref = pd.read_csv(study.R / "forecasts.csv", parse_dates=["as_of"])
    keys = ["as_of", "target", "horizon"]
    p = p.merge(
        ref[keys + ["expanded", "expanded_bc", "expanded_inputs"]],
        on=keys,
        validate="1:1",
    )
    jobs = []
    for d, g in p.groupby("as_of"):
        eligible = a.loc[a.available <= d]
        if len(eligible[~eligible.index.isin(config.COVID_M)]) < 36:
            continue
        jobs.append(
            (d, {pd.Period(t): h for t, h in zip(g.target, g.horizon)}, eligible)
        )
    with ProcessPoolExecutor(5) as pool:
        rows = [r for batch in pool.map(estimate, jobs) for r in batch]
    f = pd.DataFrame(
        rows, columns=["as_of", "target", "model", "prediction", "iterations", "inputs"]
    )
    p["active"] = p.as_of.isin(f.as_of)
    models = ["raw", "confirmed", "expanded", "expanded_bc"]
    for name, cols in GROUPS.items():
        z = f[f.model == name].set_index(["as_of", "target"])
        z = z.reindex(pd.MultiIndex.from_frame(p[["as_of", "target"]])).reset_index()
        assert z.prediction.notna().equals(p.active)
        assert (z.inputs[p.active] == p.expanded_inputs[p.active] + len(cols)).all()
        p[name] = z.prediction.fillna(p.expanded)
        p[name + "_bc"] = study.corrections(p, p[name])
        models.extend([name, name + "_bc"])
    scores = []
    for truth in ["year", "actual", "latest"]:
        g = p[p.active & p[truth].notna()]
        for period, subset in [
            ("active", g),
            ("complete", g.groupby("target").filter(lambda t: len(t) == 8)),
        ]:
            err = subset[models].sub(subset[truth], axis=0)
            for name in models:
                scores.append(
                    [
                        truth,
                        period,
                        name,
                        len(err),
                        subset.target.nunique(),
                        (err[name] ** 2).mean() ** 0.5,
                        err[name].abs().mean(),
                        err[name].mean(),
                    ]
                )
    OUT.mkdir(exist_ok=True, parents=True)
    s = pd.DataFrame(
        scores,
        columns=["truth", "sample", "model", "n", "quarters", "rmse", "mae", "bias"],
    )
    s.to_csv(OUT / "scores.csv", index=False, float_format="%.8f")
    p.loc[p.active].to_csv(OUT / "forecasts.csv", index=False, float_format="%.8f")
    print(
        "First eligible date",
        jobs[0][0],
        "dates",
        len(jobs),
        "capped fits",
        len(f[f.iterations >= 200].drop_duplicates(["as_of", "model"])),
    )
    print(
        s.query("truth=='year' and sample=='complete'").round(4).to_string(index=False)
    )


if __name__ == "__main__":
    main()
