"""State budget revenue from the Ministry of Finance's monthly budget execution bulletin.

The General Accounting Office publishes, for every month, a preliminary bulletin
("prosorino", about the 15th of the next month) and a final one ("oristiko", about the 25th);
the dates are on https://minfin.gov.gr/en/fiscal-policy/release-calendar/. Files are PDFs up to
September 2026 and Excel from October 2026. They are found through the site's WordPress media
index (wp-json/wp/v2/media?search=Deltio), which lists every uploaded bulletin back to 2014.

Table 3 ("Έσοδα κρατικού προϋπολογισμού") gives revenue cumulated from January, on a modified
cash basis, EUR mn, for last year and this year. We read the rows by their item code, which is
stable since at least 2020:

    net_revenue     net state budget revenue (gross minus tax refunds)
    taxes           I.   taxes
    vat             1    VAT
    vat_fuel        1.α  VAT on petroleum products
    vat_other       1.γ  VAT on other goods and services (the consumption signal)
    excise_energy   2.α  excise on energy products
    vehicle_tax     5    vehicle registration tax
    income_tax_pers Ε.1  income tax paid by individuals (mostly withholding on wages, pensions)
    income_tax_corp Ε.2  corporate income tax

Table 1 ("Βασικός πίνακας", in every bulletin, preliminary included) also gives spending by
economic category. Two lines are read from it, by their Roman item codes:

    exp_wages       I.   compensation of employees (state wage bill)
    exp_transfers   III. transfers (mostly to social security funds, hospitals, local government)
    exp_purchases   IV.  purchases of goods and services (intermediate consumption)
    exp_fixed_assets IX. acquisitions of fixed assets (mostly defence equipment, cash basis)
    exp_pib         XI.  spending of the Public Investment Budget (ΠΔΕ: national and EU
                         co-financed public investment)
    exp_rrf         XII. spending of the Recovery and Resilience Facility (from 2021)

and `exp_invest` = exp_pib + exp_rrf is derived in processed().

Monthly values are differences of the cumulated figures within each year. Caveats: cash-basis
receipts shift between months (instalments, deadline extensions, refunds), and the PDFs use a
font whose Greek letters do not extract as text, which is why rows are found by item code.

Storage: data/raw/mof_budget/bulletins.csv (one row per bulletin: URL, upload date, kind,
sha256), data/raw/mof_budget/releases_long.csv (every figure read; committed). Files are cached
in data/raw/mof_budget/files/ (not committed). Output: data/processed/mof_budget_monthly.csv
and `budget_*` panel columns (final bulletins; first releases are in releases_long).
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
import requests

from . import paths

MEDIA = "https://minfin.gov.gr/wp-json/wp/v2/media"
CALENDAR_URL = "https://minfin.gov.gr/en/fiscal-policy/release-calendar/"
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
RAW = paths.RAW / "mof_budget"
FILES = RAW / "files"
INDEX = RAW / "bulletins.csv"
LONG = RAW / "releases_long.csv"
FIRST_YEAR = 2020
NAME_RE = re.compile(r"(?i)deltio[._\- ]+(\d{1,2})[._\- ]+(20\d\d)[._\- ]*(prosorino|oristiko)")

CODES = {"I.": "taxes", "1": "vat", "1.α": "vat_fuel", "1.γ": "vat_other", "2.α": "excise_energy",
         "5": "vehicle_tax", "E.1": "income_tax_pers", "E.2": "income_tax_corp"}
# spending items of Table 1: code -> (occurrence on the page, variable). Revenue items I.-VII.
# come first on the page, so spending items I., III., IV. are the second occurrence of their code.
EXP_ITEMS = {"I.": (2, "exp_wages"), "III.": (2, "exp_transfers"), "IV.": (2, "exp_purchases"),
             "IX.": (1, "exp_fixed_assets"), "XI.": (1, "exp_pib"), "XII.": (1, "exp_rrf")}
EXP_CODES = {c: v for c, (_, v) in EXP_ITEMS.items()}
VARS = ["net_revenue"] + list(CODES.values())
EXP_VARS = list(EXP_CODES.values())
LONG_COLS = ["file", "kind", "uploaded", "period", "year_col", "variable", "ytd"]


def _norm_code(c: str) -> str:
    return c.replace("Ε", "E").replace("Ι", "I").replace("Χ", "X").strip()


# ----------------------------------------------------------------------------- listing
def list_bulletins() -> pd.DataFrame:
    rows, page = [], 1
    while True:
        r = requests.get(MEDIA, params=dict(search="Deltio", per_page=100, page=page,
                                            _fields="source_url,date"), headers=HEADERS, timeout=120)
        if r.status_code == 400:          # past the last page
            break
        r.raise_for_status()
        items = r.json()
        for x in items:
            url = x["source_url"]
            name = url.rsplit("/", 1)[-1]
            m = NAME_RE.search(name)
            if not m or re.search(r"(?i)gen[_ ]?kyb", name) or not re.search(r"\.(pdf|xlsx)$", name, re.I):
                continue
            month, year, kind = int(m.group(1)), int(m.group(2)), m.group(3).lower()
            if not 1 <= month <= 12:
                continue
            rows.append(dict(period=f"{year}-{month:02d}", kind=kind, uploaded=x["date"][:10],
                             url=url, ext=name.rsplit(".", 1)[-1].lower()))
        if len(items) < 100:
            break
        page += 1
    df = pd.DataFrame(rows)
    # one file per (period, kind): prefer Excel, then the latest upload
    df["pref"] = (df["ext"] == "xlsx").astype(int)
    df = df.sort_values(["period", "kind", "pref", "uploaded"])
    return df.groupby(["period", "kind"], as_index=False).last().drop(columns="pref")


# ----------------------------------------------------------------------------- parsing
def _to_num(s) -> float | None:
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip()
    if not re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*(?:,\d+)?", s):
        return None
    return float(s.replace(".", "").replace(",", "."))


def _numbers(parts: list[str]) -> list[float | None]:
    return [_to_num(x) for x in parts]


def parse_pdf_text(text: str) -> dict[str, tuple[float, float]]:
    out = _parse_pdf_revenue(text)
    out.update(_parse_pdf_spending(text))
    return out


def _spending_from_rows(rows) -> dict[str, tuple[float, float]]:
    """rows: (label, last year YTD, this year YTD) in page order. Picks EXP_ITEMS by code and
    occurrence; stops at the balance line "3." (Table 2 below reuses the codes)."""
    seen: dict[str, int] = {}
    out = {}
    for label, a, b in rows:
        if re.match(r"^3\.\s", label):
            break
        m = re.match(r"^(\S+?\.)(?:\s|$)", label)
        if not m:
            continue
        code = _norm_code(m.group(1))
        seen[code] = seen.get(code, 0) + 1
        if code in EXP_ITEMS and seen[code] == EXP_ITEMS[code][0] and a is not None and b is not None:
            out.setdefault(EXP_ITEMS[code][1], (a, b))
    return out


def _parse_pdf_spending(text: str) -> dict[str, tuple[float, float]]:
    """Table 1 spending lines (the page that holds item XI.)."""
    for page in text.split("\f"):
        if not re.search(r"^\s*(X|Χ)(I|Ι)\.\s", page, re.M):
            continue
        rows = []
        for line in page.splitlines():
            parts = re.split(r"\s{2,}", line.strip())
            if not parts or not parts[0]:
                continue
            vals = _numbers(parts[1:])
            rows.append((parts[0], vals[0] if len(vals) >= 2 else None, vals[1] if len(vals) >= 2 else None))
        out = _spending_from_rows(rows)
        if out:
            return out
    return {}


def _parse_pdf_revenue(text: str) -> dict[str, tuple[float, float]]:
    """variable -> (last year YTD, this year YTD). Final bulletins: Table 3 (the page with item
    1.γ). Preliminary bulletins have only Table 1: net revenue and taxes."""
    pages = text.split("\f")
    page = next((p for p in pages if re.search(r"^\s*1\.γ\s", p, re.M)), None)
    table1 = page is None
    if table1:
        page = next((p for p in pages if re.search(r"^\s*I\.\s+\S+\s{2,}-?\d", p, re.M)), None)
    if page is None:
        return {}
    out, want_net = {}, False
    for line in page.splitlines():
        parts = re.split(r"\s{2,}", line.strip())
        if not parts or not parts[0]:
            continue
        nums = _numbers(parts)
        if want_net and len(parts) >= 2 and nums[0] is not None and nums[1] is not None:
            out["net_revenue"] = (nums[0], nums[1])     # numbers on the line after the label
            want_net = False
            continue
        label = parts[0]
        vals = _numbers(parts[1:])
        has = len(vals) >= 2 and vals[0] is not None and vals[1] is not None
        is_net = re.search(r"\(α\)\s*-\s*\(β\)", label) or (table1 and re.match(r"^1\.\s", label))
        if is_net and "net_revenue" not in out:
            if has:
                out["net_revenue"] = (vals[0], vals[1])
            else:
                want_net = True
            continue
        if not has:
            continue
        m = re.match(r"^(\S+?\.?)(?:\s|$)", label)
        code = _norm_code(m.group(1)) if m else ""
        if table1 and code != "I.":
            continue
        if code in CODES and CODES[code] not in out:
            out[CODES[code]] = (vals[0], vals[1])
    return out


def parse_xlsx(content: bytes) -> dict[str, tuple[float, float]]:
    x = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None)
    out = _parse_xlsx_revenue(x)
    t1 = next((v for k, v in x.items() if k.strip().upper().startswith("ΒΑΣΙΚΟΣ")), None)
    if t1 is not None:
        out.update(_parse_xlsx_spending(t1))
    return out


def _year_columns(sheet: pd.DataFrame) -> tuple[int | None, int | None]:
    for i in range(min(20, len(sheet))):
        row = [str(v).strip() for v in sheet.iloc[i]]
        if "(1)" in row and "(2)" in row:
            return row.index("(1)"), row.index("(2)")
    return None, None


def _parse_xlsx_spending(sheet: pd.DataFrame) -> dict[str, tuple[float, float]]:
    c1, c2 = _year_columns(sheet)
    if c1 is None:
        return {}
    rows = []
    for i in range(len(sheet)):
        labels = [str(v).strip() for v in sheet.iloc[i, :c1] if pd.notna(v)]
        if not labels:
            continue
        rows.append((labels[0], _to_num(sheet.iloc[i, c1]), _to_num(sheet.iloc[i, c2])))
    return _spending_from_rows(rows)


def _parse_xlsx_revenue(x: dict) -> dict[str, tuple[float, float]]:
    sheet = next((v for k, v in x.items() if k.strip().upper().startswith("ΕΣΟΔΑ")), None)
    table1 = sheet is None                      # preliminary bulletin: Table 1 only
    if table1:
        sheet = next((v for k, v in x.items() if k.strip().upper().startswith("ΒΑΣΙΚΟΣ")), None)
    if sheet is None:
        return {}
    # columns holding (1) last year and (2) this year
    c1, c2 = _year_columns(sheet)
    if c1 is None:
        return {}
    out = {}
    for i in range(len(sheet)):
        a, b = _to_num(sheet.iloc[i, c1]), _to_num(sheet.iloc[i, c2])
        if a is None or b is None:
            continue
        labels = [str(v).strip() for v in sheet.iloc[i, :c1] if pd.notna(v)]
        text = " ".join(labels)
        if "net_revenue" not in out and (re.search(r"\(α\)\s*-\s*\(β\)", text)
                                         or (table1 and re.match(r"^1\.\s", text))):
            out["net_revenue"] = (a, b)
            continue
        code = ""
        for lab in labels:
            m = re.match(r"^(\S+?\.?)(?:\s|$)", lab)
            if m and _norm_code(m.group(1)) in CODES:
                code = _norm_code(m.group(1))
                break
        if code and CODES[code] not in out and (not table1 or code == "I."):
            out[CODES[code]] = (a, b)
    return out


def _pdftotext(content: bytes) -> str:
    if not shutil.which("pdftotext"):
        raise RuntimeError("pdftotext (poppler-utils) is needed to read PDF budget bulletins")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "b.pdf"
        f.write_bytes(content)
        r = subprocess.run(["pdftotext", "-layout", str(f), "-"], check=True, capture_output=True)
        return r.stdout.decode("utf-8", errors="replace")


def parse_file(content: bytes, ext: str) -> dict[str, tuple[float, float]]:
    return parse_xlsx(content) if ext == "xlsx" else parse_pdf_text(_pdftotext(content))


# ----------------------------------------------------------------------------- update
def read_long() -> pd.DataFrame:
    if not LONG.exists():
        return pd.DataFrame(columns=LONG_COLS)
    return pd.read_csv(LONG, dtype={"period": str, "file": str})


def update(log=print, reparse: bool = False) -> int:
    """Fetch bulletins not read yet. Returns the number of new bulletins. reparse=True reads
    every bulletin again (after the parser learned new items) and replaces their figures."""
    idx = list_bulletins()
    idx = idx[idx["period"] >= f"{FIRST_YEAR}-01"]
    old = read_long()
    if reparse:
        old = old[~old["file"].isin(idx["url"].map(lambda u: u.rsplit("/", 1)[-1]))]
    done = set(old["file"])
    todo = idx[~idx["url"].map(lambda u: u.rsplit("/", 1)[-1]).isin(done)]
    if todo.empty:
        log("  budget: nothing new")
        return 0
    FILES.mkdir(parents=True, exist_ok=True)
    new, meta = [], []
    for r in todo.itertuples():
        name = r.url.rsplit("/", 1)[-1]
        f = FILES / name
        try:
            if f.exists():
                content = f.read_bytes()
            else:
                resp = requests.get(r.url, headers=HEADERS, timeout=120)
                resp.raise_for_status()
                content = resp.content
                f.write_bytes(content)
            vals = parse_file(content, r.ext)
        except Exception as e:
            log(f"  budget {r.period} {r.kind}: failed ({str(e)[:100]})")
            continue
        missing = [v for v in VARS if v not in vals]          # spending items not counted
        if (r.kind == "oristiko" and len(missing) > 3) or "taxes" not in vals:
            log(f"  budget {r.period} {r.kind}: table not read ({name})")
            continue
        y = int(r.period[:4])
        for var, (prev, cur) in vals.items():
            new.append(dict(file=name, kind=r.kind, uploaded=r.uploaded, period=r.period,
                            year_col=y, variable=var, ytd=cur))
            new.append(dict(file=name, kind=r.kind, uploaded=r.uploaded,
                            period=f"{y - 1}{r.period[4:]}", year_col=y - 1, variable=var, ytd=prev))
        meta.append(dict(period=r.period, kind=r.kind, uploaded=r.uploaded, url=r.url,
                         sha256=hashlib.sha256(content).hexdigest()))
        log(f"  budget {r.period} {r.kind}: {len(vals)} items"
            + (f", missing {missing}" if missing and r.kind == "oristiko" else ""))
    if not new:
        return 0
    RAW.mkdir(parents=True, exist_ok=True)
    allv = pd.concat([old, pd.DataFrame(new)], ignore_index=True)[LONG_COLS]
    allv.sort_values(["period", "uploaded", "file", "variable"]).to_csv(LONG, index=False)
    mi = pd.concat([pd.read_csv(INDEX, dtype=str) if INDEX.exists() else pd.DataFrame(),
                    pd.DataFrame(meta)], ignore_index=True)
    mi.drop_duplicates().sort_values(["period", "kind"]).to_csv(INDEX, index=False)
    return len(meta)


def processed(log=print) -> pd.DataFrame | None:
    """Monthly revenue (EUR mn) from the latest final figures of each month."""
    d = read_long()
    if d.empty:
        return None
    # a month's own bulletin, final preferred; else the next year's restatement
    d["rank"] = (d["kind"] == "oristiko").astype(int) * 2 + (d["year_col"] == d["period"].str[:4].astype(int)).astype(int)
    d = d.sort_values(["rank", "uploaded"]).groupby(["period", "variable"], as_index=False).last()
    ytd = d.pivot(index="period", columns="variable", values="ytd").sort_index()
    ytd = ytd[[v for v in VARS + EXP_VARS if v in ytd.columns]]
    ytd.index = pd.PeriodIndex(ytd.index, freq="M")
    ytd = ytd.reindex(pd.period_range(ytd.index.min(), ytd.index.max(), freq="M"))
    # January is the cumulated figure itself; a gap in the bulletins leaves the next month empty
    monthly = ytd.groupby(ytd.index.year).diff()
    jan = ytd.index.month == 1
    monthly[jan] = ytd[jan]
    if "exp_pib" in monthly:                      # RRF spending starts in 2021: zero before
        monthly["exp_invest"] = monthly["exp_pib"] + monthly.reindex(columns=["exp_rrf"]).iloc[:, 0].fillna(0.0)
    monthly.index = monthly.index.to_timestamp()
    monthly.index.name = "date"
    monthly = monthly.add_prefix("budget_")
    monthly.to_csv(paths.PROCESSED / "mof_budget_monthly.csv", float_format="%.1f")
    log(f"  budget: {monthly.shape[1]} series, {monthly.index.min():%Y-%m} to {monthly.index.max():%Y-%m}")
    return monthly


def calendar_rows(years: list[int]) -> pd.DataFrame:
    """Release dates of the bulletins from the ministry's release calendar page."""
    import datetime as dt
    import html as _html
    t = requests.get(CALENDAR_URL, headers=HEADERS, timeout=120).text
    t = re.sub(r"<script.*?</script>", "", t, flags=re.S)
    s = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", t)))
    rows = []
    for d, title, ref in re.findall(
            r"(\d{1,2}/\d{1,2}/20\d\d) (State Budget Execution Monthly Bulletin(?: \(Preliminary\))?) "
            r"([A-Z][a-z]+ 20\d\d)", s):
        date = dt.datetime.strptime(d, "%d/%m/%Y").date()
        if date.year in years:
            rows.append(dict(date=date, time_athens="", source="Ministry of Finance", release=title,
                             reference_period=ref, datasets="mof_budget", rule=""))
    return pd.DataFrame(rows)
