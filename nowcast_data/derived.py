"""Series built from other downloads: short-stay platform nights as a monthly series, and
deflated (real) versions of nominal indicators.

Short-stay platforms: Eurostat tour_ce_omn12 is an annual table with a month dimension (nights
spent at short-stay accommodation booked through Airbnb, Booking, Expedia and Tripadvisor, from
2018). It is released in batches, months after the reference month, so it is mainly a
history and forecasting series.

Real series divide a nominal series by the closest consumer price index (2025 = 100), so the
result is in 2025 prices. The matches are approximations: consumer prices stand in for export
and producer prices where Greece publishes none monthly.

    bop_serv_exp_real      services exports (BoP)       / HICP restaurants and accommodation
    budget_vat_other_real  VAT on other goods/services  / HICP all items
    budget_taxes_real      tax revenue                  / HICP all items
    budget_exp_invest_real public investment spending   / HICP all items
    manuf_turn_real        manufacturing turnover        / domestic producer prices (ppi)
    exp_goods_real         goods exports, EUR            / domestic producer prices (ppi)
  quarterly panel:
    turn_accom_food_real   accommodation and food turnover / HICP restaurants and accommodation
    turn_transport_real    transport turnover            / HICP services related to transport
"""
from __future__ import annotations

import pandas as pd

from . import vintages

REAL_M = {
    "bop_serv_exp_real": ("bop_serv_exp", "hicp_rest_accom"),
    "budget_vat_other_real": ("budget_vat_other", "hicp"),
    "budget_taxes_real": ("budget_taxes", "hicp"),
    "budget_exp_invest_real": ("budget_exp_invest", "hicp"),
    "manuf_turn_real": ("manuf_turn", "ppi"),
    "exp_goods_real": ("exp_goods", "ppi"),
}
REAL_Q = {
    "turn_accom_food_real": ("turn_accom_food", "hicp_rest_accom"),
    "turn_transport_real": ("turn_transport", "hicp_serv_transport"),
}
DESCRIPTIONS = {
    "bop_serv_exp_real": "Services exports deflated by HICP restaurants and accommodation",
    "budget_vat_other_real": "VAT on other goods and services deflated by HICP",
    "budget_taxes_real": "Tax revenue deflated by HICP",
    "budget_exp_invest_real": "Public investment spending (PDE + RRF) deflated by HICP",
    "manuf_turn_real": "Manufacturing turnover deflated by domestic producer prices",
    "exp_goods_real": "Goods exports (EUR, SA) deflated by domestic producer prices",
    "turn_accom_food_real": "Accommodation and food turnover deflated by HICP restaurants and accommodation",
    "turn_transport_real": "Transport turnover deflated by HICP services related to transport",
    "shortstay_nights": "Nights at short-stay accommodation booked via online platforms, all guests",
    "shortstay_nights_foreign": "Nights at short-stay accommodation booked via online platforms, foreign guests",
}


def shortstay_monthly(log=print) -> pd.DataFrame | None:
    try:
        _, df = vintages.load_eurostat_dataset("tour_ce_omn12")
    except FileNotFoundError:
        return None
    df = df[(df["indic_to"] == "NGT_SP") & df["month"].str.fullmatch(r"M\d\d")]
    df = df.assign(date=pd.to_datetime(df["period"] + "-" + df["month"].str[1:] + "-01"),
                   series=df["c_resid"].map({"TOTAL": "shortstay_nights", "FOR": "shortstay_nights_foreign"}))
    w = df.dropna(subset=["series"]).pivot_table(index="date", columns="series", values="value", aggfunc="last")
    log(f"  short-stay platforms: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w


def _deflate(frame: pd.DataFrame, prices: pd.DataFrame, spec: dict) -> pd.DataFrame:
    out = {}
    for new, (nom, defl) in spec.items():
        if nom in frame.columns and defl in prices.columns:
            out[new] = frame[nom] / prices[defl] * 100
    return pd.DataFrame(out, index=frame.index)


def add_real_monthly(monthly: pd.DataFrame) -> pd.DataFrame:
    return monthly.join(_deflate(monthly, monthly, REAL_M))


def add_real_quarterly(quarterly: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    pq = monthly.resample("QS").mean(numeric_only=True).reindex(quarterly.index)
    return quarterly.join(_deflate(quarterly, pq, REAL_Q))
