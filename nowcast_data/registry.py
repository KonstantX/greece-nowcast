"""One table of every series the nowcast can use, with the two flags the project decides on:

  available     can we get it reliably?
                  yes            automated download from an open source
                  manual         public, but the source blocks scripts: downloaded by hand
                  licence        needs a paid licence or a data agreement
                  no             not published in a usable form (or not at all)
                  planned        we would build it ourselves (scoped, not built)
  publishable   may the raw data go in this public repository?
                  yes            open data, reused with credit to the source
                  outputs only   used in the model, kept out of the repo (data/external/);
                                 the public site shows only nowcasts computed with it
                  no             not used

and when it arrives:

  lag_days      typical days from the END of the reference period to first publication
                (negative = before the period ends); assumptions until measured from our own
                release log
  release       the rule or calendar the scheduler follows

`build()` writes data/processed/series_registry.csv; `table()` returns it.
"""
from __future__ import annotations

import pandas as pd

from . import (bis, bog_bop, catalog, derived, ecb, ecfin_bcs, elstat_turnover, ember, eurocontrol,
               golden_visa, gtrends, paths)

COLS = ["id", "source", "block", "freq", "description", "available", "publishable", "lag_days",
        "release", "access", "notes"]

ELSTAT_REL = "ELSTAT release calendar (12:00 Athens), then Eurostat within days"
_BLOCK = {
    "namq": "national accounts", "lfsi": "labour", "gov_": "fiscal", "sts_in": "industry",
    "sts_tr": "retail", "sts_se": "services", "sts_co": "construction", "une_": "labour",
    "prc_": "prices", "ei_bs": "surveys", "ei_et": "trade", "tour": "tourism", "avia": "tourism",
    "ei_is": "energy", "nrg_": "energy", "irt_": "financial", "ei_mf": "financial", "bop_": "external",
    "lc_": "labour", "jvs": "labour",
}
_RELEASE = {
    "ei_bs": "EC business and consumer surveys: second-to-last working day of the month",
    "irt_": "ECB/Eurostat, early in the following month",
    "nrg_cb_oilm": "Eurostat monthly oil statistics, about 10 weeks after the month",
    "bop_c6_m": "Bank of Greece balance of payments, about 50 days after the month; Eurostat soon after",
    "avia": "Eurostat, about 3 months after the month",
}


def _block(ds: str) -> str:
    return next((b for p, b in _BLOCK.items() if ds.startswith(p)), "other")


def _release(ds: str) -> str:
    return next((r for p, r in _RELEASE.items() if ds.startswith(p)), ELSTAT_REL)


def eurostat_rows() -> list[dict]:
    return [dict(id=s["id"], source=f"Eurostat {s['ds']}", block=_block(s["ds"]), freq=s["freq"],
                 description=s["desc"], available="yes", publishable="yes", lag_days=s["lag"],
                 release=_release(s["ds"]), access="Eurostat API", notes="")
            for s in catalog.SERIES]


def other_rows() -> list[dict]:
    rows = []
    add = lambda **k: rows.append({c: k.get(c, "") for c in COLS})  # noqa: E731
    # OECD real-time GDP vintages
    add(id="oecd_vintages", source="OECD revisions database", block="real-time targets", freq="Q/M",
        description="Monthly editions of GDP, components, IP, retail, CPI, unemployment, employment",
        available="yes", publishable="yes", lag_days=10,
        release="new OECD edition about mid-month; checked weekly", access="OECD SDMX API")
    # ERGANI
    add(id="ergani_*", source="Ministry of Labour, ERGANI monthly reports", block="labour", freq="M",
        description="Private-sector hires, exits, net balance, hires by contract type",
        available="yes", publishable="yes", lag_days=45,
        release="no fixed date; reports page checked Mondays and Thursdays", access="PDF/Word reports")
    # Unemployment research candidates (docs/unemployment.md)
    add(id="dypa_registered", source="DYPA (public employment service) monthly registered unemployed",
        block="labour", freq="M", description="Registered unemployed and benefit recipients",
        available="planned", publishable="yes", lag_days=25,
        release="DYPA monthly statistics, around the 20th of the following month",
        access="dypa.gov.gr (not reachable from the cloud environment; fetch from a PC)",
        notes="Candidate predictor for the unemployment rate")
    add(id="lfs_quarterly", source="Eurostat lfsq_urgan / ELSTAT quarterly LFS", block="labour",
        freq="Q", description="Quarterly LFS unemployment rate (NSA), larger sample than monthly",
        available="planned", publishable="yes", lag_days=75, release=ELSTAT_REL,
        access="Eurostat API", notes="Alternative or benchmark target for the unemployment work")
    add(id="jvs", source="Eurostat jvs_q_nace2", block="labour", freq="Q",
        description="Job vacancy rate and vacancies", available="planned", publishable="yes",
        lag_days=75, release="Eurostat, about 75 days after the quarter", access="Eurostat API",
        notes="Candidate predictor for the unemployment rate")
    # ECB (Bank of Greece data)
    for sid, (ds, key, desc, _) in ecb.SERIES.items():
        block = ("payments" if ds in ("PCP", "PAY", "PMC") else "financial" if ds == "IRS"
                 else "deposits" if sid.startswith("deposits") else "credit")
        add(id=sid, source=f"ECB Data Portal {ds} ({'national central banks' if ds == 'IRS' else 'Bank of Greece'})",
            block=block, freq={"PCP": "H", "PAY": "Q", "PMC": "Q"}.get(ds, "M"), description=desc, available="yes",
            publishable="yes", lag_days=ecb.LAG[ds], access="ECB data API",
            release={"BSI": "ECB monetary developments press release (about 28 days after the month)",
                     "MIR": "ECB MFI interest rate statistics (about 5 weeks after the month)",
                     "PCP": "ECB payment statistics, half-yearly",
                     "PAY": "ECB payment statistics, quarterly (about 75 days after the quarter)",
                     "PMC": "ECB payment statistics by merchant category, quarterly (about 75 days after the quarter)",
                     "IRS": "ECB long-term interest rate statistics, first days of the next month"}[ds])
    for sid, desc in ecb.DERIVED.items():
        add(id=sid, source="ECB Data Portal IRS (derived)", block="financial", freq="M",
            description=desc, available="yes", publishable="yes", lag_days=ecb.LAG["IRS"],
            release="with the IRS yields", access="computed from yield_10y_gr and yield_10y_de")
    # EUROCONTROL flights
    for sid, desc in [("flights_gr", "IFR flights (arrivals + departures) at 13 Greek airports, monthly sum of daily counts"),
                      ("flights_athens", "IFR flights at Athens airport (LGAV), monthly sum"),
                      ("flights_islands", "IFR flights at 11 island and regional tourist airports, monthly sum")]:
        add(id=sid, source="EUROCONTROL Aviation Intelligence Portal, airport traffic", block="tourism",
            freq="D", description=desc, available="yes", publishable="yes", lag_days=eurocontrol.LAG,
            release="yearly CSV refreshed early each month with the previous month's days",
            access="CSV download (aiu-portal.netlify.app/csv)",
            notes="Daily from 2016; panel holds complete months only")
    add(id="elec_price", source="Ember European wholesale electricity prices (HEnEx day-ahead via ENTSO-E)",
        block="energy", freq="D", description="Wholesale electricity price, day-ahead, EUR/MWh (monthly mean in the panel)",
        available="yes", publishable="yes", lag_days=ember.LAG, release="daily CSV, updated daily",
        access="Ember open CSV (CC-BY-4.0)", notes="Daily from 2015")
    # Derived: short-stay platform nights and deflated series
    for sid in ["shortstay_nights", "shortstay_nights_foreign"]:
        add(id=sid, source="Eurostat tour_ce_omn12", block="tourism", freq="M",
            description=derived.DESCRIPTIONS[sid], available="yes", publishable="yes", lag_days=150,
            release="Eurostat experimental statistics, quarterly batches", access="Eurostat API",
            notes="Airbnb, Booking, Expedia, Tripadvisor data shared with Eurostat; from 2018")
    for sid, (nom, defl) in {**derived.REAL_M, **derived.REAL_Q}.items():
        add(id=sid, source=f"derived: {nom} / {defl}", block="real (deflated)",
            freq="Q" if sid in derived.REAL_Q else "M", description=derived.DESCRIPTIONS[sid],
            available="yes", publishable="yes", lag_days="", release="with its nominal series",
            access="computed in nowcast_data/derived.py", notes="Consumer or producer prices as proxy deflator")
    for sid, desc in [("gv_applications", "Golden visa: initial investor residence permit applications filed in the month"),
                      ("gv_issued", "Golden visa: initial investor residence permits issued in the month")]:
        add(id=sid, source="Ministry of Migration, monthly legal migration fact sheet (annex B)",
            block="real estate", freq="M", description=desc, available="yes", publishable="yes",
            lag_days=golden_visa.LAG, release="monthly annex, no fixed date (about 4-6 weeks after the month)",
            access="PDF annex, tables 13b and 15", notes="From 2021-03; breaks at the 2023-2024 threshold rises")
    # BIS house prices (Bank of Greece index)
    for sid, (key, desc) in bis.SERIES.items():
        add(id=sid, source="BIS selected residential property prices (Bank of Greece)", block="real estate",
            freq="Q", description=desc, available="yes", publishable="yes", lag_days=bis.LAG,
            release="Bank of Greece about 8 weeks after the quarter; BIS quarterly update",
            access="BIS SDMX API (WS_SPP)",
            notes="Only Greek house price index; not in Eurostat or ECB. Quarter dated at its last month")
    # IPTO
    for sid, desc in [("elec_load_net", "System load net of pumping, MWh (daily; monthly sums in the panel)"),
                      ("elec_load_hv150", "Load of consumers on the 150 kV grid (large industry), MWh")]:
        add(id=sid, source="IPTO/ADMIE SystemRealizationSCADA", block="energy", freq="D",
            description=desc, available="yes", publishable="yes", lag_days=1,
            release="daily file next morning about 06:05 Athens; fetched with each run",
            access="ADMIE file API",
            notes="Transmission-level: falls as rooftop solar grows; use y/y and weather-adjust")
    # ELSTAT vehicles
    for sid, desc in [("veh_pcars_total", "Passenger cars licensed for the first time (new + used imports)"),
                      ("veh_pcars_new", "New passenger cars licensed for the first time"),
                      ("veh_cars_total", "Road motor cars licensed for the first time"),
                      ("veh_moto_total", "Motorcycles > 50cc licensed for the first time")]:
        add(id=sid, source="ELSTAT SME24 press release", block="consumption", freq="M",
            description=desc, available="yes", publishable="yes", lag_days=13,
            release="ELSTAT calendar: Issuing of motor vehicle licences", access="ELSTAT PDF",
            notes="Not on Eurostat; history from 2012 via the releases")
    # ELSTAT turnover from tax records (VAT returns / myDATA e-books)
    for sid, desc in elstat_turnover.DESCRIPTIONS.items():
        add(id=sid, source="ELSTAT SBR07 Evolution of turnover of enterprises (tax records)",
            block="turnover", freq="M", description=desc + ", thousand EUR, NSA, nominal",
            available="yes", publishable="yes", lag_days=elstat_turnover.LAG,
            release="ELSTAT calendar: Evolution of turnover of enterprises",
            access="ELSTAT Excel tables",
            notes="From 2019-01; firms with double-entry books; every release restates history "
                  "(big revisions each January)")
    # Looked for, not usable (December 2026)
    add(id="aade_mydata", source="AADE myDATA statistics page", block="turnover", freq="",
        description="E-invoicing / e-books volumes and values", available="no", publishable="",
        notes="Only live counters on aade.gr/statistika-mydata; no time series. ELSTAT SBR07 is "
              "the published aggregate of the same records")
    _aade_access = ("aade.gr (refuses cloud machines): scripts/update_aade.cmd (double-click on a PC) "
                    "downloads and pushes; text in data/raw/aade/text, workbooks in data/raw/aade/xlsx")
    add(id="aade_budget_exec", source="AADE budget execution data (stoiheia ektelesis proypologismoy)",
        block="fiscal", freq="M", description="Revenue collected by AADE by tax (VAT, excise, income tax), EUR mn",
        available="manual", publishable="yes", lag_days=20, release="monthly, no fixed calendar",
        access=_aade_access,
        notes="PDF from 2017-01; November 2026 already out in December 2026. Parser pending")
    add(id="aade_revenue_reports", source="AADE monthly revenue reports (ektheseis esodon)",
        block="fiscal", freq="M", description="Tax revenue by tax, incl. VAT, vs targets",
        available="manual", publishable="yes", lag_days=90, release="monthly, no fixed calendar",
        access=_aade_access,
        notes="PDF from 2015; latest May 2026 as of December 2026 (months late); the Ministry of "
              "Finance bulletin (mof_budget) has VAT about 3 weeks after the month")
    add(id="aade_kpis", source="AADE open data: Monitoring of tax and customs administration",
        block="fiscal", freq="M", description="Monthly KPI workbook (revenue collection, arrears, audits)",
        available="manual", publishable="yes", lag_days=60, release="monthly, no fixed calendar",
        access=_aade_access,
        notes="xlsx from 2013 (annual files before 2019); latest March 2026 as of December 2026")
    add(id="dias_iris", source="DIAS interbank system / IRIS instant payments", block="payments",
        freq="A", description="Volume and value of interbank and IRIS payments", available="no",
        publishable="", notes="Annual press releases only")
    add(id="cards_monthly", source="Banks, card acquirers (Cardlink, Nexi, Viva), Bank of Greece",
        block="payments", freq="M", description="Monthly card spending", available="licence",
        publishable="outputs only",
        notes="No public monthly series; would need a data agreement. ECB PAY/PMC quarterly is the "
              "nearest public substitute (cards_*_q)")
    # Ministry of Finance
    for v, desc in [("net_revenue", "Net state budget revenue"), ("taxes", "Tax revenue"),
                    ("vat", "VAT revenue"), ("vat_other", "VAT on goods and services other than fuel and tobacco"),
                    ("vat_fuel", "VAT on petroleum products"), ("excise_energy", "Excise duty on energy products"),
                    ("vehicle_tax", "Vehicle registration tax"),
                    ("income_tax_pers", "Income tax paid by individuals"),
                    ("income_tax_corp", "Corporate income tax"),
                    ("exp_wages", "Compensation of employees (state wage bill)"),
                    ("exp_transfers", "Transfers (social security funds, hospitals, local government)"),
                    ("exp_purchases", "Purchases of goods and services"),
                    ("exp_fixed_assets", "Acquisitions of fixed assets (mostly defence equipment)"),
                    ("exp_pib", "Public Investment Budget (PDE) spending"),
                    ("exp_rrf", "Recovery and Resilience Facility spending"),
                    ("exp_invest", "Public investment spending: PDE plus RRF")]:
        add(id=f"budget_{v}", source="Ministry of Finance, state budget execution bulletin",
            block="fiscal", freq="M", description=f"{desc}, EUR mn, cash basis", available="yes",
            publishable="yes", lag_days=15,
            release="Ministry release calendar: preliminary about the 15th, final about the 25th",
            access="Excel/PDF bulletin",
            notes="Monthly = difference of year-to-date figures; from 2019 (revenue detail from final "
                  "bulletins, spending from Table 1 of every bulletin)")
    # Eurostat-sourced additions are in eurostat_rows (oil deliveries, BoP services)
    # Google Trends
    for sid, (term, geo, block) in gtrends.TERMS.items():
        add(id=sid, source="Google Trends", block=f"search ({block})", freq="M",
            description=f'Search interest "{term}" ({geo or "worldwide"})', available="yes",
            publishable="yes", lag_days=0, release="monthly run on the 2nd; current month partial",
            access="pytrends (unofficial API, rate limited)",
            notes="Sampled index: small differences between downloads; keep vintages")
    # European Commission business and consumer surveys (run in Greece by IOBE)
    for sid, (code, desc) in ecfin_bcs.PANEL.items():
        add(id=sid, source="European Commission DG ECFIN business and consumer surveys (IOBE)",
            block="surveys", freq="M", description=f"{desc}, balance, SA ({code})", available="yes",
            publishable="yes", lag_days=ecfin_bcs.LAG,
            release="DG ECFIN BCS release, second-to-last working day of the reference month",
            access="ECFIN Excel archives", notes="Substitute for PMI; all ~600 Greek series in ecfin_bcs_monthly.csv")
    add(id="iobe_bulletin", source="IOBE monthly business and consumer survey bulletin", block="surveys",
        freq="M", description="Economic climate, consumer confidence, sector business expectation "
                              "indices (2000-2010=100) and sub-sector commentary",
        available="yes", publishable="yes", lag_days=5,
        release="iobe.gr, early in the following month (e.g. November 2026 on 2 December)",
        access="PDF bulletin", notes="Not fetched: the same survey results reach DG ECFIN and Eurostat "
                                     "earlier (headline indices identical; sector indices rescaled balances)")
    # Manual / licensed / not available
    for sid, desc in bog_bop.DESCRIPTIONS.items():
        add(id=sid, source="Bank of Greece, balance of payments monthly data",
            block="tourism" if "travel" in sid else "external", freq="M", description=desc,
            available="manual", publishable="yes", lag_days=bog_bop.LAG,
            release="BoG monthly balance of payments press release (about day 20 of month t+2)",
            access="bankofgreece.gr Excel (refuses cloud machines): scripts/update_bog.cmd (double-click) or "
                   "scripts/fetch_bog.py on a PC, into data/manual/bog_bop_monthly.xlsx",
            notes="From 2002. Eurostat's monthly BoP for Greece has only total services")
    add(id="bog_card_spending", source="Bank of Greece / DIAS", block="consumption", freq="M",
        description="Monthly card spending", available="no", publishable="no", lag_days="",
        release="", access="not published monthly",
        notes="Only half-yearly official card payments (cards_value_h from ECB). Monthly data would "
              "need an agreement with banks, DIAS or AADE (e-receipts)")
    add(id="pmi_manuf", source="S&P Global / HCOB Greece Manufacturing PMI", block="surveys",
        freq="M", description="Manufacturing PMI, headline and sub-indices", available="licence",
        publishable="outputs only", lag_days=1,
        release="first working day of the next month, 10:00 Athens (S&P release calendar)",
        access="licensed: put data/external/pmi_manuf.csv on the machine that runs the model",
        notes="Optional. The Commission/IOBE surveys (esi, conf_*, bcs_*) are used in its place; "
              "no services or composite PMI is compiled for Greece")
    add(id="news_sentiment", source="Greek news, scored by an LLM", block="sentiment", freq="D",
        description="Daily economic sentiment and topic intensity from Greek news headlines",
        available="planned", publishable="outputs only", lag_days=0,
        release="daily", access="see docs/news_sentiment.md",
        notes="Article text is copyrighted: publish only our scores, not the text")
    return rows


def table() -> pd.DataFrame:
    t = pd.DataFrame(eurostat_rows() + other_rows(), columns=COLS)
    # a deflated series arrives with the later of its nominal series and its deflator
    lag = t.set_index("id")["lag_days"]
    for sid, (nom, defl) in {**derived.REAL_M, **derived.REAL_Q}.items():
        both = [lag.get(nom), lag.get(defl)]
        both = [float(x) for x in both if x not in (None, "") and pd.notna(x)]
        if both:
            t.loc[t["id"] == sid, "lag_days"] = max(both)
    return t


def build(log=print) -> pd.DataFrame:
    t = table()
    t.to_csv(paths.PROCESSED / "series_registry.csv", index=False)
    log(f"  registry: {len(t)} series; available " +
        ", ".join(f"{k} {v}" for k, v in t["available"].value_counts().items()))
    return t
