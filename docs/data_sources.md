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

## Not on Eurostat / still missing

- Card spending and payments (Bank of Greece / DIAS), bank credit and deposits (BoG, ECB).
- PMI (S&P Global; licensed, cannot be published here).
- ELSTAT-only releases: building activity counts, monthly turnover by sector in detail,
  tax revenue (Ministry of Finance), VAT receipts.
- Services turnover in volume (Greece reports value only).
- High-frequency: electricity load from ADMIE/IPTO (daily), Google Trends, road tolls.
- Eurostat does not keep its own vintages; our own archive starts 2026-12-18.
