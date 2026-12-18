"""Bank of Greece balance of payments, monthly detail.

Source: "Balance of payments: monthly data" on
https://www.bankofgreece.gr/en/statistics/external-sector/balance-of-payments/main-components
(file BPM6_Basic_data_of_Balance_of_Payments-Monthly_data.xlsx), from January 2002, published
about 50 days after the month (around the 20th of month t+2). Eurostat's monthly balance of
payments for Greece has only total services, so this file is the only monthly source for the
travel / transport split, EU fund flows and direct investment.

The Bank of Greece website refuses scripts on cloud machines (HTTP 403), so the file is
downloaded on a PC with scripts/update_bog.cmd (double-click) into data/manual/bog_bop_monthly.xlsx and
committed. This module reads it by row labels within each numbered section:

    bop_travel_rec        I.B.1 Travel receipts (non-resident spending in Greece)
    bop_transport_rec     I.B.1 Transport receipts (mostly sea transport: shipping)
    bop_othserv_rec       I.B.1 Other services receipts
    bop_travel_pay        I.B.2 Travel payments (Greek residents abroad)
    bop_transport_pay     I.B.2 Transport payments
    bop_goods_exp_core    I.A.1 Exports of goods other than oil and ships
    bop_goods_imp_core    I.A.2 Imports of goods other than oil and ships
    bop_oil_exp           I.A.1 Oil exports (refined products)
    bop_secinc_gg_rec     I.D.1 Secondary income receipts of general government (EU current transfers)
    bop_capital_gg_rec    II.1  Capital account receipts of general government (EU structural funds)
    bop_fdi_liab          IV.A  Direct investment, liabilities (net inflows of FDI into Greece,
                                 including non-residents' purchases of real estate)

All EUR mn, not seasonally adjusted. Output: data/processed/bog_bop_monthly.csv and panel columns.
"""
from __future__ import annotations

import pandas as pd

from . import paths

FILE = paths.ROOT / "data" / "manual" / "bog_bop_monthly.xlsx"
URL = ("https://www.bankofgreece.gr/RelatedDocuments/"
       "BPM6_Basic_data_of_Balance_of_Payments-Monthly_data.xlsx")
LAG = 52

# (section code, row label) -> series id
ROWS = {
    ("I.B.1", "Travel"): "bop_travel_rec",
    ("I.B.1", "Transport"): "bop_transport_rec",
    ("I.B.1", "Other services"): "bop_othserv_rec",
    ("I.B.2", "Travel"): "bop_travel_pay",
    ("I.B.2", "Transport"): "bop_transport_pay",
    ("I.A.1", "Other goods"): "bop_goods_exp_core",
    ("I.A.2", "Other goods"): "bop_goods_imp_core",
    ("I.A.1", "Oil"): "bop_oil_exp",
    ("I.D.1", "General Government"): "bop_secinc_gg_rec",
    ("II.1", "General Government"): "bop_capital_gg_rec",
    ("IV.A", "Liabilities"): "bop_fdi_liab",
}
DESCRIPTIONS = {
    "bop_travel_rec": "Travel receipts (non-resident spending in Greece), EUR mn",
    "bop_transport_rec": "Transport receipts (mostly shipping), EUR mn",
    "bop_othserv_rec": "Other services receipts, EUR mn",
    "bop_travel_pay": "Travel payments (residents' spending abroad), EUR mn",
    "bop_transport_pay": "Transport payments, EUR mn",
    "bop_goods_exp_core": "Goods exports excluding oil and ships, EUR mn",
    "bop_goods_imp_core": "Goods imports excluding oil and ships, EUR mn",
    "bop_oil_exp": "Oil exports, EUR mn",
    "bop_secinc_gg_rec": "Secondary income receipts of general government (EU current transfers), EUR mn",
    "bop_capital_gg_rec": "Capital transfers to general government (EU structural funds), EUR mn",
    "bop_fdi_liab": "Direct investment liabilities: net FDI inflows incl. real estate, EUR mn",
}
_GREEK = str.maketrans({"Ι": "I", "Α": "A", "Β": "B", "Δ": "D"})


def parse(path=FILE) -> pd.DataFrame:
    x = pd.read_excel(path, header=None)
    hdr = next(i for i in range(10)
               if pd.notna(pd.to_datetime(str(x.iloc[i, 2]).strip(), format="%b-%y", errors="coerce")))
    dates = pd.to_datetime(x.iloc[hdr, 2:].astype(str).str.strip(), format="%b-%y", errors="coerce")
    out, section = {}, None
    for i in range(hdr + 1, len(x)):
        code = x.iloc[i, 0]
        if isinstance(code, str) and code.strip():
            section = code.strip().translate(_GREEK)
        label = str(x.iloc[i, 1]).strip()
        sid = ROWS.get((section, label))
        if sid and sid not in out:
            out[sid] = pd.to_numeric(x.iloc[i, 2:], errors="coerce").to_numpy()
    w = pd.DataFrame(out, index=dates)
    w = w[w.index.notna()].sort_index()
    w.index.name = "date"
    return w[[s for s in DESCRIPTIONS if s in w.columns]]


def processed(log=print) -> pd.DataFrame | None:
    if not FILE.exists():
        return None
    w = parse()
    w.to_csv(paths.PROCESSED / "bog_bop_monthly.csv", float_format="%.2f")
    missing = [s for s in DESCRIPTIONS if s not in w.columns]
    log(f"  bank of greece bop: {w.shape[1]} series, {w.index.min():%Y-%m} to {w.index.max():%Y-%m}"
        + (f"; rows not found: {missing}" if missing else ""))
    return w
