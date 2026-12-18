# Public data downloaded by hand

Some public sources refuse automated downloads (the Bank of Greece website answers HTTP 403 to
scripts and cloud machines). Their data are saved here by hand and committed, with credit.

One CSV per series, named after its id in `data/processed/series_registry.csv`, with columns
`date,value` (date = first day of the month). Optional `<id>.meta` with source URL and
download date. Expected:

- `bog_travel_receipts.csv`: Bank of Greece, balance of payments, travel receipts, EUR mn
  (Statistics > External sector > Balance of payments > Travel services)

Licensed data (PMI) do NOT go here: they go in `data/external/`, which is git-ignored.
