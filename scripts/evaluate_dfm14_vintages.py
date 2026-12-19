"""Replay the December 2026 DFM-14 study using only repository inputs."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd

from nowcast_model import config, data, dfm14

R = Path("results/dfm14_vintages")
SOURCE = Path("data/processed/vintages")
REF = pd.Timestamp("2026-12-18")
C = dfm14.SERIES
X = ["ip", "retail", "unemp"]
KEY = ["target", "horizon"]
MODES = ("expanded", "supported")


def base():
    """Keep the original forecast calendar and both open targets at the cutoff."""
    f = pd.read_csv("results/dfm14/forecasts.csv", parse_dates=["as_of"])
    q = pd.period_range("2015Q1", "2026Q3", freq="Q")
    targets = q[~q.year.isin([2020, 2021])].astype(str)
    keep = f.target.isin(targets) | (
        (f.as_of == REF) & f.target.isin(["2026Q4", "2027Q1"])
    )
    p = (
        f.loc[(f.model == "DFM-14") & keep, ["as_of", *KEY, "forecast"]]
        .rename(columns={"forecast": "raw"})
        .sort_values(KEY)
        .reset_index(drop=True)
    )
    assert len(p) == 314 and not p.duplicated(KEY).any()
    g = pd.read_csv("data/processed/oecd_gdp_first_release.csv")
    g.index = g.period.str.replace("-", "")
    for c, k in [
        ("actual", "growth_first"),
        ("year", "growth_after_12m"),
        ("latest", "growth_latest"),
    ]:
        p[c] = p.target.map(g[k])
    assert p.actual.count() == 312 and p.year.count() == 280
    p["confirmed"] = corrections(p, p.raw)
    return p


def corrections(p, z):
    """Only calibrate on quarters already published at the forecast date."""
    first = matrices()["gdp"].dropna(how="all").notna().idxmax(axis=1)
    edition = first.rename(index=str).reindex(p.target).reset_index(drop=True)
    errors = pd.DataFrame(
        {"target": pd.PeriodIndex(p.target, freq="Q"), "error": z - p.actual}
    )
    adj = {}
    for d in p.as_of.unique():
        d = pd.Timestamp(d)
        available = edition <= d.to_period("M") - int(d.day < 15)
        assert (p.loc[available, "as_of"] <= d).all()
        adj[d] = (
            dfm14.bias_adjustment(errors.loc[available], d) if available.any() else 0.0
        )
    return z - p.as_of.map(adj)


@lru_cache(None)
def matrices():
    o = pd.read_csv("data/processed/oecd_realtime_long.csv.gz")
    results = {}
    for c in X:
        t = o[o.series == c].pivot(index="period", columns="edition", values="value")
        t.index = pd.PeriodIndex(t.index, freq="M")
        t.columns = pd.to_datetime(t.columns.astype(str), format="%Y%m").to_period("M")
        t = t.reindex(pd.period_range("2000-12", REF.to_period("M"), freq="M"))
        a = t.diff() if c == "unemp" else 100 * np.log(t.where(t > 0)).diff()
        results[c] = a.loc["2001-01":, : REF.to_period("M")]
    results["gdp"] = data.gdp_triangle().loc["2001Q1":, : REF.to_period("M")]
    return results


def prepare(d):
    """Keep original publication lags and mask OECD values absent in that edition."""
    cutoff = d.to_period("M") - int(d.day < 15)
    x = data.monthly_transformed()[C].loc[: d.to_period("M")].copy()
    for c, lag in data.lags(str(REF.date()))[C].items():
        x.loc[x.index.end_time.normalize() + pd.Timedelta(days=lag) > d, c] = np.nan
    y = (
        matrices()["gdp"]
        .loc[: data.last_released_quarter(d), :cutoff]
        .iloc[:, -1]
        .dropna()
    )
    for c in X:
        x[c] = (
            matrices()[c]
            .loc[: d.to_period("M"), :cutoff]
            .iloc[:, -1]
            .where(x[c].notna())
        )
    return x, y


SUR = [c for c in C if c.startswith("conf_")]
OTHER = ["veh_pcars_new", "nights", "ergani_balance"]


@lru_cache(None)
def archive():
    a = pd.read_csv(SOURCE / "releases.csv", parse_dates=["date"])
    a.period = pd.PeriodIndex(a.period, freq="M")
    return a.sort_values("date")


def panel(d, mode):
    x, y = prepare(d)
    x = x.copy()
    rows = archive()
    obs = rows[rows.date <= d].drop_duplicates(["period", "series"], keep="last")
    for c in OTHER + SUR:
        z = obs[obs.series == c].set_index("period").value.reindex(x.index)
        if c in SUR:
            x[c] = z if mode == "supported" else z.combine_first(x[c])
        else:
            if c == "ergani_balance":
                z = z.diff(12)
            else:
                z = 100 * np.log(z).diff(12)
            if mode == "supported" or c == "veh_pcars_new":
                x[c] = z
            else:
                start = "2023-10" if c == "nights" else "2013-05"
                x.loc[start:, c] = z.loc[start:]
    if mode == "supported":
        x = x.drop(columns=["exp_vol", "imp_goods", "elec_cons"])
    assert y.index[-1] <= data.last_released_quarter(d)
    return data.Vintage(d, x, y, y.index[-1])


def task(job):
    d, qs, n = job
    v = panel(d, n)
    assert min(qs) > v.last_q
    f, r = dfm14.predict(v, qs, series=list(v.x))
    return [
        {
            "as_of": d,
            "target": str(q),
            "horizon": h,
            "model": n,
            "forecast": f[q],
            "inputs": r.model.k_endog_M,
            "iterations": r.mle_retvals["iter"],
        }
        for q, h in qs.items()
    ]


def replay(workers, check):
    p = base()
    jobs = []
    for d, g in reversed(list(p.groupby("as_of"))):
        qs = {pd.Period(t): h for t, h in zip(g.target, g.horizon)}
        for n in MODES:
            jobs.append((d, qs, n))
    with ProcessPoolExecutor(workers) as pool:
        rows = []
        for i, rs in enumerate(pool.map(task, jobs), 1):
            rows.extend(rs)
            if i % 16 == 0:
                print(i, len(jobs), flush=True)
    f = pd.DataFrame(rows)
    assert len(f) == 2 * len(p) and (f.forecast.abs() < 20).all()
    cols = ["raw", "confirmed"]
    for n in MODES:
        z = f.loc[f.model == n, ["as_of", *KEY, "forecast", "iterations", "inputs"]]
        z = z.rename(
            columns={
                "forecast": n,
                "iterations": n + "_iterations",
                "inputs": n + "_inputs",
            }
        )
        p = p.merge(z, on=["as_of", *KEY], validate="1:1")
        p[n + "_bc"] = corrections(p, p[n])
        cols.extend([n, n + "_bc"])
    assert len(p) == 314 and p[cols].notna().all().all()
    scores, coverage = report(p, cols)
    outputs = {"forecasts": p, "scores": scores, "coverage": coverage}
    if not check:
        R.mkdir(exist_ok=True, parents=True)
    for name, frame in outputs.items():
        dest = R / (name + ".csv")
        if check:
            # Compare the public CSV representation, including missing targets.
            actual = pd.read_csv(
                StringIO(frame.to_csv(index=False, float_format="%.10f"))
            )
            pd.testing.assert_frame_equal(pd.read_csv(dest), actual, rtol=0, atol=1e-8)
            print("Verified", dest, len(frame), "rows")
        else:
            frame.to_csv(dest, index=False, float_format="%.10f")


def report(p, cols):
    """Paired four-quarter blocks retain all horizons and separate both eras."""
    rng = np.random.default_rng(907)
    scores = []

    def evaluate(g, period, truth):
        g = g.dropna(subset=[truth])
        e = g[cols].sub(g[truth], axis=0)
        sq = e.pow(2).groupby(g.target).mean()
        rm = e.pow(2).mean() ** 0.5
        lo = hi = np.full(len(cols), np.nan)
        if len(sq) >= 7:
            ix = []
            for a in [
                np.where(sq.index < "2020Q1")[0],
                np.where(sq.index >= "2022Q1")[0],
            ]:
                k = len(a)
                if k:
                    start = rng.integers(k, size=(5000, (k + 3) // 4, 1))
                    ix.append(a[((start + np.arange(4)) % k).reshape(5000, -1)[:, :k]])
            take = np.concatenate(ix, axis=1)
            w = g.groupby("target").size().values
            draws = np.sqrt(
                (sq.values * w[:, None])[take].sum(1) / w[take].sum(1)[:, None]
            )
            lo, hi = np.quantile(draws - draws[:, 1:2], [0.025, 0.975], axis=0)
        scores.append(
            pd.DataFrame(
                {
                    "period": period,
                    "truth": truth,
                    "model": cols,
                    "n": len(g),
                    "quarters": len(sq),
                    "rmse": rm.values,
                    "mae": e.abs().mean().values,
                    "bias": e.mean().values,
                    "vs_raw": rm.values - rm.raw,
                    "vs_corrected": rm.values - rm.confirmed,
                    "low": lo,
                    "high": hi,
                    "wins": sq.lt(sq.confirmed, axis=0).sum().values,
                }
            )
        )

    good = p[p.expanded_iterations.between(11, 199)].as_of
    for name, g in [
        ("full", p),
        ("pre", p[p.target < "2020Q1"]),
        ("post", p[p.target >= "2022Q1"]),
        ("recent", p[p.target >= "2024Q1"]),
        ("eight", p[p.target >= "2024Q4"]),
        ("uncapped", p[p.as_of.isin(good)]),
    ]:
        for y in ["actual", "year", "latest"]:
            evaluate(g, name, y)
        for y in ["actual", "latest"]:
            evaluate(g[g.year.notna()], name + "_matched", y)
    for h in range(-3, 5):
        evaluate(p[p.horizon == h], "h" + str(h), "year")
    coverage = []
    stream = archive()
    for d in sorted(p.as_of.unique()):
        data_d = panel(d, "expanded")
        subset = stream[stream.date <= d]
        for c in C:
            s = data_d.x[c].dropna().loc["2001":]
            s = s[~s.index.isin(config.COVID_M)]
            ix = pd.PeriodIndex(
                subset.loc[subset.series == c, "period"].unique(), freq="M"
            )
            if c in OTHER:
                ix = ix.intersection(ix + 12)
            backed = len(s) if c in X else int(s.index.isin(ix).sum())
            coverage.append(
                {
                    "date": d,
                    "series": c,
                    "available": len(s),
                    "archived": backed,
                    "lag_proxy": len(s) - backed,
                    "last": s.index.max(),
                }
            )
    return pd.concat(scores, ignore_index=True), pd.DataFrame(coverage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--check", action="store_true", help="Verify all results without writing"
    )
    args = parser.parse_args()
    replay(args.workers, args.check)
