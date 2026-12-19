# Greece GDP nowcast

An open, real-time nowcast of Greek GDP growth. This repository holds the data layer: it
collects monthly and quarterly indicators for Greece as they are released, keeps every vintage,
and builds tidy panels for the model. First nowcast models and their pseudo-real-time backtest:
[docs/model_results.md](docs/model_results.md) (code in `nowcast_model/`). Unemployment rate
forecasts (nowcast to two years ahead, real-time backtest): [docs/unemployment.md](docs/unemployment.md)
(code in `unemp_model/`).

**Website: https://konstantx.github.io/greece-nowcast/** (headline indicators and release calendar).

## DFM-14 historical release study

The [December 2026 report](docs/dfm14_report/main.pdf) compares the frozen benchmark
with a replay using 3,657 additional historical observations. Against GDP measured a year
after first release, corrected RMSE was 0.694 percentage points for the benchmark and
0.695 for the replay. Some indicators still rely on publication lags.
See the [archive and its limitations](data/processed/vintages/) and
[results and reproduction instructions](results/dfm14_vintages/).

## What is collected

| Source | What | How often |
|---|---|---|
| Eurostat API | 55 series for Greece: quarterly national accounts, industry, retail, services, construction, labour, prices, trade, tourism, energy, EC business and consumer surveys, bond yields | On ELSTAT / EC release days |
| OECD revisions database | Monthly vintages of Greek GDP, its components, IP, retail, CPI, unemployment, employment back to 1999-2004 | Monthly edition |
| Ministry of Labour (ERGANI) | Private-sector hires, exits and net balance, parsed from the public monthly reports, 2001 to date | When a new report appears |
| ECB Data Portal (Bank of Greece data) | Bank credit to firms and households (stocks, flows, growth), new loans by purpose, deposits of households and firms, half-yearly card payments; Greek and German 10-year yields (spread) | Weekdays from the 25th to the 5th |
| IPTO / ADMIE | Daily electricity load: system, large industry (150 kV), Attica, 2011 to date | Mondays and Thursdays |
| ELSTAT (direct) | First registrations of cars and motorcycles | ELSTAT calendar |
| Ministry of Finance | State budget revenue (VAT, excise, income taxes) and public investment spending (Public Investment Budget, Recovery Fund), from the monthly bulletin | Ministry calendar (15th and 25th) |
| EUROCONTROL | Daily flights at 13 Greek airports (Athens, Thessaloniki, islands), 2016 to date | Mondays and Thursdays until last month is in |
| BIS (Bank of Greece index) | Residential property prices, nominal and real, quarterly from 1997 | Monday sweep |
| Google Trends | Search interest for labour, consumption and tourism terms | Monthly |
| European Commission (DG ECFIN) surveys, run by IOBE | Full business and consumer survey detail: every question, sub-sector and industrial grouping | End of each month |

Every series carries two flags in `data/processed/series_registry.csv`: **available** (can we
get it reliably) and **publishable** (may the raw data be in this public repository). Licensed
series such as the PMI are used only on a machine that has them (`data/external/`, never
committed); this repository and the public site then show only model outputs.

Full list with codes, coverage and caveats: [docs/data_sources.md](docs/data_sources.md),
[docs/ergani.md](docs/ergani.md), [docs/greek_indicators.md](docs/greek_indicators.md) (Greece-specific additions and how they test) and, for the planned news index, [docs/news_sentiment.md](docs/news_sentiment.md). Current series list: `data/processed/series_catalog.csv`.

## How updates are scheduled

Data are pulled by release calendar, not blindly every day.

- `calendar/releases.csv` lists every ELSTAT release for this year and next (parsed from
  ELSTAT's published calendar, 12:00 Athens time), the EC survey dates, and which of our
  datasets each release feeds. It is rebuilt on the 1st of each month
  (`.github/workflows/update-calendar.yml`), since ELSTAT occasionally moves dates.
- `.github/workflows/update-data.yml` wakes on weekdays at 11:30 UTC. Its first step reads the
  calendar and ends the job within seconds if no release is due. On a release day it asks
  Eurostat's table of contents whether the affected datasets have been updated (Eurostat picks
  up ELSTAT figures on the day or a few days later), downloads only those, and keeps looking
  for up to 10 days until the Greek data arrive.
- Mondays: a sweep checks every dataset for unscheduled updates and revisions, and the OECD
  database for a new monthly edition. Mondays and Thursdays: the ERGANI page is checked.
- The workflow commits only when something new was fetched. Each new file is tagged with the
  calendar release it carries in `data/raw/release_events.csv` (for news decomposition later).

## Storage

```
data/raw/eurostat/<YYYY-MM-DDTHHMM>/<dataset>.json.gz   raw Eurostat responses (gzipped JSON-stat)
data/raw/oecd/<YYYY-MM-DDTHHMM>/<series>.csv.gz         OECD revisions extracts
data/raw/manifest.csv                                    every download: URL, hashes, Eurostat update stamp, stored or not
data/raw/release_log.csv                                 first time each (series, period) was seen, with its value
data/raw/release_events.csv                              which calendar release each new file carries
data/raw/ergani/reports.csv, text_cache.zip, text/       ERGANI report index and extracted text
data/processed/                                          panels and tidy files for modelling
```

Raw files are stored only when their data change: each download is compared with the last
stored copy on a hash of the observations (Eurostat's own timestamp is ignored), so a vintage
folder contains only the datasets that changed that day. The data as of any date is the newest
stored copy of each dataset on or before it. Processed files are written byte-for-byte
reproducibly, so a run without new data changes nothing. The ERGANI reports themselves
(~380 MB of PDF and Word files) are not committed; their URLs and checksums are in
`reports.csv` and their text is what the parser reads.

## Run it yourself

```
pip install -r requirements.txt
python scripts/update_data.py                       # fetch everything, rebuild data/processed
python scripts/update_data.py --datasets sts_inpr_m # one Eurostat dataset
python scripts/update_data.py --process-only        # rebuild processed files only
python scripts/scheduled_update.py plan             # what the scheduler would fetch today
python scripts/build_calendar.py                    # rebuild the release calendar
```

Python 3.10+. Reading new ERGANI Word reports needs LibreOffice; PDFs need `pdftotext` or `pypdf`.

## Licence

Code: MIT ([LICENSE](LICENSE)). Data produced here: CC BY 4.0, with credit to the original
sources ([data/LICENSE.md](data/LICENSE.md)).

## Website

`site/` holds a static page (plain HTML/CSS/JS, charts with [Apache ECharts](https://echarts.apache.org/)).
`scripts/build_site.py` copies it to `_site/` and writes the data it shows
(`data/indicators.json`, `data/calendar.json`, `data/meta.json`). `.github/workflows/site.yml`
rebuilds and deploys it to GitHub Pages after every data or calendar update, on pushes that touch
the site or the data, and once a day.

- Headline indicators are listed in `INDICATORS` at the top of `scripts/build_site.py`: add an
  entry there to show another series. Release dates come from `calendar/releases.csv` by dataset
  (and, where several releases feed one dataset, by release name).
- A series marked `publishable = false` in `data/processed/series_catalog.csv` is never written
  to the site.
- Preview locally: `python scripts/build_site.py && python -m http.server -d _site`.
