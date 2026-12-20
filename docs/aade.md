# AADE archive and VAT test

The 20 December 2026 download contains 317 statistical documents. The three listing pages also linked the same general IT interoperability PDF. The downloader excludes that navigation item.

| Collection | Coverage at first download | Contents |
|---|---|---|
| [Budget execution](https://www.aade.gr/shediasmos-apologismos/statistika/stoiheia-ektelesis-proypologismoy-aade) | 119 monthly PDFs, January 2017 through November 2026 | AADE's own appropriations, commitments, payment orders and payments |
| [Tax revenue](https://www.aade.gr/shediasmos-apologismos/statistika/ektheseis-gia-tin-exelixi-kai-diakymansi-ton-forologikon-esodon) | 126 reports including annual reports, through May 2026 | State tax receipts including VAT by collection channel |
| [Administration KPIs](https://www.aade.gr/open-data-kpis) | 70 workbooks and two debt PDFs, through March 2026 | Tax administration, collection, arrears and refunds |

The [index](../data/raw/aade/files.csv) gives links, source hashes and first download dates. PDF text preserves columns. Original PDFs stay in the local cache. The existing double-click updater pushes to main. To keep review separate, run the Python downloader in a branch instead. The snapshot can be used without downloading again.

## VAT by collection channel

[Monthly data](../data/processed/aade_vat.csv) cover January 2019 through May 2026 in EUR million. Tax offices (11101) and customs (11102) are separate. Earlier reports have a different layout. Annual tables provide December as the residual after subtracting eleven monthly observations. The same calculation applies to prior-year comparisons. The parser checks the reported shares against each other and validates published comparisons against the preceding reports. A changed layout or material revision requires review.

For May 2026 tax offices collected 1,657.51 and customs 684.13. Their sum of 2,341.64 rounds to the Ministry of Finance's 2,342. Across 79 common observations, the median absolute difference is 0.37 million. Total collections overlap closely with existing budget VAT. The potentially new information is the split.

## Evaluation

Use the [vintage study environment](../results/dfm14_vintages/) from the repository root.

```sh
python -m scripts.aade_vat
python -m scripts.evaluate_aade_vat
```

The tax series are nominal annual log changes using comparisons printed in each report. At each forecast date a report is counted only after the end of its URL upload month, two to seven months after the reference month. This approximates release timing. The archive first-seen date is not a historical release date. No November 2026 tax receipt is inferred from agency spending.

All unobserved values stay missing. The existing estimator excludes monthly series with fewer than 36 usable observations after the COVID mask. The first eligible forecast is 15 October 2023. Before then, candidate histories coincide with the reconstructed benchmark, including for bias calibration. Each candidate uses its own recursive first-release adjustment. DFM-14, the live log and the production panel are unchanged.

[Forecasts](../results/aade_vat/forecasts.csv) and [scores](../results/aade_vat/scores.csv) use raw and confirmed for frozen DFM-14 and its correction. Expanded and expanded_bc are the matching reconstructed references. Office, customs and both add the respective VAT channels to the latter panel. The suffix _bc denotes correction. Outcomes are year (GDP after 12 months), actual (first OECD) and latest (December 2026). Active scores use every eligible dated forecast with an outcome. Complete scores require all eight horizons.

| Corrected model | RMSE, seven complete quarters | RMSE, all 63 eligible forecasts |
|---|---:|---:|
| Frozen DFM-14 | 0.260 | 0.272 |
| Reconstructed DFM-14 | 0.269 | 0.294 |
| Tax offices | 0.270 | 0.291 |
| Customs | 0.269 | 0.294 |
| Both | 0.270 | 0.286 |

These are percentage points against one-year GDP. The seven complete quarters span 2024Q1–2025Q3. Including partial quarters adds 2023Q3 and 2023Q4. Neither comparison supports a production change. The number of independent quarters is small.
