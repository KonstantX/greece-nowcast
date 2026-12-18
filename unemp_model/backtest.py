"""Real-time backtest: on the 15th of every month, take the unemployment vintage published by
then and the indicators' ragged edge, re-estimate every model and forecast L+1 .. L+H.

Horizon k = target month - forecast month (k < 0 backcast, 0 current month, 24 = two years)."""
from __future__ import annotations

import os
import traceback
from concurrent.futures import ProcessPoolExecutor

for _k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

from . import data, models  # noqa: E402

FIRST_ORIGIN = "2014-01-15"


def origins(first=FIRST_ORIGIN, last=None) -> list[pd.Timestamp]:
    last = pd.Timestamp(last) if last else pd.Timestamp.today()
    ds = pd.date_range(first, last, freq="MS") + pd.Timedelta(days=14)
    return [d for d in ds if d <= last]


def run_origin(as_of, names=None) -> list[dict]:
    c = models.context(as_of)
    M = c.as_of.to_period("M")
    rows = []
    for n in names or list(models.MODELS):
        try:
            f = models.MODELS[n](c)
        except Exception:
            traceback.print_exc()
            continue
        for t, v in f.items():
            rows.append(dict(as_of=c.as_of.date(), last=str(c.L), target=str(t), h=(t - c.L).n,
                             k=(t - M).n, model=n, forecast=v))
    return rows


def add_combos(fc: pd.DataFrame) -> pd.DataFrame:
    fc = fc[~fc["model"].isin(models.COMBOS)]
    w = fc.pivot_table(index=["as_of", "last", "target", "h", "k"], columns="model", values="forecast")
    extra = []
    for name, members in models.COMBOS.items():
        m = w[[c for c in members if c in w.columns]].mean(axis=1).rename("forecast").reset_index()
        m["model"] = name
        extra.append(m)
    fc = pd.concat([fc, *extra], ignore_index=True)
    fc = fc[~fc["model"].str.endswith("_bc")]
    rev = {d: data.mean_revision(d) for d in fc["as_of"].unique()}
    bc = fc[fc["model"].isin(models.BIAS_CORRECTED)].copy()
    bc["forecast"] += bc["as_of"].map(rev)
    bc["model"] += "_bc"
    return pd.concat([fc, bc], ignore_index=True)


def run(dates=None, names=None, workers=4) -> pd.DataFrame:
    dates = dates or origins()
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(run_origin, dates, [names] * len(dates))):
            rows.extend(r)
            if i % 12 == 0:
                print(f"{dates[i].date()} done", flush=True)
    return add_combos(pd.DataFrame(rows))


# ---------------------------------------------------------------------------- evaluation


def attach(fc: pd.DataFrame) -> pd.DataFrame:
    o = data.outturns()
    o.index = o.index.astype(str)
    fc = fc.copy()
    for col in ("first", "m12", "latest"):
        fc[col] = fc["target"].map(o[col])
    fc["covid"] = pd.PeriodIndex(fc["target"], freq="M").isin(data.COVID_EVAL)
    return fc


def dm_test(e1, e2, h=1):
    """Diebold-Mariano with HLN correction; positive = model 1 worse."""
    d = e1 ** 2 - e2 ** 2
    n = len(d)
    if n < 12:
        return np.nan, np.nan
    dbar = d.mean()
    lags = min(max(h - 1, 0), n // 4)
    gamma = [np.mean((d[j:] - dbar) * (d[:n - j] - dbar)) for j in range(lags + 1)]
    var = (gamma[0] + 2 * sum((1 - j / (lags + 1)) * g for j, g in enumerate(gamma[1:], 1))) / n
    if var <= 0:
        return np.nan, np.nan
    dm = dbar / np.sqrt(var) * np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    return float(dm), float(2 * (1 - stats.t.cdf(abs(dm), df=n - 1)))


def scores(fc, truth="first", first="2014-07", last=None, ks=None, bench="rw", covid=False,
           common: list[str] | None = None):
    """RMSE by horizon k and model, relative to `bench`. With `common`, every model is scored on
    the (origin, target) pairs where all models in `common` have a forecast."""
    fc = attach(fc)
    t = pd.PeriodIndex(fc["target"], freq="M")
    keep = (t >= pd.Period(first, "M")) & fc[truth].notna() & (fc["covid"] == covid)
    if last:
        keep &= t <= pd.Period(last, "M")
    if ks is not None:
        keep &= fc["k"].isin(ks)
    fc = fc[keep].copy()
    fc["err"] = fc["forecast"] - fc[truth]
    if common:
        ok = fc[fc["model"].isin(common)].dropna(subset=["forecast"])
        cnt = ok.groupby(["as_of", "target"])["model"].nunique()
        keep_pairs = set(cnt[cnt == len(set(common))].index)
        fc = fc[[(a, t) in keep_pairs for a, t in zip(fc["as_of"], fc["target"])]]
    rows = []
    for (k, m), g in fc.groupby(["k", "model"]):
        b = fc[(fc["k"] == k) & (fc["model"] == bench)].set_index("as_of")["err"].dropna()
        e = g.set_index("as_of")["err"].dropna()
        com = e.index.intersection(b.index)
        dm, p = dm_test(e[com].to_numpy(), b[com].to_numpy(), h=max(k + 3, 1)) if m != bench else (np.nan, np.nan)
        rows.append(dict(k=k, model=m, n=len(com), rmse=np.sqrt((e[com] ** 2).mean()),
                         bias=e[com].mean(),
                         rel=np.sqrt((e[com] ** 2).mean()) / np.sqrt((b[com] ** 2).mean()),
                         dm=dm, p=p))
    return pd.DataFrame(rows)
