# Dynamic bias correction

RMSE in pp against the first OECD release (equal weight per quarter and horizon). DM p-values compare with uncorrected DFM-14 on squared errors averaged per quarter.

## 2015Q1-2026Q3 ex COVID (39 quarters)

| Correction | AR(1) | DFM-14 | Bridge pool | DFM-14 + top 5 indicators |
|---|---:|---:|---:|---:|
| none | 0.741 | 0.607 | 0.673 | 0.610 |
| window 4 | 0.684 | 0.641 | 0.661 | 0.647 |
| window 8 | 0.657 | 0.630 | 0.634 | 0.630 |
| window 12 | 0.655 | 0.620 | 0.622 | 0.625 |
| expanding | 0.796* | 0.640 | 0.631 | 0.623 |
| decay, half-life 2q | 0.699 | 0.644 | 0.681 | 0.659 |
| decay, half-life 4q | 0.673 | 0.622 | 0.643 | 0.633 |
| decay, half-life 8q | 0.687 | 0.620 | 0.629 | 0.623 |
| window 8, half the bias | 0.671 | 0.607 | 0.634 | 0.613 |
| decay 4q, half the bias | 0.683 | 0.606 | 0.640 | 0.615 |
| window 8, same horizon | 0.657 | 0.639 | 0.640 | 0.627 |
| decay 4q, same horizon | 0.670 | 0.631 | 0.644 | 0.632 |
| window 8, vs current GDP | 0.660 | 0.641 | 0.643 | 0.642 |
| decay 4q, vs current GDP | 0.682 | 0.636 | 0.658 | 0.647 |
| window 8, from 2022 (live rule) | 0.713 | 0.635 | 0.663 | 0.633 |

## 2015Q1-2019Q4 (20 quarters)

| Correction | AR(1) | DFM-14 | Bridge pool | DFM-14 + top 5 indicators |
|---|---:|---:|---:|---:|
| none | 0.609 | 0.609 | 0.618 | 0.619 |
| window 4 | 0.602 | 0.633 | 0.584 | 0.623 |
| window 8 | 0.602 | 0.662 | 0.587 | 0.640 |
| window 12 | 0.601 | 0.650 | 0.571 | 0.638 |
| expanding | 0.753 | 0.632 | 0.590 | 0.627 |
| decay, half-life 2q | 0.613 | 0.639 | 0.607 | 0.638 |
| decay, half-life 4q | 0.607 | 0.635 | 0.585 | 0.632 |
| decay, half-life 8q | 0.640 | 0.634 | 0.579 | 0.630 |
| window 8, half the bias | 0.591 | 0.620 | 0.578 | 0.617 |
| decay 4q, half the bias | 0.598 | 0.610 | 0.583 | 0.615 |
| window 8, same horizon | 0.603 | 0.677 | 0.599 | 0.635 |
| decay 4q, same horizon | 0.603 | 0.651 | 0.592 | 0.634 |
| window 8, vs current GDP | 0.610 | 0.678 | 0.605 | 0.661 |
| decay 4q, vs current GDP | 0.615 | 0.649 | 0.602 | 0.648 |
| window 8, from 2022 (live rule) | 0.602 | 0.662 | 0.587 | 0.640 |

## 2022Q1-2026Q3 (19 quarters)

| Correction | AR(1) | DFM-14 | Bridge pool | DFM-14 + top 5 indicators |
|---|---:|---:|---:|---:|
| none | 0.858 | 0.606 | 0.726 | 0.601 |
| window 4 | 0.760 | 0.648 | 0.733 | 0.672 |
| window 8 | 0.711 | 0.594 | 0.681 | 0.620 |
| window 12 | 0.707 | 0.587 | 0.671 | 0.611 |
| expanding | 0.840 | 0.648 | 0.672 | 0.618 |
| decay, half-life 2q | 0.780 | 0.649 | 0.751 | 0.679 |
| decay, half-life 4q | 0.737 | 0.608 | 0.699 | 0.633 |
| decay, half-life 8q | 0.734 | 0.604 | 0.678 | 0.616 |
| window 8, half the bias | 0.747 | 0.592 | 0.687 | 0.609 |
| decay 4q, half the bias | 0.763 | 0.602 | 0.695 | 0.616 |
| window 8, same horizon | 0.709 | 0.595 | 0.680 | 0.619 |
| decay 4q, same horizon | 0.733 | 0.609 | 0.695 | 0.630 |
| window 8, vs current GDP | 0.709 | 0.599 | 0.681 | 0.622 |
| decay 4q, vs current GDP | 0.746 | 0.622 | 0.713 | 0.647 |
| window 8, from 2022 (live rule) | 0.813 | 0.606 | 0.736 | 0.627 |

## 2024Q1-2026Q3 (11 quarters)

| Correction | AR(1) | DFM-14 | Bridge pool | DFM-14 + top 5 indicators |
|---|---:|---:|---:|---:|
| none | 0.564 | 0.344 | 0.434 | 0.327 |
| window 4 | 0.366 | 0.367 | 0.378 | 0.405 |
| window 8 | 0.340 | 0.313 | 0.351 | 0.361 |
| window 12 | 0.365 | 0.317 | 0.369 | 0.360 |
| expanding | 0.489 | 0.393* | 0.356 | 0.331 |
| decay, half-life 2q | 0.377 | 0.358 | 0.395 | 0.399 |
| decay, half-life 4q | 0.359 | 0.322 | 0.368 | 0.361 |
| decay, half-life 8q | 0.358 | 0.313 | 0.360 | 0.335 |
| window 8, half the bias | 0.394 | 0.309 | 0.367 | 0.341 |
| decay 4q, half the bias | 0.409 | 0.319 | 0.376 | 0.343 |
| window 8, same horizon | 0.338 | 0.310 | 0.356 | 0.359 |
| decay 4q, same horizon | 0.356 | 0.320 | 0.371 | 0.362 |
| window 8, vs current GDP | 0.343 | 0.322 | 0.355 | 0.364 |
| decay 4q, vs current GDP | 0.365 | 0.328 | 0.375 | 0.369 |
| window 8, from 2022 (live rule) | 0.332 | 0.300 | 0.340 | 0.341 |

\* / \*\* Diebold-Mariano p < 0.10 / 0.05 against uncorrected DFM-14.

## RMSE by horizon, 2015Q1-2026Q3 ex COVID

| Model, correction | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AR(1), none | 0.75 | 0.75 | 0.74 | 0.73 | 0.73 | 0.74 | 0.74 | 0.74 |
| AR(1), decay, half-life 4q | 0.64 | 0.64 | 0.64 | 0.64 | 0.65 | 0.72 | 0.73 | 0.72 |
| AR(1), decay 4q, half the bias | 0.67 | 0.67 | 0.67 | 0.67 | 0.67 | 0.71 | 0.71 | 0.71 |
| AR(1), decay 4q, same horizon | 0.63 | 0.63 | 0.64 | 0.64 | 0.64 | 0.72 | 0.72 | 0.72 |
| DFM-14, none | 0.65 | 0.61 | 0.62 | 0.60 | 0.59 | 0.59 | 0.60 | 0.60 |
| DFM-14, decay, half-life 4q | 0.65 | 0.61 | 0.63 | 0.61 | 0.60 | 0.61 | 0.62 | 0.63 |
| DFM-14, decay 4q, half the bias | 0.64 | 0.60 | 0.62 | 0.60 | 0.59 | 0.59 | 0.60 | 0.60 |
| DFM-14, decay 4q, same horizon | 0.70 | 0.64 | 0.64 | 0.61 | 0.60 | 0.61 | 0.62 | 0.62 |
| Bridge pool, none | 0.69 | 0.69 | 0.66 | 0.66 | 0.66 | 0.68 | 0.67 | 0.67 |
| Bridge pool, decay, half-life 4q | 0.64 | 0.63 | 0.63 | 0.64 | 0.65 | 0.65 | 0.65 | 0.65 |
| Bridge pool, decay 4q, half the bias | 0.65 | 0.64 | 0.63 | 0.63 | 0.64 | 0.65 | 0.64 | 0.64 |
| Bridge pool, decay 4q, same horizon | 0.65 | 0.64 | 0.63 | 0.64 | 0.64 | 0.65 | 0.65 | 0.65 |
| DFM-14 + top 5 indicators, none | 0.64 | 0.60 | 0.60 | 0.62 | 0.63 | 0.57 | 0.61 | 0.60 |
| DFM-14 + top 5 indicators, decay, half-life 4q | 0.63 | 0.60 | 0.61 | 0.63 | 0.66 | 0.61 | 0.66 | 0.65 |
| DFM-14 + top 5 indicators, decay 4q, half the bias | 0.63 | 0.60 | 0.60 | 0.62 | 0.64 | 0.59 | 0.63 | 0.62 |
| DFM-14 + top 5 indicators, decay 4q, same horizon | 0.66 | 0.62 | 0.61 | 0.63 | 0.66 | 0.60 | 0.65 | 0.64 |

## Forecasts on 2026-12-18 (q/q %)

| Model | Correction | 2026Q4 | 2027Q1 |
|---|---|---:|---:|
| AR(1) | decay 4q, half the bias | 0.50 | 0.38 |
| AR(1) | decay, half-life 4q | 0.70 | 0.58 |
| AR(1) | none | 0.30 | 0.18 |
| AR(1) | window 8 | 0.67 | 0.56 |
| AR(1) | window 8, from 2022 (live rule) | 0.67 | 0.56 |
| Bridge pool | decay 4q, half the bias | 0.46 | 0.51 |
| Bridge pool | decay, half-life 4q | 0.56 | 0.60 |
| Bridge pool | none | 0.37 | 0.41 |
| Bridge pool | window 8 | 0.53 | 0.57 |
| Bridge pool | window 8, from 2022 (live rule) | 0.53 | 0.57 |
| DFM-14 | decay 4q, half the bias | 0.64 | 0.52 |
| DFM-14 | decay, half-life 4q | 0.55 | 0.43 |
| DFM-14 | none | 0.74 | 0.62 |
| DFM-14 | window 8 | 0.53 | 0.41 |
| DFM-14 | window 8, from 2022 (live rule) | 0.53 | 0.41 |
| DFM-14 + top 5 indicators | decay 4q, half the bias | 0.48 | 0.54 |
| DFM-14 + top 5 indicators | decay, half-life 4q | 0.47 | 0.53 |
| DFM-14 + top 5 indicators | none | 0.49 | 0.55 |
| DFM-14 + top 5 indicators | window 8 | 0.46 | 0.52 |
| DFM-14 + top 5 indicators | window 8, from 2022 (live rule) | 0.46 | 0.52 |
