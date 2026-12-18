# DFM-14 out of sample: real-time selection, combinations and tourism block

RMSE in percentage points against the first OECD release, equal weight per target quarter and horizon (Fcst m1 to Back m2). Ratio to AR(1) in brackets. DM p-values compare each model with DFM-14 on squared errors averaged per quarter.

## 2015Q1-2026Q3 ex COVID (39 quarters, 312 forecasts)

| Model | RMSE | vs AR(1) | Bias | DM p vs DFM-14 |
|---|---:|---:|---:|---:|
| AR(1) | 0.741 | 1.00 | -0.375 | 0.22 |
| Bridge pool | 0.673 | 0.91 | -0.293 | 0.41 |
| U-MIDAS pool | 0.673 | 0.91 | -0.282 | 0.42 |
| DFM-14 | 0.607 | 0.82 | +0.032 |  |
| Selected, expanding | 0.614 | 0.83 | +0.094 | 0.68 |
| Selected, rolling 12q | 0.592 | 0.80 | +0.068 | 0.38 |
| Selected, by horizon | 0.602 | 0.81 | +0.083 | 0.75 |
| Equal: DFM-14, bridge, U-MIDAS | 0.616 | 0.83 | -0.181 | 0.87 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.618 | 0.83 | -0.183 | 0.84 |
| DFM-14 + flights | 0.605 | 0.82 | +0.055 | 0.87 |
| DFM-14 + tourism factor | 0.728 | 0.98 | +0.016 | 0.14 |
| DFM-14 + tourism factor with flights | 0.604 | 0.81 | +0.075 | 0.85 |

## 2015Q1-2019Q4 (20 quarters, 160 forecasts)

| Model | RMSE | vs AR(1) | Bias | DM p vs DFM-14 |
|---|---:|---:|---:|---:|
| AR(1) | 0.609 | 1.00 | -0.227 | 1.00 |
| Bridge pool | 0.618 | 1.01 | -0.275 | 0.91 |
| U-MIDAS pool | 0.614 | 1.01 | -0.248 | 0.94 |
| DFM-14 | 0.609 | 1.00 | -0.082 |  |
| Selected, expanding | 0.607 | 1.00 | +0.015 | 0.95 |
| Selected, rolling 12q | 0.579 | 0.95 | -0.028 | 0.22 |
| Selected, by horizon | 0.599 | 0.98 | +0.006 | 0.72 |
| Equal: DFM-14, bridge, U-MIDAS | 0.590 | 0.97 | -0.202 | 0.74 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.591 | 0.97 | -0.203 | 0.75 |
| DFM-14 + flights | 0.609 | 1.00 | -0.082 | 0.33 |
| DFM-14 + tourism factor | 0.609 | 1.00 | -0.025 | 0.98 |
| DFM-14 + tourism factor with flights | 0.610 | 1.00 | -0.024 | 0.93 |

## 2022Q1-2026Q3 (19 quarters, 152 forecasts)

| Model | RMSE | vs AR(1) | Bias | DM p vs DFM-14 |
|---|---:|---:|---:|---:|
| AR(1) | 0.858 | 1.00 | -0.531 | 0.18 |
| Bridge pool | 0.726 | 0.85 | -0.313 | 0.39 |
| U-MIDAS pool | 0.731 | 0.85 | -0.319 | 0.39 |
| DFM-14 | 0.606 | 0.71 | +0.152 |  |
| Selected, expanding | 0.622 | 0.73 | +0.178 | 0.36 |
| Selected, rolling 12q | 0.606 | 0.71 | +0.170 | 1.00 |
| Selected, by horizon | 0.604 | 0.70 | +0.164 | 0.95 |
| Equal: DFM-14, bridge, U-MIDAS | 0.642 | 0.75 | -0.160 | 0.70 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.646 | 0.75 | -0.162 | 0.67 |
| DFM-14 + flights | 0.601 | 0.70 | +0.199 | 0.85 |
| DFM-14 + tourism factor | 0.835 | 0.97 | +0.058 | 0.14 |
| DFM-14 + tourism factor with flights | 0.597 | 0.70 | +0.180 | 0.77 |

## 2024Q1-2026Q3 (11 quarters, 88 forecasts)

| Model | RMSE | vs AR(1) | Bias | DM p vs DFM-14 |
|---|---:|---:|---:|---:|
| AR(1) | 0.564 | 1.00 | -0.447 | 0.14 |
| Bridge pool | 0.434 | 0.77 | -0.256 | 0.47 |
| U-MIDAS pool | 0.437 | 0.77 | -0.264 | 0.44 |
| DFM-14 | 0.344 | 0.61 | +0.156 |  |
| Selected, expanding | 0.383 | 0.68 | +0.176 | 0.02 |
| Selected, rolling 12q | 0.369 | 0.65 | +0.165 | 0.02 |
| Selected, by horizon | 0.360 | 0.64 | +0.138 | 0.23 |
| Equal: DFM-14, bridge, U-MIDAS | 0.348 | 0.62 | -0.121 | 0.96 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.350 | 0.62 | -0.121 | 0.94 |
| DFM-14 + flights | 0.375 | 0.66 | +0.200 | 0.04 |
| DFM-14 + tourism factor | 0.456 | 0.81 | +0.321 | 0.06 |
| DFM-14 + tourism factor with flights | 0.363 | 0.64 | +0.166 | 0.33 |

## RMSE by horizon, 2015Q1-2026Q3 ex COVID

| Model | Fcst m1 | Fcst m2 | Fcst m3 | Now m1 | Now m2 | Now m3 | Back m1 | Back m2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AR(1) | 0.75 | 0.75 | 0.74 | 0.73 | 0.73 | 0.74 | 0.74 | 0.74 |
| Bridge pool | 0.69 | 0.69 | 0.66 | 0.66 | 0.66 | 0.68 | 0.67 | 0.67 |
| U-MIDAS pool | 0.69 | 0.69 | 0.67 | 0.66 | 0.66 | 0.68 | 0.67 | 0.67 |
| DFM-14 | 0.65 | 0.61 | 0.62 | 0.60 | 0.59 | 0.59 | 0.60 | 0.60 |
| Selected, expanding | 0.62 | 0.59 | 0.65 | 0.61 | 0.61 | 0.60 | 0.61 | 0.61 |
| Selected, rolling 12q | 0.62 | 0.59 | 0.61 | 0.59 | 0.58 | 0.58 | 0.58 | 0.58 |
| Selected, by horizon | 0.63 | 0.60 | 0.62 | 0.62 | 0.59 | 0.58 | 0.58 | 0.59 |
| Equal: DFM-14, bridge, U-MIDAS | 0.63 | 0.61 | 0.62 | 0.61 | 0.61 | 0.61 | 0.61 | 0.62 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.64 | 0.62 | 0.63 | 0.61 | 0.61 | 0.61 | 0.61 | 0.61 |
| DFM-14 + flights | 0.64 | 0.60 | 0.62 | 0.60 | 0.59 | 0.59 | 0.60 | 0.60 |
| DFM-14 + tourism factor | 0.63 | 0.61 | 0.63 | 0.67 | 0.74 | 0.74 | 0.85 | 0.89 |
| DFM-14 + tourism factor with flights | 0.62 | 0.59 | 0.63 | 0.61 | 0.58 | 0.59 | 0.60 | 0.61 |

## Specification chosen in real time

Selection starts once 8 released quarters can be scored (2013-09-15). Share of forecast dates:

| Specification | Expanding | Rolling 12q |
|---|---:|---:|
| 14x1p3 | 39% | 0% |
| 14x1p4 | 26% | 0% |
| 19x1p4 | 25% | 20% |
| 19x1p3 | 7% | 4% |
| 19x1p1 | 2% | 18% |
| 14x2p3 | 1% | 0% |
| 19x2p1 | 0% | 47% |
| 14x1p1 | 0% | 8% |
| 14x2p4 | 0% | 2% |
| 19x2p4 | 0% | 1% |

On 2026-12-18: expanding choice 14x1p4, rolling choice 19x1p1.

## Accuracy weights on 2026-12-18

Inverse MSE per horizon over every released quarter (pandemic excluded).

| Horizon | DFM-14 | Bridge | U-MIDAS |
|---|---:|---:|---:|
| -1 | 0.26 | 0.37 | 0.37 |
| 2 | 0.37 | 0.31 | 0.31 |

## Forecasts on 2026-12-18 (q/q %)

| Model | 2026Q4 | 2027Q1 |
|---|---:|---:|
| AR(1) | 0.30 | 0.18 |
| Bridge pool | 0.37 | 0.41 |
| U-MIDAS pool | 0.40 | 0.37 |
| DFM-14 | 0.74 | 0.62 |
| Selected, expanding | 0.81 | 0.67 |
| Selected, rolling 12q | 0.79 | 0.68 |
| Selected, by horizon | 0.80 | 0.68 |
| Equal: DFM-14, bridge, U-MIDAS | 0.50 | 0.46 |
| Weighted: DFM-14, bridge, U-MIDAS | 0.51 | 0.45 |
| DFM-14 + flights | 0.82 | 0.68 |
| DFM-14 + tourism factor | 0.89 | 0.70 |
| DFM-14 + tourism factor with flights | 0.79 | 0.65 |
