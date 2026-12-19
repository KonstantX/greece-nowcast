# DFM-14 out of sample and in real time

18 December 2026 · follows [dfm14.md](dfm14.md)

**DFM-14 holds up outside the quarters it was chosen on, but nothing we tried beats it.**
Over 2015–2026 (excluding the pandemic) it scores 0.61 pp RMSE against 0.74 for AR(1) and
0.67 for the bridge and U-MIDAS pools. Choosing a specification in real time, combining with the
pools, and adding a tourism factor or flights all land within ±0.02 pp of it, and none of those
differences is statistically significant. All of the gain over AR(1) comes from 2022 onwards.
In 2015–19 no model beats AR(1).

DFM-14 is therefore frozen, and from 2026Q4 it is logged in real time with every data update.

## What was run

`scripts/dfm14_realtime.py` re-estimates every model on the 15th of each month from October 2011
to December 2026 (184 dates), using the same information sets as the first backtest
([model_results.md](model_results.md)). Monthly data are today's revised values cut at their
publication lags. GDP is the OECD edition available on each date. The pandemic is masked in
estimation and left out of the scores. Scores use the first OECD release with equal weight per
quarter and horizon.

* **Grid:** the 16 DFM specifications searched for DFM-14: panels of 14 or 19 series (the
  19-series panel adds nominal goods exports, capital-goods import volume, BoP services and goods
  receipts and the current account), one or two factors, and AR order 1–4.
* **Real-time selection:** on each date, pick the grid specification with the lowest MSE on the
  quarters already released, measured against the GDP estimate published by then. Three rules
  were tried: expanding window, the last 12 quarters, and a separate choice per horizon.
  Selection starts once eight quarters can be scored (September 2013).
* **Combinations:** DFM-14 with the bridge and U-MIDAS pools, equal weights and inverse-MSE weights
  by horizon, with the weights computed in real time.
* **Tourism:** DFM-14 plus flights on the global factors; plus a tourism factor loading on nights,
  arrivals and GDP; and the same with flights.

## Results

| RMSE, pp (ratio to AR(1)) | 2015–26 ex COVID | 2015–19 | 2022–26Q3 | 2024–26Q3 |
|---|---:|---:|---:|---:|
| AR(1) | 0.741 | 0.609 | 0.858 | 0.564 |
| Bridge pool | 0.673 (0.91) | 0.618 (1.01) | 0.726 (0.85) | 0.434 (0.77) |
| U-MIDAS pool | 0.673 (0.91) | 0.614 (1.01) | 0.731 (0.85) | 0.437 (0.77) |
| **DFM-14** | **0.607 (0.82)** | **0.609 (1.00)** | **0.606 (0.71)** | **0.344 (0.61)** |
| Selected in real time, expanding | 0.614 (0.83) | 0.607 (1.00) | 0.622 (0.73) | 0.383 (0.68)* |
| Selected in real time, last 12 quarters | 0.592 (0.80) | 0.579 (0.95) | 0.606 (0.71) | 0.369 (0.65)* |
| Selected in real time, by horizon | 0.602 (0.81) | 0.599 (0.98) | 0.604 (0.70) | 0.360 (0.64) |
| DFM-14 + pools, equal weights | 0.616 (0.83) | 0.590 (0.97) | 0.642 (0.75) | 0.348 (0.62) |
| DFM-14 + pools, accuracy weights | 0.618 (0.83) | 0.591 (0.97) | 0.646 (0.75) | 0.350 (0.62) |
| DFM-14 + flights | 0.605 (0.82) | 0.609 (1.00) | 0.601 (0.70) | 0.375 (0.66)* |
| DFM-14 + tourism factor | 0.728 (0.98) | 0.609 (1.00) | 0.835 (0.97) | 0.456 (0.81) |
| DFM-14 + tourism factor with flights | 0.604 (0.81) | 0.610 (1.00) | 0.597 (0.70) | 0.363 (0.64) |

\* Diebold-Mariano p < 0.05 against DFM-14, on squared errors averaged per quarter. No other
difference from DFM-14 is significant at 10%. Full tables, bias and horizons are in
[results/dfm14/tables.md](../results/dfm14/tables.md).

* **The 0.344 in 2024–26 is partly selection luck.** A forecaster choosing from the same 16
  specifications in real time would have scored 0.36–0.38 there, which is significantly worse.
  Over the long window, DFM-14 sits in the middle of the real-time rules.
* **Real-time selection is unstable.** The expanding rule mostly picks one-factor models with
  long lags (14x1p3, 14x1p4, 19x1p4). The rolling rule switches between 19x2p1 and 19x1p1. None
  picks DFM-14's 14x2p1, which only stands out in recent quarters.
* **Combining does not help on balance.** The pools are biased down (−0.28 pp) and DFM-14 is
  biased up since 2022 (+0.15 pp), so averaging helps in 2015–19 and hurts after 2022. Accuracy
  weights are close to equal (0.26–0.37 on DFM-14 at present), so they change little.
* **A tourism factor without flights is unstable.** 27% of fits hit the EM limit, and backcasts
  degrade to 0.85–0.89. Adding flights stabilises it, but neither flights version improves
  on DFM-14. Flights enter only from 2022, when 36 post-pandemic observations exist, so their
  evaluation window is short.
* **Within-quarter sharpening is still small.** DFM-14's RMSE falls from 0.65 three months
  before the quarter to 0.59 at the end of the quarter, then stays flat.

## Live record

`scripts/live_dfm14.py` runs in the *Update data* workflow after each data commit. It writes
to `results/live/dfm14/`:

* `latest.csv`: the current nowcast for each target, bias-corrected q/q and y/y first (the
  headline), then the correction and the raw forecast.
* `log.csv`: one row per run and target whenever DFM-14's inputs change: the date, the data
  commit, a hash of the exact model inputs, the last observation of each series and of GDP, the
  bias-corrected and raw q/q and y/y.
* `news.csv`: the change in the raw forecast since the previous run, split into parameter
  re-estimation, revisions to data already seen, and the news in each new observation (expected
  value, observed value, impact in GDP pp). These parts add up exactly.
* `inputs/DATE.csv.gz`: the transformed model inputs, so any run can be re-created or compared.
* `releases.csv`: every input value as received, on every run: series, date first seen,
  period, level (GDP in levels). A row is added only when a value is new or revised, so the
  file is a real-time archive of all fourteen indicators and GDP, in the same layout as
  `data/processed/vintages/releases.csv`. Rows from the first run are marked `seeded` (history
  as it stood then, not release dates).

The headline is the bias-corrected forecast (decided 19 December 2026): the raw forecast minus
the mean first-release error of the last eight released quarters from 2022 onwards
(`dfm14.bias_adjustment`, at least four quarters). The raw forecast is kept next to it so both
can be scored.

First entry, 18 December 2026: **2026Q4 +0.53% q/q (+2.04% y/y)** bias-corrected, raw +0.74%
(+2.24% y/y). 2027Q1: +0.41% q/q bias-corrected, raw +0.62%.

## Caveats

* Monthly data are revised values (pseudo-real-time). The live log is the only true
  real-time record, and it starts with 2026Q4.
* The 2012–14 GDP vintages are partly filled from later data, so selection in 2013–14 sees
  slightly cleaner errors than a forecaster did.
* Forecasts at different horizons for the same quarter are not independent. DM tests average
  per quarter, but with 11–39 quarters they have little power.

## Next

1. Score the live log once 2026Q4 is released (flash estimate around early March 2027).
2. Find out why every model ties AR(1) in 2015–19: check block contributions, and whether the
   capital-controls period of 2015 and its GDP revisions dominate.
3. Treat the bias as part of the model, for example with a time-varying mean or a Bayesian DFM
   with stochastic volatility, instead of correcting it afterwards.
