"""Build the static website (GitHub Pages) from the processed data and the release calendar.

    python scripts/build_site.py                 # writes _site/
    python scripts/build_site.py --out somewhere

The page itself (HTML, CSS, JS) lives in site/ and is copied as is. This script adds
site data files:

    data/indicators.json   headline indicators: latest value, change, release dates, history
    data/calendar.json     release calendar with the datasets each release feeds
    data/nowcast.json      GDP nowcast: current headline, next GDP release, recent quarters
                           (nowcast before the first release, first release, estimate a year later)
    data/meta.json         build time, data vintage, sources

To add a headline indicator, add an entry to INDICATORS below. A series whose row in
data/processed/series_catalog.csv says publishable = false is never written to the site.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
CALENDAR = ROOT / "calendar" / "releases.csv"
ERGANI_INDEX = ROOT / "data" / "raw" / "ergani" / "reports.csv"
SITE_SRC = ROOT / "site"
LIVE = ROOT / "results" / "live" / "dfm14"
REPLAY = ROOT / "results" / "dfm14_vintages" / "forecasts.csv"
GDP_FIRST = PROCESSED / "oecd_gdp_first_release.csv"
NOWCAST_QUARTERS = 8          # released quarters shown in the nowcast chart
GDP_LAG_DAYS = 65             # fallback release lag when a quarter is not in the calendar

HISTORY_START = "2010"   # first year kept for charts

# --- Headline indicators -----------------------------------------------------------------
# Each entry: which series, how it is shown, and where its release dates come from.
#   series   series id(s) in eurostat_long.csv or "ergani:<column>" for ergani_monthly.csv
#   show     "yoy" (% change on a year earlier), "level"
#   change   "pp" (difference in percentage points), "pts" (index points), "pct" (growth)
#   polarity 1 if a rise is good news, -1 if bad (unemployment), 0 if neither (prices, yields)
#   dataset  Eurostat dataset matched against calendar/releases.csv for release dates
#   match    optional text the release name must contain (when several releases feed a dataset)
INDICATORS = [
    # ---- Greek economy / Headline ----
    dict(id="gdp", pages=["headline"], group="Activity", title="Real GDP", wide=True, series=["gdp"], show="yoy",
         unit="% y/y", change="pp", chart="bar", extra="qoq", dataset="namq_10_gdp",
         match="quarterly national accounts",
         note="Chain-linked volumes, seasonally and calendar adjusted.",
         source="ELSTAT via Eurostat (namq_10_gdp)"),
    dict(id="ip", pages=["headline"], group="Activity", title="Industrial production", series=["ip"], show="yoy",
         unit="% y/y", change="pp", chart="line", dataset="sts_inpr_m", smooth=3,
         note="Total industry (B-D), seasonally and calendar adjusted. Line: 3-month average.",
         source="ELSTAT via Eurostat (sts_inpr_m)"),
    dict(id="retail", pages=["headline"], group="Activity", title="Retail sales volume", series=["retail"],
         show="yoy", unit="% y/y", change="pp", chart="line", dataset="sts_trtu_m", match="retail trade", smooth=3,
         note="Retail trade excluding motor fuel, seasonally and calendar adjusted. Line: 3-month average.",
         source="ELSTAT via Eurostat (sts_trtu_m)"),
    dict(id="tourism", pages=["headline"], group="Activity", title="Tourist nights, non-residents",
         series=["nights_foreign"], show="yoy", unit="% y/y", change="pp", chart="line", dataset="tour_occ_nim",
         match="nights spent", smooth=3, axis=[-40, 60],
         note="Nights spent by non-residents in tourist accommodation. Line: 3-month average. Axis capped "
              "at -40% and +60%.",
         source="ELSTAT via Eurostat (tour_occ_nim)"),
    dict(id="exports", pages=["headline"], group="Activity", title="Goods exports, volume", series=["exp_vol"],
         show="yoy", unit="% y/y", change="pp", chart="line", dataset="ei_eteu27_2020_m", smooth=3,
         axis=[-40, 60],
         note="Volume of goods exports to all destinations, seasonally adjusted. Line: 3-month average. "
              "Axis capped at -40% and +60%.",
         source="ELSTAT via Eurostat (ei_eteu27_2020_m)"),
    dict(id="hicp", pages=["headline"], group="Prices and sentiment", title="Inflation (HICP)",
         series=["hicp", "hicp_core"], labels=["Headline", "Core"], show="yoy", unit="% y/y", change="pp",
         chart="line", dataset="prc_hicp_minr", match="harmonised", polarity=0,
         extras=[dict(series="hicp_core", label="Core", unit="%")],
         note="Harmonised index of consumer prices. Core excludes energy and food.",
         source="ELSTAT via Eurostat (prc_hicp_minr)"),
    dict(id="esi", pages=["headline"], group="Prices and sentiment", title="Economic sentiment", series=["esi"],
         show="level", unit="index", change="pts", chart="line", dataset="ei_bssi_m_r2", ref_line=100,
         note="Economic sentiment indicator; long-term average = 100.",
         source="European Commission (DG ECFIN) business and consumer surveys"),
    dict(id="bond", pages=["headline"], group="Prices and sentiment", title="10-year government bond yield",
         series=["bond_10y"], show="level", unit="%", change="pp", chart="line", dataset="irt_lt_mcby_m",
         polarity=0,
         note="Monthly average of the 10-year benchmark (Maastricht criterion yield).",
         source="Bank of Greece via Eurostat (irt_lt_mcby_m)"),

    # ---- Greek economy / Labour market ----
    dict(id="unemp", pages=["labour"], group="Employment", title="Unemployment rate",
         series=["unemp", "unemp_youth"], labels=["Total", "Under 25"], tf=["level", "level"], show="level",
         unit="%", change="pp", chart="line", dataset="une_rt_m", polarity=-1,
         extras=[dict(series="unemp_youth", label="Under 25", unit="%")],
         note="Monthly estimates, seasonally adjusted. Total: ages 15-74.",
         source="ELSTAT via Eurostat (une_rt_m)"),
    dict(id="ergani", pages=["labour"], group="Employment", title="Private-sector hires and exits (ERGANI)",
         wide=True, series=["ergani:hires", "ergani:exits"], labels=["Hires", "Exits"], show="level",
         unit="jobs", change="yoy_level", chart="line", headline="ergani:balance", headline_label="Net balance",
         release_from="ergani",
         note="Monthly flows of private-sector employees. Net balance = hires minus exits; compare with the "
              "same month a year earlier.",
         source="Ministry of Labour, ERGANI monthly report"),
    dict(id="ergani12", pages=["labour"], group="Employment", title="ERGANI net balance, 12m sum",
         series=["ergani:balance"], tf=["sum12"], show="level", unit="jobs", change="diff", chart="line",
         release_from="ergani", ref_line=0,
         note="Sum of monthly net balances over the last 12 months. Removes seasonality.",
         source="Ministry of Labour, ERGANI monthly report"),
    dict(id="emp", pages=["labour"], group="Employment", title="Employment (LFS)", series=["emp_lfs"],
         show="yoy", unit="% y/y", change="pp", chart="bar", dataset="lfsi_emp_q", match="labour force survey",
         note="Employed persons aged 15-74, Labour Force Survey, seasonally adjusted.",
         source="ELSTAT via Eurostat (lfsi_emp_q)"),
    dict(id="eei", pages=["labour"], group="Employment", title="Employment expectations",
         series=["eei"], show="level", unit="index", change="pts", chart="line", dataset="ei_bsee_m_r2",
         ref_line=100,
         note="Employment expectations indicator from business surveys; long-term average = 100.",
         source="European Commission (DG ECFIN) business and consumer surveys"),
    dict(id="wages", pages=["labour"], group="Wages and labour demand", title="Wage growth vs inflation", wide=True,
         series=["wages_lci", "hicp"], labels=["Wages", "HICP inflation"], tf=["yoy", "q_yoy"], show="yoy",
         derived="real_wage", unit="% y/y", change="pp", chart="line", dataset="lc_lci_r2_q",
         match="index of wages cost",
         extras=[dict(series="hicp", label="HICP", unit="%"), dict(series="real_wage", label="Real wages", unit="%")],
         note="Wages: labour cost index, wages and salaries per hour worked, business economy (B-S), "
              "y/y on unadjusted data. HICP: quarterly average, y/y. Real wages: wages deflated by HICP.",
         source="ELSTAT via Eurostat (lc_lci_r2_q, prc_hicp_minr)"),
    dict(id="vacancy", pages=["labour"], group="Wages and labour demand", title="Job vacancy rate",
         series=["vacancy_rate"], show="level", unit="%", change="pp", chart="line", dataset="jvs_q_r21",
         match="job vacancies", polarity=0,
         note="Vacancies as % of occupied plus vacant posts, NACE Rev. 2.1 B-T, seasonally adjusted.",
         source="ELSTAT via Eurostat (jvs_q_r21)"),
]

PAGES = [dict(id="headline", title="Headline"), dict(id="labour", title="Labour market")]

def _num(x):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, 4)


def blocked_series() -> set[str]:
    """Series the catalog marks as not publishable (column may not exist yet)."""
    path = PROCESSED / "series_catalog.csv"
    if not path.exists():
        return set()
    cat = pd.read_csv(path, dtype=str)
    if "publishable" not in cat.columns:
        return blocked_by_registry()
    flag = cat["publishable"].fillna("true").str.strip().str.lower()
    return set(cat.loc[flag.isin(["false", "0", "no", "n"]), "series"]) | blocked_by_registry()


def blocked_by_registry() -> set[str]:
    """Series whose raw data may not be published per data/processed/series_registry.csv
    (publishable other than 'yes', e.g. 'outputs only' for licensed PMI)."""
    path = PROCESSED / "series_registry.csv"
    if not path.exists():
        return set()
    reg = pd.read_csv(path, dtype=str)
    flag = reg["publishable"].fillna("yes").str.strip().str.lower()
    return set(reg.loc[flag != "yes", "id"])


def load_series() -> dict[str, pd.Series]:
    """All series as pandas Series indexed by Period (monthly or quarterly)."""
    out: dict[str, pd.Series] = {}
    long = pd.read_csv(PROCESSED / "eurostat_long.csv", dtype={"period": str})
    for sid, g in long.groupby("series"):
        freq = g["freq"].iloc[0]
        idx = pd.PeriodIndex(g["period"].str.replace("-Q", "Q"), freq="Q" if freq == "Q" else "M")
        s = pd.Series(g["value"].to_numpy(dtype=float), index=idx).sort_index()
        out[sid] = s[~s.index.duplicated(keep="last")]
    erg = PROCESSED / "ergani_monthly.csv"
    if erg.exists():
        e = pd.read_csv(erg, dtype={"period": str})
        idx = pd.PeriodIndex(e["period"], freq="M")
        for col in ("hires", "exits", "balance", "exits_dismissal_fixed_term", "exits_voluntary"):
            if col in e:
                out[f"ergani:{col}"] = pd.Series(e[col].to_numpy(dtype=float), index=idx).dropna()
    return out


def yoy(s: pd.Series) -> pd.Series:
    lag = 4 if s.index.freqstr.startswith("Q") else 12
    full = s.reindex(pd.period_range(s.index.min(), s.index.max(), freq=s.index.freq))
    return (full / full.shift(lag) - 1) * 100


def transform(s: pd.Series, tf: str) -> pd.Series:
    if tf == "yoy":
        return yoy(s)
    if tf == "sum12":
        full = s.reindex(pd.period_range(s.index.min(), s.index.max(), freq=s.index.freq))
        return full.rolling(12).sum()
    if tf == "q_yoy":                                   # monthly -> complete-quarter average -> y/y
        q = s.groupby(s.index.asfreq("Q")).agg(["mean", "count"])
        return yoy(q.loc[q["count"] == 3, "mean"])
    return s


def period_label(p: pd.Period) -> str:
    if p.freqstr.startswith("Q"):
        return f"Q{p.quarter} {p.year}"
    return p.strftime("%b %Y")


def period_key(p: pd.Period) -> str:
    return f"{p.year}-Q{p.quarter}" if p.freqstr.startswith("Q") else p.strftime("%Y-%m")


def load_calendar() -> list[dict]:
    if not CALENDAR.exists():
        return []
    with CALENDAR.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["datasets"] = [d for d in (r.get("datasets") or "").split() if d]
        r["release"] = r["release"].strip(" ,–-")
        r["reference_period"] = r["reference_period"].strip(" ,–-")
    return rows


MONTH_NAMES = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], 1)}


def ref_key(ref: str) -> str | None:
    """'October 2026' -> '2026-10'; '3rd quarter 2026' -> '2026-Q3'; else None."""
    parts = ref.lower().replace(",", " ").split()
    if len(parts) == 2 and parts[0] in MONTH_NAMES and parts[1].isdigit():
        return f"{parts[1]}-{MONTH_NAMES[parts[0]]:02d}"
    if len(parts) == 3 and parts[1] == "quarter" and parts[0][:1].isdigit() and parts[2].isdigit():
        return f"{parts[2]}-Q{parts[0][0]}"
    return None


def feeds(row: dict, cfg: dict) -> bool:
    if cfg.get("dataset") not in row["datasets"]:
        return False
    return not cfg.get("match") or cfg["match"] in row["release"].lower()


def release_dates(cal: list[dict], cfg: dict, period: str, today: date) -> dict:
    """Release that published the latest period we hold, the next one, and any release already
    out whose figures have not reached Eurostat yet."""
    if not cfg.get("dataset"):
        return {}
    hits = [r for r in cal if feeds(r, cfg)]
    past = [r for r in hits if r["date"] <= today.isoformat()]
    fut = [r for r in hits if r["date"] > today.isoformat()]
    def pick(r):
        k = ref_key(r["reference_period"])
        short = period_label(pd.Period(k.replace("-Q", "Q"), "Q" if "Q" in k else "M")) if k else r["reference_period"]
        return dict(date=r["date"], release=r["release"], ref=short, source=r["source"])
    out = {}
    same = [r for r in past if ref_key(r["reference_period"]) == period]
    if same:
        out["last"] = pick(same[-1])
        newer = [r for r in past if r["date"] > same[-1]["date"]
                 and (ref_key(r["reference_period"]) or "") > period]
        if newer:
            out["pending"] = pick(newer[-1])
    elif past:
        out["last"] = pick(past[-1])
    if fut:
        out["next"] = pick(fut[0])
    return out


def ergani_release() -> dict:
    """ERGANI reports have no fixed date: report the latest one and the month it was uploaded."""
    if not ERGANI_INDEX.exists():
        return {}
    idx = pd.read_csv(ERGANI_INDEX, dtype=str)
    idx = idx[idx["report_period"].notna()]
    upload = idx["url"].str.extract(r"/uploads/(\d{4})/(\d{2})/")
    idx = idx.assign(upload=upload[0] + "-" + upload[1]).sort_values(["report_period", "upload"])
    last = idx.iloc[-1]
    return {"last": dict(month=last["upload"], ref=pd.Period(last["report_period"], "M").strftime("%b %Y"),
                         release="ERGANI monthly report", source="Ministry of Labour", url=last["url"]),
            "next": dict(note="No fixed date; usually one to two months after the reference month.")}


def build_indicator(cfg: dict, data: dict[str, pd.Series], cal: list[dict], today: date,
                    blocked: set[str]) -> dict | None:
    ids = cfg["series"] + ([cfg["headline"]] if cfg.get("headline") else [])
    if any(i in blocked for i in ids) or any(i not in data for i in ids):
        missing = [i for i in ids if i not in data]
        print(f"skip {cfg['id']}: " + (f"missing {missing}" if missing else "not publishable"))
        return None

    tfs = cfg.get("tf") or [cfg["show"]] * len(cfg["series"])
    shown = {sid: transform(data[sid], tf).dropna() for sid, tf in zip(cfg["series"], tfs)}
    labels = list(cfg.get("labels") or [cfg["title"]])
    order = list(cfg["series"])
    if cfg.get("derived") == "real_wage":
        w, p = shown[cfg["series"][0]], shown[cfg["series"][1]]
        shown["real_wage"] = (((1 + w / 100) / (1 + p.reindex(w.index) / 100) - 1) * 100).dropna()
        order.append("real_wage")
        labels.append("Real wages")

    main_id = cfg.get("headline") or cfg["series"][0]
    main = shown.get(main_id)
    if main is None:
        main = data[main_id].dropna()
    last_p = main.index.max()
    value = main.loc[last_p]

    change = None
    compare = None
    if cfg["change"] == "yoy_level":
        prev_p = last_p - 12
        if prev_p in main.index:
            change = value - main.loc[prev_p]
            compare = period_label(prev_p)
    else:
        prev_p = last_p - 1
        if prev_p in main.index:
            change = value - main.loc[prev_p]
            compare = period_label(prev_p)

    start = pd.Period(HISTORY_START + ("Q1" if last_p.freqstr.startswith("Q") else "-01"), last_p.freq)
    series_out = []
    for k, sid in enumerate(order):
        s = shown[sid]
        s = s[s.index >= start]
        sm = cfg.get("smooth")
        series_out.append(dict(
            id=sid, label=labels[k], kind="bar" if sid == "real_wage" else None,
            points=[[period_key(p), _num(v)] for p, v in s.items()],
            smooth=[[period_key(p), _num(v)] for p, v in s.rolling(sm).mean().dropna().items()] if sm else None,
        ))

    extras = []
    if cfg.get("extra") == "qoq":
        lvl = data[cfg["series"][0]]
        q = (lvl / lvl.shift(1) - 1) * 100
        extras.append(dict(label="q/q", value=_num(q.loc[last_p]), unit="%"))
    for e in cfg.get("extras", []):
        s = shown[e["series"]]
        if last_p in s.index:
            extras.append(dict(label=e["label"], value=_num(s.loc[last_p]), unit=e["unit"]))
    if cfg["id"] == "ergani":
        for col, lab in (("ergani:hires", "Hires"), ("ergani:exits", "Exits")):
            s = data[col]
            if last_p in s.index:
                g = (s.loc[last_p] / s.loc[last_p - 12] - 1) * 100 if (last_p - 12) in s.index else None
                extras.append(dict(label=lab, value=_num(s.loc[last_p]), unit="jobs", yoy=_num(g)))
    rel = ergani_release() if cfg.get("release_from") == "ergani" else release_dates(cal, cfg, period_key(last_p), today)

    return dict(
        id=cfg["id"], pages=cfg["pages"], group=cfg["group"], title=cfg["title"], unit=cfg["unit"], show=cfg["show"],
        change_kind=cfg["change"], chart=cfg["chart"], note=cfg["note"], source=cfg["source"],
        headline_label=cfg.get("headline_label"),
        period=period_key(last_p), period_label=period_label(last_p), freq=last_p.freqstr[0],
        value=_num(value), change=_num(change), compare=compare, extras=extras,
        polarity=cfg.get("polarity", 1), ref_line=cfg.get("ref_line"),
        axis=cfg.get("axis"), wide=bool(cfg.get("wide")),
        release=rel, series=series_out,
    )


def build_calendar(cal: list[dict], indicators: list[dict]) -> dict:
    tracked = {d for r in cal for d in r["datasets"]}
    rows = []
    for r in cal:
        heads = list(dict.fromkeys(c["title"] for c in INDICATORS if feeds(r, c)))
        rows.append(dict(date=r["date"], time=r.get("time_athens") or "", source=r["source"],
                         release=r["release"], ref=r["reference_period"], datasets=r["datasets"],
                         tracked=bool(r["datasets"]), headline=heads))
    erg = ergani_release()
    return dict(releases=rows, n_tracked_datasets=len(tracked),
                unscheduled=[dict(source="Ministry of Labour", release="ERGANI monthly report",
                                  note=erg.get("next", {}).get("note", ""), last=erg.get("last"))])


# --- GDP nowcast ------------------------------------------------------------------------
QNA_CFG = dict(dataset="namq_10_gdp", match="quarterly national accounts")


def gdp_release_dates(cal: list[dict]) -> dict[str, str]:
    """Quarter key ('2026-Q4') -> date of the first quarterly national accounts release."""
    out: dict[str, str] = {}
    for r in cal:
        k = ref_key(r["reference_period"])
        if feeds(r, QNA_CFG) and k and "Q" in k and k not in out:
            out[k] = r["date"]
    return out


def build_nowcast(cal: list[dict], data: dict[str, pd.Series], today: date) -> dict | None:
    """Headline: the earliest target quarter in the live log's latest run (bias-corrected DFM-14).
    History: for each of the last NOWCAST_QUARTERS released quarters, the last bias-corrected
    nowcast made before its first release (live log, else the historical replay), the first
    release (OECD real-time editions, else ELSTAT via Eurostat) and the estimate one year after
    the first release where it exists."""
    latest_p, log_p = LIVE / "latest.csv", LIVE / "log.csv"
    if not latest_p.exists():
        print("skip nowcast: no live log")
        return None
    latest = pd.read_csv(latest_p, dtype={"target": str})
    rel_dates = gdp_release_dates(cal)

    def key(q: str) -> str:
        return q.replace("Q", "-Q")

    def released_on(q: pd.Period) -> str:
        return rel_dates.get(period_key(q)) or (q.end_time.normalize() + pd.Timedelta(days=GDP_LAG_DAYS)).date().isoformat()

    first = pd.read_csv(GDP_FIRST, dtype={"period": str}).set_index("period") if GDP_FIRST.exists() else pd.DataFrame()
    gdp = data.get("gdp")
    gdp_qoq = ((gdp / gdp.shift(1) - 1) * 100).dropna() if gdp is not None else pd.Series(dtype=float)

    def first_release(q: pd.Period):
        k = period_key(q)
        if k in first.index and pd.notna(first.at[k, "growth_first"]):
            row = first.loc[k]
            rev = row["growth_after_12m"] if pd.notna(row["growth_after_12m"]) else None
            return float(row["growth_first"]), (float(rev) if rev is not None else None), float(row["growth_latest"])
        if released_on(q) <= today.isoformat() and q in gdp_qoq.index:
            v = float(gdp_qoq[q])
            return v, None, v
        return None, None, None

    # every bias-corrected nowcast on record: replay first, live log on top
    hist = []
    if REPLAY.exists():
        r = pd.read_csv(REPLAY, dtype={"target": str})
        hist.append(r[["as_of", "target", "horizon", "confirmed"]].rename(columns={"confirmed": "qoq"}))
    if log_p.exists():
        lg = pd.read_csv(log_p, dtype={"target": str})
        hist.append(lg[["as_of", "target", "horizon", "adj_qoq"]].rename(columns={"adj_qoq": "qoq"}).assign(live=True))
    hist = pd.concat(hist, ignore_index=True)
    hist["live"] = hist.get("live", False)
    hist["live"] = hist["live"].fillna(False).astype(bool)

    # headline: earliest target not yet released
    latest["q"] = latest["target"].map(lambda t: pd.Period(t, "Q"))
    open_ = latest[latest["q"].map(lambda q: first_release(q)[0] is None)].sort_values("q")
    if open_.empty:
        print("skip nowcast: no open target")
        return None
    head = open_.iloc[0]
    hq = head["q"]
    nxt = open_.iloc[1] if len(open_) > 1 else None

    # released quarters, newest last
    quarters = []
    q = hq - 1
    while len(quarters) < NOWCAST_QUARTERS and q.year >= 2015:
        fr, rev, lat = first_release(q)
        if fr is not None:
            rd = released_on(q)
            h = hist[(hist["target"] == str(q)) & (hist["as_of"] < rd)]
            h = h.sort_values(["as_of", "live"])
            nc = h.iloc[-1] if len(h) else None
            quarters.append(dict(q=period_key(q), label=period_label(q), released=rd,
                                 nowcast=None if nc is None else round(float(nc["qoq"]), 3),
                                 nowcast_date=None if nc is None else nc["as_of"],
                                 nowcast_live=bool(nc["live"]) if nc is not None else False,
                                 first=round(fr, 3), revised=None if rev is None else round(rev, 3),
                                 latest=round(lat, 3)))
        q -= 1
    quarters.reverse()

    # accuracy of the bias-corrected nowcast at the headline's horizon, against the first release
    errs = []
    sub = hist[(hist["horizon"] == int(head["horizon"]))]
    for t, g in sub.groupby("target"):
        tq = pd.Period(t, "Q")
        if tq.year < 2022 or tq >= hq:
            continue
        fr = first_release(tq)[0]
        g = g[g["as_of"] < released_on(tq)].sort_values(["as_of", "live"])
        if fr is not None and len(g):
            errs.append(float(g.iloc[-1]["qoq"]) - fr)
    rmse = round(math.sqrt(sum(e * e for e in errs) / len(errs)), 3) if len(errs) >= 4 else None

    return dict(
        model="DFM-14, bias-corrected",
        as_of=head["as_of"],
        target=dict(q=period_key(hq), label=period_label(hq), qoq=round(float(head["adj_qoq"]), 3),
                    yoy=round(float(head["adj_yoy"]), 3), raw_qoq=round(float(head["raw_qoq"]), 3),
                    bias_adj=round(float(head["bias_adj"]), 3), horizon=int(head["horizon"]),
                    release=released_on(hq), release_scheduled=period_key(hq) in rel_dates,
                    rmse=rmse, rmse_n=len(errs)),
        next=None if nxt is None else dict(q=period_key(nxt["q"]), label=period_label(nxt["q"]),
                                           qoq=round(float(nxt["adj_qoq"]), 3), yoy=round(float(nxt["adj_yoy"]), 3)),
        quarters=quarters,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--today", default=None, help="YYYY-MM-DD (default: today, Athens)")
    a = ap.parse_args()

    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE_SRC, out)
    (out / "data").mkdir(exist_ok=True)

    today = date.fromisoformat(a.today) if a.today else pd.Timestamp.now(tz="Europe/Athens").date()
    data = load_series()
    cal = load_calendar()
    blocked = blocked_series()

    inds = [i for c in INDICATORS if (i := build_indicator(c, data, cal, today, blocked))]
    vintage = None
    cat = PROCESSED / "series_catalog.csv"
    if cat.exists():
        vintage = pd.read_csv(cat, dtype=str)["vintage"].dropna().max()

    def dump(name, obj):
        (out / "data" / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
                                          encoding="utf-8")

    dump("indicators.json", dict(pages=PAGES, indicators=inds))
    dump("calendar.json", build_calendar(cal, inds))
    nowcast = build_nowcast(cal, data, today)
    if nowcast:
        dump("nowcast.json", nowcast)
    dump("meta.json", dict(built=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                           today=today.isoformat(), vintage=vintage))
    (out / ".nojekyll").write_text("")
    print(f"site written to {out}: {len(inds)} indicators, {len(cal)} calendar rows")


if __name__ == "__main__":
    main()
