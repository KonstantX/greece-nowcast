"""Release calendar: when each source publishes, and which of our datasets each release feeds.

Sources
  * ELSTAT publishes a yearly releases calendar (12:00 Athens time). The current year is an
    HTML table on https://www.statistics.gr/en/calendar; next year's is a PDF linked there.
  * DG ECFIN business and consumer surveys (ei_bs*): no machine-readable calendar; released on
    the second-to-last working day of the month in almost all months, so a rule is used.
  * ERGANI and the OECD revisions database have no fixed dates; they are checked on a weekly
    sweep (see scripts/scheduled_update.py).
  * Ministry of Finance budget bulletins: the ministry's release calendar page (preliminary about
    the 15th, final about the 25th). Dataset `mof_budget`.
  * ELSTAT vehicle licences (`elstat_vehicles`) come from ELSTAT's own calendar, like the rest.
  * Rule-based sources with no published calendar are scheduled in scripts/scheduled_update.py:
    IPTO daily load (Mondays and Thursdays), ECB credit (weekdays from the 25th to the 5th),
    Google Trends (once a month).

Our data come from the Eurostat API, which picks up ELSTAT's figures on the release day or a few
days later. A release date therefore says when to START looking; the scheduler keeps checking
for up to `WINDOW_DAYS` until Eurostat's dataset has been updated.

Output: calendar/releases.csv, one row per release:
  date, time_athens, source, release, reference_period, datasets (space-separated), rule
Releases that feed none of our datasets are kept (datasets empty) for reference.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

from . import paths

ELSTAT_PAGE = "https://www.statistics.gr/en/calendar"
ELSTAT_BASE = "https://www.statistics.gr"
HEADERS = {"User-Agent": "greece-nowcast-data/0.1"}
CALENDAR_FILE = paths.CALENDAR / "releases.csv"
FIELDS = ["date", "time_athens", "source", "release", "reference_period", "datasets", "rule"]

# ELSTAT release title (regex, case-insensitive, matched from the start) -> Eurostat datasets
ELSTAT_MAP: list[tuple[str, list[str]]] = [
    (r"quarterly national accounts", ["namq_10_gdp", "namq_10_a10", "namq_10_a10_e", "namq_10_fcs"]),
    (r"annual national accounts", ["namq_10_gdp", "namq_10_a10", "namq_10_a10_e", "namq_10_fcs"]),
    (r"labou?r force survey \(monthly", ["une_rt_m"]),
    (r"labou?r force survey$", ["lfsi_emp_q"]),
    (r"quarterly non-financial accounts of general government", ["gov_10q_ggnfa"]),
    (r"industrial production index", ["sts_inpr_m"]),
    (r"turnover index in industry", ["sts_intv_m"]),
    (r"producer price index in industry", ["sts_inppd_m"]),
    (r"turnover index in retail trade", ["sts_trtu_m"]),
    (r"monthly turnover indices for motor trade", ["sts_trtu_m"]),
    (r"monthly turnover indices in the services sector", ["sts_setu_q"]),
    (r"production index in construction", ["sts_copr_q"]),
    (r"building activity survey", ["sts_cobp_m"]),
    (r"harmoni[sz]ed index of consumer prices", ["prc_hicp_minr"]),
    (r"commercial transactions of greece", ["ei_eteu27_2020_m"]),
    (r"arrivals and nights spent", ["tour_occ_nim", "tour_occ_arm"]),
    (r"index of wages cost", ["lc_lci_r2_q"]),
    (r"job vacancies", ["jvs_q_r21"]),
    # not on Eurostat: fetched from ELSTAT directly (nowcast_data/elstat_vehicles.py)
    (r"issuing of motor vehicle licen[cs]es", ["elstat_vehicles"]),
    (r"evolution of turnover of enterprises$", ["elstat_turnover"]),   # nowcast_data/elstat_turnover.py
]
ECFIN_SURVEYS = ["ei_bssi_m_r2", "ei_bsee_m_r2", "ei_bsco_m"]
WINDOW_DAYS = 10            # keep looking for a release on Eurostat for this many days


def datasets_for(title: str) -> list[str]:
    t = re.sub(r"\s+", " ", title.strip().lower())
    for pat, ds in ELSTAT_MAP:
        if re.match(pat, t):
            return ds
    return []


# ----------------------------------------------------------------------------- ELSTAT
def _get(url: str) -> bytes:
    import requests
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    return r.content


def parse_elstat_html(page: str) -> pd.DataFrame:
    """Rows of the current-year table on the calendar page."""
    cell = r'<td class="{}">(.*?)</td>'
    pat = re.compile(cell.format("contentDay") + r"\s*" + cell.format("contentIndicator")
                     + r"\s*" + cell.format("contentPeriod"), re.S)
    rows = []
    for d, t, p in pat.findall(page):
        txt = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in (d, t, p)]
        try:
            date = dt.datetime.strptime(txt[0], "%d/%m/%y").date()
        except ValueError:
            continue
        rows.append(dict(date=date, release=txt[1], reference_period=txt[2]))
    return pd.DataFrame(rows)


def _pdf_text(pdf: bytes) -> str:
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "cal.pdf"
        f.write_bytes(pdf)
        if shutil.which("pdftotext"):
            r = subprocess.run(["pdftotext", "-layout", str(f), "-"], check=True, capture_output=True)
            return r.stdout.decode("utf-8", errors="replace")
        from pypdf import PdfReader
        return "\n".join(p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(f)).pages)


def parse_elstat_pdf(text: str, year: int) -> pd.DataFrame:
    """Rows of the yearly PDF: 'dd/mm Title    Reference period' (titles may wrap)."""
    rows = []
    line_re = re.compile(r"^\s*(\d{2})/(\d{2})\s+(.+?)(?:\s{3,}(\S.*?))?\s*$")
    cont_re = re.compile(r"^\s{4,}([a-z(].*?)(?:\s{3,}(\S.*?))?\s*$")
    for line in text.splitlines():
        m = line_re.match(line)
        if m:
            day, month, title, ref = m.groups()
            try:
                date = dt.date(year, int(month), int(day))
            except ValueError:
                continue
            rows.append(dict(date=date, release=title.strip(), reference_period=(ref or "").strip()))
            continue
        c = cont_re.match(line)
        if c and rows:                                   # wrapped title / reference period
            more, ref = c.groups()
            if more and not re.match(r"^(and )?\d", more):
                rows[-1]["release"] += " " + more.strip()
            if ref:
                rows[-1]["reference_period"] = (rows[-1]["reference_period"] + " " + ref).strip()
            elif more and re.match(r"^and \d", more):
                rows[-1]["reference_period"] += " " + more.strip()
    return pd.DataFrame(rows)


def elstat(years: list[int], log=print) -> pd.DataFrame:
    page = _get(ELSTAT_PAGE).decode("utf-8", errors="replace")
    frames = []
    cur = parse_elstat_html(page)
    html_years = set(pd.to_datetime(cur["date"]).dt.year) if not cur.empty else set()
    for y in years:
        if y in html_years:
            df = cur[pd.to_datetime(cur["date"]).dt.year == y]
            log(f"  ELSTAT {y}: {len(df)} releases (web page)")
        else:
            links = re.findall(r'href="(/documents/[^"]*?%s[^"]*?\.pdf[^"]*)"' % y, page)
            links = [l.strip() for l in links if re.search(r"(?i)calendar", l)]
            if not links:
                log(f"  ELSTAT {y}: calendar not published yet")
                continue
            df = parse_elstat_pdf(_pdf_text(_get(ELSTAT_BASE + links[0])), y)
            log(f"  ELSTAT {y}: {len(df)} releases (PDF)")
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=FIELDS)
    out = pd.concat(frames, ignore_index=True)
    out["time_athens"] = "12:00"
    out["source"] = "ELSTAT"
    out["datasets"] = out["release"].map(lambda t: " ".join(datasets_for(t)))
    out["rule"] = ""
    return out


# ----------------------------------------------------------------------------- rules
def _working_days(year: int, month: int) -> list[dt.date]:
    d = dt.date(year, month, 1)
    out = []
    while d.month == month:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def ecfin_surveys(years: list[int]) -> pd.DataFrame:
    rows = []
    for y in years:
        for m in range(1, 13):
            d = _working_days(y, m)[-2]
            rows.append(dict(date=d, time_athens="12:00", source="EC DG ECFIN",
                             release="Business and consumer surveys",
                             reference_period=f"{dt.date(y, m, 1):%B %Y}",
                             datasets=" ".join(ECFIN_SURVEYS), rule="second-to-last working day"))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- build
def build(years: list[int] | None = None, log=print) -> pd.DataFrame:
    """Rebuild calendar/releases.csv for `years` (default: this year and next). Rows for other
    years already in the file are kept."""
    today = dt.date.today()
    years = years or [today.year, today.year + 1]
    parts = [elstat(years, log), ecfin_surveys(years)]
    try:                                    # Ministry of Finance budget bulletins
        from . import mof_budget
        mof = mof_budget.calendar_rows(years)
        log(f"  Ministry of Finance: {len(mof)} bulletin dates")
        parts.append(mof)
    except Exception as e:
        log(f"  Ministry of Finance calendar unavailable ({e})")
    new = pd.concat(parts, ignore_index=True)
    new["date"] = pd.to_datetime(new["date"]).dt.strftime("%Y-%m-%d")
    if CALENDAR_FILE.exists():
        old = pd.read_csv(CALENDAR_FILE, dtype=str, keep_default_na=False)
        years_new = set(new["date"].str[:4]) | {str(y) for y in years}
        # keep other years; for an ELSTAT year that could not be fetched now, keep the old rows
        got = {(s, y) for s, y in zip(new["source"], new["date"].str[:4])}
        keep = old[[(y not in years_new) or ((s, y) not in got)
                    for s, y in zip(old["source"], old["date"].str[:4])]]
        new = pd.concat([keep, new], ignore_index=True)
    new = new[FIELDS].drop_duplicates().sort_values(["date", "source", "release"])
    paths.CALENDAR.mkdir(parents=True, exist_ok=True)
    new.to_csv(CALENDAR_FILE, index=False)
    log(f"  calendar: {len(new)} releases, {int((new['datasets'] != '').sum())} feed our datasets")
    return new
