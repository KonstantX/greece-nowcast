"""Business and consumer survey results for Greece, full detail, from the European Commission.

The surveys behind the Greek sentiment indices are run by IOBE for the European Commission
(DG ECFIN, Joint Harmonised EU Programme of Business and Consumer Surveys). The same results
are published in three places:

  * DG ECFIN, at the end of the reference month (second-to-last working day; e.g. November 2026
    on 27 November): headline indicators plus every question and sub-sector, as Excel files in
    zip archives. This module reads those files.
  * Eurostat (ei_bssi_m_r2, ei_bsco_m, ...), the same day or a few days later: headline
    confidence indicators, already in catalog.py (esi, conf_*, eei, cons_major_purch).
  * IOBE's monthly bulletin (iobe.gr, "Έρευνες Οικονομικής Συγκυρίας"), a few days into the next
    month (November 2026 on 2 December). The economic climate index and consumer confidence are
    the Commission's figures; the sector "business expectations" indices are IOBE's rescaling
    (2000-2010=100) of the Commission's confidence balances, so they carry the same information.

So the Commission files are the earliest, most detailed and machine-readable source, and they
are free to reuse with credit (Commission reuse policy, Decision 2011/833/EU).

Files: https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-
surveys/download-business-and-consumer-survey-data/time-series_en. Each release sits in a folder
nace2_ecfin_YYMM (YYMM = latest reference month); the folder name is read from the page.

Codes: <SURVEY>.EL.<SECTOR>.<QUESTION>.<TYPE>.M, e.g. INDU.EL.TOT.5.BS.M = industry, all sectors,
question 5 (production expectations), balance, seasonally adjusted, monthly. COF = confidence.
Some sub-sectors are discontinued for Greece (e.g. food and beverage service, 56, ends in
January 2025); the panel subset uses only series that are current. Every release is kept (data/raw/ecfin_bcs/<YYYY-MM>.csv.gz, Greek series only), because seasonal
adjustment revises past values each month.
"""
from __future__ import annotations

import io
import re
import zipfile

import pandas as pd

from . import paths
from .sources import _get

RAW = paths.RAW / "ecfin_bcs"
PAGE = ("https://economy-finance.ec.europa.eu/economic-forecast-and-surveys/business-and-consumer-surveys/"
        "download-business-and-consumer-survey-data/time-series_en")
BASE = "https://ec.europa.eu/economy_finance/db_indicators/surveys/documents/series/"
# seasonally adjusted monthly files (all-country archives; Greek columns are kept)
FILES = ["main_indicators_sa", "industry_total_sa", "services_total_sa", "retail_total_sa",
         "building_total_sa", "consumer_total_sa", "industry_mig_sa", "industry_subsectors_sa",
         "services_subsectors_sa", "retail_subsectors_sa", "building_subsectors_sa"]
LAG = -2   # days after the end of the reference month (published before it ends)

# Columns added to the panel (prefix bcs_). Headline confidence indicators are already in the
# panel from Eurostat (esi, conf_ind, conf_serv, conf_retail, conf_constr, conf_cons, eei).
PANEL = {
    "bcs_ind_orders": ("INDU.EL.TOT.2.BS.M", "Industry: order books"),
    "bcs_ind_export_orders": ("INDU.EL.TOT.3.BS.M", "Industry: export order books"),
    "bcs_ind_prod_exp": ("INDU.EL.TOT.5.BS.M", "Industry: production expectations"),
    "bcs_ind_price_exp": ("INDU.EL.TOT.6.BS.M", "Industry: selling price expectations"),
    "bcs_ind_conf_consumer_goods": ("INDU.EL.CONS.COF.BS.M", "Industry confidence: consumer goods"),
    "bcs_ind_conf_intermediate": ("INDU.EL.INTM.COF.BS.M", "Industry confidence: intermediate goods"),
    "bcs_ind_conf_capital": ("INDU.EL.INVE.COF.BS.M", "Industry confidence: capital goods"),
    "bcs_serv_demand_past": ("SERV.EL.TOT.2.BS.M", "Services: demand, past 3 months"),
    "bcs_serv_demand_exp": ("SERV.EL.TOT.3.BS.M", "Services: demand expectations"),
    "bcs_serv_price_exp": ("SERV.EL.TOT.6.BS.M", "Services: price expectations"),
    "bcs_serv_conf_accommodation": ("SERV.EL.55.COF.BS.M", "Services confidence: accommodation"),
    "bcs_serv_conf_water_transport": ("SERV.EL.50.COF.BS.M", "Services confidence: water transport"),
    "bcs_serv_conf_travel": ("SERV.EL.79.COF.BS.M", "Services confidence: travel agencies, tour operators"),
    "bcs_serv_conf_land_transport": ("SERV.EL.49.COF.BS.M", "Services confidence: land transport"),
    "bcs_retail_activity_past": ("RETA.EL.TOT.1.BS.M", "Retail: business activity (sales), past 3 months"),
    "bcs_retail_activity_exp": ("RETA.EL.TOT.4.BS.M", "Retail: business activity expectations"),
    "bcs_retail_conf_food": ("RETA.EL.FBT.COF.BS.M", "Retail confidence: food, beverages, tobacco"),
    "bcs_retail_conf_motor": ("RETA.EL.45.COF.BS.M", "Retail confidence: motor vehicles"),
    "bcs_constr_orders": ("BUIL.EL.TOT.3.BS.M", "Construction: order books"),
    "bcs_constr_conf_buildings": ("BUIL.EL.41.COF.BS.M", "Construction confidence: buildings"),
    "bcs_constr_conf_civil": ("BUIL.EL.42.COF.BS.M", "Construction confidence: civil engineering"),
    "bcs_cons_fin_exp": ("CONS.EL.TOT.2.BS.M", "Consumers: own financial situation, next 12 months"),
    "bcs_cons_econ_exp": ("CONS.EL.TOT.4.BS.M", "Consumers: general economic situation, next 12 months"),
    "bcs_cons_price_exp": ("CONS.EL.TOT.6.BS.M", "Consumers: price expectations, next 12 months"),
    "bcs_cons_unemp_exp": ("CONS.EL.TOT.7.BS.M", "Consumers: unemployment expectations"),
    "bcs_cons_major_purch_now": ("CONS.EL.TOT.8.BS.M", "Consumers: major purchases at present"),
    "bcs_cons_savings_exp": ("CONS.EL.TOT.11.BS.M", "Consumers: savings, next 12 months"),
}


def latest_folder() -> str:
    """'nace2_ecfin_2611' for the release covering November 2026."""
    html = _get(PAGE).text
    found = re.findall(r"series/(nace2_ecfin_(\d{4}))/", html)
    if not found:
        raise RuntimeError("no nace2_ecfin_YYMM folder found on the ECFIN download page")
    return max(found, key=lambda x: x[1])[0]


def _ref_month(folder: str) -> str:
    yymm = folder.rsplit("_", 1)[1]
    return f"20{yymm[:2]}-{yymm[2:]}"


def _greek_columns(xlsx: bytes) -> pd.DataFrame:
    """All monthly Greek series in one workbook, wide (date x code)."""
    book = pd.ExcelFile(io.BytesIO(xlsx))
    frames = []
    for sh in book.sheet_names:
        if sh in ("Index", "INFO") or "QUARTER" in sh.upper():
            continue
        d = pd.read_excel(book, sheet_name=sh, index_col=0)
        cols = [c for c in d.columns if re.search(r"(^|\.)EL\.", str(c))]
        if not cols:
            continue
        d = d[cols]
        d.index = pd.to_datetime(d.index, errors="coerce")
        frames.append(d[d.index.notna()])
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, axis=1)
    # main_indicators names columns "EL.ESI" etc.; make them like the others
    out.columns = [f"MAIN.{c}" if c.startswith("EL.") else c for c in out.columns]
    return out.loc[:, ~out.columns.duplicated()]


def fetch(folder: str | None = None, log=print) -> int:
    """Download the latest release if not stored yet. Returns 1 if a new release was stored."""
    folder = folder or latest_folder()
    ref = _ref_month(folder)
    out = RAW / f"{ref}.csv.gz"
    if out.exists():
        log(f"  ecfin_bcs: release {ref} already stored")
        return 0
    frames = []
    for name in FILES:
        url = f"{BASE}{folder}/{name}_nace2.zip"
        raw = _get(url, timeout=300).content
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for member in z.namelist():
                if member.endswith(".xlsx") and ("_m_" in member or "_q" not in member):
                    frames.append(_greek_columns(z.read(member)))
    wide = pd.concat(frames, axis=1)
    wide = wide.loc[:, ~wide.columns.duplicated()].sort_index()
    wide.index = wide.index.to_period("M").to_timestamp()
    wide = wide.dropna(how="all", axis=1).copy()
    long = (wide.rename_axis("date").reset_index()
            .melt(id_vars="date", var_name="series", value_name="value").dropna())
    long["date"] = long["date"].dt.strftime("%Y-%m-%d")
    RAW.mkdir(parents=True, exist_ok=True)
    long.to_csv(out, index=False, compression={"method": "gzip", "mtime": 0})
    log(f"  ecfin_bcs: release {ref} stored ({wide.shape[1]} Greek series, {wide.index.min():%Y-%m} to "
        f"{wide.index.max():%Y-%m})")
    return 1


def load_release(ref: str | None = None) -> pd.DataFrame | None:
    """Wide frame (month x code) of one stored release (default: the latest)."""
    files = sorted(RAW.glob("*.csv.gz"))
    if ref:
        files = [f for f in files if f.name.startswith(ref)]
    if not files:
        return None
    long = pd.read_csv(files[-1])
    wide = long.pivot(index="date", columns="series", values="value")
    wide.index = pd.to_datetime(wide.index)
    return wide.sort_index()


def processed(log=print) -> pd.DataFrame | None:
    """Writes every Greek series of the latest release to data/processed/ecfin_bcs_monthly.csv
    and returns the curated panel columns (bcs_*)."""
    wide = load_release()
    if wide is None:
        return None
    wide.rename_axis("date").to_csv(paths.PROCESSED / "ecfin_bcs_monthly.csv", float_format="%.4g")
    missing = [code for code, _ in PANEL.values() if code not in wide.columns]
    if missing:
        log(f"  ecfin_bcs: missing in latest release: {', '.join(missing)}")
    cols = {sid: wide[code] for sid, (code, _) in PANEL.items() if code in wide.columns}
    out = pd.DataFrame(cols)
    out.index.name = "date"
    return out
