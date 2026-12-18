"""Build the static website (GitHub Pages) from the processed data and the release calendar.

    python scripts/build_site.py                 # writes _site/
    python scripts/build_site.py --out somewhere

The page itself (HTML, CSS, JS) lives in site/ and is copied as is. This script adds
site data files:

    data/indicators.json   headline indicators: latest value, change, release dates, history
    data/calendar.json     release calendar with the datasets each release feeds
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
    dict(id="gdp", group="Activity", title="Real GDP", wide=True, series=["gdp"], show="yoy",
         unit="% y/y", change="pp", chart="bar", extra="qoq", dataset="namq_10_gdp", match="quarterly national accounts",
         note="Chain-linked volumes, seasonally and calendar adjusted.",
         source="ELSTAT via Eurostat (namq_10_gdp)"),
    dict(id="ip", group="Activity", title="Industrial production", series=["ip"], show="yoy",
         unit="% y/y", change="pp", chart="line", dataset="sts_inpr_m", smooth=3,
         note="Total industry (B-D), seasonally and calendar adjusted. Line: 3-month average.",
         source="ELSTAT via Eurostat (sts_inpr_m)"),
    dict(id="retail", group="Activity", title="Retail sales volume", series=["retail"], show="yoy",
         unit="% y/y", change="pp", chart="line", dataset="sts_trtu_m", match="retail trade", smooth=3,
         note="Retail trade excluding motor fuel, seasonally and calendar adjusted. Line: 3-month average.",
         source="ELSTAT via Eurostat (sts_trtu_m)"),
    dict(id="tourism", group="Activity", title="Tourist nights, non-residents", series=["nights_foreign"],
         show="yoy", unit="% y/y", change="pp", chart="line", dataset="tour_occ_nim", match="nights spent", smooth=3,
         axis=[-40, 60],
         note="Nights spent by non-residents in tourist accommodation. Line: 3-month average. The chart "
              "axis is capped at -40% and +60%, so the 2020-22 pandemic swings run off the scale.",
         source="ELSTAT via Eurostat (tour_occ_nim)"),
    dict(id="exports", group="Activity", title="Goods exports, volume", series=["exp_vol"], show="yoy",
         unit="% y/y", change="pp", chart="line", dataset="ei_eteu27_2020_m", smooth=3, axis=[-40, 60],
         note="Volume of goods exports to all destinations, seasonally adjusted. Line: 3-month average. "
              "The chart axis is capped at -40% and +60%.",
         source="ELSTAT via Eurostat (ei_eteu27_2020_m)"),
    dict(id="unemp", group="Labour market", title="Unemployment rate", series=["unemp"], show="level",
         unit="%", change="pp", chart="line", dataset="une_rt_m", polarity=-1,
         note="Monthly estimate, ages 15-74, seasonally adjusted.",
         source="ELSTAT via Eurostat (une_rt_m)"),
    dict(id="ergani", group="Labour market", wide=True, title="Private-sector hires and exits (ERGANI)",
         series=["ergani:hires", "ergani:exits"], labels=["Hires", "Exits"], show="level",
         unit="jobs", change="yoy_level", chart="line", headline="ergani:balance",
         note="Monthly flows of private-sector employees. Net balance = hires minus exits; strongly "
              "seasonal, so compare with the same month a year earlier.",
         source="Ministry of Labour, ERGANI monthly report"),
    dict(id="hicp", group="Prices and sentiment", title="Inflation (HICP)", series=["hicp", "hicp_core"],
         labels=["Headline", "Core"], show="yoy", unit="% y/y", change="pp", chart="line",
         dataset="prc_hicp_minr", match="harmonised", polarity=0,
         note="Harmonised index of consumer prices. Core excludes energy and food.",
         source="ELSTAT via Eurostat (prc_hicp_minr)"),
    dict(id="esi", group="Prices and sentiment", title="Economic sentiment", series=["esi"], show="level",
         unit="index", change="pts", chart="line", dataset="ei_bssi_m_r2", ref_line=100,
         note="Economic sentiment indicator; long-term average = 100.",
         source="European Commission (DG ECFIN) business and consumer surveys"),
    dict(id="bond", group="Prices and sentiment", title="10-year government bond yield", series=["bond_10y"],
         show="level", unit="%", change="pp", chart="line", dataset="irt_lt_mcby_m", polarity=0,
         note="Monthly average of the 10-year benchmark (Maastricht criterion yield).",
         source="Bank of Greece via Eurostat (irt_lt_mcby_m)"),
]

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
        return set()
    flag = cat["publishable"].fillna("true").str.strip().str.lower()
    return set(cat.loc[flag.isin(["false", "0", "no", "n"]), "series"])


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

    shown = {}
    for sid in cfg["series"]:
        s = data[sid]
        shown[sid] = (yoy(s) if cfg["show"] == "yoy" else s).dropna()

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
    for k, sid in enumerate(cfg["series"]):
        s = shown[sid]
        s = s[s.index >= start]
        sm = cfg.get("smooth")
        series_out.append(dict(
            id=sid, label=(cfg.get("labels") or [cfg["title"]])[k],
            points=[[period_key(p), _num(v)] for p, v in s.items()],
            smooth=[[period_key(p), _num(v)] for p, v in s.rolling(sm).mean().dropna().items()] if sm else None,
        ))

    extras = []
    if cfg.get("extra") == "qoq":
        lvl = data[cfg["series"][0]]
        q = (lvl / lvl.shift(1) - 1) * 100
        extras.append(dict(label="q/q", value=_num(q.loc[last_p]), unit="%"))
    if cfg["id"] == "ergani":
        for col, lab in (("ergani:hires", "Hires"), ("ergani:exits", "Exits")):
            s = data[col]
            if last_p in s.index:
                g = (s.loc[last_p] / s.loc[last_p - 12] - 1) * 100 if (last_p - 12) in s.index else None
                extras.append(dict(label=lab, value=_num(s.loc[last_p]), unit="jobs", yoy=_num(g)))
    if len(cfg["series"]) > 1 and cfg["id"] == "hicp":
        core = shown["hicp_core"]
        if last_p in core.index:
            extras.append(dict(label="Core", value=_num(core.loc[last_p]), unit="% y/y"))

    rel = ergani_release() if cfg["id"] == "ergani" else release_dates(cal, cfg, period_key(last_p), today)

    return dict(
        id=cfg["id"], group=cfg["group"], title=cfg["title"], unit=cfg["unit"], show=cfg["show"],
        change_kind=cfg["change"], chart=cfg["chart"], note=cfg["note"], source=cfg["source"],
        headline_label="Net balance" if cfg.get("headline") else None,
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
        heads = [c["title"] for c in INDICATORS if feeds(r, c)]
        rows.append(dict(date=r["date"], time=r.get("time_athens") or "", source=r["source"],
                         release=r["release"], ref=r["reference_period"], datasets=r["datasets"],
                         tracked=bool(r["datasets"]), headline=heads))
    erg = ergani_release()
    return dict(releases=rows, n_tracked_datasets=len(tracked),
                unscheduled=[dict(source="Ministry of Labour", release="ERGANI monthly report",
                                  note=erg.get("next", {}).get("note", ""), last=erg.get("last"))])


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

    dump("indicators.json", dict(indicators=inds))
    dump("calendar.json", build_calendar(cal, inds))
    dump("meta.json", dict(built=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                           today=today.isoformat(), vintage=vintage))
    (out / ".nojekyll").write_text("")
    print(f"site written to {out}: {len(inds)} indicators, {len(cal)} calendar rows")


if __name__ == "__main__":
    main()
