"""New vehicle licences (first registrations) from ELSTAT's monthly press release.

ELSTAT publication SME24 "Vehicle licensing": one page per month,
https://www.statistics.gr/en/statistics/-/publication/SME24/<YYYY>-M<MM>, with the press release
(PDF) for that month. Released about 13 days after the month ends (ELSTAT calendar: "Issuing of
motor vehicle licences"). Not on Eurostat. The press release is in English from 2014; Table 1
gives, for Greece and Attica, the month's figures for the current year and the two before, as
Total / New / Used (from 2016) or Total / Used (2014-2015). We read the Greece rows:

    cars_*        road motor cars (passenger cars + buses + lorries)
    pcars_*       passenger cars       (*_total, *_new, *_used)
    moto_total    motorcycles over 50 cc

Each release also restates the same month of the two previous years, which gives values back
to about 2012 and a check on revisions. The latest statement of each month is used.

Storage: data/raw/elstat_vehicles/releases_long.csv (every figure from every release, with the
document URL and sha256; committed). PDFs are cached in data/raw/elstat_vehicles/files/ (not
committed). Output: data/processed/elstat_vehicles_monthly.csv and `veh_*` panel columns.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import re

import pandas as pd
import requests

from . import paths

BASE = "https://www.statistics.gr"
PAGE = BASE + "/en/statistics/-/publication/SME24/{y}-M{m:02d}"
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
RAW = paths.RAW / "elstat_vehicles"
FILES = RAW / "files"
LONG = RAW / "releases_long.csv"
FIRST = (2014, 1)
ROWS = {"Road motor cars": "cars", "Passenger Cars": "pcars", "Motorcycles": "moto"}
LONG_COLS = ["release", "doc_url", "sha256", "period", "variable", "value"]


def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    return r


def press_release_url(year: int, month: int) -> str | None:
    """URL of the month's press release (the PDF document whose title starts with 'Issuing')."""
    t = _get(PAGE.format(y=year, m=month)).text
    if f"{year}" not in t:
        return None
    for href, label in re.findall(r'href="([^"]*documentID=\d+[^"]*)"[^>]*>\s*([^<]{0,200})', t):
        if re.match(r"(?i)\s*(issuing|vehicle circulation licen)", label):
            return html.unescape(href)
    return None


def _pdf_text(content: bytes) -> str:
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(content)) as p:
            return "\n".join((pg.extract_text() or "") for pg in p.pages[:6])
    except ImportError:
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(content)).pages[:6])


_INT = re.compile(r"^\d{1,3}(?:[.,]\d{3})*$")


def _ints(tokens: list[str]) -> list[int]:
    out = []
    for t in tokens:
        if not _INT.match(t):
            break
        out.append(int(re.sub(r"[.,]", "", t)))
    return out


def _num(s: str) -> int:
    return int(re.sub(r"[.,]", "", s))


def parse_headline(text: str, year: int, month: int) -> list[dict]:
    """Figures stated in the text of the release (current month and same month a year
    earlier). These are reliable in every layout; Table 1 is checked against them."""
    t = re.sub(r"\s+", " ", text)
    cur, prev = f"{year}-{month:02d}", f"{year - 1}-{month:02d}"
    out = []
    m = re.search(r"in \w+ %d,? ([\d.,]+) road motor cars" % year, t)
    if m:
        out.append(dict(period=cur, variable="cars_total", value=_num(m.group(1))))
        m2 = re.search(r"when ?the ?number ?of ?road ?motor ?cars ?was ([\d.,]*\d)", t[m.end():m.end() + 300])
        if m2:
            out.append(dict(period=prev, variable="cars_total", value=_num(m2.group(1))))
    m = re.search(r"total number of ([\d.,]*\d) new cars were put into circulation in \w+ %d "
                  r"compared with ([\d.,]*\d)" % year, t)
    if m:
        out += [dict(period=cur, variable="cars_new", value=_num(m.group(1))),
                dict(period=prev, variable="cars_new", value=_num(m.group(2)))]
    m = re.search(r"otorcycles[^.]*?(?:amounted to|were) ([\d.,]*\d),? (?:against|compared with) "
                  r"([\d.,]*\d)", t)
    if m:
        out += [dict(period=cur, variable="moto_total", value=_num(m.group(1))),
                dict(period=prev, variable="moto_total", value=_num(m.group(2)))]
    return out


def parse_release(text: str, year: int, month: int) -> list[dict]:
    """Headline figures, plus Greece-total rows of Table 1 when they agree with the headline
    (the December layout, which merges Tables 1 and 2, is rejected this way)."""
    head = parse_headline(text, year, month)
    table = parse_table1(text, year, month)
    h = {(r["period"], r["variable"]): r["value"] for r in head}
    tb = {(r["period"], r["variable"]): r["value"] for r in table}
    key = (f"{year}-{month:02d}", "cars_total")
    if key in h and tb.get(key) == h[key]:
        for k, x in h.items():          # the table wins; the text fills what it lacks
            tb.setdefault(k, x)
        return [dict(period=p, variable=v, value=x) for (p, v), x in tb.items()]
    return head


def parse_table1(text: str, year: int, month: int) -> list[dict]:
    """Greece-total figures of Table 1: list of dict(period, variable, value)."""
    lines = text.splitlines()
    # Table 1 header: the three years, in the order of the columns
    years = None
    start = 0
    for i, l in enumerate(lines):
        if re.match(r"(?i)\s*table\s*1\b", l):
            for l2 in lines[i:i + 12]:
                ys = re.findall(r"\b(20\d\d)\b", l2)
                if len(ys) >= 3 and len(set(ys[:3])) == 3:
                    years = [int(y) for y in ys[:3]]
                    start = i
                    break
            if years:
                break
    if not years:
        return []
    out, seen = [], set()
    for l in lines[start:start + 40]:
        l = re.sub(r">\s*50\s*cc", "", l)
        for lab, var in ROWS.items():
            if var in seen:
                continue
            m = re.match(r"^\s*(?:\d\.\s*)?%s\b[^\d]*?(?:50\s*cc\s*)?(\d.*)$" % re.escape(lab), l, re.I)
            if not m:
                continue
            nums = _ints(m.group(1).split())
            k = len(nums) // 3
            if len(nums) not in (6, 9):
                continue
            seen.add(var)
            for j, y in enumerate(years):
                grp = nums[j * k:(j + 1) * k]
                per = f"{y}-{month:02d}"
                out.append(dict(period=per, variable=f"{var}_total", value=grp[0]))
                if var != "moto":
                    used = grp[-1]
                    new = grp[1] if k == 3 else grp[0] - used
                    out.append(dict(period=per, variable=f"{var}_new", value=new))
                    out.append(dict(period=per, variable=f"{var}_used", value=used))
    return out


def read_long() -> pd.DataFrame:
    if not LONG.exists():
        return pd.DataFrame(columns=LONG_COLS)
    return pd.read_csv(LONG, dtype={"release": str, "period": str})


def update(until: dt.date | None = None, log=print) -> int:
    """Fetch releases for months not stored yet. Returns the number of new releases."""
    old = read_long()
    have = set(old["release"])
    until = until or dt.date.today()
    y, m = FIRST
    todo = []
    while (y, m) < (until.year, until.month):
        if f"{y}-{m:02d}" not in have:
            todo.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    # only the most recent months can still appear; older gaps are tried once per run anyway
    new = []
    FILES.mkdir(parents=True, exist_ok=True)
    for y, m in todo:
        rel = f"{y}-{m:02d}"
        try:
            url = press_release_url(y, m)
        except Exception as e:
            log(f"  vehicles {rel}: page failed ({e})")
            continue
        if not url:
            continue
        f = FILES / f"{rel}.pdf"
        content = f.read_bytes() if f.exists() else _get(url).content
        if content[:4] != b"%PDF":
            log(f"  vehicles {rel}: not a PDF")
            continue
        f.write_bytes(content)
        rows = parse_release(_pdf_text(content), y, m)
        if not rows:
            log(f"  vehicles {rel}: table not found")
            continue
        sha = hashlib.sha256(content).hexdigest()
        new += [dict(release=rel, doc_url=url, sha256=sha, **r) for r in rows]
        log(f"  vehicles {rel}: {len(rows)} figures")
    if not new:
        return 0
    allv = pd.concat([old, pd.DataFrame(new)], ignore_index=True)[LONG_COLS]
    allv = allv.sort_values(["release", "period", "variable"])
    RAW.mkdir(parents=True, exist_ok=True)
    allv.to_csv(LONG, index=False)
    return len({r["release"] for r in new})


def processed(log=print) -> pd.DataFrame | None:
    """Monthly wide frame: latest statement of each (period, variable)."""
    d = read_long()
    if d.empty:
        return None
    d = d.sort_values(["release"]).groupby(["period", "variable"], as_index=False).last()
    w = d.pivot(index="period", columns="variable", values="value")
    w.index = pd.to_datetime(w.index + "-01")
    w.index.name = "date"
    w = w.add_prefix("veh_")
    w.to_csv(paths.PROCESSED / "elstat_vehicles_monthly.csv")
    log(f"  vehicles: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w
