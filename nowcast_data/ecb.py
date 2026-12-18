"""Bank credit for Greece from the ECB Data Portal (data compiled by the Bank of Greece).

The Bank of Greece's own website cannot be reached by automated clients (it answers HTTP 403
to scripts and cloud machines), but it reports the same monetary statistics to the ECB, whose
API is open: https://data-api.ecb.europa.eu (reuse allowed with credit to the ECB, see
https://www.ecb.europa.eu/services/disclaimer/html/index.en.html).

Two datasets:
  * BSI (balance sheet items of Greek MFIs): loan stocks, monthly transactions (flows adjusted
    for write-offs, reclassifications and loan sales) and the annual growth rate computed from
    them. Released with the euro area monetary developments, about 28 days after month end; the
    Bank of Greece publishes the same figures the same day or a day later.
  * PCP (payment statistics): value of card payments, half-yearly only, about four months after
    the half-year. Monthly card spending is not published by any official source for Greece.
  * PAY and PMC (payment statistics, quarterly from 2022Q1, about 75 days after the quarter):
    card payments by Greek-issued cards, in total and at domestic shops by merchant category
    (groceries, restaurants, fuel, hotels...), plus spending abroad and online. Only cards issued
    in Greece ("sent"); spending by foreign cards in Greece is not published.
  * MIR (MFI interest rate statistics): volumes of NEW loans in the month, by purpose. These
    react faster than stocks. Released about 35 days after month end.
  * BSI also gives deposits of Greek households and firms with Greek banks (stocks). They rise
    with the tourist season and with EU fund inflows to firms, and fell sharply in 2015.
  * IRS (long-term interest rates for convergence purposes, monthly averages of the 10-year
    benchmark yield): Greece and Germany, for the Greek-German spread. Released in the first
    days of the following month.
"""
from __future__ import annotations

import io

import pandas as pd

from . import paths, vintages
from .sources import _get

API = "https://data-api.ecb.europa.eu/service/data/"

# id -> (dataset, key, description, transform)
SERIES = {
    # BSI: Greek MFIs excl. Bank of Greece, loans to euro area counterparts
    "credit_nfc_stock": ("BSI", "M.GR.N.A.A20.A.1.U2.2240.Z01.E", "Loans to non-financial corporations, stock, EUR mn", "level"),
    "credit_nfc_flow": ("BSI", "M.GR.N.A.A20.A.4.U2.2240.Z01.E", "Loans to non-financial corporations, monthly transactions, EUR mn", "level"),
    "credit_nfc_yoy": ("BSI", "M.GR.N.A.A20.A.I.U2.2240.Z01.A", "Loans to non-financial corporations, annual growth rate, %", "level"),
    "credit_hh_stock": ("BSI", "M.GR.N.A.A20.A.1.U2.2250.Z01.E", "Loans to households, stock, EUR mn", "level"),
    "credit_hh_flow": ("BSI", "M.GR.N.A.A20.A.4.U2.2250.Z01.E", "Loans to households, monthly transactions, EUR mn", "level"),
    "credit_hh_yoy": ("BSI", "M.GR.N.A.A20.A.I.U2.2250.Z01.A", "Loans to households, annual growth rate, %", "level"),
    "credit_hh_cons_yoy": ("BSI", "M.GR.N.A.A21.A.I.U2.2250.Z01.A", "Consumer credit to households, annual growth rate, %", "level"),
    "credit_hh_house_yoy": ("BSI", "M.GR.N.A.A22.A.I.U2.2250.Z01.A", "Housing loans to households, annual growth rate, %", "level"),
    # MIR: new business volumes, EUR mn
    "newloans_nfc_small": ("MIR", "M.GR.B.A2A.A.B.0.2240.EUR.N", "New loans to corporations up to EUR 1mn, EUR mn", "dlog_yoy"),
    "newloans_hh_cons": ("MIR", "M.GR.B.A2B.A.B.A.2250.EUR.N", "New consumer loans to households, EUR mn", "dlog_yoy"),
    "newloans_hh_house": ("MIR", "M.GR.B.A2C.A.B.A.2250.EUR.N", "New housing loans to households, EUR mn", "dlog_yoy"),
    "newloans_soleprop": ("MIR", "M.GR.B.A2D.A.B.A.2253.EUR.N", "New loans to sole proprietors, EUR mn", "dlog_yoy"),
    # BSI: deposits held at Greek MFIs (excl. Bank of Greece), stocks, EUR mn
    "deposits_hh_stock": ("BSI", "M.GR.N.A.L20.A.1.U2.2250.Z01.E", "Deposits of households, stock, EUR mn", "dlog_yoy"),
    "deposits_nfc_stock": ("BSI", "M.GR.N.A.L20.A.1.U2.2240.Z01.E", "Deposits of non-financial corporations, stock, EUR mn", "dlog_yoy"),
    # IRS: 10-year benchmark government bond yields, monthly average, %
    "yield_10y_gr": ("IRS", "M.GR.L.L40.CI.0000.EUR.N.Z", "Greek 10-year government bond yield, monthly average, %", "level"),
    "yield_10y_de": ("IRS", "M.DE.L.L40.CI.0000.EUR.N.Z", "German 10-year government bond yield, monthly average, %", "level"),
    # PCP (payment statistics): the only official card-spending figure, half-yearly
    "cards_value_h": ("PCP", "H.GR.W0.W0.CP0.1._T._T.PCS_ALL._Z._X._Z.N.EUR", "Value of card payments by Greek-issued cards, EUR mn, half-yearly", "dlog_yoy"),
    # PAY / PMC (payment statistics, quarterly from 2022Q1): cards issued in Greece, EUR mn
    "cards_value_q": ("PAY", "Q.GR.W0.CP0.1._Z.N.EUR", "Card payments by Greek-issued cards, value, EUR mn, quarterly", "dlog_yoy"),
    "cards_number_q": ("PAY", "Q.GR.W0.CP0.1._Z.N.PN", "Card payments by Greek-issued cards, number, quarterly", "dlog_yoy"),
    "cards_dom_shops_q": ("PMC", "Q.GR._Z.W2.NR.G000.N.EUR", "Card payments at domestic shops (in person), value, EUR mn, quarterly", "dlog_yoy"),
    "cards_dom_online_q": ("PMC", "Q.GR._Z.W2.R.G000.N.EUR", "Card payments to domestic merchants online, value, EUR mn, quarterly", "dlog_yoy"),
    "cards_abroad_q": ("PMC", "Q.GR._Z.W1.NR.G000.N.EUR", "Card payments by Greek cards at shops abroad, value, EUR mn, quarterly", "dlog_yoy"),
    "cards_grocery_q": ("PMC", "Q.GR._Z.W2.NR.5411.N.EUR", "Card payments at domestic groceries and supermarkets, EUR mn, quarterly", "dlog_yoy"),
    "cards_restaurants_q": ("PMC", "Q.GR._Z.W2.NR.5812.N.EUR", "Card payments at domestic restaurants, EUR mn, quarterly", "dlog_yoy"),
    "cards_fuel_q": ("PMC", "Q.GR._Z.W2.NR.5541.N.EUR", "Card payments at domestic service stations, EUR mn, quarterly", "dlog_yoy"),
    "cards_hotels_q": ("PMC", "Q.GR._Z.W2.NR.GHOT.N.EUR", "Card payments at domestic hotels, EUR mn, quarterly", "dlog_yoy"),
    "cards_clothing_q": ("PMC", "Q.GR._Z.W2.NR.5651.N.EUR", "Card payments at domestic family clothing shops, EUR mn, quarterly", "dlog_yoy"),
}
LAG = {"BSI": 28, "MIR": 35, "PCP": 120, "IRS": 5, "PAY": 75, "PMC": 75}
# derived from the series above in processed()
DERIVED = {"spread_10y_de": "Greek minus German 10-year government bond yield, percentage points"}


def _keys_by_dataset() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for ds, key, *_ in SERIES.values():
        out.setdefault(ds, []).append(key)
    return out


def _combine(keys: list[str]) -> str:
    """ECB keys with '+' for the dimensions that differ, so one request gets them all."""
    parts = [k.split(".") for k in keys]
    return ".".join("+".join(dict.fromkeys(p[i] for p in parts)) for i in range(len(parts[0])))


def fetch(vintage: str, log=print) -> list[dict]:
    """One request per dataset; stored like Eurostat/OECD files (only when data change)."""
    lazy = vintages._LazyVintage(paths.RAW / "ecb", vintage, {"series": SERIES})
    prev = vintages.last_stored("ecb")
    rows = []
    for ds, keys in _keys_by_dataset().items():
        url = f"{API}{ds}/{_combine(keys)}?format=csvdata&detail=dataonly"
        try:
            raw = _get(url).content
            df = parse(raw)
            df = df[df["KEY"].isin([f"{ds}.{k}" for k in keys])]
            row = vintages._store(lazy, "ecb", ds, "csv", url, raw, df, df["TIME_PERIOD"].max(),
                                  prev.get(ds))
            log(f"  ecb      {ds:<18} {len(df):>7} obs  to {row['source_updated']}"
                + ("" if row["stored"] else "  (unchanged, not stored)"))
        except Exception as e:
            row = dict(source="ecb", dataset=ds, ok=False, error=str(e)[:300], stored=False)
            log(f"  ecb      {ds:<18} FAILED: {row['error'][:120]}")
        rows.append(row)
    for r in rows:
        r["vintage"] = lazy.name
    vintages._append_manifest(rows)
    return rows


def parse(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    return df[["KEY", "TIME_PERIOD", "OBS_VALUE"]].dropna(subset=["OBS_VALUE"])


def processed(log=print) -> pd.DataFrame | None:
    """Wide monthly frame (date x series id) from the newest stored files."""
    import gzip
    last = vintages.last_stored("ecb")
    frames = []
    for ds, row in last.items():
        df = parse(gzip.decompress((paths.ROOT / row["file"]).read_bytes()))
        frames.append(df)
    if not frames:
        return None
    df = pd.concat(frames)
    inv = {f"{ds}.{key}": sid for sid, (ds, key, *_) in SERIES.items()}
    df["series"] = df["KEY"].map(inv)
    df = df.dropna(subset=["series"])
    # half-years (2025-S1/S2) are dated at the first month of the half
    # quarters (2026-Q3) at the last month of the quarter, like the other quarterly series
    per = df["TIME_PERIOD"].str.replace("-S1", "-01").str.replace("-S2", "-07")
    for q, mth in (("-Q1", "-03"), ("-Q2", "-06"), ("-Q3", "-09"), ("-Q4", "-12")):
        per = per.str.replace(q, mth)
    df["date"] = pd.to_datetime(per + "-01")
    df["value"] = pd.to_numeric(df["OBS_VALUE"])
    w = df.pivot_table(index="date", columns="series", values="value", aggfunc="last")
    w = w[[s for s in SERIES if s in w.columns]]
    if {"yield_10y_gr", "yield_10y_de"} <= set(w.columns):
        w["spread_10y_de"] = w["yield_10y_gr"] - w["yield_10y_de"]
    log(f"  ecb: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w
