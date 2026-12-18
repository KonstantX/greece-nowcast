# Forecasting the Greek unemployment rate

Research programme: nowcast the months not yet published and forecast up to two years
(8 quarters) ahead, evaluated in real time against simple benchmarks. Code in `unemp_model/`,
runner `scripts/unemp_backtest.py`, tables and charts in `results/unemployment/`. The GDP models
(`nowcast_model/`, DFM-14 and its live log) are not touched; this work only reads their monthly
panel and lag table.

## 1. Plan

### Target

- **Monthly seasonally adjusted unemployment rate, 15-74** (ELSTAT monthly LFS, the same
  numbers Eurostat `une_rt_m` and the OECD publish). This is the headline series people
  quote, and the one that has real-time vintages.
- **Real-time vintages** from the OECD short-term statistics revisions database: one edition per
  month, with monthly Greek data in every edition since June 2012 (already downloaded with the GDP
  vintages). An edition dated YYYYMM counts as known from the 15th of that month.
- **Publication lag**: about 4 months until 2020, about 2 months since late 2021 (on 15 December
  2026 the last published month is October).
- **Three truths** for scoring: first release, the value 12 months after the first release, and
  the latest vintage. The latest is the main one: it is what the rate "really" was.
- Later: the quarterly LFS rate (larger sample, NSA) as an alternative target and a check on the
  monthly series, and y/y changes. The level error in pp equals the error in the y/y change
  whenever the base month is already published (all horizons up to about 10 months).

### What the revisions look like

| window | publication lag | mean revision after 3m | after 12m | to latest | RMS to latest |
|---|---|---|---|---|---|
| 2012-19 | 4 months | +0.02 | +0.04 | +0.36 | 0.52 |
| 2022-26 | 2 months | +0.32 | +0.44 | +0.41 | 0.63 |

Since 2022 the first release has been revised **up by about 0.4 pp on average**, most of it
within three months, and the revision noise (RMS 0.6 pp) is as large as the typical monthly
change (SD 0.55 pp). Monthly figures jump around (Feb-Mar 2026: 10.0 and 10.3, then 7.9 in May).
Any short-horizon nowcast is therefore dominated by revisions, not by the model.

### Candidate predictors (every series classified available / publishable in the registry)

| block | series in round 1 | transform | from |
|---|---|---|---|
| ERGANI flows | net balance (12-month sum), hires, exits | y/y | balance 2001, hires/exits 2013 |
| EC/IOBE surveys | EEI, consumers' unemployment expectations, employment expectations in industry, services, retail, construction; ESI, consumer confidence | level | 1985-1997 |
| Activity | industrial production, retail volume, tourist nights | y/y of 3-month average | 2000s |
| Google Trends | "ανεργία", "επίδομα ανεργίας", "αγγελίες εργασίας" | y/y | usable only from 2012/2017 (exploratory) |

Not yet used, added to the registry as *planned*: DYPA registered unemployed (monthly, about
3 weeks after the month; dypa.gov.gr is not reachable from the cloud, so it needs a fetch from a
PC like the Bank of Greece file), quarterly LFS, Eurostat job vacancies. Later candidates:
GDP nowcast (Okun), employment in national accounts, minimum-wage and benefit changes as events.
All round-1 series are publishable.

### Models

| name | description |
|---|---|
| `rw` | no change from the last published month (main benchmark) |
| `rw3` | no change from the average of the last three months |
| `ar`, `ar0` | AR(p) on monthly changes, BIC p ≤ 6, iterated; with / without drift |
| `dar`, `dar_ec` | direct regressions u(t+h) − u(t) on 3- and 12-month changes; `_ec` adds the level |
| `arx_<x>` | `dar` plus one indicator, aligned at its own ragged edge |
| `grp_<block>` | `dar` plus a block of indicators (light ridge) |
| `ridge_all` | all non-Trends indicators, ridge |
| `dfm` | one-factor DFM (AR(2) factor) on monthly changes plus 11 indicators, Kalman-smoothed |
| `combo`, `combo_erg`, `pool_*` | equal-weight averages; `combo_erg` = ERGANI block, hires, exits, `ar0` |
| `*_bc` | plus the real-time first-release bias: mean revision from first release to 12 months later over the last 36 months known at the forecast date |

Direct models: one regression per horizon, estimated on data from 2001 with the vintage known on
the forecast date; each indicator enters at the month it was last available, so the ragged edge
is the same in estimation and forecasting.

### Evaluation

- Forecast every month on the 15th, January 2014 to December 2026 (156 dates), horizons from
  the first unpublished month to 24 months past the forecast month (k = target month −
  forecast month, so k = 0 is the current month and k = −2, −1 are backcasts).
- Indicators are pseudo-real-time (registry lags, current values); the target is fully real-time.
- **COVID**: months March 2020 to June 2021 dropped from estimation (masked in the DFM); targets
  March 2020 to December 2021 left out of scores and reported separately.
- RMSE relative to no-change, Diebold-Mariano tests (HLN correction, HAC), common sample across
  models, windows 2017-19, 2022-26 and 2017-26. Also quarterly averages 0-8 quarters ahead.

## 2. Round 1 results

Full tables: [`results/unemployment/tables.md`](../results/unemployment/tables.md). Chart:
`results/unemployment/rmse_by_horizon.png`.

**RMSE relative to no-change, truth = latest vintage, targets 2022-26** (no-change RMSE in pp in
the last row):

| model | k=−1 | 0 | 3 | 6 | 12 | 18 | 24 |
|---|---|---|---|---|---|---|---|
| `combo_erg_bc` | 0.96 | 1.00 | 1.06 | 0.96 | 0.64 | 0.57 | 0.53 |
| `grp_ergani_bc` | 0.91 | 0.94 | 0.92 | 0.97 | 0.65 | 0.68 | 0.68 |
| `combo_erg` | 1.07 | 1.10 | 1.18 | 1.08 | 0.71 | 0.60 | 0.55 |
| `rw3` | 0.91 | 0.91 | 1.00 | 1.10 | 1.11 | 1.06 | 1.04 |
| `ar0` | 1.18 | 1.26 | 1.64 | 1.49 | 1.02 | 1.33 | 1.18 |
| `grp_surveys` | 1.15 | 1.25 | 1.57 | 1.61 | 1.38 | 1.66 | 1.65 |
| `dfm` | 1.20 | 1.32 | 1.83 | 2.01 | 1.48 | 1.16 | 1.06 |
| no-change RMSE (pp) | 0.80 | 0.85 | 0.82 | 0.95 | 1.65 | 2.46 | 3.08 |

Quarterly averages, 2022-26, truth = latest: `combo_erg_bc` 0.80 of no-change 3 quarters
ahead, 0.49-0.61 at 4-7 quarters, 0.64 at 8 quarters.

Against the first release (2017-26 ex COVID) the ERGANI models beat no-change at every horizon:
0.84 in the current month, 0.63 at 3 months, 0.44-0.55 at 6-24 months (significant up to 12
months).

What this says:

1. **ERGANI is the predictor that matters.** Hires and exits y/y, alone or as a block, carry
   nearly all the gain from 6 months out. The EC/IOBE surveys, activity data, Trends and the DFM
   do not beat no-change against the latest vintage; the surveys and the DFM are clearly worse.
2. **Nothing beats no-change in the first 3-6 months against the latest vintage**, because the
   error there is mostly revisions plus month-to-month noise. Bias correction (+0.47 pp today)
   and smoothing (`rw3`) are the only things that help, each by about 5-10%.
3. **Long-horizon forecasts extrapolate the 2013-2026 decline.** In 2022-26 the ERGANI models were
   still too low by 0.6-0.9 pp at 18-24 months, even though they beat no-change. The current
   two-year path (below) inherits this; it needs an anchor before it is credible.
4. COVID months: every model is worse than no-change at short horizons (no-change RMSE 1.6-1.9 pp).

## 3. Forecast on 18 December 2026 (last published month: October 2026, 7.7%)

| | Nov 2026 | Dec 2026 | Apr 2027 | Oct 2027 | Apr 2028 | Dec 2028 |
|---|---|---|---|---|---|---|
| `combo_erg_bc` | 8.1 | 8.0 | 7.7 | 7.2 | 6.6 | 5.6 |
| `combo_erg` | 7.6 | 7.6 | 7.3 | 6.8 | 6.1 | 5.1 |
| no-change | 7.7 | 7.7 | 7.7 | 7.7 | 7.7 | 7.7 |

Read the near months as "about 8% once revised" (the bias-corrected line). The 2028 values are
too low for the reason in point 3.

## 4. Next steps

1. **Anchor the long horizon**: damped trend, a time-varying equilibrium rate, or direct
   regressions on a rolling window, so the forecast stops extrapolating the post-2013 decline.
2. **Revision model**: predict the revision of the latest months (seasonal re-estimation, the
   three-month pattern), and denoise the monthly series (state-space model of signal plus
   revision noise, or use the quarterly LFS).
3. **New data**: DYPA registered unemployment (needs a PC fetch), quarterly LFS, job vacancies.
4. **ERGANI details**: seasonally adjusted monthly balance, contract types, sector breakdown.
5. Density forecasts (fan chart) and a live log like the GDP one, then a page on the site.

## Reproduce

```
python scripts/unemp_backtest.py run      # about 4 minutes on 4 cores
python scripts/unemp_backtest.py report
python scripts/unemp_backtest.py now      # today's forecasts -> results/unemployment/latest_forecast.csv
```
