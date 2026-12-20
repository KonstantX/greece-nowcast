"""What to download and which series to keep.

DATASETS: one Eurostat request each (geo=EL is added automatically). Filters are kept
narrow enough that Eurostat answers synchronously (wide requests get HTTP 413).
Each request is stored whole in the raw vintage, so extra units / adjustments are kept.

SERIES: the individual series used downstream. `sel` picks one value per remaining
dimension of the dataset. `lag_days` is the typical number of days between the END of the
reference period and the first time the value is available for Greece (approximate;
calibrate it with data/raw/release_log.csv once a few months of vintages exist).
`tf` is the suggested stationarity transform: dlog, diff, level.
"""

GEO = "EL"

DATASETS = {
    # --- Quarterly national accounts -------------------------------------------------
    "namq_10_gdp": {"unit": ["CLV20_MEUR", "CP_MEUR"], "s_adj": ["SCA", "NSA"]},
    "namq_10_a10": {"unit": ["CLV20_MEUR"], "s_adj": ["SCA"], "na_item": ["B1G"]},
    "namq_10_a10_e": {"unit": ["THS_HW"], "s_adj": ["SCA"], "nace_r2": ["TOTAL"]},
    "namq_10_fcs": {"unit": ["CLV20_MEUR"], "s_adj": ["SCA"]},
    "lfsi_emp_q": {"s_adj": ["SA"], "sex": ["T"], "age": ["Y15-64", "Y15-74", "Y20-64"]},
    "gov_10q_ggnfa": {"unit": ["MIO_EUR"], "s_adj": ["NSA"], "sector": ["S13"],
                      "na_item": ["TE", "TR", "B9"]},
    # --- Industry ---------------------------------------------------------------------
    "sts_inpr_m": {"unit": ["I21"], "nace_r2": ["B-D", "B", "C", "D", "MIG_ING", "MIG_CAG",
                                                "MIG_DCOG", "MIG_NDCOG"]},
    "sts_intv_m": {"unit": ["I21"], "nace_r2": ["C"]},
    "sts_inppd_m": {"unit": ["I21"], "nace_r2": ["B-D", "C", "MIG_NRG"]},
    # --- Trade and services -----------------------------------------------------------
    "sts_trtu_m": {"unit": ["I21"], "indic_bt": ["VOL_SLS"],
                   "nace_r2": ["G47", "G47_X_G473", "G47_FOOD", "G47_NFOOD_X_G473", "G473", "G45"]},
    # Greece reports services turnover only in value (NETTUR), by section
    "sts_setu_q": {"unit": ["I21"], "indic_bt": ["NETTUR"], "nace_r2": ["H", "I", "I55", "J", "M_STS"]},
    # --- Construction -----------------------------------------------------------------
    "sts_copr_q": {"unit": ["I21"]},
    "sts_cobp_m": {"unit": ["I21"], "cpa2_1": ["CPA_F41001_41002", "CPA_F41001", "CPA_F41002"]},
    # --- Labour -----------------------------------------------------------------------
    "une_rt_m": {"unit": ["PC_ACT", "THS_PER"], "sex": ["T"], "age": ["TOTAL", "Y_LT25"]},
    # Quarterly LFS unemployment rate (larger sample than the monthly estimate)
    "une_rt_q": {"unit": ["PC_ACT"], "sex": ["T"], "age": ["Y15-74"], "s_adj": ["SA", "NSA"]},
    # Labour cost index: wages and salaries (D11), business economy B-S
    "lc_lci_r2_q": {"unit": ["I20"], "s_adj": ["NSA", "SCA"], "lcstruct": ["D11"], "nace_r2": ["B-S"]},
    # Job vacancy rate, NACE Rev. 2.1 (jvs_q_nace2 stopped at 2025-Q4)
    "jvs_q_r21": {"indic_em": ["JVR"], "sizeclas": ["TOTAL"], "s_adj": ["SA", "NSA"], "nace_r2_1": ["B-T"]},
    # --- Prices -----------------------------------------------------------------------
    "prc_hicp_minr": {"unit": ["I25", "RCH_A"], "coicop18": ["TOTAL", "CP01", "CP04", "CP045", "CP07",
                                                              "SERV", "SERV_TRA", "CP11", "CP111", "CP112", "CP0733",
                                                              "TOT_X_NRG_FOOD", "NRG"]},
    # --- Surveys ----------------------------------------------------------------------
    "ei_bssi_m_r2": {"s_adj": ["SA"]},
    "ei_bsee_m_r2": {},
    "ei_bsco_m": {"s_adj": ["SA"]},
    # --- External trade ---------------------------------------------------------------
    "ei_eteu27_2020_m": {"partner": ["WORLD", "EXT_EU27_2020", "EU27_2020"],
                         "unit": ["MIO-EUR-SA", "MIO-EUR-NSA", "IVOL-SA"]},
    # --- Tourism and transport --------------------------------------------------------
    "tour_occ_nim": {"unit": ["NR"], "nace_r2": ["I551-I553", "I551"]},
    "tour_occ_arm": {"unit": ["NR"], "nace_r2": ["I551-I553"]},
    # Short-stay accommodation booked via online platforms (Airbnb, Booking, Expedia, Tripadvisor):
    # annual dataset with a month dimension, released in batches; turned into a monthly series in
    # nowcast_data/derived.py
    "tour_ce_omn12": {"unit": ["NR"], "c_resid": ["TOTAL", "FOR"], "indic_to": ["NGT_SP"]},
    "avia_paoc": {"freq": ["M"], "unit": ["PAS"], "tra_meas": ["PAS_CRD"],
                  "tra_cov": ["TOTAL", "INTL"], "schedule": ["TOTAL"]},
    # --- Energy -----------------------------------------------------------------------
    "ei_isen_m": {},
    "nrg_cb_em": {},
    # Oil deliveries to the domestic market (Ministry of Environment and Energy via Eurostat)
    "nrg_cb_oilm": {"nrg_bal": ["GID_OBS"], "unit": ["THS_T"],
                    "siec": ["O4600", "O4652XR5210B", "O4671XR5220B"]},
    # --- Balance of payments (Bank of Greece via Eurostat) ---------------------------
    "bop_c6_m": {"currency": ["MIO_EUR"], "bop_item": ["CA", "G", "S"], "stk_flow": ["CRE", "DEB", "BAL"],
                 "partner": ["WRL_REST"], "sector10": ["S1"], "sectpart": ["S1"]},
    # --- Financial --------------------------------------------------------------------
    "irt_lt_mcby_m": {},
    "ei_mfir_m": {},
}

# fmt: off
SERIES = [
    # id, dataset, sel, freq, lag_days, tf, description
    # Targets
    dict(id="gdp", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="B1GQ"), freq="Q", lag=65, tf="dlog", desc="Real GDP, chain-linked 2020, SCA"),
    dict(id="gdp_nsa", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="NSA", na_item="B1GQ"), freq="Q", lag=65, tf="dlog", desc="Real GDP, NSA"),
    dict(id="gdp_nom", ds="namq_10_gdp", sel=dict(unit="CP_MEUR", s_adj="SCA", na_item="B1GQ"), freq="Q", lag=65, tf="dlog", desc="Nominal GDP, SCA"),
    dict(id="cons_hh", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="P31_S14_S15"), freq="Q", lag=65, tf="dlog", desc="Household + NPISH consumption, real"),
    dict(id="cons_gov", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="P3_S13"), freq="Q", lag=65, tf="dlog", desc="Government consumption, real"),
    dict(id="gfcf", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="P51G"), freq="Q", lag=65, tf="dlog", desc="Gross fixed capital formation, real"),
    dict(id="exports", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="P6"), freq="Q", lag=65, tf="dlog", desc="Exports of goods and services, real"),
    dict(id="imports", ds="namq_10_gdp", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="P7"), freq="Q", lag=65, tf="dlog", desc="Imports of goods and services, real"),
    dict(id="gva", ds="namq_10_a10", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="B1G", nace_r2="TOTAL"), freq="Q", lag=65, tf="dlog", desc="Gross value added, real"),
    dict(id="gva_ind", ds="namq_10_a10", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="B1G", nace_r2="B-E"), freq="Q", lag=65, tf="dlog", desc="GVA industry B-E, real"),
    dict(id="gva_constr", ds="namq_10_a10", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="B1G", nace_r2="F"), freq="Q", lag=65, tf="dlog", desc="GVA construction, real"),
    dict(id="gva_trade", ds="namq_10_a10", sel=dict(unit="CLV20_MEUR", s_adj="SCA", na_item="B1G", nace_r2="G-I"), freq="Q", lag=65, tf="dlog", desc="GVA trade, transport, accommodation, real"),
    dict(id="hours_na", ds="namq_10_a10_e", sel=dict(unit="THS_HW", s_adj="SCA", na_item="EMP_DC", nace_r2="TOTAL"), freq="Q", lag=65, tf="dlog", desc="Hours worked, national accounts (EL reports hours, not persons, here)"),
    dict(id="emp_lfs", ds="lfsi_emp_q", sel=dict(s_adj="SA", sex="T", age="Y15-74", indic_em="EMP_LFS", unit="THS_PER"), freq="Q", lag=75, tf="dlog", desc="LFS employment 15-74"),
    dict(id="wages_lci", ds="lc_lci_r2_q", sel=dict(unit="I20", s_adj="NSA", lcstruct="D11", nace_r2="B-S"), freq="Q", lag=75, tf="dlog_yoy", desc="Labour cost index, wages and salaries per hour, B-S, NSA (2020=100)"),
    dict(id="unemp_q", ds="une_rt_q", sel=dict(unit="PC_ACT", s_adj="SA", sex="T", age="Y15-74"), freq="Q", lag=75, tf="diff", desc="Quarterly LFS unemployment rate 15-74, SA"),
    dict(id="unemp_q_nsa", ds="une_rt_q", sel=dict(unit="PC_ACT", s_adj="NSA", sex="T", age="Y15-74"), freq="Q", lag=75, tf="diff", desc="Quarterly LFS unemployment rate 15-74, NSA"),
    dict(id="vacancy_rate", ds="jvs_q_r21", sel=dict(indic_em="JVR", sizeclas="TOTAL", s_adj="SA", nace_r2_1="B-T"), freq="Q", lag=75, tf="diff", desc="Job vacancy rate, B-T, SA (%)"),
    dict(id="gov_exp", ds="gov_10q_ggnfa", sel=dict(unit="MIO_EUR", s_adj="NSA", sector="S13", na_item="TE"), freq="Q", lag=110, tf="dlog", desc="General government total expenditure, NSA"),
    dict(id="turn_transport", ds="sts_setu_q", sel=dict(unit="I21", s_adj="SCA", indic_bt="NETTUR", nace_r2="H"), freq="Q", lag=75, tf="dlog", desc="Turnover, transport and storage (value)"),
    dict(id="turn_accom_food", ds="sts_setu_q", sel=dict(unit="I21", s_adj="SCA", indic_bt="NETTUR", nace_r2="I"), freq="Q", lag=75, tf="dlog", desc="Turnover, accommodation and food (value)"),
    dict(id="turn_ict", ds="sts_setu_q", sel=dict(unit="I21", s_adj="SCA", indic_bt="NETTUR", nace_r2="J"), freq="Q", lag=75, tf="dlog", desc="Turnover, information and communication (value)"),
    dict(id="constr_q", ds="sts_copr_q", sel=dict(unit="I21", s_adj="SCA", indic_bt="PRD", nace_r2="F"), freq="Q", lag=75, tf="dlog", desc="Construction production, quarterly"),
    # Monthly hard data
    dict(id="ip", ds="sts_inpr_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="PRD", nace_r2="B-D"), freq="M", lag=40, tf="dlog", desc="Industrial production, total B-D"),
    dict(id="ip_manuf", ds="sts_inpr_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="PRD", nace_r2="C"), freq="M", lag=40, tf="dlog", desc="Industrial production, manufacturing"),
    dict(id="ip_energy", ds="sts_inpr_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="PRD", nace_r2="D"), freq="M", lag=40, tf="dlog", desc="Industrial production, electricity and gas"),
    dict(id="ip_capital", ds="sts_inpr_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="PRD", nace_r2="MIG_CAG"), freq="M", lag=40, tf="dlog", desc="Industrial production, capital goods"),
    dict(id="manuf_turn", ds="sts_intv_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="NETTUR", nace_r2="C"), freq="M", lag=60, tf="dlog", desc="Manufacturing turnover (nominal)"),
    dict(id="ppi", ds="sts_inppd_m", sel=dict(unit="I21", s_adj="NSA", indic_bt="PRC_PRR_DOM", nace_r2="B-D"), freq="M", lag=30, tf="dlog", desc="Producer prices, domestic market"),
    dict(id="retail", ds="sts_trtu_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="VOL_SLS", nace_r2="G47_X_G473"), freq="M", lag=58, tf="dlog", desc="Retail trade volume ex fuel"),
    dict(id="retail_food", ds="sts_trtu_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="VOL_SLS", nace_r2="G47_FOOD"), freq="M", lag=58, tf="dlog", desc="Retail trade volume, food"),
    dict(id="motor_trade", ds="sts_trtu_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="VOL_SLS", nace_r2="G45"), freq="M", lag=58, tf="dlog", desc="Motor vehicle trade volume"),
    dict(id="permits_nonres", ds="sts_cobp_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="BPRM_SQM", cpa2_1="CPA_F41002"), freq="M", lag=100, tf="dlog", desc="Building permits, non-residential, m2 of floor area"),
    dict(id="permits_total", ds="sts_cobp_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="BPRM_SQM", cpa2_1="CPA_F41001_41002"), freq="M", lag=100, tf="dlog", desc="Building permits, all buildings, m2 of floor area"),
    dict(id="permits_dw", ds="sts_cobp_m", sel=dict(unit="I21", s_adj="SCA", indic_bt="BPRM_SQM", cpa2_1="CPA_F41001"), freq="M", lag=100, tf="dlog", desc="Building permits, residential, m2 of floor area"),
    dict(id="unemp", ds="une_rt_m", sel=dict(unit="PC_ACT", s_adj="SA", sex="T", age="TOTAL"), freq="M", lag=35, tf="diff", desc="Unemployment rate, SA"),
    dict(id="unemp_youth", ds="une_rt_m", sel=dict(unit="PC_ACT", s_adj="SA", sex="T", age="Y_LT25"), freq="M", lag=35, tf="diff", desc="Youth unemployment rate, SA"),
    dict(id="hicp", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="TOTAL"), freq="M", lag=17, tf="dlog", desc="HICP all items (2025=100)"),
    dict(id="hicp_core", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="TOT_X_NRG_FOOD"), freq="M", lag=17, tf="dlog", desc="HICP ex energy and food"),
    dict(id="hicp_serv", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="SERV"), freq="M", lag=17, tf="dlog", desc="HICP services"),
    dict(id="hicp_serv_transport", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="SERV_TRA"), freq="M", lag=17, tf="dlog", desc="HICP services related to transport"),
    dict(id="hicp_rest_accom", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="CP11"), freq="M", lag=17, tf="dlog", desc="HICP restaurants and accommodation services"),
    dict(id="hicp_restaurants", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="CP111"), freq="M", lag=17, tf="dlog", desc="HICP food and beverage serving services"),
    dict(id="hicp_accom", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="CP112"), freq="M", lag=17, tf="dlog", desc="HICP accommodation services"),
    dict(id="hicp_air", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="CP0733"), freq="M", lag=17, tf="dlog", desc="HICP passenger transport by air"),
    dict(id="hicp_energy", ds="prc_hicp_minr", sel=dict(unit="I25", coicop18="NRG"), freq="M", lag=17, tf="dlog", desc="HICP energy"),
    dict(id="exp_goods", ds="ei_eteu27_2020_m", sel=dict(partner="WORLD", unit="MIO-EUR-SA", stk_flow="EXP", indic="ET-T"), freq="M", lag=45, tf="dlog", desc="Goods exports, EUR, SA"),
    dict(id="imp_goods", ds="ei_eteu27_2020_m", sel=dict(partner="WORLD", unit="MIO-EUR-SA", stk_flow="IMP", indic="ET-T"), freq="M", lag=45, tf="dlog", desc="Goods imports, EUR, SA"),
    dict(id="exp_vol", ds="ei_eteu27_2020_m", sel=dict(partner="WORLD", unit="IVOL-SA", stk_flow="EXP", indic="ET-T"), freq="M", lag=45, tf="dlog", desc="Goods export volume index, SA"),
    dict(id="imp_vol_cap", ds="ei_eteu27_2020_m", sel=dict(partner="WORLD", unit="IVOL-SA", stk_flow="IMP", indic="ET-CAP"), freq="M", lag=45, tf="dlog", desc="Capital goods import volume, SA"),
    dict(id="nights", ds="tour_occ_nim", sel=dict(unit="NR", c_resid="TOTAL", nace_r2="I551-I553"), freq="M", lag=60, tf="dlog_yoy", desc="Nights spent in tourist accommodation, NSA"),
    dict(id="nights_foreign", ds="tour_occ_nim", sel=dict(unit="NR", c_resid="FOR", nace_r2="I551-I553"), freq="M", lag=60, tf="dlog_yoy", desc="Nights spent by non-residents, NSA"),
    dict(id="arrivals", ds="tour_occ_arm", sel=dict(unit="NR", c_resid="TOTAL", nace_r2="I551-I553"), freq="M", lag=60, tf="dlog_yoy", desc="Arrivals at tourist accommodation, NSA"),
    dict(id="air_pass", ds="avia_paoc", sel=dict(unit="PAS", tra_meas="PAS_CRD", tra_cov="TOTAL", schedule="TOTAL"), freq="M", lag=90, tf="dlog_yoy", desc="Air passengers carried, NSA"),
    dict(id="elec_cons", ds="ei_isen_m", sel=dict(s_adj="NSA", indic="IS-CEL-GWH"), freq="M", lag=45, tf="dlog_yoy", desc="Electricity consumption, GWh, NSA"),
    dict(id="gas_cons", ds="ei_isen_m", sel=dict(s_adj="NSA", indic="IS-CNG-TJ"), freq="M", lag=45, tf="dlog_yoy", desc="Natural gas consumption, TJ, NSA"),
    dict(id="oil_deliv", ds="nrg_cb_oilm", sel=dict(nrg_bal="GID_OBS", unit="THS_T", siec="O4600"), freq="M", lag=70, tf="dlog_yoy", desc="Oil products, gross inland deliveries, thousand t"),
    dict(id="gasoline_deliv", ds="nrg_cb_oilm", sel=dict(nrg_bal="GID_OBS", unit="THS_T", siec="O4652XR5210B"), freq="M", lag=70, tf="dlog_yoy", desc="Motor gasoline (excl. bio) deliveries, thousand t"),
    dict(id="diesel_deliv", ds="nrg_cb_oilm", sel=dict(nrg_bal="GID_OBS", unit="THS_T", siec="O4671XR5220B"), freq="M", lag=70, tf="dlog_yoy", desc="Gas oil and diesel (excl. bio) deliveries, thousand t"),
    dict(id="bop_serv_exp", ds="bop_c6_m", sel=dict(currency="MIO_EUR", bop_item="S", stk_flow="CRE", partner="WRL_REST", sector10="S1", sectpart="S1"), freq="M", lag=50, tf="dlog_yoy", desc="Services exports (BoP credit), EUR mn, NSA: mostly travel and shipping"),
    dict(id="bop_goods_exp", ds="bop_c6_m", sel=dict(currency="MIO_EUR", bop_item="G", stk_flow="CRE", partner="WRL_REST", sector10="S1", sectpart="S1"), freq="M", lag=50, tf="dlog_yoy", desc="Goods exports (BoP credit), EUR mn, NSA"),
    dict(id="bop_ca", ds="bop_c6_m", sel=dict(currency="MIO_EUR", bop_item="CA", stk_flow="BAL", partner="WRL_REST", sector10="S1", sectpart="S1"), freq="M", lag=50, tf="level", desc="Current account balance, EUR mn, NSA"),
    # Surveys (published before the month ends)
    dict(id="esi", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-ESI-I"), freq="M", lag=-2, tf="level", desc="Economic sentiment indicator"),
    dict(id="conf_ind", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-ICI-BAL"), freq="M", lag=-2, tf="level", desc="Industrial confidence"),
    dict(id="conf_serv", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-SCI-BAL"), freq="M", lag=-2, tf="level", desc="Services confidence"),
    dict(id="conf_cons", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-CSMCI-BAL"), freq="M", lag=-2, tf="level", desc="Consumer confidence"),
    dict(id="conf_retail", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-RCI-BAL"), freq="M", lag=-2, tf="level", desc="Retail confidence"),
    dict(id="conf_constr", ds="ei_bssi_m_r2", sel=dict(s_adj="SA", indic="BS-CCI-BAL"), freq="M", lag=-2, tf="level", desc="Construction confidence"),
    dict(id="eei", ds="ei_bsee_m_r2", sel=dict(s_adj="SA", indic="BS-EEI-I", unit="INX"), freq="M", lag=-2, tf="level", desc="Employment expectations indicator"),
    dict(id="cons_major_purch", ds="ei_bsco_m", sel=dict(s_adj="SA", indic="BS-MP-NY", unit="BAL"), freq="M", lag=-2, tf="level", desc="Consumers: major purchases next 12m"),
    # Financial
    dict(id="bond_10y", ds="irt_lt_mcby_m", sel=dict(int_rt="MCBY"), freq="M", lag=5, tf="diff", desc="10y government bond yield (Maastricht)"),
]
# fmt: on

# OECD Short-term economic statistics revisions database (monthly editions = vintages).
# Key order: REF_AREA.FREQ.MEASURE.UNIT_MEASURE.ACTIVITY.EDITION
OECD_REVISIONS = {
    "flow": "OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS,",
    "keys": {
        "gdp": "GRC.Q.B1GQ_Q...",          # real GDP, national currency
        "gdp_nom": "GRC.Q.B1GQ_V...",
        "cons_hh": "GRC.Q.P3_S1M_Q...",
        "cons_gov": "GRC.Q.P3_S13_Q...",
        "exports": "GRC.Q.P6_Q...",
        "imports": "GRC.Q.P7_Q...",
        "emp": "GRC.Q.EMP...",
        "ip": "GRC.M.PRVM...",
        "retail": "GRC.M.TOVM...",
        "unemp": "GRC.M.UNEMP...",
        "cpi": "GRC.M.CP...",
    },
}
