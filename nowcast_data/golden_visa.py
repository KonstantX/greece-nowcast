"""Golden visa (permanent residence permits for investors) from the Ministry of Migration.

The ministry's monthly "Legal migration" fact sheet has an annex (ΠΑΡΑΡΤΗΜΑ Β) with two
tables covering the last 13 months, listed at https://migration.gov.gr/statistika/:

    Table 13β  applications for investor permits by month of filing (initial grants and
               renewals): we take the total of INITIAL applications in each month
    Table 15   permits issued by month of decision: initial grants and the total

Most investor permits are granted for a property purchase of at least EUR 250k-800k, so new
applications are a monthly, early signal of non-resident real estate demand (the Bank of
Greece's quarterly FDI in real estate comes a quarter later). The ministry raised the minimum
investment in 2023-2024, which shows as breaks.

Annexes with these tables start in mid-2022 (13 months back, so data from 2021-07 or so); the
newest annex wins for each month. Panel columns:
    gv_applications   initial applications filed in the month
    gv_issued         initial permits issued in the month
Storage: data/raw/golden_visa/values.csv (every figure read, with its file); the PDFs are cached
in data/raw/golden_visa/files/ (not committed).
"""
from __future__ import annotations

import re

import pandas as pd
import requests

from . import paths
from .mof_budget import _pdftotext

PAGE = "https://migration.gov.gr/statistika/"
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
RAW = paths.RAW / "golden_visa"
FILES = RAW / "files"
VALUES = RAW / "values.csv"
LAG = 35
MONTHS = {"ιαν": 1, "φεβ": 2, "μαρ": 3, "απρ": 4, "μαϊ": 5, "μαι": 5, "ιουν": 6, "ιουλ": 7,
          "αυγ": 8, "σεπ": 9, "οκτ": 10, "νοε": 11, "δεκ": 12}
ROW = re.compile(r"^\s*([Α-Ωα-ωΪϊΐ]{3,4})-(\d\d)\s+(.*)$")


def list_annexes() -> list[str]:
    html = requests.get(PAGE, headers=HEADERS, timeout=120).text
    urls = re.findall(r'https://migration\.gov\.gr/wp-content/uploads/[^"\s]*?ΠΑΡΑΡΤΗΜΑ-Β[^"\s]*?\.pdf', html)
    return sorted(set(urls))


def _month(lab: str, yy: str) -> str | None:
    m = MONTHS.get(lab.lower())
    return f"20{yy}-{m:02d}" if m else None


def _rows(block: str) -> list[tuple[str, list[int]]]:
    out = []
    for line in block.splitlines():
        r = ROW.match(line)
        if not r:
            continue
        month = _month(r.group(1), r.group(2))
        nums = [int(x.replace(".", "")) for x in re.findall(r"\d[\d.]*", r.group(3))]
        if month and nums:
            out.append((month, nums))
    return out


def parse_text(text: str) -> list[dict]:
    out = []
    a = text.find("Πίνακας 13β")
    if a >= 0:
        end = text.find("ΑΝΑΝΕΩΣΕΙΣ", a)          # initial grants come first
        for month, nums in _rows(text[a:end if end > a else a + 4000]):
            out.append(dict(month=month, variable="gv_applications", value=nums[-1]))
    b = text.find("Πίνακας 15")
    if b >= 0:
        for month, nums in _rows(text[b:b + 4000]):
            out.append(dict(month=month, variable="gv_issued", value=nums[0]))
    return out


def update(log=print) -> int:
    old = pd.read_csv(VALUES, dtype=str) if VALUES.exists() else pd.DataFrame(columns=["file"])
    done = set(old["file"])
    FILES.mkdir(parents=True, exist_ok=True)
    new = []
    for url in list_annexes():
        name = url.rsplit("/", 1)[-1]
        if name in done:
            continue
        f = FILES / name
        try:
            if not f.exists():
                r = requests.get(url, headers=HEADERS, timeout=120)
                r.raise_for_status()
                f.write_bytes(r.content)
            rows = parse_text(_pdftotext(f.read_bytes()))
        except Exception as e:
            log(f"  golden visa {name[:60]}: failed ({str(e)[:80]})")
            continue
        upl = re.search(r"/uploads/(\d{4})/(\d\d)/", url)
        for r in rows:
            new.append(dict(file=name, uploaded=f"{upl.group(1)}-{upl.group(2)}", **r))
        new.append(dict(file=name, uploaded=f"{upl.group(1)}-{upl.group(2)}", month="", variable="", value=""))
    if not new:
        log("  golden visa: nothing new")
        return 0
    allv = pd.concat([old, pd.DataFrame(new).astype(str)], ignore_index=True)
    RAW.mkdir(parents=True, exist_ok=True)
    allv.sort_values(["uploaded", "file", "variable", "month"]).to_csv(VALUES, index=False)
    log(f"  golden visa: {sum(1 for r in new if r['variable'])} figures from {len({r['file'] for r in new})} annexes")
    return 1


def processed(log=print) -> pd.DataFrame | None:
    if not VALUES.exists():
        return None
    d = pd.read_csv(VALUES, dtype=str).dropna(subset=["variable"])
    d = d[d["variable"] != ""]
    d = d.sort_values(["uploaded", "file"]).groupby(["month", "variable"], as_index=False).last()
    w = d.pivot(index="month", columns="variable", values="value").astype(float)
    w.index = pd.to_datetime(w.index + "-01")
    w.index.name = "date"
    w = w[[c for c in ["gv_applications", "gv_issued"] if c in w.columns]]
    log(f"  golden visa: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w
