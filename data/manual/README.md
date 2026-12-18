# Public data downloaded by hand

Some public sources refuse automated downloads (the Bank of Greece website answers HTTP 403 to
scripts and cloud machines). Their data are saved here by hand and committed, with credit.

- `bog_bop_monthly.xlsx`: Bank of Greece, "Balance of payments: monthly data"
  (https://www.bankofgreece.gr/en/statistics/external-sector/balance-of-payments/main-components),
  saved as downloaded by `scripts/update_bog.cmd` (double-click on a Windows PC: downloads and pushes it)
  and read by `nowcast_data/bog_bop.py`: travel, transport and other services receipts, EU
  transfers, FDI inflows and more (`bop_*` columns).

Other hand-downloaded series: one CSV per series, named after its id in
`data/processed/series_registry.csv`, with columns `date,value` (date = first day of the month).

Licensed data (PMI) do NOT go here: they go in `data/external/`, which is git-ignored.
