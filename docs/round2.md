# Round 2: searching for a model that beats DFM-14

18 December 2026 · same replay and scoring as [dfm14_realtime.md](dfm14_realtime.md)

**No model beat DFM-14.** Across 2015–2026 (excluding the pandemic), every one of 17
alternatives came within 1% of its RMSE or did worse. None was significantly better. The limit seems to be the
target, not the models: much of the first release of Greek GDP growth cannot be predicted from
the data available at the time.

## Why 2015–19 is hard

In 2015–19 the first OECD release of q/q growth had a standard deviation of 0.56 pp, but later
revisions moved it by 0.98 pp (SD). Over 2015–2026, the revision in the first year alone has an
SD of 0.58 pp, against 0.64 pp for growth itself. Early figures for 2015–16 changed sign
repeatedly: 2015Q4 went from −0.66 to +2.38. No indicator can track numbers that move like this,
so every model ties AR(1) in that period. After 2022 the revisions are smaller (0.53 pp) and
DFM-14 beats AR(1) by 29%.

Part of DFM-14's recent edge is simply getting the average right. AR(1) with real-time bias
correction scores 0.343 in 2024–26, the same as DFM-14's 0.344.

## What was tried

`scripts/round2.py` runs every model on the same 184 dates, choosing everything in real time.

| RMSE, pp vs first release | 2015–26 ex COVID | 2015–19 | 2022–26 | 2024–26 |
|---|---:|---:|---:|---:|
| AR(1) | 0.741 | 0.609 | 0.858 | 0.564 |
| AR(1), real-time bias correction | 0.655 | 0.598 | 0.709 | 0.343 |
| **DFM-14** | **0.607** | **0.609** | **0.606** | **0.344** |
| DFM-14, real-time bias correction | 0.622 | 0.644 | 0.599 | 0.322 |
| DFM-14 estimated from 2008 | 0.653 | 0.669 | 0.635 | 0.360 |
| DFM-14 on a rolling 10-year window | 0.699 | 0.696 | 0.703 | 0.388 |
| DFM-14 + flights, from 2008 | 0.647 | 0.669 | 0.623 | 0.301 |
| DFM-14 + tourism factor with flights | 0.604 | 0.610 | 0.597 | 0.363 |
| Sector-block DFM (real, surveys, labour, tourism) | 0.874 | 0.634 | 1.070 | 0.668 |
| Best single indicator, chosen in real time | 0.814 | 0.809 | 0.819 | 0.482 |
| Top 5 indicators, chosen in real time | 0.676 | 0.678 | 0.674 | 0.438 |
| Top 10 indicators, chosen in real time | 0.641 | 0.625 | 0.658 | 0.426 |
| DFM-14 + top 5 indicators | 0.610 | 0.619 | 0.601 | 0.327 |

Per-period tables, bias, DM tests and horizons are in
[results/round2/tables.md](../results/round2/tables.md).

* **Shorter estimation samples make things worse.** Dropping the 2001–07 boom and the crisis
  costs more in lost information than it gains in relevance.
* **Sector blocks overfit.** Five factors on 17 series are unstable and drift upwards after 2022.
* **Picking indicators by track record does not work.** The single best indicator changes often
  and scores worse than AR(1). Averaging the top 10 is close to the full bridge pool. The picks
  are mostly IOBE/EC capital-goods and industry confidence, goods imports and ERGANI hires. On
  18 December the top 5 for 2026Q4 are flights and ERGANI.
* **Bias correction swaps one period for another.** It helps after 2022 and hurts in 2015–19.
* **Flights help only recently.** DFM-14 + flights scores 0.301 in 2024–26, the best there, but it
  is not significant (p = 0.23) and it is worse in earlier years.

## What would make a real difference

1. **Better information, not better models:** card spending, VAT and myDATA e-invoicing receipts,
   and a longer flights history. All the gains so far come from timely, hard activity data.
2. **A cleaner target:** also forecast and score GDP as estimated a year after release (or the
   latest vintage), and publish the first release as a separate, noisier estimate.
3. **Uncertainty:** with this much release noise, a density forecast (a Bayesian DFM with
   stochastic volatility, or empirical error bands by horizon) is worth more than shaving
   0.01 pp off the point RMSE.
4. **Keep DFM-14 as the headline,** log it live, and add "DFM-14 + top 5 indicators" and
   "DFM-14 + flights" as live challengers so their accuracy accumulates.
