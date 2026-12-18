"""Forecast evaluation: RMSE / MAE by model and horizon, RMSE relative to the AR benchmark,
Diebold-Mariano tests (squared loss, Harvey-Leybourne-Newbold small-sample correction)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from . import config, data


def outturns() -> pd.DataFrame:
    """First release (OECD real-time editions) and latest vintage, q/q %."""
    fr = data.gdp_first_release()
    lat = data.gdp_latest()
    out = pd.DataFrame({"first": fr["growth_first"], "latest": lat})
    out["first_edition"] = fr["first_edition"]
    out.index = out.index.astype(str)
    return out


def attach(fc: pd.DataFrame) -> pd.DataFrame:
    o = outturns()
    fc = fc.copy()
    fc["first"] = fc["target"].map(o["first"])
    fc["latest"] = fc["target"].map(o["latest"])
    q = pd.PeriodIndex(fc["target"], freq="Q")
    fc["covid"] = q.isin(config.COVID_EVAL)
    return fc


def dm_test(e1: np.ndarray, e2: np.ndarray, h: int = 1) -> tuple[float, float]:
    """DM statistic and two-sided p-value; positive = model 1 has larger squared errors."""
    d = e1 ** 2 - e2 ** 2
    n = len(d)
    if n < 8:
        return np.nan, np.nan
    dbar = d.mean()
    gamma = [np.mean((d[k:] - dbar) * (d[:n - k] - dbar)) for k in range(h)]
    var = (gamma[0] + 2 * sum(gamma[1:])) / n
    if var <= 0:
        return np.nan, np.nan
    dm = dbar / np.sqrt(var)
    dm *= np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    p = 2 * (1 - stats.t.cdf(abs(dm), df=n - 1))
    return float(dm), float(p)


def scores(fc: pd.DataFrame, truth: str = "first", first_target=config.BACKTEST_FIRST_TARGET,
           last_target=None, bench: str = "ar") -> pd.DataFrame:
    fc = attach(fc)
    q = pd.PeriodIndex(fc["target"], freq="Q")
    keep = (~fc["covid"]) & (q >= first_target) & fc[truth].notna()
    if last_target is not None:
        keep &= q <= last_target
    fc = fc[keep].copy()
    fc["err"] = fc["forecast"] - fc[truth]
    rows = []
    for (h, m), g in fc.groupby(["horizon", "model"]):
        b = fc[(fc["horizon"] == h) & (fc["model"] == bench)].set_index("target")["err"]
        e = g.set_index("target")["err"].dropna()
        common = e.index.intersection(b.dropna().index)
        dm, p = dm_test(e[common].to_numpy(), b[common].to_numpy()) if m != bench else (np.nan, np.nan)
        rows.append(dict(horizon=h, model=m, n=len(e), rmse=np.sqrt((e ** 2).mean()),
                         mae=e.abs().mean(), bias=e.mean(),
                         rel_rmse=np.sqrt((e[common] ** 2).mean()) / np.sqrt((b[common] ** 2).mean()),
                         dm_stat=dm, dm_p=p))
    return pd.DataFrame(rows)
