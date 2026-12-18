# Dynamic bias correction

18 December 2026 · `scripts/bias_dynamic.py`, results in [results/bias/tables.md](../results/bias/tables.md)

**Real-time bias correction fixes AR(1) and the bridge pool, but not DFM-14.** Over 2015–2026
(excluding the pandemic), correcting AR(1) lowers its RMSE from 0.741 to 0.655, but that is
still worse than uncorrected DFM-14 (0.607). DFM-14's bias changes sign between periods: −0.08
pp in 2015–19 and +0.15 pp since 2022. Any correction that helps recently therefore hurts in the
earlier period, and over the whole sample the two cancel out.

On each date the correction subtracts a weighted mean of the errors of quarters already released.
The variants change the weighting (last 4, 8 or 12 quarters, all quarters, or exponential decay
with a half-life of 2, 4 or 8 quarters), the size (full or half the bias), the errors used (all
horizons, or the same horizon), and the reference figure (first release, or the GDP estimate
current on the date).

| RMSE, pp | 2015–26 ex COVID | 2015–19 | 2022–26 | 2024–26 |
|---|---:|---:|---:|---:|
| AR(1), none | 0.741 | 0.609 | 0.858 | 0.564 |
| AR(1), last 8 quarters | 0.657 | 0.602 | 0.711 | 0.340 |
| AR(1), last 12 quarters | 0.655 | 0.601 | 0.707 | 0.365 |
| Bridge pool, none | 0.673 | 0.618 | 0.726 | 0.434 |
| Bridge pool, last 12 quarters | 0.622 | 0.571 | 0.671 | 0.369 |
| **DFM-14, none** | **0.607** | **0.609** | **0.606** | **0.344** |
| DFM-14, last 8 quarters | 0.630 | 0.662 | 0.594 | 0.313 |
| DFM-14, decay with 8-quarter half-life | 0.620 | 0.634 | 0.604 | 0.313 |
| DFM-14, last 8 quarters, half the bias | 0.607 | 0.620 | 0.592 | 0.309 |
| DFM-14, decay 4q, half the bias | 0.606 | 0.610 | 0.602 | 0.319 |
| DFM-14, live rule (last 8 post-2021 quarters) | 0.635 | 0.662 | 0.606 | 0.300 |

None of the DFM-14 variants differs significantly from uncorrected DFM-14.

* **Short windows chase noise.** With 4 quarters or a 2-quarter half-life, every model gets worse.
* **Half the bias is the safe choice.** It never costs more than 0.01 pp in any period and gains
  0.03 pp in 2024–26.
* **Use the first release as the reference.** Measuring errors against the GDP estimate
  current on the date is slightly worse, and errors by horizon add noise.
* The correction lowers the 2026Q4 nowcast from +0.74% (raw) to +0.53–0.64%.

## Recommendation

Keep raw DFM-14 as the headline. In the live log, replace the secondary "bias-adjusted" figure
(the full mean over the last eight post-2021 quarters) with **half the mean error of the last
eight quarters**. That rule is the most robust here, but it is still chosen in-sample, so the live
log should keep showing the raw figure alongside it.
