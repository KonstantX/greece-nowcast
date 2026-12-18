# ERGANI: private-sector employee flows

Code: `nowcast_data/ergani.py`, run by `scripts/update_data.py`.

## Source used: the public monthly reports

The Ministry of Labour publishes one report a month on
https://ypergasias.gov.gr/apascholisi/ektheseis-p-s-ergani/ ("Ροές μισθωτής απασχόλησης στον
ιδιωτικό τομέα"). The page links 152 monthly reports, March 2013 to September 2026: PDFs to
early 2023, Word (.doc/.docx) since. All are stored as published in `data/raw/ergani/reports/`,
with `data/raw/ergani/reports.csv` (URL, label on the page, sha256, download time).

Coverage and timing:

- Reports appear 1 to 2 months after the reference month (upload folder on the site, 2021 on:
  1 month in 37 cases, 2 months in 21, 3 to 4 months in 9). September 2026 is the latest;
  October 2026 is not out yet (2026-12-18).
- Headline flows are **never revised**: in all 126 months that a later report repeats, the
  figure equals the first release. So the reports are their own real-time archive and the
  only real-time issue is the publication lag.
- One source error: the October 2020 report shows October 2018 as "October 2019" in its
  comparison column. The code detects such copies and keeps the first release.
- 14 months have no readable report of their own: 2013-03 and 2013-04 (older press-release
  format), 2014-11 (file without a text layer), and 2014-06 to 2014-10, 2015-11, 2016-09,
  2016-11, 2017-03, 2017-07, 2017-10, which the page links to another month's file. They are
  filled from the report a year later (same-month column), 2015-11 from year-to-date
  differences and 2014-11 from Table IV hires and the Table II balance (`flows_source`).

## What is extracted (national, private sector, number of jobs, not seasonally adjusted)

| Column in `ergani_monthly.csv` | Report table | From |
|---|---|---|
| `hires` | I | 2012-03 (2012 via the year-later column) |
| `exits` = `exits_dismissal_fixed_term` + `exits_voluntary` | I | 2012-03 |
| `balance` = hires - exits | I, and II before 2012 | 2001-01 (before March 2013: DYPA manual filings, as quoted in Table II) |
| `hires_full_time`, `hires_part_time`, `hires_rotating` | IV | 2013-03 |
| `conv_full_to_part`, `conv_full_to_rotating_agreed`, `conv_full_to_rotating_unilateral` | VI | 2013-07, a few gaps |
| `flows_source`, `balance_source` | | which table each value came from |
| `<var>_first`, `<var>_revised` | I | own report vs the report a year later (identical so far) |

Checks run on every build: hires - exits = balance, the two exit types add up to exits, the
contract types add up to hires, no month missing from March 2013. Annual sums equal the
annual balances the Ministry quotes (e.g. 2023: 116,649; 2025: 77,074). The ERGANI columns
also go into `panel_monthly.csv` as `ergani_*`.

`data/processed/ergani_releases_long.csv` keeps every number from every report
(report_period, uploaded_month, period, variable, value, table), for real-time work.

Not extracted (in the reports, could be added): balance by region and regional unit, by sex
and age, top and bottom 5 NACE codes and occupations, daily flows of the month (Table V),
company-level agreements, late manual filings at DYPA (Table XV, a few hundred jobs a month).

## Definitions and breaks

- Hires: form E3 announcements. Exits: E5 voluntary, E6 dismissal of open-ended contracts
  (with or without notice), E7 end of fixed-term contract.
- **Break, 16 Feb 2026: ERGANI II.** From then on, hires are "start of hiring" declarations
  (plus hires for lending, temporary-work agencies only) and exits are a longer list of
  declarations (voluntary exit, retirement, death, dismissal with/without notice, end of
  fixed-term, end of probation...). The report maps old forms to new ones. Watch levels
  from March 2026.
- Before March 2013 flows were filed on paper (DYPA/OAED); only the balance is available here.
- 2020-2021: employees in suspension (anastoli) are not exits.
- Flows are strongly seasonal (tourism: big positive April-May, negative October-November).

## Cross-check

The series built from the public reports were checked month by month against two independent
tabulations of the same ERGANI flows (2012-2026) and matched exactly.

## Refreshing

`python scripts/update_data.py` checks the Ministry page and downloads reports not yet in
`reports.csv`, then re-parses everything (`--no-ergani` skips the check, `--process-only`
only re-parses). The scheduled workflow checks the page on Mondays and Thursdays.

Text from each report is what the parser reads, so it is committed and the binary reports are
not: `data/raw/ergani/text_cache.zip` holds the text of the reports stored on 2026-12-18 and
`data/raw/ergani/text/` the text of later ones. Re-parsing therefore needs no report files.
New reports are Word .doc files: converting them needs LibreOffice (`soffice`; installed by the
workflow only when a new .doc report arrives) or Microsoft Word with `pywin32`. PDFs need
`pdftotext` or `pypdf`. The page or report layout may change; the build prints parse problems
and failed checks.
