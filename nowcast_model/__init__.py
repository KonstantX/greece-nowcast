"""Nowcasting models for Greek real GDP growth (q/q, seasonally and calendar adjusted).

Layers:
- config:    which series enter, how each is transformed, COVID window, evaluation windows
- data:      transformed monthly panel, publication lags, pseudo-real-time vintages, real-time GDP
- models:    AR / random walk benchmarks, pooled bridge, pooled U-MIDAS, elastic net,
             gradient boosting, mixed-frequency dynamic factor model, pooled combination
- backtest:  rolls the models over past information sets
- evaluate:  error statistics, relative RMSE, Diebold-Mariano tests
"""
