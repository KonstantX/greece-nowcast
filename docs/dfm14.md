# Greek GDP nowcasting | DFM-14 research note

18 December 2026 · Data snapshot `581f63c`

**Keep DFM-14 as the research benchmark.** It had the lowest RMSE among
16 specifications varying panel size (14 or 19), factors (one or two)
and lag order (one through four). The margin was small. No extension has
yet demonstrated a reliable improvement across economic regimes.

## Evidence

We forecast seasonally adjusted real GDP growth quarter on quarter.
DFM-14 uses two common factors with separate AR(1) dynamics. Its monthly
inputs cover industrial production, retail volume, export volume, goods
imports, unemployment, five sector and consumer confidence balances,
overnight stays, electricity consumption, net ERGANI employment flows
and new passenger cars.

| Selected model | RMSE (percentage points) |
| --- | ---: |
| **DFM-14, two factors, one lag** | **0.344** |
| DFM-14, two factors, four lags | 0.347 |
| Best 19-series specification | 0.349 |
| Four sector-specific factors | 0.416 |
| Expenditure components with approximate GDP weights | 0.470 |
| DFM-14 plus flights, household deposits, sovereign spread and house prices | 0.327 |
| DFM-14 with rolling bias correction | 0.300 |

The first three rows come from the original grid. Later experiments
included screening 49 new indicators and testing direct annual growth
models with adjusted and unadjusted GDP. Annual models gave no clear
reason to change the quarterly target. The expenditure approach needs
better treatment of inventories and non-additive chain-linked volumes.

The four extra indicators helped in this sample. Bias correction also
helped recently, but raised RMSE from 0.610 to 0.630 in 2015–19.
A flight-based forecast average benefited from offsetting biases.
We set it aside because the incremental contribution of flights remains
uncertain. Repeated selection on 11 quarters makes small gains fragile.

## Reproduce the benchmark

Run `python -m scripts.dfm14` from the repository root with the project
dependencies. The script reproduces the first row only. Expected RMSE
is 0.3436, MAE 0.2718 and mean forecast minus actual +0.1555 pp.

The replay uses OECD first releases for 2024Q1–2026Q3. Each quarter has
eight equally weighted forecasts on the 15th, starting three months
before the quarter and ending two months after it. Backcasts use all
information available by that date. Monthly observations are revised
data masked by publication lags, so this is a pseudo-real-time test.
The 88 forecasts share only 11 outcomes.

## Next steps

1. Audit coverage, release delays, revisions and breaks by economic block.
   Inspect factor loadings and correlations. Remove one series and one
   block at a time to measure incremental value.
2. Compare monthly, annual and rolling three-month growth, survey levels
   and changes, and deflated monetary indicators. Test compact, medium
   and broad panels with predictor selection repeated inside each forecast origin.
3. Investigate gaps in real trade, services turnover, card spending,
   construction, payrolls and trading-partner demand. Check history,
   licensing and publication timing before integrating new sources.
4. Evaluate by horizon and regime across the debt crisis, recovery,
   pandemic stress period and reopening. Report bias, MAE, RMSE and
   uncertainty by quarter. Average only independently defensible models.
   Freeze choices before recording prospective forecasts from 2026Q4.
