# DFM-14 historical replay

[Methodology and findings](../../docs/dfm14_report/main.pdf) · [Overleaf source](../../docs/dfm14_report/main.tex) · [Release archive](../../data/processed/vintages/)

The forecast date determines which GDP and monthly releases enter estimation. The evaluation target is real GDP growth measured one year after the first OECD observation. The correction uses only announced first releases, subject to both the OECD edition and the model's GDP publication rule. The original model, archived raw forecasts and live log remain unchanged.

| Specification | Full RMSE | Recent RMSE | Recent bias |
|---|---:|---:|---:|
| Frozen | 0.694 | 0.340 | +0.216 |
| Frozen corrected | 0.694 | 0.260 | +0.025 |
| Expanded vintages | 0.700 | 0.362 | +0.249 |
| Expanded corrected | 0.695 | 0.269 | −0.017 |

Units are percentage points. The full one-year sample covers 2015–19 and 2022Q1–2025Q3 (35 quarters). Recent results start in 2024Q1 (seven quarters). The corrected replay's RMSE difference from the corrected benchmark is +0.0018 points with a paired 95% block bootstrap interval of −0.011 to +0.013. The recent bias improvement warrants monitoring over more quarters.

## Reproduce from a clean checkout

Use the commit containing this study so that subsequent data updates do not alter the input panel. Run from the repository root in an isolated Python environment. The tested numerical environment used Python 3.12.14 and the following versions.

```sh
python -m pip install numpy==2.3.5 pandas==3.0.1 scipy==1.18.1 statsmodels==0.15.0 patsy==1.0.3
python -m scripts.evaluate_dfm14_vintages --workers 2 --check
```

Set OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and OMP_NUM_THREADS to 1 before starting Python. Adjust worker count to available memory. Verification runs 256 fits for 128 dates, compares all three CSVs within 1e-8 absolute tolerance for floating-point values and leaves files untouched. Different numerical libraries can change convergence. Omit `--check` to write the outputs. The two benchmark columns use [archived DFM-14 forecasts](../dfm14/forecasts.csv) and the existing recursive bias rule. Only the two research panels are refitted.

The report is standalone. Compile `main.tex` with pdfLaTeX twice or upload it directly to Overleaf.

## Reading the results

- [Forecasts](forecasts.csv) contains 312 scored predictions plus two open targets. Subtract `year`, `actual` (first OECD observation) or `latest` (December 2026 vintage) from a forecast for the signed error. Positive values indicate overprediction. Horizons −3 through 4 count months relative to the quarter's first month.
- `raw` and `confirmed` are the frozen and corrected benchmarks. `expanded` replays available releases. `supported` removes monthly values without archival support and changes the number of eligible inputs. It is a sensitivity test. The suffix `_bc` denotes the recursive correction. Count iteration diagnostics once per date.
- [Scores](scores.csv) pools forecast errors. The pre and post periods end in 2019 and start in 2022 respectively. The eight-quarter window begins in 2024Q4 and has fewer mature outcomes. Matched comparisons require a one-year outcome. Uncapped comparisons retain expanded fits with 11–199 iterations. Low and high bound the RMSE difference versus confirmed using 5,000 paired, four-quarter circular block draws within eras, seed 907. Wins count quarters with strictly lower MSE.
- [Coverage](coverage.csv) counts transformed observations before the minimum history requirement. OECD unemployment and the two OECD proxies for industry and retail count as archived. Export volume, imports and electricity still rely on lagged latest data, as do missing survey histories and earlier tourism and ERGANI observations. The latter values may contain later revisions.
