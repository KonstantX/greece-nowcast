"""ERGANI monthly reports (Ministry of Labour): private-sector employee flows for Greece.

Source page: https://ypergasias.gov.gr/apascholisi/ektheseis-p-s-ergani/
One report per month (PDF to 2023, mostly Word .doc/.docx since), March 2013 onwards.
Each report is a new publication, so the archive of reports IS the real-time vintage archive.

What is taken from each report (all national, private sector, in jobs):
  Table I    the report month and the same month a year earlier (as revised by now), and
             year-to-date for both years: hires, exits, exits split into (A) dismissals of
             open-ended contracts + ends of fixed-term contracts and (B) voluntary exits, balance.
  Table II   the report month's net balance for every year back to 2001 (DYPA data before
             ERGANI started in March 2013) and the year-to-date balance per year.
  Table IV   hires by contract type (full-time, part-time, rotating), every month of the year
             to date.
  Table VI   conversions of full-time contracts into part-time / rotating work in the month.

Raw files: data/raw/ergani/reports/<file as published>; one row per file in
data/raw/ergani/reports.csv (url, sha256, downloaded_at). Files are never overwritten: a
re-published report has a new URL and is stored next to the old one. Text extracted from
each file is cached in data/raw/ergani/text/ (text_cache.zip holds the text of the reports
stored at the first build).

Converting files to text needs
  * PDF:  `pdftotext` (poppler) if on PATH, else the pure-Python `pypdf` (layout mode);
  * .docx: nothing (read with the standard library, table cells kept whole);
  * .doc: LibreOffice (`soffice`) if found, else Microsoft Word through `pywin32` (Windows),
    to turn it into .docx first.
"""
from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import paths

URL = "https://ypergasias.gov.gr/apascholisi/ektheseis-p-s-ergani/"
HEADERS = {"User-Agent": "Mozilla/5.0 (nowcast data pipeline)"}
RAW = paths.RAW / "ergani"
REPORTS = RAW / "reports"
TEXT = RAW / "text"
TEXT_ZIP = RAW / "text_cache.zip"      # text of the reports stored at the first build (2026-12-18)
INDEX = RAW / "reports.csv"

MONTHS = ["ΙΑΝΟΥΑΡΙΟΣ", "ΦΕΒΡΟΥΑΡΙΟΣ", "ΜΑΡΤΙΟΣ", "ΑΠΡΙΛΙΟΣ", "ΜΑΙΟΣ", "ΙΟΥΝΙΟΣ", "ΙΟΥΛΙΟΣ",
          "ΑΥΓΟΥΣΤΟΣ", "ΣΕΠΤΕΜΒΡΙΟΣ", "ΟΚΤΩΒΡΙΟΣ", "ΝΟΕΜΒΡΙΟΣ", "ΔΕΚΕΜΒΡΙΟΣ"]
# genitive forms used in titles ("ΜΗΝΟΣ ΔΕΚΕΜΒΡΙΟΥ 2023")
MONTHS_GEN = [m[:-1] + "Υ" for m in MONTHS]

TABLE1_VARS = ["hires", "exits", "exits_dismissal_fixed_term", "exits_voluntary", "balance"]
CONTRACT_VARS = ["hires_full_time", "hires_part_time", "hires_rotating"]
CONVERSION_VARS = ["conv_full_to_part", "conv_full_to_rotating_agreed", "conv_full_to_rotating_unilateral"]

DESCRIPTIONS = {
    "hires": "Hires (announcements of hiring, form E3 / ERGANI II start-of-hiring declarations)",
    "exits": "Exits: dismissals and ends of fixed-term contracts plus voluntary exits",
    "exits_dismissal_fixed_term": "Exits: dismissals of open-ended contracts and ends of fixed-term contracts",
    "exits_voluntary": "Exits: voluntary",
    "balance": "Net flows (hires minus exits)",
    "hires_full_time": "Hires, full-time contracts",
    "hires_part_time": "Hires, part-time contracts",
    "hires_rotating": "Hires, rotating (intermittent) work contracts",
    "conv_full_to_part": "Conversions of full-time contracts to part-time",
    "conv_full_to_rotating_agreed": "Conversions of full-time to rotating work, by agreement",
    "conv_full_to_rotating_unilateral": "Conversions of full-time to rotating work, employer's decision",
}


# ============================================================================ text helpers
def _norm(s: str) -> str:
    """Upper case, no accents, micro sign -> mu, single spaces."""
    import unicodedata
    s = s.replace("µ", "μ")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.upper()).strip()


def _unshift(s: str) -> str:
    """Some 2013-2023 PDFs carry a broken font map in which capitals from Σ on come out one
    code point early (Τ->Σ, Σ->U+03A2, Ω->Ψ ...). Undo that for capitals, only on lines that
    show the tell-tale U+03A2 (a code point that is never a real letter)."""
    if "\u03a2" not in s:
        return s
    return "".join(chr(ord(c) + 1) if "\u03a2" <= c <= "\u03a8" else c for c in s)


NUM = r"[-−–]?\s?\d{1,3}(?:[.,]\d{3})*"


def _nums(line: str) -> list[int]:
    out = []
    for m in re.finditer(r"(?<![\d.,])([-−–]?)\s?(\d{1,3}(?:[.]\d{3})+|\d+)(?![\d,]|\.\d)", line):
        sign, digits = m.groups()
        out.append((-1 if sign else 1) * int(digits.replace(".", "")))
    return out


def _period(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _shift(period: str, months: int) -> str:
    y, m = map(int, period.split("-"))
    k = y * 12 + m - 1 + months
    return _period(k // 12, k % 12 + 1)


# ============================================================================ listing & download
def list_report_links(page_html: str | None = None) -> pd.DataFrame:
    """Monthly reports linked from the Ministry page: label, url, label_period (from the label)."""
    import requests
    if page_html is None:
        r = requests.get(URL, headers=HEADERS, timeout=60)
        r.raise_for_status()
        page_html = r.text
    rows, seen = [], set()
    for href, text in re.findall(r'<a[^>]+href="([^"]+\.(?:docx?|pdf))"[^>]*>(.*?)</a>', page_html, re.S | re.I):
        url = html.unescape(href).replace("http://", "https://")
        label = re.sub(r"\s+", " ", re.sub("<[^>]+>", "", html.unescape(text))).strip()
        if "/uploads/" not in url or url in seen:
            continue
        n = _norm(label)
        m = re.fullmatch(r"(\S+) (\d{4})", n)
        name = _norm(urllib.parse.unquote(url.rsplit("/", 1)[-1]))
        monthly = bool(m) or "ERGANH" in name or "ΕΡΓΑΝΗ" in name
        if not monthly or "ΕΙΔΙΚΟ" in n or "ΣΤΟΧΕΥΜ" in n or "ΕΤΗΣΙΑ" in n or "EIDIKO" in name or "ΕΙΔΙΚΟ" in name \
                or "ΕΤΗΣΙΑ" in name or "ΣΤΟΧΕΥΜΕΝ" in name:
            continue                                     # annual / special issues are not monthly reports
        lp = None
        if m:
            mon = m.group(1).replace("ΔΕΚΕΜΒΙΟΣ", "ΔΕΚΕΜΒΡΙΟΣ")
            if mon in MONTHS:
                lp = _period(int(m.group(2)), MONTHS.index(mon) + 1)
        seen.add(url)
        rows.append(dict(label=label, url=url, label_period=lp))
    return pd.DataFrame(rows)


def _index() -> pd.DataFrame:
    if INDEX.exists():
        return pd.read_csv(INDEX, dtype=str)
    return pd.DataFrame(columns=["file", "url", "label", "label_period", "report_period", "sha256",
                                 "bytes", "downloaded_at"])


def download_new(log=print) -> pd.DataFrame:
    """Download every monthly report not yet in data/raw/ergani/reports.csv. Returns the new rows."""
    import requests
    REPORTS.mkdir(parents=True, exist_ok=True)
    idx = _index()
    have = set(idx["url"])
    links = list_report_links()
    new = []
    for r in links.itertuples():
        if r.url in have:
            continue
        rel = urllib.parse.unquote(r.url.split("/uploads/", 1)[1])          # 2026/10/9.-ERGANH-....doc
        name = rel.replace("/", "_")
        path = REPORTS / name
        if path.exists():                                                   # same name, other URL
            path = REPORTS / (path.stem + "_" + hashlib.sha1(r.url.encode()).hexdigest()[:6] + path.suffix)
        try:
            resp = requests.get(r.url, headers=HEADERS, timeout=180)
            resp.raise_for_status()
        except Exception as e:                                              # keep going; retried next run
            log(f"  ERGANI: could not download {r.url}: {e}")
            continue
        path.write_bytes(resp.content)
        new.append(dict(file=path.name, url=r.url, label=r.label, label_period=r.label_period or "",
                        report_period="", sha256=hashlib.sha256(resp.content).hexdigest(),
                        bytes=str(len(resp.content)),
                        downloaded_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        log(f"  ERGANI: new report {r.label} -> {path.name}")
    if new:
        idx = pd.concat([idx, pd.DataFrame(new)], ignore_index=True)
        idx.to_csv(INDEX, index=False)
    return pd.DataFrame(new)


# ============================================================================ conversion to text
def _soffice() -> str | None:
    for c in ("soffice", "libreoffice"):
        if shutil.which(c):
            return shutil.which(c)
    for p in (r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if os.path.exists(p):
            return p
    return None


def _doc_to_docx(src: Path, out_dir: Path) -> Path:
    """Old binary .doc -> .docx with LibreOffice, else Microsoft Word (pywin32)."""
    docx = out_dir / (src.stem + ".docx")
    so = _soffice()
    if so:
        subprocess.run([so, "--headless", "--convert-to", "docx", "--outdir", str(out_dir), str(src)],
                       check=True, capture_output=True, timeout=300)
        return docx
    try:
        import pythoncom
        import win32com.client
    except ImportError as e:
        raise RuntimeError("Converting .doc needs LibreOffice or Microsoft Word with pywin32") from e
    pythoncom.CoInitialize()
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible, word.DisplayAlerts = False, 0
    word.AutomationSecurity = 3                                             # macros off
    try:
        doc = word.Documents.Open(str(src.resolve()), False, True, False)
        try:
            doc.SaveAs2(str(docx.resolve()), FileFormat=16)                 # wdFormatXMLDocument
        finally:
            doc.Close(0)
    finally:
        word.Quit()
    return docx


def _docx_to_text(path: Path) -> str:
    """Body of a .docx in reading order: a paragraph per line, a table row per line with its
    cells separated by three spaces (so numbers are never split, unlike a page layout)."""
    import xml.etree.ElementTree as ET
    import zipfile
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def text_of(el):
        parts = []
        for t in el.iter():
            if t.tag == W + "t" and t.text:
                parts.append(t.text)
            elif t.tag in (W + "tab", W + "br", W + "p"):
                parts.append(" ")
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def walk(el, out):
        for ch in el:
            if ch.tag == W + "p":
                out.append(text_of(ch))
            elif ch.tag == W + "tbl":
                for tr in ch.iter(W + "tr"):
                    cells = [text_of(tc) for tc in tr.findall(W + "tc")]
                    out.append("   ".join(cells))
            elif ch.tag in (W + "sdt", W + "sdtContent", W + "body"):
                walk(ch, out)

    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    out: list[str] = []
    walk(root.find(W + "body"), out)
    return "\n".join(out)


def _pdf_to_text(pdf: Path) -> str:
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True, timeout=300)
        return r.stdout.decode("utf-8", errors="replace")
    from pypdf import PdfReader
    return "\n".join(p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(pdf)).pages)


def report_text(file: str) -> str:
    """Layout text of a stored report (cached in data/raw/ergani/text/)."""
    TEXT.mkdir(parents=True, exist_ok=True)
    cache = TEXT / (file + ".txt")
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    if TEXT_ZIP.exists():
        import zipfile
        with zipfile.ZipFile(TEXT_ZIP) as z:
            if file + ".txt" in z.namelist():
                return z.read(file + ".txt").decode("utf-8")
    src = REPORTS / file
    suffix = src.suffix.lower()
    if suffix == ".pdf":
        txt = _pdf_to_text(src)
    elif suffix == ".docx":
        txt = _docx_to_text(src)
    else:
        with tempfile.TemporaryDirectory() as td:
            txt = _docx_to_text(_doc_to_docx(src, Path(td)))
    cache.write_text(txt, encoding="utf-8")
    return txt


# ============================================================================ parsing
def _report_period(text: str, hint: str | None) -> str | None:
    """Reference month: the month-year named most often near the top of the report (title,
    Table I header, first paragraph). Other dates there (press-release date, "since March
    2013") are named once."""
    head = "\n".join(_unshift(l) for l in text.splitlines()[:120])
    counts: dict[str, int] = {}
    for t in (_norm(head),):
        for names in (MONTHS, MONTHS_GEN, [m[:-1] for m in MONTHS]):
            for m in re.finditer(r"\b(" + "|".join(names) + r")\s+(20\d\d)\b", t):
                p = _period(int(m.group(2)), names.index(m.group(1)) + 1)
                counts[p] = counts.get(p, 0) + 1
    if not counts:
        return hint
    best = max(counts.values())
    top = [p for p, c in counts.items() if c == best]
    if hint in top:
        return hint
    return max(top)                       # report month is the latest of the tied candidates


def _table_block(lines: list[str], roman: str, start: int = 0, length: int = 60) -> tuple[int, list[str]]:
    """Lines after the heading 'Πίνακας <roman>' (Latin or Greek I/V/X)."""
    pat = re.compile(r"^\s*Π[ίι]νακας\s+" + roman + r"\s*$")
    for i in range(start, len(lines)):
        ln = lines[i].translate(str.maketrans("ΙΧ", "IX"))
        if pat.match(ln):
            return i, lines[i + 1:i + 1 + length]
    return -1, []


def parse_table1(lines: list[str]) -> dict | None:
    """{var: [month, month a year ago, diff, (ytd, ytd a year ago, diff)]}.

    The table always has its five rows in the same order (hires, exits, A: dismissals and
    fixed-term ends, B: voluntary exits, balance). Row labels are not matched, because
    several PDFs mangle lower-case Greek ("Πποσλήψειρ", "Ιζοδύγιο"): the first five lines
    with figures are taken and accepted only if hires - exits = balance and A + B = exits."""
    i, block = _table_block(lines, "I", length=45)
    if i < 0:
        return None
    rows = []
    for ln in block:
        if re.search(r"\b(" + "|".join(MONTHS + [m[:-1] for m in MONTHS]) + r")\s+20\d\d", _norm(ln)):
            continue                                                         # header: "Ιανουάριος 2025 (1)"
        ln = re.sub(r"\((?:Ι|I){1,2}\s*[-–]\s*(?:Ι|I){1,2}\)", "", ln)      # "(Ι-ΙΙ)"
        ln = re.sub(r"\(\s*\d[\d\s\-–]*\)", "", ln)                         # "(1 – 2)", "( 3)"
        ln = re.sub(r"^\s*(?:Ι|I|V){1,3}\.\s", " ", ln)                      # "ΙΙ. Αποχωρήσεις"
        v = _nums(ln)
        big = [x for x in v if abs(x) >= 100]
        if len(v) >= 3 and len(big) >= 2 and not all(1990 <= x <= 2100 for x in v):
            rows.append(v)
        if len(rows) == 5:
            break
    if len(rows) < 5:
        return None
    out = dict(zip(TABLE1_VARS, rows))
    h, e, a, b_, bal = (out[k][0] for k in TABLE1_VARS)
    if abs(h - e - bal) > 2 or abs(a + b_ - e) > 2:
        return None
    return out


def parse_table2(lines: list[str]) -> dict[int, tuple[int, int | None]]:
    """{year: (balance of the report month in that year, balance year to date)}."""
    i, block = _table_block(lines, "II", length=60)
    out = {}
    for ln in block:
        m = re.match(r"^\s*(20\d\d|19\d\d)\s+(.*)$", ln)
        if m:
            v = _nums(m.group(2))
            if 1 <= len(v) <= 2:
                out[int(m.group(1))] = (v[0], v[1] if len(v) > 1 else None)
        elif out and re.search(r"[A-Za-zΑ-Ωα-ω]{4,}", ln) and "Ισο" not in ln:
            break
    return out


def parse_table4(lines: list[str], year: int, report_month: int = 12) -> dict[str, list[int]]:
    """{period: [full-time, part-time, rotating, total]}: Table IV, hires by contract type for
    each month of the year so far. A row is kept only if the three types add up to the total."""
    i, block = _table_block(lines, "IV", length=45)
    out: dict[str, list[int]] = {}
    pending = None
    for raw in block:
        l = _norm(_unshift(raw))
        if re.match(r"^(ΠΙΝΑΚΑΣ|ΣΤΟΝ ΠΙΝΑΚΑ|ΔΙΑΓΡΑΜΜΑ)", l) and out:
            break
        m = re.search(r"\b(" + "|".join(MONTHS) + r")\b(?:\s+(20\d\d))?", l)
        rest = l
        if m and "ΣΥΝΟΛΟ" not in l and "ΕΩΣ" not in l:
            mi = MONTHS.index(m.group(1)) + 1
            # rows without a year: the report's year, unless that month is still to come (the
            # January-March 2015 reports list the whole of 2014 this way)
            y = int(m.group(2)) if m.group(2) else (year if mi <= report_month else year - 1)
            pending = _period(y, mi)
            rest = l[m.end():]
        elif "ΣΥΝΟΛΟ" in l:
            pending = None
        if pending:
            v = _nums(rest)
            if len(v) == 4 and min(v) >= 0 and v[3] > 1000 and abs(v[0] + v[1] + v[2] - v[3]) <= 2:
                out[pending] = v
                pending = None
    return out


def parse_table6(lines: list[str]) -> list[int] | None:
    """Table VI, conversions of full-time contracts in the month: [to part-time, to rotating by
    agreement, to rotating by the employer's decision]."""
    i, block = _table_block(lines, "VI", length=25)
    if i < 0 or not any("ΜΕΤΑΤΡΟΠ" in _norm(_unshift(l)) for l in block):
        return None
    for l in block:
        v = _nums(l)
        if len(v) == 3 and min(v) >= 0 and not re.search(r"[A-Za-zΑ-Ωα-ω]{3,}", l) \
                and not all(1990 <= x <= 2100 for x in v):
            return v
    return None


def parse_report(text: str, hint: str | None = None) -> dict:
    lines = text.replace("\f", "\n").splitlines()
    per = _report_period(text, hint)
    t1 = parse_table1(lines)
    t2 = parse_table2(lines)
    t4 = parse_table4(lines, int(per[:4]), int(per[5:])) if per else {}
    t6 = parse_table6(lines)
    return dict(report_period=per, table1=t1, table2=t2, table4=t4, table6=t6)


# ============================================================================ build datasets
def releases_long(log=print) -> pd.DataFrame:
    """Every number taken from every stored report: report_period, period, variable, value, table."""
    idx = _index()
    rows, problems = [], []
    for r in idx.itertuples():
        try:
            fm = re.search(r"(20\d\d)[-_](\d\d)(?!\d)", r.file[8:])          # "ERGANH_2014-11.pdf"
            hint = f"{fm.group(1)}-{fm.group(2)}" if fm else (
                r.label_period if isinstance(r.label_period, str) and r.label_period else None)
            p = parse_report(report_text(r.file), hint)
        except Exception as e:                                             # conversion failure
            problems.append(f"{r.file}: {e}")
            continue
        rp = p["report_period"]
        if not rp:
            problems.append(f"{r.file}: no reference month")
            continue
        idx.loc[idx["file"] == r.file, "report_period"] = rp
        up = re.search(r"/uploads/(\d{4})/(\d{2})/", r.url)
        base = dict(report_period=rp, uploaded_month=f"{up.group(1)}-{up.group(2)}" if up else "", file=r.file)
        if p["table1"]:
            for var, v in p["table1"].items():
                rows.append(dict(base, period=rp, variable=var, value=v[0], table="I"))
                rows.append(dict(base, period=_shift(rp, -12), variable=var, value=v[1], table="I"))
                if len(v) >= 6:
                    rows.append(dict(base, period=rp, variable="ytd_" + var, value=v[3], table="I"))
                    rows.append(dict(base, period=_shift(rp, -12), variable="ytd_" + var, value=v[4], table="I"))
                elif rp.endswith("-01"):                                    # January: ytd = month
                    rows.append(dict(base, period=rp, variable="ytd_" + var, value=v[0], table="I"))
                    rows.append(dict(base, period=_shift(rp, -12), variable="ytd_" + var, value=v[1], table="I"))
        else:
            problems.append(f"{r.file} ({rp}): Table I not found")
        mon = int(rp[5:])
        for y, (b, ytd) in p["table2"].items():
            rows.append(dict(base, period=_period(y, mon), variable="balance", value=b, table="II"))
            if ytd is not None:
                rows.append(dict(base, period=_period(y, mon), variable="ytd_balance", value=ytd, table="II"))
        for per, v in p["table4"].items():
            for var, x in zip(CONTRACT_VARS + ["hires"], v):
                rows.append(dict(base, period=per, variable=var, value=x, table="IV"))
        if p["table6"]:
            for var, x in zip(CONVERSION_VARS, p["table6"]):
                rows.append(dict(base, period=rp, variable=var, value=x, table="VI"))
    idx.to_csv(INDEX, index=False)
    for msg in problems:
        log(f"  ERGANI parse: {msg}")
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    # the same report can be linked twice under different URLs: keep one copy of each number
    out = out.sort_values(["report_period", "file"]).drop_duplicates(
        ["report_period", "period", "variable", "table"], keep="last")
    return out.reset_index(drop=True)


def _revised_table1(rel: pd.DataFrame, log=print) -> pd.DataFrame:
    """Table I values for month p from the report for p+12 (one year of revisions), with
    copy errors removed: a few reports repeat last year's column of the previous report
    (e.g. the October 2020 report shows October 2018 figures as "October 2019")."""
    t1 = rel[(rel["table"] == "I") & ~rel["variable"].str.startswith("ytd_")]
    own = t1[t1["period"] == t1["report_period"]].set_index(["period", "variable"])["value"]
    prev = t1[t1["period"] != t1["report_period"]].set_index(["report_period", "variable"])
    rev = prev.reset_index().set_index(["period", "variable"])["value"]
    # what the report for p said about p-12
    old = prev.reset_index().assign(src=lambda d: d["report_period"])
    old = old.set_index(["report_period", "variable"])["value"]          # keyed by report p: value for p-12
    bad = []
    for p in rev.index.get_level_values(0).unique():
        p12 = _shift(p, -12)
        try:
            same = all(rev.loc[(p, v)] == old.loc[(p, v)] for v in ("hires", "exits"))
            if same and any(rev.loc[(p, v)] != own.get((p, v)) for v in ("hires", "exits")):
                bad.append(p)
        except KeyError:
            continue
    if bad:
        log(f"  ERGANI: ignoring the year-later Table I column for {', '.join(bad)} (copy of an older column)")
    return rev.drop(index=bad, level=0, errors="ignore").unstack("variable")


def monthly(rel: pd.DataFrame, log=print) -> pd.DataFrame:
    """One row per month (national, private sector, jobs).

    <var>_first    Table I of the month's own report (first release).
    <var>_revised  Table I of the report a year later (same-month comparison column).
    <var>          revised if available, else first release.
    balance before March 2012: Table II of the latest report for that calendar month (DYPA
                   data before ERGANI; same-month history, not revised in later reports).
    hires_*        Table IV of the latest report of the same year (December report when out).
    conv_*         Table VI of the month's own report.
    """
    t1 = rel[(rel["table"] == "I") & (rel["period"] == rel["report_period"])]
    first = t1.pivot_table(index="period", columns="variable", values="value", aggfunc="last")
    first = first[[c for c in TABLE1_VARS if c in first]]
    rev = _revised_table1(rel, log)
    rev = rev[[c for c in TABLE1_VARS if c in rev]]
    idx = sorted(set(first.index) | set(rev.index) | set(rel["period"]))
    out = pd.DataFrame(index=pd.Index(idx, name="period"))
    for v in TABLE1_VARS:
        f = first[v].reindex(out.index) if v in first else pd.Series(index=out.index, dtype=float)
        r = rev[v].reindex(out.index) if v in rev else pd.Series(index=out.index, dtype=float)
        out[v] = r.combine_first(f)
        out[v + "_first"] = f
        out[v + "_revised"] = r
    # months whose own report is missing or unreadable and that no later report revisits
    # (2014-11, 2015-11): year-to-date of the next report minus its month, minus year-to-date
    # of the previous report. Mixes two releases, so flagged in flows_source.
    out["flows_source"] = out["hires"].notna().map({True: "Table I", False: ""})
    ytd = rel[(rel["table"] == "I") & (rel["period"] == rel["report_period"])]
    ytd = ytd.pivot_table(index="period", columns="variable", values="value", aggfunc="last")
    for p in out.index[out["hires"].isna() & (out.index >= "2013-03")]:
        nxt, prv = _shift(p, 1), _shift(p, -1)
        if p.endswith("-12") or nxt not in ytd.index:
            continue
        for v in TABLE1_VARS:
            try:
                prev_ytd = 0 if p.endswith("-01") else ytd.loc[prv, "ytd_" + v]
                val = ytd.loc[nxt, "ytd_" + v] - ytd.loc[nxt, v] - prev_ytd
            except KeyError:
                break
            if pd.notna(val):
                out.loc[p, v] = val
                out.loc[p, "flows_source"] = "year-to-date difference"
    t2 = rel[(rel["table"] == "II") & (rel["variable"] == "balance")].sort_values("report_period")
    hist = t2.groupby("period")["value"].last().reindex(out.index)
    out["balance_source"] = out["balance"].notna().map({True: "ERGANI Table I", False: ""})
    fill = out["balance"].isna() & hist.notna()
    out.loc[fill, "balance"] = hist[fill]
    out.loc[fill, "balance_source"] = ("Table II (" + out.index[fill].map(
        lambda p: "DYPA, before ERGANI" if p < "2013-03" else "ERGANI") + ")")
    t4 = rel[rel["table"] == "IV"].sort_values("report_period")
    t4 = t4[t4["report_period"].str[:4] == t4["period"].str[:4]]
    for v in CONTRACT_VARS:
        out[v] = t4[t4["variable"] == v].groupby("period")["value"].last().reindex(out.index)
    t6 = rel[(rel["table"] == "VI") & (rel["period"] == rel["report_period"])]
    for v in CONVERSION_VARS:
        out[v] = t6[t6["variable"] == v].groupby("period")["value"].last().reindex(out.index)
    src_cols = ["flows_source", "balance_source"]
    # still no Table I flows (2014-11): hires from Table IV, exits = hires - balance
    t4h = t4[t4["variable"] == "hires"].groupby("period")["value"].last().reindex(out.index)
    gap = out["hires"].isna() & t4h.notna() & out["balance"].notna() & (out.index >= "2013-03")
    out.loc[gap, "hires"] = t4h[gap]
    out.loc[gap, "exits"] = t4h[gap] - out.loc[gap, "balance"]
    out.loc[gap, "flows_source"] = "hires from Table IV; exits = hires - balance (no split)"
    out = out.dropna(how="all", subset=[c for c in out.columns if c not in src_cols])
    lead = TABLE1_VARS + CONTRACT_VARS + CONVERSION_VARS + src_cols
    return out[lead + [c for c in out.columns if c not in lead]].sort_index()


def check(rel: pd.DataFrame, m: pd.DataFrame, log=print) -> list[str]:
    """Internal consistency: hires - exits = balance, exits = A + B, contract types sum to
    hires, and no months missing from March 2013."""
    issues = []
    t1 = m.dropna(subset=["hires", "exits", "balance"])
    bad = t1[(t1["hires"] - t1["exits"] - t1["balance"]).abs() > 2]
    issues += [f"{p}: hires - exits != balance" for p in bad.index]
    t1 = m.dropna(subset=["exits", "exits_dismissal_fixed_term", "exits_voluntary"])
    bad = t1[(t1["exits"] - t1["exits_dismissal_fixed_term"] - t1["exits_voluntary"]).abs() > 2]
    issues += [f"{p}: exit types do not sum to exits" for p in bad.index]
    if "hires_full_time" in m:
        t4 = m.dropna(subset=CONTRACT_VARS + ["hires"])
        bad = t4[(t4[CONTRACT_VARS].sum(axis=1) - t4["hires"]).abs() > 2]
        issues += [f"{p}: contract types do not sum to hires" for p in bad.index]
    have = set(m.dropna(subset=["hires"]).index)
    last = max(have) if have else "2013-03"
    p, missing = "2013-03", []
    while p <= last:
        if p not in have:
            missing.append(p)
        p = _shift(p, 1)
    if missing:
        issues.append("months without hires: " + ", ".join(missing))
    for s in issues:
        log(f"  ERGANI check: {s}")
    return issues


def build(log=print) -> dict:
    """Parse all stored reports and write data/processed/ergani_*.csv."""
    if not INDEX.exists():
        log("  ERGANI: no reports stored yet")
        return {}
    rel = releases_long(log)
    m = monthly(rel, log)
    issues = check(rel, m, log)
    paths.PROCESSED.mkdir(parents=True, exist_ok=True)
    rel.to_csv(paths.PROCESSED / "ergani_releases_long.csv", index=False)
    m.to_csv(paths.PROCESSED / "ergani_monthly.csv")
    first = m.dropna(subset=["hires"]).index
    log(f"  ERGANI: {rel['report_period'].nunique()} reports, flows {first.min()} to {first.max()}, "
        f"balance from {m.dropna(subset=['balance']).index.min()}; {len(issues)} check issue(s)")
    return {"releases": rel, "monthly": m, "issues": issues}
