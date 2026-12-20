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

## 3. Round 2: anchor, denoising, new data, bands, live log

### New data

- **Quarterly LFS rate** (Eurostat `une_rt_q`, SA and NSA, from 2003): `unemp_q`, `unemp_q_nsa`
  in the panel. Shown in the fan chart.
- **Job vacancy rate** (`vacancy_rate`, already in the panel) as a quarterly indicator
  (`arx_vacancy_rate`, and with ERGANI in `grp_erg_vac_d97`).
- **DYPA registered unemployment**: `nowcast_data/dypa.py` reads the monthly press release
  (registered total, 12+ months, benefit recipients, of which seasonal tourism workers, and the
  release date, so it is used in true real time). dypa.gov.gr refuses cloud machines, so
  `scripts/update_dypa.cmd` (double-click on the PC, like the Bank of Greece and AADE files)
  downloads the PDFs and pushes their text to `data/raw/dypa/`. The parser is tested on two
  releases; the models (`arx_dypa_*`) switch on once the history is in the repository.

### Models added

| name | idea |
|---|---|
| `grp_ergani_d97`, `_d94` | ERGANI block with its monthly increments damped by 0.97^h (0.94^h): the forecast slows down instead of extending the post-2013 fall |
| `grp_ergani_nc`, `dar_nc` | no intercept and no centring: zero predicted change when hires and exits growth are zero |
| `grp_ergani_w96` | ERGANI block estimated on the last 8 years only |
| `uc`, `erg_uc` | local-level (signal plus noise) model: no change from the denoised level; ERGANI changes added to it |
| `rt_weighted` | per horizon, weights 1/MSE of past errors, scored against the vintage known at the time |
| `*_bc` | as before, plus the real-time first-release bias (0.47 pp today) |

### Results (truth = latest vintage, RMSE relative to no-change)

| model | targets | k=0 | 3 | 6 | 12 | 18 | 24 |
|---|---|---|---|---|---|---|---|
| **`grp_ergani_d97_bc`** (headline) | 2017-26 ex COVID | 1.01 | 0.85 | 0.79 | 0.46 | 0.44 | 0.37 |
| | 2022-26 | 0.93 | 0.91 | 0.92 | 0.50 | 0.44 | 0.37 |
| `grp_ergani_bc` (round 1 best block) | 2022-26 | 0.94 | 0.92 | 0.97 | 0.65 | 0.68 | 0.68 |
| `combo_erg_bc` (round 1 headline) | 2022-26 | 1.00 | 1.06 | 0.96 | 0.64 | 0.57 | 0.53 |
| `rt_weighted` | 2022-26 | 0.96 | 0.94 | 0.89 | 0.63 | 0.74 | 0.67 |
| `uc` | 2017-26 ex COVID | 0.98* | 0.99 | 1.04 | 0.97 | 0.94 | 0.95 |
| `grp_ergani_nc_bc` | 2022-26 | 1.05 | 1.21 | 1.15 | 1.60 | 1.77 | 1.57 |

\* DM p<0.05 (few results are significant: 2022-26 has 58 forecast dates and long-horizon errors overlap). Common sample across all models. Quarterly averages, 2022-26: the headline is 0.74 of no-change 3 quarters ahead
and 0.39-0.51 at 4-8 quarters.

1. **Damping is the anchor that works.** It removes most of the long-horizon bias (mean error at
   24 months −0.07 pp against −1.65 pp undamped) and roughly halves the no-change error at
   1-2 years. 0.97 and 0.94 give similar results, so the choice is not fragile, but the factor
   was picked after looking at the backtest.
2. **Dropping the intercept does not work**: the regressors' "neutral" values are not neutral
   enough, and forecasts get worse at every horizon.
3. **Denoising helps only a little.** The local-level model beats no-change significantly in the
   current month, but only by 2%. The first-release bias correction does more (5-10% in
   2022-26). Revisions remain the main source of error in the first 3 months.
4. **Vacancies** help at 18-24 months (0.35-0.42 with ERGANI) and hurt below a year: not in the
   headline for now.
5. **Real-time weighting** is steadier than any single model but not better than the damped
   block.

### Forecast bands

Bands come from the headline model's own past errors (last 60 months of forecasts, scored
against the vintage known at the time), pooled across horizons after scaling by h^b, with b
fitted on the same errors (`unemp_model/realtime.py`). Coverage in the backtest, truth =
latest, 2017-26 ex COVID: 80% bands hold 77-78% of outcomes at 1-12 months, 70% at 13-24
months and 59% for backcasts/current month (revisions are larger than the young vintages
suggest). Full table in `results/unemployment/tables.md`; chart `results/unemployment/fan_chart.png`.

### Live log

`scripts/live_unemp.py` runs in the "Update data" workflow after DFM-14. It logs today's path
(headline with 50/80/90% bands, uncorrected forecast, no-change) to
`results/live/unemployment/log.csv` whenever the published rate or the ERGANI inputs change;
`latest.csv` holds the current path.

## 4. Forecast on 20 December 2026 (last published month: October 2026, 7.7%)

| | Dec 2026 | Apr 2027 | Oct 2027 | Dec 2028 |
|---|---|---|---|---|
| headline (`grp_ergani_d97_bc`) | 8.1 | 7.9 | 7.4 | 6.1 |
| 80% band | 7.5-9.1 | 7.2-9.0 | 6.6-8.7 | 5.3-7.5 |
| uncorrected | 7.6 | 7.4 | 6.9 | 5.6 |
| no-change | 7.7 | 7.7 | 7.7 | 7.7 |

## 5. Next steps

1. Run `scripts/update_dypa.cmd` on the PC, then test DYPA (y/y registered and benefit
   recipients) in the backtest.
2. Model the revisions directly: monthly figures are revised when the quarterly LFS comes out;
   use `unemp_q` and the position of the month in the quarter.
3. Score the damping factor in real time (choose it each month from past errors) to remove the
   look-ahead in point 1.
4. A page for the site: fan chart and the live path.

## Reproduce

```
python scripts/unemp_backtest.py run      # about 5 minutes on 4 cores; also real-time combination and bands
python scripts/unemp_backtest.py report   # tables, RMSE chart, fan chart
python scripts/live_unemp.py              # live log entry (only if inputs changed)
python scripts/unemp_backtest.py now      # today's forecasts -> results/unemployment/latest_forecast.csv
```
