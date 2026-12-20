# Card spending and VAT/e-invoicing data

18 December 2026

Greece publishes **no monthly card-spending series** and **no myDATA time series**. The closest
public substitutes are now in the pipeline:

| Source | What | Frequency, history | Lag | Available | Publishable |
|---|---|---|---|---|---|
| ELSTAT SBR07, *Evolution of turnover of enterprises* (`turn_*`) | Turnover that firms keeping double-entry books declare to AADE (VAT returns, myDATA e-books), total and by NACE section/division | Monthly from 2019-01, NSA, nominal | ~46 days | yes (Excel) | yes |
| ECB payment statistics PAY/PMC (`cards_*_q`) | Card payments by Greek-issued cards: total, domestic shops, online, abroad, and by merchant type (groceries, restaurants, fuel, hotels, clothing) | Quarterly from 2022Q1 | ~75 days | yes (ECB API) | yes |
| ECB PCP (`cards_value_h`, already in) | Card payments, value | Half-yearly from 2022 | ~120 days | yes | yes |
| Ministry of Finance bulletin (`budget_vat*`, already in) | VAT revenue, total, fuel, other | Monthly from 2019 | ~20 days | yes | yes |
| AADE revenue reports | Tax revenue by tax, incl. VAT | Monthly PDFs | 2–7 months in the VAT sample | [PC archive](aade.md) | yes |
| AADE KPI workbooks | Monthly administration KPIs | Monthly xlsx, 2013– | months; latest March 2026 | manual | yes |
| AADE myDATA statistics page | Live counters only | none | — | no | — |
| DIAS / IRIS | Interbank and instant payments | Annual press releases | — | no | — |
| Banks, card acquirers | Monthly card spending | — | — | licence (data agreement) | outputs only |

All entries are in `data/processed/series_registry.csv`.

## ELSTAT turnover

* `nowcast_data/elstat_turnover.py` reads both Excel files of every release since April 2022
  (54 releases). `data/raw/elstat_turnover/releases_long.csv` keeps each release's new or
  revised figures, so real-time vintages can be rebuilt. Each January the business register is
  updated, and the whole history is revised.
* Fifteen panel series: the total; sections C, F, G, H, I, J, M, N, R; and divisions 45, 46, 47,
  55, 56. In thousand euro, NSA, nominal. The models use the y/y change.
* It runs on ELSTAT's calendar like the vehicle licences. The calendar rows *Evolution of
  turnover of enterprises* are now tagged `elstat_turnover`.

## Does it help the nowcast? Not yet measurable

* After the 12-month transformation and the pandemic mask there are only about 20 usable
  quarters. That is below the 24 that bridge and U-MIDAS models need, and the DFM accepts the
  series only from mid-2024.
* Added to DFM-14 (2024Q1–2026Q3, 11 quarters), the total raises RMSE from 0.344 to 0.355.
  Adding retail and accommodation/food as well raises it to 0.413.
* Over 2022–2026 its y/y growth tracks GDP y/y closely (correlation 0.87–0.92 for total, trade,
  and accommodation/food, against 0.23 for the retail volume index). That correlation comes
  almost entirely from the 2022 rebound, however: from 2023 on it is between −0.4 and +0.2.
* Quarterly card payments have 15 usable y/y quarters, and their correlation with GDP y/y is
  0.35.

Both sources are worth collecting now so that their real-time record builds up. They should be
re-tested when the turnover series has about 24 post-pandemic quarters (2027–28).
