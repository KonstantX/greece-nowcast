# DFM-14 with government spending and inventory indicators (internal experiment)

Question: do budget spending and survey stocks fix the 2023 misses (2023Q1 forecast about +0.7 vs
first release −0.06; 2023Q3 about +0.9 vs +0.02)? Script: `scripts/gov_inventory.py`; outputs
`results/gov_inventory/`. Nothing in the live log or site changes.

## Set-up

Same replay as the release-archive study (`expanded`: archived first releases where available,
lagged latest data otherwise; GDP from OECD editions; 128 forecast dates, 2015Q1–2026Q3 ex
2020–21). The baseline reproduces that study's forecasts to 5e-9. Added inputs:

| Input | Source | Timing |
|---|---|---|
| gov_cons: wages + purchases of goods and services | MoF budget bulletins, cash, y/y of 3-month sums | each month as first published (preliminary +15 days, final +25 days) |
| gov_inv: PDE + RRF spending | same | same |
| stk_ind: industry stocks of finished products (sign reversed) | EC survey INDU.EL.TOT.4 | latest values, 2 days before month-end (no archive) |
| stk_ret: retail stocks (sign reversed) | EC survey RETA.EL.TOT.2 | same |

Budget data start in 2019; with COVID masked they enter from about 2022 (at least 18
observations instead of 36). Goods imports are already in DFM-14.

## Results (RMSE, pp)

| Model | First release 2015–26 | 2022–26 | 2023 | 2024–26 | One-year GDP 2015–25 | 2022–25 | 2023 | 2024–25 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DFM-14, corrected | 0.613 | 0.625 | 0.796 | 0.302 | 0.695 | 0.491 | 0.656 | 0.269 |
| + government, corrected | 0.611 | 0.623 | 0.763 | 0.314 | 0.694 | 0.485 | 0.630 | 0.271 |
| + PDE/RRF only, corrected | 0.613 | 0.627 | 0.784 | 0.314 | 0.695 | 0.489 | 0.643 | 0.276 |
| + stocks, corrected | 0.614 | 0.621 | 0.748 | 0.331 | 0.697 | 0.491 | 0.628 | 0.286 |
| + both, corrected | 0.612 | 0.618 | 0.729 | 0.333 | 0.695 | 0.486 | 0.612 | 0.285 |
| DFM-14, raw | 0.619 | 0.637 | 0.775 | 0.358 | 0.700 | 0.505 | 0.617 | 0.362 |
| + government, raw | 0.612 | 0.623 | 0.726 | 0.347 | 0.694 | 0.486 | 0.578 | 0.335 |
| + stocks, raw | 0.644 | 0.681 | 0.854 | 0.429 | 0.717 | 0.554 | 0.700 | 0.409 |

* Without correction, the government block helps a little and significantly (2022–26 MSE
  difference interval −0.040 to 0.000) because it lowers the upward bias. Once the bias
  correction is applied, the gain is gone (0.623 vs 0.625, n.s.) and 2024–26 is significantly
  worse (0.314 vs 0.302).
* Survey stocks raise the upward bias and worsen raw forecasts; corrected they tie.
* 2023 is not fixed. Average 2023Q1 forecasts: DFM-14 corrected 0.73, + government 0.67, + both
  0.77, against −0.06. 2023Q3: 0.99, 0.95, 0.86 against +0.02. Cash spending moves too little and
  survey stocks do not track the inventory unwinding in national accounts.

Conclusion: keep DFM-14 corrected unchanged.
