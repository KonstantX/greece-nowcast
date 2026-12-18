"""HTTP clients for Eurostat (JSON-stat 2.0) and the OECD SDMX API, plus parsers."""
from __future__ import annotations

import io
import json
import time
import urllib.parse

import pandas as pd
import requests

EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
OECD_API = "https://sdmx.oecd.org/public/rest/data/"
HEADERS = {"User-Agent": "greek-nowcast-data/0.1", "Accept-Encoding": "gzip"}


def _get(url: str, timeout: int = 180, tries: int = 4) -> requests.Response:
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r
            # Eurostat answers 413 "ASYNCHRONOUS_RESPONSE" for large requests; retry later
            # rarely helps, so we fail fast and let the caller narrow the filters.
            if r.status_code in (400, 404, 413):
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            err = RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        except requests.RequestException as e:  # network hiccup
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed after {tries} tries: {err}")


# ----------------------------------------------------------------------------- Eurostat
def eurostat_url(dataset: str, geo: str, filters: dict) -> str:
    q = [("geo", geo)]
    for k, vals in filters.items():
        for v in vals if isinstance(vals, (list, tuple)) else [vals]:
            q.append((k, v))
    return EUROSTAT_API + dataset + "?" + urllib.parse.urlencode(q)


def eurostat_fetch(dataset: str, geo: str, filters: dict) -> tuple[str, bytes]:
    url = eurostat_url(dataset, geo, filters)
    return url, _get(url).content


def jsonstat_to_long(raw: bytes | dict) -> pd.DataFrame:
    """Flatten a Eurostat JSON-stat 2.0 dataset into one row per observation."""
    d = json.loads(raw) if isinstance(raw, (bytes, str)) else raw
    ids, sizes = d["id"], d["size"]
    codes = []
    for dim in ids:
        idx = d["dimension"][dim]["category"]["index"]
        codes.append(sorted(idx, key=idx.get))
    strides = [1] * len(ids)
    for i in range(len(ids) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    values = d.get("value", {}) or {}
    status = d.get("status", {}) or {}
    if isinstance(values, list):  # dense form
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    rows = []
    for k, v in values.items():
        flat = int(k)
        row = {}
        for dim, st, cl in zip(ids, strides, codes):
            row[dim] = cl[(flat // st) % len(cl)]
        row["value"] = v
        row["status"] = status.get(k, "") if isinstance(status, dict) else ""
        rows.append(row)
    df = pd.DataFrame(rows, columns=ids + ["value", "status"])
    return df.rename(columns={"time": "period"})


def eurostat_updated(raw: bytes) -> str:
    try:
        return json.loads(raw).get("updated", "")
    except Exception:
        return ""


# ----------------------------------------------------------------------------- OECD
def oecd_fetch(flow: str, key: str) -> tuple[str, bytes]:
    url = f"{OECD_API}{flow}/{key}?format=csv"
    return url, _get(url, timeout=600).content


def oecd_csv_to_long(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), dtype={"EDITION": str, "TIME_PERIOD": str})
    keep = ["REF_AREA", "FREQ", "MEASURE", "UNIT_MEASURE", "ACTIVITY", "EDITION",
            "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]
    return df[[c for c in keep if c in df.columns]]
