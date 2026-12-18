# Greece-specific indicators: what was added and how they test

December 2026. The new series are collected now, and each will be judged on its own merits
before it enters the models. Only the first batch (below) has a model transform, so only those
series are used by the bridge, U-MIDAS and DFM code. Everything else is in the panel and
registry, waiting for that decision.

## Added series

| Block | Panel columns | Source | Freq / from | Lag (days) |
|---|---|---|---|---|
| Air traffic | `flights_gr`, `flights_athens`, `flights_islands` | EUROCONTROL airport traffic | daily, 2016 | ~15 |
| Bank deposits | `deposits_hh_stock`, `deposits_nfc_stock` | ECB BSI (Bank of Greece) | M, 2003 | 28 |
| Sovereign spread | `yield_10y_gr`, `yield_10y_de`, `spread_10y_de` | ECB IRS | M, 1992 | 5 |
| House prices | `house_prices`, `house_prices_real` | BIS (Bank of Greece index) | Q, 1997 | ~90 |
| Public spending | `budget_exp_pib`, `budget_exp_rrf`, `budget_exp_invest`, `budget_exp_wages`, `budget_exp_transfers`, `budget_exp_purchases`, `budget_exp_fixed_assets` | Ministry of Finance bulletin, Table 1 | M, 2019 | 15 |
| Balance of payments detail | `bop_travel_rec`, `bop_transport_rec`, `bop_othserv_rec`, `bop_travel_pay`, `bop_transport_pay`, `bop_goods_exp_core`, `bop_goods_imp_core`, `bop_oil_exp`, `bop_secinc_gg_rec`, `bop_capital_gg_rec`, `bop_fdi_liab` | Bank of Greece (manual: `scripts/update_bog.cmd`) | M, 2002 | ~52 |
| Golden visa | `gv_applications`, `gv_issued` | Ministry of Migration monthly annex | M, 2021-03 | ~35 |
| Electricity price | `elec_price` | Ember (HEnEx day-ahead) | daily, 2015 | 1 |
| Tourism prices | `hicp_serv`, `hicp_serv_transport`, `hicp_rest_accom`, `hicp_restaurants`, `hicp_accom`, `hicp_air` | Eurostat HICP | M, 1996 | 17 |
| Building permits | `permits_nonres`, `permits_total` | Eurostat | M, 2001 | ~100 |
| Short-stay platforms | `shortstay_nights`, `shortstay_nights_foreign` | Eurostat tour_ce_omn12 | M, 2018 | ~150 |
| Deflated series | `*_real` (services exports, VAT, taxes, public investment, manufacturing turnover, goods exports; quarterly accommodation/food and transport turnover) | `derived.py` | as inputs | as inputs |

Already in the pipeline before (no change): capital goods import volume (`imp_vol_cap`),
quarterly construction production (`constr_q`), half-yearly card payments (`cards_value_h`).

Not added: the Athens airport and Fraport monthly PDFs only cover the current and previous year
(EUROCONTROL flights cover the same airports from 2016); HCAA statistics refuse scripts (HTTP
403); Bank of Greece FDI in real estate is not in the monthly BoP file (total FDI inflows
`bop_fdi_liab` is).

## Test 1: does the current pool improve?

Pseudo-real-time backtest, 15th of each month, RMSE of GDP q/q growth against the first release,
COVID quarters excluded. "base" leaves the first-batch series out; "new" adds them to the bridge
and U-MIDAS pools; "new + DFM" also puts flights, household deposits, the spread and house prices
in the factor model.

| Pool RMSE, targets from 2015Q1 | Fcst m1 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|
| base | 0.643 | 0.634 | 0.614 | 0.617 | 0.627 | 0.623 |
| new | 0.643 | 0.634 | 0.613 | 0.617 | 0.627 | 0.624 |
| new + DFM | 0.634 | 0.627 | 0.612 | 0.614 | 0.621 | 0.619 |

The pools barely move. Each pool is an equal-weight average of about 130 single-indicator
regressions, so ten new series cannot shift it much. Over 2012-2026 the DFM with the new series
is slightly worse, and over 2023-2026 it is worse too (0.54 against 0.51 at Now m1). So the
default DFM is unchanged (switch `NOWCAST_DFM_NEW=1` to try it).

Full tables: `results/indicator_tests/pool_comparison_scores.csv`.

## Test 2: each indicator on its own

`scripts/test_single_indicators.py`: one bridge or U-MIDAS regression per indicator (plus
lagged GDP), information dates from October 2018, at least 16 quarters of training data. The
table shows RMSE relative to AR(1) on the same dates; below 1 beats AR.

| Indicator | Bridge, nowcast | Bridge, backcast | U-MIDAS, nowcast |
|---|---:|---:|---:|
| flights_gr | 0.61 | 0.58 | 0.72 |
| flights_athens | 0.61 | 0.56 | 0.71 |
| flights_islands | 0.61 | 0.58 | 0.71 |
| house_prices | 0.84 | 0.90 | 0.83 |
| deposits_nfc_stock | 0.85 | 0.90 | 0.86 |
| esi (existing) | 0.86 | 0.91 | 0.87 |
| ergani_hires (existing) | 0.87 | 0.90 | 0.92 |
| nights (existing) | 0.90 | 1.00 | 1.21 |
| spread_10y_de | 0.91 | 0.95 | 0.95 |
| deposits_hh_stock | 0.96 | 1.03 | 1.02 |
| air_pass (existing) | 0.98 | 0.93 | 1.16 |
| ip (existing) | 1.02 | 1.18 | 1.13 |

Flights are the best single indicator tested, by a wide margin. On the 16 quarters where they
can be scored (2022Q4-2026Q3), the flights bridge has a nowcast RMSE of 0.39pp, against 0.45pp
for ERGANI hires, 0.56pp for the ESI and 0.64pp for AR(1). Caveats: 16 quarters is a short
sample, and it includes the 2022-2023 tourism rebound. Public investment spending has too short
a history (2019-) to be scored reliably.

Full tables: `results/indicator_tests/single_indicator_scores.csv`.

## What this suggests for the model

- Equal-weight pooling hides a strong indicator. Weighting single-indicator models by their
  past accuracy (the next step already planned) would let flights count.
- A tourism block in the DFM (flights, nights, travel receipts) is worth trying rather than
  adding flights to the single common factor.
- The production pools require 24 quarters of training data, so flights enter the pool from
  about 2024Q3 targets. The live nowcast already uses them.
