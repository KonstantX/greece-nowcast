"""Residential property prices for Greece from the BIS (data compiled by the Bank of Greece).

The Bank of Greece's index of prices of residential properties (flats, all Greece) is the only
house price index for Greece: Greece is not in Eurostat's house price index or the ECB's
residential property price tables, and the Bank of Greece website blocks scripts (HTTP 403).
The BIS republishes it in its selected residential property prices dataset (WS_SPP), whose
SDMX API is open (https://stats.bis.org; reuse allowed with credit to the BIS and the source).

    house_prices       nominal index, 2010 = 100 (BIS unit 628)
    house_prices_real  deflated by CPI, 2010 = 100

Quarterly, from 1997. The Bank of Greece publishes a quarter about 7-8 weeks after it ends; the
BIS picks it up at its next quarterly update, so the usable lag is about 90 days. In the monthly
panel each quarter's value sits in its last month; the model data layer carries it forward.
Stored like the ECB files: data/raw/bis/<vintage>/spp.csv.gz, only when the data change.
"""
from __future__ import annotations

import gzip
import io

import pandas as pd

from . import paths, vintages
from .sources import _get

API = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_SPP/1.0/"
SERIES = {
    "house_prices": ("Q.GR.N.628", "Residential property prices (flats), nominal, 2010=100"),
    "house_prices_real": ("Q.GR.R.628", "Residential property prices (flats), real, 2010=100"),
}
LAG = 90


def fetch(vintage: str, log=print) -> list[dict]:
    lazy = vintages._LazyVintage(paths.RAW / "bis", vintage, {"series": SERIES})
    prev = vintages.last_stored("bis")
    key = "Q.GR.N+R.628"
    url = f"{API}{key}?format=csv"
    try:
        raw = _get(url).content
        df = parse(raw)
        row = vintages._store(lazy, "bis", "spp", "csv", url, raw, df, df["TIME_PERIOD"].max(),
                              prev.get("spp"))
        log(f"  bis      spp                {len(df):>7} obs  to {row['source_updated']}"
            + ("" if row["stored"] else "  (unchanged, not stored)"))
    except Exception as e:
        row = dict(source="bis", dataset="spp", ok=False, error=str(e)[:300], stored=False)
        log(f"  bis      spp                FAILED: {row['error'][:120]}")
    row["vintage"] = lazy.name
    vintages._append_manifest([row])
    return [row]


def parse(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    df["KEY"] = df["FREQ"] + "." + df["REF_AREA"] + "." + df["VALUE"] + "." + df["UNIT_MEASURE"]
    return df[["KEY", "TIME_PERIOD", "OBS_VALUE"]].dropna(subset=["OBS_VALUE"])


def processed(log=print) -> pd.DataFrame | None:
    """Monthly-dated frame: each quarter's value in its last month."""
    row = vintages.last_stored("bis").get("spp")
    if row is None:
        return None
    df = parse(gzip.decompress((paths.ROOT / row["file"]).read_bytes()))
    inv = {key: sid for sid, (key, _) in SERIES.items()}
    df["series"] = df["KEY"].map(inv)
    df = df.dropna(subset=["series"])
    q = pd.PeriodIndex(df["TIME_PERIOD"].str.replace("-Q", "Q"), freq="Q")
    df["date"] = q.asfreq("M", how="end").to_timestamp()
    df["value"] = pd.to_numeric(df["OBS_VALUE"])
    w = df.pivot_table(index="date", columns="series", values="value", aggfunc="last")
    w = w[[s for s in SERIES if s in w.columns]]
    log(f"  bis: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w
