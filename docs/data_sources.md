# Data sources for the Greek GDP nowcast

First vintage: 2026-12-18. Code: `nowcast_data/` (see the README). Series list with codes and
coverage: `data/processed/series_catalog.csv`.

## Eurostat series (55, all with data)

Lag = assumed days from end of reference period to first availability for Greece. To be
replaced by measured lags from `data/raw/release_log.csv` after a few months of runs.

| Block | Series (id) | Freq | Sample | Lag |
|---|---|---|---|---|
| Target | Real GDP SCA (`gdp`), NSA, nominal | Q | 1995Q1-2026Q3 | 65 |
| Expenditure | Household and government consumption, GFCF, exports, imports | Q | 1995Q1-2026Q3 | 65 |
| Output | GVA total, industry, construction, trade-transport-accommodation | Q | 1995Q1-2026Q3 | 65 |
| Labour (NA) | Hours worked (`hours_na`; Eurostat has hours, not persons, for EL recent quarters) | Q | 1995Q1-2026Q3 | 65 |
| Labour (LFS) | Employment 15-74 | Q | 2009Q1-2026Q3 | 75 |
| Labour costs | Labour cost index, wages and salaries per hour, B-S, NSA (`wages_lci`, lc_lci_r2_q) | Q | 2000Q1-2026Q3 | 75 |
| Labour demand | Job vacancy rate, NACE Rev. 2.1 B-T, SA (`vacancy_rate`, jvs_q_r21; jvs_q_nace2 ended 2025Q4) | Q | 2014Q1-2026Q3 | 75 |
| Fiscal | General government total expenditure | Q | 1999Q1-2026Q2 | 110 |
| Services | Turnover in value: transport, accommodation and food, ICT | Q | 2000Q1-2026Q3 | 75 |
| Construction | Construction production | Q | 2000Q1-2026Q2 | 75 |
| Industry | IP total, manufacturing, energy, capital goods | M | 2000-01 to 2026-10 | 40 |
| Industry | Manufacturing turnover; producer prices | M | to 2026-09 / 2026-10 | 60 / 30 |
| Retail | Retail volume ex fuel, food; motor trade (from 2021) | M | to 2026-09 | 58 |
| Construction | Residential building permits (m2) | M | 2001-01 to 2026-08 | 100 |
| Labour | Unemployment rate, total and youth | M | 1998-04 to 2026-10 | 35 |
| Prices | HICP total, core, energy (new COICOP 2018 dataset) | M | 1996-01 to 2026-11 | 17 |
| Trade | Goods exports/imports (EUR, SA), export volume, capital goods import volume | M | 2002-01 to 2026-10 | 45 |
| Tourism | Nights spent (total, non-residents), arrivals | M | 1994 to 2026-09 | 60 |
| Transport | Air passengers | M | 1998-01 to 2026-04 | 90 |
| Energy | Electricity and gas consumption | M | 2008-01 to 2026-10 | 45 |
| Surveys | ESI, industry, services, consumer, retail, construction confidence, EEI, consumer major purchases | M | 1982 to 2026-11 | -2 |
| Financial | 10-year bond yield | M | 1992-09 to 2026-11 | 5 |

## OECD revisions database (real-time vintages)

Dataflow `OECD.SDD.STES/DSD_STES_REVISIONS@DF_STES_REVISIONS`. Each monthly edition is a
full vintage. For Greece:

| Series | Editions | Notes |
|---|---|---|
| Real GDP, nominal GDP, household and government consumption, exports, imports | 2004-04 to 2026-12 (257) | No new SA quarters in editions 2011-11 to 2013-07, no editions 2013-08 to 2014-11 (ELSTAT had suspended SA quarterly accounts). Levels rounded to EUR 0.1bn in 2010-2018 editions, so first-release q/q growth then is only accurate to about 0.2 pp |
| Industrial production, retail volume, CPI, goods exports/imports | 1999-02 to 2026-12 (335) | Complete |
| Unemployment rate | 2002-12 to 2026-12 | |
| Employment | 2003-11 to 2026-12 (quarterly) | |

First look at GDP revisions (quarters 2005-2025 with at least 12 months of later editions):
mean absolute revision of q/q growth from first release to today is 1.0 pp, and 0.5 pp after
the first year; correlation of first release with latest is 0.81. Greek GDP revisions are large,
so the backtest target choice matters.

## ERGANI (Ministry of Labour monthly reports)

Private-sector employee flows from the public monthly reports, parsed from the PDF/Word
files (details, definitions and breaks:
`docs/ergani.md`). File: `data/processed/ergani_monthly.csv`; also in `panel_monthly.csv`
as `ergani_*`.

| Series | Freq | Sample | Lag |
|---|---|---|---|
| Hires, exits (dismissals and fixed-term ends; voluntary), net balance | M | 2012-03 to 2026-09 | 30-60 |
| Net balance, long history (DYPA before March 2013) | M | 2001-01 to 2026-09 | 30-60 |
| Hires by contract: full-time, part-time, rotating | M | 2013-03 to 2026-09 | 30-60 |
| Conversions of full-time contracts to part-time / rotating | M | 2013-07 to 2026-09 | 30-60 |

Never revised so far; break on 16 Feb 2026 (ERGANI II forms). NSA.

## Other sources (added 2026-12-18)

Every series, old and new, is listed with its `available` / `publishable` flags, assumed lag
and release rule in `data/processed/series_registry.csv` (built by `nowcast_data/registry.py`).

| Source (module) | Series | Freq | From | Lag (days) | Release rule |
|---|---|---|---|---|---|
| ECB Data Portal, Bank of Greece data (`ecb.py`) | Loans to NFCs and households: stock, transactions, annual growth; consumer and housing credit growth; new loans to firms, consumer, housing, sole proprietors | M | 2003 (new loans 2010) | 28 / 35 | ECB monetary developments (~28 days), MIR (~35 days) |
| ECB Data Portal, Bank of Greece data (`ecb.py`) | Deposits of households and of non-financial corporations, stocks | M | 2003 | 28 | ECB monetary developments |
| ECB long-term interest rates (`ecb.py`) | Greek and German 10-year benchmark yields, monthly averages; `spread_10y_de` = Greek minus German | M | 1992 (Greece) | 5 | First days of the next month |
| ECB payment statistics (`ecb.py`) | Value of card payments (`cards_value_h`) | H | 2022 | ~120 | Half-yearly |
| IPTO/ADMIE daily files (`ipto.py`) | Net system load, 150 kV (large industry) load, Attica load; daily, monthly sums in the panel | D | 2011-01-01 | 1 | Next morning ~06:05 |
| ELSTAT SME24 press release (`elstat_vehicles.py`) | First registrations: passenger cars (total/new/used), road motor cars, motorcycles | M | 2012 | ~13 | ELSTAT calendar |
| Ministry of Finance bulletin (`mof_budget.py`) | Net revenue, taxes, VAT (total, fuel, other goods and services), energy excise, vehicle registration tax, personal and corporate income tax; spending of the Public Investment Budget (`budget_exp_pib`, Table 1 item XI), of the Recovery and Resilience Facility (`budget_exp_rrf`, item XII) and their sum (`budget_exp_invest`) | M | 2020 (2019 via restatements) | 15 / 25 | Ministry calendar: preliminary ~15th, final ~25th |
| EUROCONTROL airport traffic (`eurocontrol.py`) | Daily IFR arrivals plus departures at 13 Greek airports; monthly sums for all (`flights_gr`), Athens (`flights_athens`) and the 11 island and regional airports (`flights_islands`) | D | 2016 | ~15 | Yearly CSV refreshed early each month |
| Ministry of Migration legal migration annex (`golden_visa.py`) | Golden visa: initial applications by month of filing (`gv_applications`), initial permits issued by month of decision (`gv_issued`) | M | 2021-03 | ~35 | Monthly PDF annex, no fixed date |
| Ember wholesale electricity prices (`ember.py`) | Day-ahead price for Greece (HEnEx via ENTSO-E), EUR/MWh; monthly mean `elec_price` | D | 2015 | 1 | Daily CSV |
| Bank of Greece monthly BoP (`bog_bop.py`) | Travel, transport, other services receipts and payments; goods excl. oil and ships; EU transfers to government (current and capital); FDI liabilities | M | 2002 | ~52 | Manual: `scripts/update_bog.cmd` |
| DYPA registered unemployment (`dypa.py`) | Registered unemployed (total, 12+ months), benefit recipients (total, seasonal tourism workers) | M | as published on dypa.gov.gr | ~22 | Manual: `scripts/update_dypa.cmd` |
| Eurostat `tour_ce_omn12` (`derived.py`) | Nights at short-stay accommodation booked via platforms, all and foreign guests | M | 2018 | ~150 | Eurostat batches |
| Derived real series (`derived.py`) | Deflated services exports, VAT, taxes, public investment, manufacturing turnover, goods exports; quarterly accommodation/food and transport turnover | M/Q | as inputs | as inputs | With inputs |
| BIS selected property prices, Bank of Greece index (`bis.py`) | Residential property prices (flats), nominal and real, 2010=100 (`house_prices`, `house_prices_real`) | Q | 1997 | ~90 (BoG ~55) | BIS quarterly update; Monday sweep |
| Eurostat `nrg_cb_oilm` | Oil products, gasoline, diesel deliveries | M | 2013 | ~70 | Monday sweep |
| Eurostat `bop_c6_m` (Bank of Greece BoP) | Services exports, goods exports, current account | M | 2002 | ~50 | Monday sweep |
| Google Trends (`gtrends.py`) | 10 search terms: labour, consumption, tourism demand | M | 2004 | 0 | Monthly |
| European Commission business and consumer surveys, run in Greece by IOBE (`ecfin_bcs.py`) | All ~575 Greek series: every question by sector, industry by main industrial grouping and NACE division, services, retail and construction sub-sectors, consumer questions. 27 go into the panel as `bcs_*` | M | 1985 (sub-sectors later) | -2 | DG ECFIN release, second-to-last working day of the month |

Caveats:
- IPTO load is measured on the transmission system, so it falls as rooftop solar grows: use
  year-on-year changes and weather adjustment. Files are provisional SCADA data.
- Budget revenue is cash-based: deadlines and instalment schedules move receipts between
  months. Preliminary bulletins carry only net revenue and total taxes.
- Vehicle licences in December releases come from the text (the tables are merged in that
  layout), so passenger-car detail is missing for some Decembers.
- The survey results appear first in the Commission's files (end of the reference month), then
  on Eurostat (headline confidence indicators, already in the catalog), then in IOBE's bulletin
  early the next month. IOBE's economic climate index and consumer confidence are the
  Commission's figures; its sector "business expectations" indices (2000-2010=100) are
  rescaled Commission confidence balances. So the bulletin is not fetched. Seasonal adjustment
  revises past values, so each release is kept (`data/raw/ecfin_bcs/<YYYY-MM>.csv.gz`).
- Public investment spending is cash-based and lumpy (December peaks, Recovery Fund payment
  waves); the bulletins we can find start in 2019, so this series is too short to be scored in the
  backtest yet. Bulletins from 2014-2016 exist but 2017-2019 are missing from the ministry's site.
- Greece is not in Eurostat's house price index or the ECB's property price tables; the BIS
  copy of the Bank of Greece index is the only open machine-readable source. Quarters sit in
  the last month of the quarter in the monthly panel; the model carries them forward.
- EUROCONTROL counts flights, not passengers; it moves with seat capacity, so a load-factor
  change in a season is missed. Only complete months enter the panel.
- Google Trends indices are sampled by Google and shift slightly between downloads; each
  monthly download is kept.

## Not automated

| Series | Why | What we do |
|---|---|---|
| Bank of Greece monthly balance of payments (travel, transport, other services, EU transfers, FDI) | bankofgreece.gr refuses cloud machines (HTTP 403) | `scripts/update_bog.cmd` (double-click on a PC) saves the Excel to `data/manual/bog_bop_monthly.xlsx`; `bog_bop.py` reads 11 series from 2002 |
| DYPA monthly registered unemployment | dypa.gov.gr refuses cloud machines | `scripts/update_dypa.cmd` (double-click on a PC) pushes the text of each press release to `data/raw/dypa/text`; `dypa.py` reads it |
| Monthly card spending | No official monthly series for Greece (only half-yearly ECB payment statistics) | Would need an agreement with banks, DIAS or AADE (e-receipts) |
| PMI (HCOB/S&P Global Greece Manufacturing) | Licensed | Put it in `data/external/pmi_manuf.csv` on the machine that runs the model; never committed; the site shows only outputs. No services PMI exists for Greece. Optional: the Commission/IOBE surveys cover the same ground |
| Greek news sentiment | To be built | Scoped in [news_sentiment.md](news_sentiment.md) |
| Services turnover in volume | Greece reports value only | Deflate with HICP services if needed |

Eurostat does not keep its own vintages; our own archive starts 2026-12-18.
