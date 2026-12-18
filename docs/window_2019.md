# Focusing on 2019–2026

18 December 2026 · `scripts/window_2019.py`, full rankings in [results/window_2019/tables.md](../results/window_2019/tables.md)

2015–19 is unusual: the capital controls, the start of the recovery, and first releases that
were later revised by more than they moved. This note re-ranks the 104 replayed models (DFM-14,
the 16-specification grid, the round 2 challengers, and every bias-correction variant) on the
later period, and tests estimating DFM-14 on shorter samples.

**Even on 2019–26, nothing is clearly better than DFM-14.**

| Window | Quarters | DFM-14 RMSE | DFM-14 rank | Best model | Best RMSE | DM p |
|---|---:|---:|---:|---|---:|---:|
| 2019Q1–2026Q3 ex COVID | 23 | 0.659 | 16 of 104 | DFM-14 + top 3 indicators | 0.641 (−3%) | 0.64 |
| 2022Q1–2026Q3 | 19 | 0.606 | 23 of 105 | DFM-14, bias over last 12 quarters | 0.587 (−3%) | 0.41 |
| 2024Q1–2026Q3 | 11 | 0.344 | 27 of 105 | DFM-14, live bias rule | 0.300 (−13%) | 0.46 |

* No model is significantly better than DFM-14 in any of these windows. Several are
  significantly worse in 2024–26, which is expected: DFM-14 was chosen on those quarters.
* The top of every ranking is within 3% of DFM-14, except in 2024–26. With about 100 candidates,
  the best of them will look about that much better by chance alone.
* 2019 is still hard: in 2019Q4 the first release was −0.69% and DFM-14 forecast +0.5% to +1.05%.

## Shorter estimation samples

| DFM-14 estimated from | RMSE 2022–26 | Bias | Forecast for 2026Q4 |
|---|---:|---:|---:|
| 2001 (DFM-14) | 0.606 | +0.15 | 0.74 |
| 2008 | 0.635 | +0.11 | 0.59 |
| 2013 | 0.737 | +0.29 | 0.58 |
| 2017 | 0.767 | +0.33 | 0.68 |

Shorter samples are clearly worse. With the pandemic masked, a 2017 start leaves only about three
years of pre-pandemic data, and the model cannot run at all before March 2020. The factor model
needs the long history, including the crisis years, to pin down the loadings. Starting later
makes it noisier, not more relevant.

## Takeaway

Narrowing the evaluation to 2019–26 or 2022–26 does not change the ranking in a way the data can
confirm. Choosing a model or a bias rule because it wins on 11–19 recent quarters would mostly
fit noise. Bias correction does help recently (−2 to −13%), and that is the one decision still
open.
