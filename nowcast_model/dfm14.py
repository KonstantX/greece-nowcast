"""DFM-14: the frozen benchmark specification (docs/dfm14.md).

Fourteen monthly indicators, two global factors with AR(1) dynamics, quarterly real GDP growth
(q/q, SCA) linked through the Mariano-Murasawa restriction. Frozen on 18 December 2026: changing
anything here starts a new model, not a new version of this one.

Prediction convention (as in scripts/dfm14.py): the forecast for target quarters at horizons
-3..2 comes from the Kalman filter's forecast; once the quarter has ended (horizons 3 and 4) the
smoothed estimate, which conditions on every observation in the information set, is used.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, data, models

SERIES = [
    "ip", "retail", "exp_vol", "imp_goods", "unemp", "conf_ind", "conf_serv",
    "conf_cons", "conf_retail", "conf_constr", "nights", "elec_cons",
    "ergani_balance", "veh_pcars_new",
]
FACTORS = 2
FACTOR_ORDER = 1
FROZEN = "2026-12-18"

# Bias rule logged next to the raw figure (not the headline): subtract the mean signed error of
# the last eight released quarters (equal weight per quarter, averaged over its horizons), using
# only post-pandemic quarters (2022Q1 on) and at least four of them.
BIAS_WINDOW = 8
BIAS_MIN = 4
BIAS_FROM = pd.Period("2022Q1", "Q")


def predict(v: data.Vintage, targets: dict[pd.Period, int], series=SERIES, factors=FACTORS,
            factor_order=FACTOR_ORDER, factor_multiplicities=None, est_start=None):
    """Forecasts {target: q/q %} for {target: horizon}, plus the fitted results."""
    pred, res = models.dfm(v, list(targets), series=series, factors=factors,
                           factor_order=factor_order, return_results=True,
                           factor_multiplicities=factor_multiplicities,
                           est_start=est_start)
    if any(h >= 3 for h in targets.values()):
        smoothed = res.predict(information_set="smoothed")["gdp"]
        pred = {q: float(smoothed.get(q.asfreq("M", how="end"), pred[q])) if h >= 3 else pred[q]
                for q, h in targets.items()}
    return pred, res


def bias_adjustment(errors: pd.DataFrame, as_of) -> float:
    """Mean signed error (forecast minus first release) of the last BIAS_WINDOW quarters whose
    first release was out by `as_of`. `errors` has columns target (Period), error."""
    as_of = pd.Timestamp(as_of)
    e = errors[errors["target"].map(lambda q: q >= BIAS_FROM and data.gdp_released(q, as_of))
               & errors["error"].notna()]
    by_q = e.groupby("target")["error"].mean().sort_index()
    if len(by_q) < BIAS_MIN:
        return 0.0
    return float(by_q.tail(BIAS_WINDOW).mean())


def first_release() -> pd.Series:
    f = data.gdp_first_release()
    return f["growth_first"].astype(float)
