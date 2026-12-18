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

from . import catalog, ecb, ecfin_bcs, gtrends, paths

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
    # ECB (Bank of Greece data)
    for sid, (ds, key, desc, _) in ecb.SERIES.items():
        add(id=sid, source=f"ECB Data Portal {ds} (Bank of Greece)", block="credit" if ds != "PCP" else "payments",
            freq="H" if ds == "PCP" else "M", description=desc, available="yes", publishable="yes",
            lag_days=ecb.LAG[ds], access="ECB data API",
            release={"BSI": "ECB monetary developments press release (about 28 days after the month)",
                     "MIR": "ECB MFI interest rate statistics (about 5 weeks after the month)",
                     "PCP": "ECB payment statistics, half-yearly"}[ds])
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
    # Ministry of Finance
    for v, desc in [("net_revenue", "Net state budget revenue"), ("taxes", "Tax revenue"),
                    ("vat", "VAT revenue"), ("vat_other", "VAT on goods and services other than fuel and tobacco"),
                    ("vat_fuel", "VAT on petroleum products"), ("excise_energy", "Excise duty on energy products"),
                    ("vehicle_tax", "Vehicle registration tax"),
                    ("income_tax_pers", "Income tax paid by individuals"),
                    ("income_tax_corp", "Corporate income tax")]:
        add(id=f"budget_{v}", source="Ministry of Finance, state budget execution bulletin",
            block="fiscal", freq="M", description=f"{desc}, EUR mn, cash basis", available="yes",
            publishable="yes", lag_days=15,
            release="Ministry release calendar: preliminary about the 15th, final about the 25th",
            access="Excel/PDF bulletin", notes="Monthly = difference of year-to-date figures; from 2020")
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
    add(id="bog_travel_receipts", source="Bank of Greece, balance of payments", block="tourism",
        freq="M", description="Travel receipts (non-resident spending in Greece), EUR mn",
        available="manual", publishable="yes", lag_days=52,
        release="BoG monthly balance of payments press release (about day 20 of month t+2)",
        access="bankofgreece.gr Excel: blocks scripts and cloud machines (HTTP 403); "
               "download by hand into data/manual/",
        notes="Eurostat bop_c6_m has total services exports (bop_serv_exp) automatically, not travel alone")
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
    return pd.DataFrame(eurostat_rows() + other_rows(), columns=COLS)


def build(log=print) -> pd.DataFrame:
    t = table()
    t.to_csv(paths.PROCESSED / "series_registry.csv", index=False)
    log(f"  registry: {len(t)} series; available " +
        ", ".join(f"{k} {v}" for k, v in t["available"].value_counts().items()))
    return t
