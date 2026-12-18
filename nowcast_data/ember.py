"""Wholesale electricity prices for Greece from Ember's European wholesale price dataset.

Ember republishes day-ahead market prices from ENTSO-E (for Greece: the HEnEx day-ahead
market) as one open CSV with every country, daily from 2015:
https://files.ember-energy.org/public-downloads/price/outputs/european_wholesale_electricity_price_data_daily.csv
(licence CC-BY-4.0, credit Ember). Updated daily; the lag is about one day.

Greece has had some of the highest wholesale power prices in Europe since 2021 (gas-fired
marginal plant, limited interconnection), so this is the cleanest high-frequency measure of the
energy cost shock to firms and households.

Panel column: elec_price (monthly mean of daily prices, EUR/MWh); daily values in
data/processed/ember_daily.csv. Storage: data/raw/ember/prices_daily_greece.csv.gz (Greek rows
of the file as downloaded, rewritten only when they change).
"""
from __future__ import annotations

import gzip
import io

import pandas as pd

from . import paths
from .sources import _get

URL = "https://files.ember-energy.org/public-downloads/price/outputs/european_wholesale_electricity_price_data_daily.csv"
RAW = paths.RAW / "ember"
FILE = RAW / "prices_daily_greece.csv.gz"
LAG = 1


def update(log=print) -> int:
    raw = _get(URL, timeout=300).content
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    gr = df[df["ISO3 Code"] == "GRC"].sort_values("Date")
    data = gr.to_csv(index=False).encode()
    RAW.mkdir(parents=True, exist_ok=True)
    if FILE.exists() and gzip.decompress(FILE.read_bytes()) == data:
        log(f"  ember: unchanged ({len(gr)} days)")
        return 0
    FILE.write_bytes(gzip.compress(data, mtime=0))
    log(f"  ember: {len(gr)} days to {gr['Date'].max()}")
    return 1


def processed(log=print) -> pd.DataFrame | None:
    if not FILE.exists():
        return None
    d = pd.read_csv(FILE, parse_dates=["Date"]).set_index("Date")["Price (EUR/MWhe)"].rename("elec_price")
    d.index.name = "date"
    d.to_frame().to_csv(paths.PROCESSED / "ember_daily.csv", float_format="%.2f")
    days = d.resample("MS").size()
    m = d.resample("MS").mean()[days == days.index.days_in_month].to_frame()
    log(f"  ember: elec_price {m.index.min():%Y-%m} to {m.index.max():%Y-%m}")
    return m
