"""What can be learned from past forecasts in real time: forecast bands from past errors and
accuracy-weighted combinations.

On each forecast date T only the vintage published by T is known, so past forecasts (made
before T, target month already published at T) are scored against that vintage. Nothing here
uses later data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import data

WINDOW = 60          # past forecast dates used (months)
MIN_ERRORS = 24
QUANTILES = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
CANDIDATES = ["rw_bc", "uc_bc", "ar0_bc", "grp_ergani_bc", "grp_ergani_d97_bc", "grp_ergani_d94_bc",
              "combo_erg_bc"]


def past_errors(fc: pd.DataFrame, models: list[str]) -> dict:
    """{T: DataFrame(as_of, k, model, err)} errors of forecasts made before T, scored against
    the vintage published at T, for targets published by T (COVID targets left out)."""
    f = fc[fc["model"].isin(models)].dropna(subset=["forecast"]).copy()
    f["as_of"] = pd.to_datetime(f["as_of"])
    f["tp"] = pd.PeriodIndex(f["target"], freq="M")
    f = f[~f["tp"].isin(data.COVID_EVAL)]
    out = {}
    dates = sorted(f["as_of"].unique())
    for T in dates:
        u = data.u_vintage(T)
        past = f[(f["as_of"] < T) & (f["as_of"] >= T - pd.DateOffset(months=WINDOW))
                 & (f["tp"] <= u.index.max())]
        if past.empty:
            continue
        e = past["forecast"].to_numpy() - u.reindex(past["tp"]).to_numpy()
        out[pd.Timestamp(T)] = past.assign(err=e)[["as_of", "k", "model", "err"]].dropna()
    return out


def bands(fc: pd.DataFrame, model: str, errs: dict | None = None) -> pd.DataFrame:
    """Quantile bands for `model` from its own past errors (real time).

    Errors are pooled across horizons after scaling by h**b, with h = months after the last
    published month and b fitted on the same past errors (log RMSE on log h); the pooled scaled
    quantiles are scaled back to each horizon. Long horizons have few past errors of their own,
    so pooling is what lets their bands widen with the horizon."""
    errs = errs or past_errors(fc, [model])
    f = fc[fc["model"] == model].dropna(subset=["forecast"]).copy()
    f["as_of"] = pd.to_datetime(f["as_of"])
    rows = []
    for T, g in f.groupby("as_of"):
        e = errs.get(pd.Timestamp(T))
        if e is None:
            continue
        e = e[e["model"] == model].merge(
            f[["as_of", "k", "h"]].drop_duplicates(), on=["as_of", "k"], how="left").dropna()
        if len(e) < 3 * MIN_ERRORS:
            continue
        r = e.groupby("h")["err"].agg(lambda x: np.sqrt(np.mean(x ** 2)) if len(x) >= 12 else np.nan).dropna()
        if len(r) >= 3:
            b = float(np.clip(np.polyfit(np.log(r.index.to_numpy(float)), np.log(r.to_numpy()), 1)[0], 0, 1))
        else:
            b = 0.5
        z = e["err"].to_numpy() / e["h"].to_numpy(float) ** b
        qz = np.quantile(z, QUANTILES)
        for _, x in g.iterrows():
            row = dict(as_of=x["as_of"].date(), target=x["target"], k=x["k"], h=x["h"], model=model,
                       forecast=x["forecast"], scale_exponent=round(b, 3))
            # truth = forecast - error, so the p-quantile of the truth is forecast - q_(1-p)(error)
            for p, v in zip(QUANTILES, qz[::-1]):
                row[f"q{int(p * 100):02d}"] = x["forecast"] - v * x["h"] ** b
            rows.append(row)
    return pd.DataFrame(rows)


def weighted_combo(fc: pd.DataFrame, models: list[str] = CANDIDATES, errs: dict | None = None,
                   name: str = "rt_weighted") -> pd.DataFrame:
    """Per horizon, weights proportional to 1/MSE of each model's past errors (real time)."""
    errs = errs or past_errors(fc, models)
    f = fc[fc["model"].isin(models)].dropna(subset=["forecast"]).copy()
    f["as_of"] = pd.to_datetime(f["as_of"])
    w = f.pivot_table(index=["as_of", "last", "target", "h", "k"], columns="model", values="forecast")
    out = []
    for (T, last, target, h, k), row in w.iterrows():
        e = errs.get(pd.Timestamp(T))
        if e is None:
            continue
        cnt = e.groupby("k")["err"].size() / max(e["model"].nunique(), 1)
        ok_k = [x for x in sorted(cnt.index) if cnt[x] >= MIN_ERRORS]
        if not ok_k:
            continue
        use = next((x for x in ok_k if x >= k), ok_k[-1])
        kk = e[e["k"] == use]
        mse = kk.groupby("model")["err"].apply(lambda x: np.mean(x ** 2) if len(x) >= MIN_ERRORS else np.nan)
        mse = mse.reindex(row.index)
        ok = row.notna() & mse.notna()
        if not ok.any():
            continue
        wt = 1 / mse[ok]
        out.append(dict(as_of=T.date(), last=last, target=target, h=h, k=k, model=name,
                        forecast=float((row[ok] * wt).sum() / wt.sum())))
    return pd.DataFrame(out)
