"""Model configuration: series transforms, samples and the COVID treatment."""
from __future__ import annotations

import os

import pandas as pd

# How each monthly indicator is made stationary before modelling.
#   dlog  : 100 * month-on-month log change (seasonally adjusted series)
#   yoy   : 100 * 12-month log change (not seasonally adjusted, strictly positive)
#   d12   : 12-month difference of the level (NSA series that can be zero or negative)
#   diff  : first difference (rates already seasonally adjusted)
#   level : as published (survey balances, growth rates)
TRANSFORMS: dict[str, str] = {}
for s in ["ip", "ip_manuf", "ip_energy", "ip_capital", "manuf_turn", "retail", "retail_food",
          "motor_trade", "permits_dw", "exp_goods", "imp_goods", "exp_vol", "imp_vol_cap"]:
    TRANSFORMS[s] = "dlog"
for s in ["ppi", "hicp", "hicp_core", "hicp_energy", "nights", "nights_foreign", "arrivals",
          "air_pass", "elec_cons", "gas_cons", "oil_deliv", "gasoline_deliv", "diesel_deliv",
          "bop_serv_exp", "bop_goods_exp", "ergani_hires", "ergani_exits",
          "ergani_exits_dismissal_fixed_term", "ergani_exits_voluntary", "ergani_hires_full_time",
          "ergani_hires_part_time", "ergani_hires_rotating", "credit_nfc_stock", "credit_hh_stock",
          "newloans_nfc_small", "newloans_hh_cons", "newloans_hh_house", "newloans_soleprop",
          "elec_load_net", "elec_load_hv150", "veh_cars_new", "veh_cars_total", "veh_cars_used",
          "veh_moto_total", "veh_pcars_new", "veh_pcars_total", "veh_pcars_used",
          "budget_net_revenue", "budget_taxes", "budget_vat", "budget_vat_fuel", "budget_vat_other",
          "budget_excise_energy", "budget_vehicle_tax", "budget_income_tax_pers",
          "budget_income_tax_corp",
          # Greece-specific additions (December 2026)
          "flights_gr", "flights_athens", "flights_islands", "deposits_hh_stock",
          "deposits_nfc_stock", "house_prices", "house_prices_real", "budget_exp_pib",
          "budget_exp_invest",
          # ELSTAT turnover from tax records (December 2026), NSA nominal, from 2019
          "turn_total", "turn_c_manuf", "turn_f_constr", "turn_g_trade", "turn_h_transport",
          "turn_i_accom_food", "turn_j_ict", "turn_m_prof", "turn_n_admin", "turn_r_arts",
          "turn_45_motor", "turn_46_wholesale", "turn_47_retail", "turn_55_accom", "turn_56_food"]:
    TRANSFORMS[s] = "yoy"
for s in ["ergani_balance", "bop_ca", "credit_nfc_flow", "credit_hh_flow", "gt_unemployment",
          "gt_unemp_benefit", "gt_jobs", "gt_cars", "gt_mortgage", "gt_loan", "gt_eshop",
          "gt_greece_hotels", "gt_flights_athens", "gt_greek_islands"]:
    TRANSFORMS[s] = "d12"
for s in ["unemp", "unemp_youth", "bond_10y", "spread_10y_de"]:
    TRANSFORMS[s] = "diff"
for s in ["esi", "conf_ind", "conf_serv", "conf_cons", "conf_retail", "conf_constr", "eei",
          "cons_major_purch", "credit_nfc_yoy", "credit_hh_yoy", "credit_hh_cons_yoy",
          "credit_hh_house_yoy"]:
    TRANSFORMS[s] = "level"
# every bcs_* survey column is a seasonally adjusted balance -> level (added in data.py)

# Compact, long-history set for the dynamic factor model (hard data, surveys, labour, tourism).
DFM_SERIES = [
    "ip", "ip_manuf", "manuf_turn", "retail", "exp_vol", "imp_goods", "unemp",
    "esi", "conf_ind", "conf_serv", "conf_cons", "conf_retail", "conf_constr", "eei",
    "bcs_ind_prod_exp", "bcs_serv_demand_past", "bcs_retail_activity_past",
    "nights", "arrivals", "elec_cons", "ergani_hires", "ergani_balance",
    "credit_nfc_yoy", "credit_hh_yoy", "veh_pcars_new", "hicp_core",
]

# Quarterly series kept in the monthly panel at the last month of each quarter. In a vintage the
# latest published quarter is carried forward (up to 2 months) so that monthly models can use it.
QUARTERLY_IN_MONTHLY = ["house_prices", "house_prices_real"]

# Greece-specific indicators added in December 2026 (flights, deposits, spread, house prices,
# public investment spending). Listed so that the backtest can be run with and without them:
#   NOWCAST_DROP_NEW=1     leave them out of every model (the baseline)
#   NOWCAST_DFM_NEW=1      also add the long ones to the dynamic factor model
NEW_SERIES = ["flights_gr", "flights_athens", "flights_islands", "deposits_hh_stock",
              "deposits_nfc_stock", "spread_10y_de", "house_prices", "house_prices_real",
              "budget_exp_pib", "budget_exp_invest"]
DFM_NEW = ["flights_gr", "deposits_hh_stock", "spread_10y_de", "house_prices"]
DROP_NEW = os.environ.get("NOWCAST_DROP_NEW") == "1"
if os.environ.get("NOWCAST_DFM_NEW") == "1":
    DFM_SERIES = DFM_SERIES + DFM_NEW

# Indicators with history back to the early 2000s: used by elastic net and boosting, which need
# a complete feature matrix over the training sample.
WIDE_START = "2003-01-01"

# Estimation starts here (most indicators begin in 2000-2002).
EST_START = pd.Period("2001Q1", "Q")

# COVID: quarters dropped from estimation (regressions) and masked as missing (DFM, monthly data
# Mar 2020 - Jun 2021). Evaluation reports them separately.
COVID_Q = pd.period_range("2020Q1", "2021Q2", freq="Q")
COVID_M = pd.period_range("2020-03", "2021-06", freq="M")
COVID_EVAL = pd.period_range("2020Q1", "2021Q4", freq="Q")

# Backtest: target quarters and the information dates (15th of each month).
BACKTEST_FIRST_TARGET = pd.Period("2012Q1", "Q")
CLEAN_FIRST_TARGET = pd.Period("2015Q1", "Q")  # true first releases exist from here on
ASOF_DAY = 15

# Horizon label: months from the start of the target quarter to the information date.
#   -3..-1 forecast (quarter not started), 0..2 nowcast, 3..4 backcast (before the flash estimate)
HORIZONS = list(range(-3, 5))

GDP_LAG_DAYS = 65  # ELSTAT flash quarterly accounts, roughly t+60..70 days
