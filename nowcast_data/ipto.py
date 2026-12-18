"""Daily electricity load from IPTO / ADMIE (the Greek transmission system operator).

Source: ADMIE's public "Operation & Market Files" API
(https://www.admie.gr/en/market/market-statistics/file-download-api). One Excel file per day,
category `SystemRealizationSCADA` ("Unit Production and System Facts"), published the next
morning at about 06:05 Athens time, available without gaps from 2011-01-01. The first rows of the
sheet hold hourly system figures with a daily SUM column (MWh):

    ΣΥΝΟΛΙΚΟ ΦΟΡΤΙΟ          total system load (incl. pumping)
    TOTAL PUMPING            pumped-storage consumption
    ΚΑΤΑΝΑΛΩΤΕΣ 150(KV)      consumers connected at 150 kV: large industry
    ΦΟΡΤΙΟ ΑΤΤΙΚΗΣ           Attica load (from 2020 or so)
    NET LOAD                 total load minus pumping (from 2020; computed for earlier days)

Caveats
  * SCADA data are provisional ("ΜΗ-ΠΙΣΤΟΠΟΙΗΜΕΝΑ"); ADMIE re-uploads a day now and then with a
    higher version suffix (_02, ...). The highest version is kept.
  * This is load on the transmission system. Rooftop and other distribution-connected solar
    output is netted out, so system load trends down as small PV grows, independently of
    activity. Use year-on-year changes, and weather-adjust (heating/cooling degree days) before
    reading it as an activity signal. Crete was connected in 2021 (AC) and 2025 (DC); its
    flows are kept separately.

Storage
  data/raw/ipto/files/        downloaded .xls (not committed; ~170 KB a day)
  data/raw/ipto/scada_daily.csv  one row per day: figures read from the file + URL, version,
                               published time and sha256 of the file (committed)
  data/processed/ipto_daily.csv, and monthly sums in panel_monthly.csv (elec_*).

The data are public; derived daily totals are published here with credit to IPTO/ADMIE.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import hashlib
import re

import pandas as pd
import requests

from . import paths

API = "https://www.admie.gr/getOperationMarketFilewRange"
CATEGORY = "SystemRealizationSCADA"
FIRST_DAY = dt.date(2011, 1, 1)
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
RAW = paths.RAW / "ipto"
FILES = RAW / "files"
DAILY = RAW / "scada_daily.csv"

# row label in column B (normalised) -> our column
ROWS = {
    "ΣΥΝΟΛΙΚΟ ΦΟΡΤΙΟ": "load_total",
    "TOTAL PUMPING": "pumping",
    "ΚΑΤΑΝΑΛΩΤΕΣ 150": "load_hv150",
    "ΚΑΤΑΝΑΛΩΤΕΣ 150KV": "load_hv150",
    "ΦΟΡΤΙΟ ΑΤΤΙΚΗΣ": "load_attica",
    "NET LOAD": "load_net",
    "AC KRHTH": "crete_ac",
    "DC KRHTH": "crete_dc",
    "TOTAL IMPORTS": "imports",
    "TOTAL EXPORTS": "exports",
}
VALUE_COLS = ["load_total", "pumping", "load_net", "load_hv150", "load_attica", "crete_ac",
              "crete_dc", "imports", "exports"]
META_COLS = ["date", "version", "published", "url", "sha256"]


def _req(url: str, params: dict | None = None, tries: int = 6) -> requests.Response:
    """GET with backoff: ADMIE answers 403/429 now and then when asked quickly."""
    import time
    err = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=120)
            if r.status_code == 200:
                return r
            err = RuntimeError(f"HTTP {r.status_code} for {r.url}")
        except requests.RequestException as e:
            err = e
        time.sleep(5 * 2 ** i)
    raise err


def list_files(start: dt.date, end: dt.date) -> pd.DataFrame:
    """Files ADMIE lists for days in [start, end] (one request per year at most)."""
    rows = []
    y0 = start
    while y0 <= end:
        y1 = min(end, dt.date(y0.year, 12, 31))
        r = _req(API, dict(dateStart=y0.isoformat(), dateEnd=y1.isoformat(), FileCategory=CATEGORY))
        for x in r.json() or []:
            m = re.search(r"(\d{8})_%s_(\d+)\.xls" % CATEGORY, x["file_path"])
            if not m:
                continue
            rows.append(dict(date=dt.datetime.strptime(m.group(1), "%Y%m%d").date(),
                             version=int(m.group(2)), url=x["file_path"],
                             published=dt.datetime.strptime(x["file_published"], "%d.%m.%Y %H:%M")
                             .strftime("%Y-%m-%dT%H:%M")))
        y0 = y1 + dt.timedelta(days=1)
    df = pd.DataFrame(rows, columns=["date", "version", "url", "published"])
    # highest version per day
    return df.sort_values(["date", "version"]).groupby("date", as_index=False).last()


def parse_file(content: bytes) -> dict:
    """Daily SUM (MWh) of the system rows of one SystemRealizationSCADA file."""
    import io
    sheets = pd.read_excel(io.BytesIO(content), header=None, engine="xlrd", sheet_name=None)
    # since late 2021 the first sheet is report-generator metadata: take the data sheet
    v = next((x for x in sheets.values()
              if x.shape[1] > 2 and x.iloc[:20, 1].astype(str).str.contains("ΦΟΡΤΙΟ").any()),
             next(iter(sheets.values())))
    # the SUM column is labelled in the header row of the first block
    sum_col = None
    for i in range(min(10, len(v))):
        hits = [j for j, c in enumerate(v.iloc[i]) if str(c).strip().upper() == "SUM"]
        if hits:
            sum_col = hits[0]
            break
    if sum_col is None:
        sum_col = v.shape[1] - 1
    out = {}
    for i in range(min(40, len(v))):
        lab = re.sub(r"\s+", " ", str(v.iloc[i, 1]).strip().upper())
        col = ROWS.get(lab)
        if col and col not in out:
            val = pd.to_numeric(v.iloc[i, sum_col], errors="coerce")
            if pd.notna(val):
                out[col] = float(val)
    if "load_net" not in out and "load_total" in out:
        out["load_net"] = out["load_total"] - out.get("pumping", 0.0)
    return out


def _fetch_one(row: dict, keep_files: bool = True) -> dict:
    FILES.mkdir(parents=True, exist_ok=True)
    f = FILES / row["url"].rsplit("/", 1)[-1]
    if f.exists():
        content = f.read_bytes()
    else:
        content = _req(row["url"]).content
        if keep_files:
            f.write_bytes(content)
    rec = dict(row, sha256=hashlib.sha256(content).hexdigest())
    rec.update(parse_file(content))
    return rec


def read_daily() -> pd.DataFrame:
    if not DAILY.exists():
        return pd.DataFrame(columns=META_COLS + VALUE_COLS)
    return pd.read_csv(DAILY, dtype={"url": str, "published": str, "sha256": str})


def update(start: dt.date | None = None, end: dt.date | None = None, workers: int = 6,
           keep_files: bool = True, log=print) -> int:
    """Download days not stored yet (or re-published with a higher version). Returns the number
    of new or changed days. keep_files=False does not cache the .xls (for the backfill)."""
    old = read_daily()
    # days whose file could not be read are retried
    ok = old["load_net"].notna() if len(old) else pd.Series(dtype=bool)
    have = {pd.Timestamp(d).date(): int(v) for d, v in zip(old.loc[ok, "date"], old.loc[ok, "version"])}
    end = end or dt.date.today()
    if start is None:
        missing = [pd.Timestamp(d).date() for d in old.loc[~ok, "date"]] if len(old) else []
        start = min([max(have) - dt.timedelta(days=7)] + missing) if have else FIRST_DAY
    listing = list_files(start, end)
    todo = [r for r in listing.to_dict("records")
            if have.get(r["date"]) is None or r["version"] > have[r["date"]]]
    if not todo:
        log(f"  ipto: nothing new ({start} to {end})")
        return 0
    log(f"  ipto: {len(todo)} day(s) to fetch ({todo[0]['date']} to {todo[-1]['date']})")
    new, failed = [], []
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(_fetch_one, r, keep_files): r for r in todo}
        for i, fu in enumerate(cf.as_completed(futs), 1):
            try:
                new.append(fu.result())
            except Exception as e:
                failed.append((futs[fu]["date"], str(e)[:100]))
            if i % 500 == 0:
                log(f"    {i}/{len(todo)}")
    if failed:
        log(f"  ipto: {len(failed)} failed, e.g. {failed[:3]}")
    if not new:
        return 0
    nd = pd.DataFrame(new)
    nd["date"] = pd.to_datetime(nd["date"]).dt.strftime("%Y-%m-%d")
    old["date"] = pd.to_datetime(old["date"]).dt.strftime("%Y-%m-%d") if len(old) else old["date"]
    allv = pd.concat([old[~old["date"].isin(nd["date"])], nd], ignore_index=True)
    allv = allv.reindex(columns=META_COLS + VALUE_COLS).sort_values("date")
    RAW.mkdir(parents=True, exist_ok=True)
    allv.to_csv(DAILY, index=False, float_format="%.0f")
    log(f"  ipto: {len(nd)} day(s) stored, {len(allv)} in total")
    return len(nd)


def processed(log=print) -> dict | None:
    """Daily file and monthly aggregates for the panel."""
    d = read_daily()
    if d.empty:
        return None
    d["date"] = pd.to_datetime(d["date"])
    d = d.set_index("date").sort_index()
    daily = d[VALUE_COLS]
    daily.to_csv(paths.PROCESSED / "ipto_daily.csv", float_format="%.0f")
    g = daily.groupby(daily.index.to_period("M"))
    monthly = pd.DataFrame({
        "elec_load_net": g["load_net"].sum(min_count=1),
        "elec_load_hv150": g["load_hv150"].sum(min_count=1),
        "elec_days": g["load_net"].count(),
    })
    # incomplete months (current month) are dropped: the nowcast uses daily data for those
    full = monthly["elec_days"] == monthly.index.days_in_month
    monthly = monthly[full].drop(columns="elec_days")
    monthly.index = monthly.index.to_timestamp()
    log(f"  ipto: {len(daily)} days ({daily.index.min():%Y-%m-%d} to {daily.index.max():%Y-%m-%d})")
    return {"daily": daily, "monthly": monthly}
