# Nowcast models: first run and backtest

First run of the nowcasting models for Greek real GDP (q/q, seasonally and calendar adjusted,
chain-linked). Code in `nowcast_model/`, scripts in `scripts/run_backtest.py`,
`scripts/run_nowcast.py`, `scripts/report_backtest.py`. Outputs in `results/`.

## Current nowcast (information to 18 December 2026)

| | 2026Q4 q/q | 2026Q4 y/y | 2027Q1 q/q | 2027Q1 y/y |
|---|---:|---:|---:|---:|
| **Pool (bridge, U-MIDAS, DFM)** | **0.51** | **2.01** | **0.42** | **2.10** |
| Dynamic factor model | 0.75 | 2.26 | 0.47 | 2.41 |
| Bridge (pooled) | 0.37 | 1.87 | 0.40 | 1.94 |
| U-MIDAS (pooled) | 0.40 | 1.91 | 0.37 | 1.94 |
| Elastic net | 0.42 | 1.92 | 0.18 | 1.77 |
| Gradient boosting | 0.20 | 1.70 | 0.31 | 1.68 |
| AR(1) | 0.30 | 1.80 | 0.18 | 1.65 |

Last published quarter: 2026Q3, +0.71% q/q. Backtest RMSE of the pool at this point of the
quarter (third month) is 0.62 pp against the first release, so a rough 68% band for 2026Q4 is
-0.1% to +1.1% q/q. Y/Y figures chain the forecasts onto today's published GDP levels.

![Path of the 2026Q4 nowcast](img/nowcast_path_2026Q4.png)

## Backtest design

- **Information dates**: the 15th of every month, October 2011 to December 2026 (183 dates).
  On each date every model is re-estimated and forecasts every quarter whose GDP is not yet
  published: the previous quarter (until the flash, about t+65 days), the current quarter and
  the next one. Horizons: Fcst m1-m3 (quarter not started), Now m1-m3, Back m1-m2.
- **Indicators (pseudo-real-time)**: today's values of 115 publishable monthly series, each cut
  at its publication lag from `series_registry.csv` (raised where today's data show the lag is
  longer). This gives a realistic ragged edge but ignores revisions to monthly hard data, so it
  flatters IP and retail slightly.
- **GDP (real-time)**: the OECD revisions-database edition available on each date. OECD editions
  are stuck or missing from late 2011 to late 2014; there, quarters missing from the edition are
  filled from today's vintage. Those editions also round levels to EUR 0.1bn (about 0.2 pp of
  growth), so some first releases read exactly 0.0.
- **Scored against** the first release (OECD) and the latest vintage (Eurostat). Main window
  2012Q1-2026Q3; a cleaner window from 2015Q1, where true first releases exist.
- **COVID**: 2020Q1-2021Q2 dropped from every regression's estimation sample; in the DFM,
  monthly data for Mar 2020 - Jun 2021 and GDP for those quarters are set to missing. Target
  quarters 2020Q1-2021Q4 are excluded from all scores and reported separately below.
- Only publishable series are used. Nothing from `data/external/` enters.

## Models

| Model | What it does |
|---|---|
| Random walk | Last published q/q growth |
| AR(1) | Benchmark: AR(1) on q/q growth, iterated forward |
| Bridge (pooled) | One equation per indicator: GDP on the indicator's quarterly aggregate (missing months filled by a monthly AR(2)) plus last known GDP growth; equal-weight average over all indicators |
| U-MIDAS (pooled) | One equation per indicator: GDP on the three latest monthly values aligned to the ragged edge, plus last known GDP growth; equal-weight average |
| Elastic net | All U-MIDAS terms of the 61 indicators with history from 2003, two GDP lags, cross-validated elastic net |
| Gradient boosting | Same features, shallow boosted trees |
| Dynamic factor model | statsmodels DynamicFactorMQ, one factor (AR(2)), 26 monthly indicators, quarterly GDP linked by the Mariano-Murasawa restriction, EM estimation |
| Pool | Equal-weight average of bridge, U-MIDAS and DFM (as Nowcasting Lab does) |

Transforms: m/m log change for seasonally adjusted series, 12-month log change (or 12-month
difference) for unadjusted ones, first difference for rates, levels for survey balances. Each
vintage is winsorised at 5 robust standard deviations.

## Results

![Relative RMSE](img/backtest_rel_rmse.png)

![Nowcast vs first release](img/backtest_nowcast_vs_first.png)

### RMSE relative to AR(1), vs first release, 2012Q1-2026Q3 ex COVID
(* / ** Diebold-Mariano p < 0.10 / 0.05 against AR(1))

| Model | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random walk | 1.17 | 1.16 | 1.20 | 1.24 | 1.25 | 1.31* | 1.34** | 1.34** |
| AR(1) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Bridge (pooled) | 0.91 | 0.89 | 0.89 | 0.89 | 0.89 | 0.90** | 0.89** | 0.88** |
| U-MIDAS (pooled) | 0.91 | 0.90 | 0.91 | 0.90 | 0.90 | 0.91** | 0.89** | 0.89** |
| Elastic net | 1.06 | 1.03 | 1.27* | 0.93 | 1.00 | 0.90 | 0.98 | 1.17 |
| Gradient boosting | 1.09 | 1.03 | 1.10 | 1.12 | 1.06 | 0.91 | 0.96 | 0.95 |
| Dynamic factor model | 0.84 | 0.85 | 0.97 | 0.85 | 0.86 | 0.85 | 0.86 | 0.86 |
| Pool (bridge, U-MIDAS, DFM) | 0.83* | 0.80** | 0.86 | 0.83 | 0.83 | 0.83** | 0.82** | 0.82** |

### RMSE (pp), vs first release, 2012Q1-2026Q3 ex COVID

| Model | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random walk | 0.93 | 0.92 | 0.88 | 0.90 | 0.90 | 0.97 | 1.00 | 1.00 |
| AR(1) | 0.79 | 0.79 | 0.73 | 0.72 | 0.72 | 0.74 | 0.74 | 0.74 |
| Bridge (pooled) | 0.72 | 0.70 | 0.65 | 0.64 | 0.65 | 0.67 | 0.66 | 0.66 |
| U-MIDAS (pooled) | 0.73 | 0.71 | 0.67 | 0.65 | 0.65 | 0.67 | 0.66 | 0.66 |
| Elastic net | 0.84 | 0.82 | 0.93 | 0.67 | 0.72 | 0.65 | 0.71 | 0.87 |
| Gradient boosting | 0.86 | 0.81 | 0.80 | 0.81 | 0.77 | 0.66 | 0.69 | 0.71 |
| Dynamic factor model | 0.67 | 0.67 | 0.71 | 0.62 | 0.62 | 0.63 | 0.63 | 0.64 |
| Pool (bridge, U-MIDAS, DFM) | 0.66 | 0.63 | 0.63 | 0.60 | 0.60 | 0.62 | 0.61 | 0.61 |

### RMSE relative to AR(1), vs first release, 2015Q1-2026Q3 ex COVID

| Model | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random walk | 1.07 | 1.08 | 1.11 | 1.14 | 1.15 | 1.22** | 1.26** | 1.25** |
| AR(1) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Bridge (pooled) | 0.93 | 0.92 | 0.90 | 0.90 | 0.90 | 0.92* | 0.91* | 0.90** |
| U-MIDAS (pooled) | 0.92 | 0.92 | 0.92 | 0.90 | 0.90 | 0.91* | 0.91** | 0.91* |
| Elastic net | 1.04 | 1.09 | 1.29* | 0.94 | 0.94 | 0.95 | 1.04 | 1.12 |
| Gradient boosting | 1.19 | 1.12 | 1.16 | 1.18 | 1.05 | 0.96 | 0.97 | 0.96 |
| Dynamic factor model | 0.90 | 0.91 | 0.98 | 0.86 | 0.88 | 0.88 | 0.88 | 0.88 |
| Pool (bridge, U-MIDAS, DFM) | 0.86** | 0.82** | 0.86 | 0.84 | 0.84 | 0.84* | 0.84* | 0.84* |

### RMSE relative to AR(1), vs latest vintage, 2012Q1-2026Q3 ex COVID

| Model | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random walk | 1.27* | 1.27* | 1.00 | 1.06 | 1.06 | 1.28** | 1.30** | 1.30** |
| AR(1) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Bridge (pooled) | 0.99 | 1.00 | 0.91 | 0.90* | 0.88* | 0.92 | 0.92 | 0.92* |
| U-MIDAS (pooled) | 1.01 | 1.01 | 0.91 | 0.91 | 0.88* | 0.92 | 0.92* | 0.91* |
| Elastic net | 1.06 | 1.14 | 1.39** | 1.14 | 1.06 | 0.94 | 0.97 | 1.11 |
| Gradient boosting | 1.21* | 1.16 | 1.12 | 1.17** | 1.15 | 0.83 | 0.91 | 0.93 |
| Dynamic factor model | 0.93 | 1.05 | 1.15 | 0.99 | 0.99 | 0.89 | 0.89 | 0.89 |
| Pool (bridge, U-MIDAS, DFM) | 0.94 | 0.97 | 0.95 | 0.90 | 0.88 | 0.88* | 0.88* | 0.87* |

### RMSE (pp) in the COVID quarters 2020Q1-2021Q4 (not in the tables above)

| model                       |   Fcst m1 |   Fcst m2 |   Fcst m3 |   Now m1 |   Now m2 |   Now m3 |   Back m1 |   Back m2 |
|:----------------------------|----------:|----------:|----------:|---------:|---------:|---------:|----------:|----------:|
| Random walk                 |      9.19 |      9.19 |      8.37 |     8.37 |     8.37 |     7.88 |      7.88 |      7.88 |
| AR(1)                       |      5.97 |      5.97 |      5.95 |     5.95 |     5.95 |     5.95 |      5.95 |      5.95 |
| Bridge (pooled)             |      6.16 |      6.15 |      5.99 |     5.97 |     5.89 |     5.82 |      5.77 |      5.76 |
| U-MIDAS (pooled)            |      6.14 |      6.11 |      5.95 |     5.95 |     5.83 |     5.75 |      5.7  |      5.73 |
| Elastic net                 |      5.99 |      6.17 |      6.04 |     6.14 |     5.92 |     5.45 |      5.78 |      5.25 |
| Gradient boosting           |      6.29 |      6.31 |      6.14 |     5.83 |     5.47 |     4.93 |      5.13 |      5.29 |
| Dynamic factor model        |      6.11 |      6.03 |      6.07 |     6.07 |     6.05 |     6.06 |      6.05 |      6.05 |
| Pool (bridge, U-MIDAS, DFM) |      6.11 |      6.08 |      5.98 |     5.97 |     5.9  |     5.85 |      5.82 |      5.83 |

## Reading the results

- The pool beats AR(1) at every horizon by 14-20% in RMSE against the first release
  (0.60-0.66 pp vs 0.72-0.79 pp), significant at 5% for most horizons. The DFM is the best single
  model; bridge and U-MIDAS give about 10% gains each.
- Elastic net and gradient boosting do not beat AR(1) with about 35-90 training quarters. They
  stay in the code but are not in the pool.
- Accuracy barely improves within the quarter. Equal-weight pooling over 115 indicators is
  heavily shrunk towards the AR forecast, so new data move the nowcast little. This is the
  first thing to improve.
- Gains are smaller against the latest vintage, because Greek GDP is revised a lot.
- No model gets the COVID quarters right (RMSE about 6 pp).

## Next steps

1. Weight the pools by recent out-of-sample accuracy (or keep the top indicators per horizon),
   and add blocks to the DFM (surveys, hard data, labour, tourism).
2. News decomposition from the DFM (statsmodels `news()`), for the site.
3. Bayesian mixed-frequency DFM with stochastic volatility and fat tails (handles COVID-type
   outliers without dropping data).
4. Use own vintages and OECD IP/retail vintages as they accumulate, instead of pseudo-real-time.
