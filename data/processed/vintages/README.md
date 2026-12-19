# Historical monthly releases for the DFM-14 study

The 18 December 2026 archive adds 3,657 observations for eight of the fourteen indicators. The [evaluation](../../../results/dfm14_vintages/) reads the committed CSV directly. No download is needed for estimation.

## Release table

Each row in `releases.csv` is unique by series, availability date (`date`) and reference month (`period`). The value is a level, net flow or confidence balance. Select the most recent row dated on or before the forecast date for each series and period, then transform. A comparative figure printed in a later bulletin cannot enter earlier forecasts.

| Series | Source | Reports | Rows | Timing |
|---|---|---:|---:|---|
| veh_pcars_new | ELSTAT new passenger cars | 155 | 465 | Printed dates |
| nights | ELSTAT overnight stays | 37 | 74 | Printed dates |
| ergani_balance | ERGANI Table I | 149 | 298 | Assumed 49 days after month-end |
| conf_ind, conf_serv, conf_cons, conf_retail, conf_constr | European Commission survey annexes | 47 | 2,820 | 28 printed dates and 19 assumed month-ends |

For ELSTAT and Commission rows, join `source` to `name` in the car, tour or survey manifest for the original URL and SHA-256. ERGANI uses the report filename from [the existing extraction](../ergani_releases_long.csv) and [report inventory](../../raw/ergani/reports.csv). The car extraction uses [published comparisons](../../raw/elstat_vehicles/releases_long.csv) where available and reads the remaining observations from the PDF tables. The timing field distinguishes printed dates from estimates.

## Optional source verification

From the repository root, install the Python dependencies described in the [evaluation guide](../../../results/dfm14_vintages/) and put `pdftotext` on PATH. The verification used Poppler 25.02.0. Then run

```sh
python -m scripts.build_vintages --check
```

This downloads 239 PDFs into ignored `outputs/vintage_pdfs/`, checks their hashes and compares every rebuilt row with the committed table. Use `--cache PATH --offline` to read existing files named after the manifest keys with a .pdf extension. Servers can rate-limit access. Retry with the same cache. A changed file fails verification. Investigate it before changing a manifest. Omit `--check` to regenerate the table.

The archive is specific to this research cutoff. Extending it requires reviewing new bulletin layouts, dates, manifests and the script cutoff. Do not silently substitute revised editions. Neither this table nor the replay provides a complete real-time history of all fourteen indicators.
