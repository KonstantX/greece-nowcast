"""Monthly turnover of all enterprises from tax records (ELSTAT publication SBR07).

ELSTAT's "Evolution of turnover of enterprises" adds up the turnover that firms keeping
double-entry books declare every month to the tax administration (AADE: VAT returns and myDATA
e-books). It is the closest public monthly series to "VAT receipts" or "e-invoicing" for Greece:
AADE itself publishes no monthly myDATA statistics, and its revenue reports appear months late.

    https://www.statistics.gr/en/statistics/-/publication/SBR07/<YYYY>-M<MM>

Each release (about 45 days after the month, on ELSTAT's calendar) has two Excel files: by NACE
section and by NACE division, quarterly and monthly from January 2019, in thousand euro, not
seasonally adjusted, nominal. Every release restates the whole history, so revisions are kept.
Releases on the site start with April 2022.

Storage: data/raw/elstat_turnover/releases_long.csv holds, for every release, the figures that
are new or differ from the previous release (first statements and revisions), with the document
URL and sha256. Excel files are cached in data/raw/elstat_turnover/files/ (not committed).
Output: data/processed/elstat_turnover_monthly.csv and `turn_*` panel columns.
Reuse: ELSTAT data may be reused with credit to the source.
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
PAGE = BASE + "/en/statistics/-/publication/SBR07/{y}-M{m:02d}"
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
RAW = paths.RAW / "elstat_turnover"
FILES = RAW / "files"
LONG = RAW / "releases_long.csv"
FIRST = (2022, 4)
LAG = 46
LONG_COLS = ["release", "doc_url", "sha256", "period", "variable", "value"]

# NACE code -> panel id (turnover in thousand euro)
CODES = {
    "Total": "turn_total", "C": "turn_c_manuf", "F": "turn_f_constr", "G": "turn_g_trade",
    "H": "turn_h_transport", "I": "turn_i_accom_food", "J": "turn_j_ict", "M": "turn_m_prof",
    "N": "turn_n_admin", "R": "turn_r_arts", "45": "turn_45_motor", "46": "turn_46_wholesale",
    "47": "turn_47_retail", "55": "turn_55_accom", "56": "turn_56_food",
}
DESCRIPTIONS = {
    "turn_total": "Turnover, all enterprises with double-entry books",
    "turn_c_manuf": "Turnover, manufacturing (NACE C)",
    "turn_f_constr": "Turnover, construction (NACE F)",
    "turn_g_trade": "Turnover, wholesale and retail trade (NACE G)",
    "turn_h_transport": "Turnover, transport and storage (NACE H)",
    "turn_i_accom_food": "Turnover, accommodation and food services (NACE I)",
    "turn_j_ict": "Turnover, information and communication (NACE J)",
    "turn_m_prof": "Turnover, professional, scientific and technical (NACE M)",
    "turn_n_admin": "Turnover, administrative and support services (NACE N)",
    "turn_r_arts": "Turnover, arts, entertainment and recreation (NACE R)",
    "turn_45_motor": "Turnover, motor vehicle trade and repair (NACE 45)",
    "turn_46_wholesale": "Turnover, wholesale trade (NACE 46)",
    "turn_47_retail": "Turnover, retail trade (NACE 47)",
    "turn_55_accom": "Turnover, accommodation (NACE 55)",
    "turn_56_food": "Turnover, food and beverage services (NACE 56)",
}


def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    return r


def excel_urls(year: int, month: int) -> list[str]:
    """Document links on the release page (the Excel tables are served by the same portlet)."""
    t = _get(PAGE.format(y=year, m=month)).text
    if f"{year}" not in t:
        return []
    urls = [html.unescape(h) for h in re.findall(r'href="(https?://[^"]*documents_WAR[^"]*)"', t)]
    return [u for u in dict.fromkeys(urls) if "p_p_lifecycle=2" in u]


def _month(label) -> pd.Period | None:
    if isinstance(label, (pd.Timestamp, dt.datetime, dt.date)):
        return pd.Period(label, "M")
    s = str(label).strip()
    for fmt in ("%b-%y", "%B-%y", "%b-%Y", "%B %Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return pd.Period(dt.datetime.strptime(s, fmt), "M")
        except ValueError:
            pass
    return None


def _value(x) -> float | None:
    if isinstance(x, (int, float)) and pd.notna(x):
        return float(x)
    s = str(x).strip().rstrip("*").strip()
    if not s or s.startswith("*") or s.lower() == "nan":
        return None
    s = s.replace(".", "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_excel(content: bytes) -> list[dict]:
    """Monthly figures for the CODES found in any sheet with a row of month labels."""
    out = []
    for _, t in pd.read_excel(io.BytesIO(content), sheet_name=None, header=None).items():
        hdr = None
        for i in range(min(len(t), 12)):
            months = {j: _month(v) for j, v in enumerate(t.iloc[i]) if _month(v) is not None}
            if len(months) >= 6:
                hdr = (i, months)
                break
        if hdr is None:
            continue
        i, months = hdr
        for _, row in t.iloc[i + 1:].iterrows():
            cells = [str(c).strip() for c in row.iloc[:3]]
            # section table: code in column 0 ('Total' for the sum); division table: section in
            # column 0 and the two-digit division in column 1
            if len(cells[1]) == 2 and cells[1].isdigit():
                code = cells[1] if cells[1] in CODES else None
            else:
                code = cells[0] if cells[0] in CODES else None
            if code is None:
                continue
            for j, p in months.items():
                v = _value(row.iloc[j])
                if v is not None:
                    out.append(dict(period=str(p), variable=CODES[code], value=v))
    df = pd.DataFrame(out)
    if df.empty:
        return []
    return df.drop_duplicates(["period", "variable"], keep="first").to_dict("records")


def read_long() -> pd.DataFrame:
    if not LONG.exists():
        return pd.DataFrame(columns=LONG_COLS)
    return pd.read_csv(LONG, dtype={"release": str, "period": str})


def update(until: dt.date | None = None, log=print) -> int:
    """Fetch releases not stored yet. Returns the number of new releases."""
    old = read_long()
    have = set(old["release"])
    until = until or dt.date.today()
    y, m = FIRST
    todo = []
    while (y, m) < (until.year, until.month):
        if f"{y}-{m:02d}" not in have:
            todo.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    FILES.mkdir(parents=True, exist_ok=True)
    latest = ({} if old.empty else
              old.sort_values("release").groupby(["period", "variable"])["value"].last().to_dict())
    new = []
    for y, m in todo:
        rel = f"{y}-{m:02d}"
        try:
            urls = excel_urls(y, m)
        except Exception as e:
            log(f"  turnover {rel}: page failed ({e})")
            continue
        rows, docs = [], []
        for k, url in enumerate(urls):
            f = FILES / f"{rel}_{k}.bin"
            try:
                content = f.read_bytes() if f.exists() else _get(url).content
            except Exception as e:
                log(f"  turnover {rel}: document failed ({e})")
                continue
            if content[:2] != b"PK":          # only the Excel files (zip containers)
                continue
            f.write_bytes(content)
            sha = hashlib.sha256(content).hexdigest()
            rows += [dict(release=rel, doc_url=url, sha256=sha, **r) for r in parse_excel(content)]
        if not rows:
            continue
        d = pd.DataFrame(rows).drop_duplicates(["period", "variable"], keep="first")
        prev = [latest.get((p, v)) for p, v in zip(d["period"], d["variable"])]
        keep = [q is None or abs(x - q) > 0.5 for x, q in zip(d["value"], prev)]
        d = d[keep]
        latest.update({(r.period, r.variable): r.value for r in d.itertuples()})
        new.append(d)
        log(f"  turnover {rel}: {len(d)} new or revised figures")
    if not new:
        return 0
    allv = pd.concat([old] + new, ignore_index=True)[LONG_COLS]
    allv = allv.sort_values(["release", "variable", "period"])
    RAW.mkdir(parents=True, exist_ok=True)
    allv.to_csv(LONG, index=False, float_format="%.0f")
    return len(new)


def processed(log=print) -> pd.DataFrame | None:
    """Monthly wide frame: latest statement of each (period, variable)."""
    d = read_long()
    if d.empty:
        return None
    d = d.sort_values(["release"]).groupby(["period", "variable"], as_index=False).last()
    w = d.pivot(index="period", columns="variable", values="value")
    w.index = pd.to_datetime(w.index + "-01")
    w.index.name = "date"
    w = w[[c for c in CODES.values() if c in w.columns]]
    w.to_csv(paths.PROCESSED / "elstat_turnover_monthly.csv")
    log(f"  turnover: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}")
    return w
