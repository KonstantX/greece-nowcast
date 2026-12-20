"""Turn stored raw vintages into tidy processed files in data/processed."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import (bis, bog_bop, dypa, catalog, derived, ecb, ecfin_bcs, elstat_turnover, elstat_vehicles, ember, ergani, eurocontrol, golden_visa, gtrends, ipto, mof_budget,
               private, paths, registry, vintages)
from .periods import period_to_timestamp


def series_long(as_of=None, vintage: str | None = None) -> pd.DataFrame:
    """All catalog series from the latest stored vintage (or the one valid at `as_of`)."""
    frames, cache = [], {}
    for s in catalog.SERIES:
        if s["ds"] not in cache:
            try:
                cache[s["ds"]] = vintages.load_eurostat_dataset(s["ds"], as_of=as_of, vintage=vintage)
            except FileNotFoundError:
                cache[s["ds"]] = (None, None)
        v, df = cache[s["ds"]]
        if df is None:
            continue
        obs = vintages.select_series(df, s["sel"])
        if obs.empty:
            continue
        obs.insert(0, "series", s["id"])
        obs["freq"] = s["freq"]
        obs["vintage"] = v
        frames.append(obs)
    out = pd.concat(frames, ignore_index=True)
    out["date"] = period_to_timestamp(out["period"], "start")
    out["period_end"] = period_to_timestamp(out["period"], "end")
    return out[["series", "freq", "period", "date", "period_end", "value", "status", "vintage"]]


def to_wide(long: pd.DataFrame, freq: str) -> pd.DataFrame:
    sub = long[long["freq"] == freq]
    w = sub.pivot_table(index="date", columns="series", values="value", aggfunc="last")
    order = [s["id"] for s in catalog.SERIES if s["id"] in w.columns]
    return w[order].sort_index()


def coverage(long: pd.DataFrame, today=None) -> pd.DataFrame:
    today = pd.Timestamp(today or pd.Timestamp.today().normalize())
    rows = []
    got = long.groupby("series")
    for s in catalog.SERIES:
        r = dict(series=s["id"], dataset=s["ds"], freq=s["freq"], description=s["desc"],
                 selection=";".join(f"{k}={v}" for k, v in s["sel"].items()),
                 transform=s["tf"], lag_days_assumed=s["lag"])
        if s["id"] in got.groups:
            g = got.get_group(s["id"])
            r.update(first=g["period"].iloc[0], last=g["period"].iloc[-1], n_obs=len(g),
                     days_since_last_period_end=(today - g["period_end"].iloc[-1]).days,
                     vintage=g["vintage"].iloc[-1])
        else:
            r.update(first=None, last=None, n_obs=0, days_since_last_period_end=None, vintage=None)
        rows.append(r)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- OECD vintages
def oecd_long() -> pd.DataFrame:
    frames = []
    for name in catalog.OECD_REVISIONS["keys"]:
        try:
            df = vintages.load_oecd(name)
        except FileNotFoundError:
            continue
        df = df.rename(columns={"TIME_PERIOD": "period", "OBS_VALUE": "value", "EDITION": "edition"})
        df.insert(0, "series", name)
        frames.append(df[["series", "FREQ", "UNIT_MEASURE", "edition", "period", "value"]])
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def oecd_growth_triangle(long: pd.DataFrame, series: str = "gdp") -> pd.DataFrame:
    """period x edition matrix of q/q (or m/m) log growth in %, each computed inside its edition."""
    sub = long[long["series"] == series]
    lv = sub.pivot_table(index="period", columns="edition", values="value", aggfunc="last").sort_index()
    return 100 * np.log(lv).diff()


def oecd_first_release(long: pd.DataFrame, series: str = "gdp") -> pd.DataFrame:
    """For each period: the edition it first appeared in, first-release growth, growth after
    ~1 year of revisions, and latest growth."""
    tri = oecd_growth_triangle(long, series)
    eds = list(tri.columns)
    rows = []
    for p, r in tri.iterrows():
        avail = r.dropna()
        if avail.empty:
            continue
        first_ed = avail.index[0]
        i0 = eds.index(first_ed)
        later = avail[[e for e in avail.index if eds.index(e) >= i0 + 12]]
        rows.append(dict(period=p, first_edition=first_ed, growth_first=avail.iloc[0],
                         growth_after_12m=later.iloc[0] if len(later) else np.nan,
                         growth_latest=avail.iloc[-1], n_editions=len(avail)))
    out = pd.DataFrame(rows)
    out["revision_total"] = out["growth_latest"] - out["growth_first"]
    return out


# ----------------------------------------------------------------------------- write all
# ERGANI columns added to panel_monthly.csv (as ergani_<name>); full detail in ergani_monthly.csv
ERGANI_PANEL_COLS = ["hires", "exits", "exits_dismissal_fixed_term", "exits_voluntary", "balance",
                     "hires_full_time", "hires_part_time", "hires_rotating"]

def other_sources_monthly(log=print) -> pd.DataFrame:
    """Monthly columns from the non-Eurostat sources that may be published (each optional:
    a source with no stored data yet is skipped)."""
    frames = []
    w = ecb.processed(log)
    if w is not None:
        half = [c for c in w.columns if c.endswith("_h")]
        w[half].dropna(how="all").to_csv(paths.PROCESSED / "ecb_halfyearly.csv")
        w = w.drop(columns=half)
        w.to_csv(paths.PROCESSED / "ecb_monthly.csv")
        frames.append(w)
    for mod in (ipto, elstat_vehicles, elstat_turnover, mof_budget, gtrends, ecfin_bcs, eurocontrol, bis, ember, bog_bop, golden_visa, dypa):
        try:
            r = mod.processed(log)
        except Exception as e:                         # one broken source must not stop the rest
            log(f"  {mod.__name__}: processing failed ({e})")
            continue
        if isinstance(r, dict):
            r = r.get("monthly")
        if r is not None:
            frames.append(r)
    man = private.load(public_only=True, log=log)        # data/manual (public, hand-downloaded)
    if man is not None:
        frames.append(man)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, axis=1).sort_index()
    out.index = pd.to_datetime(out.index)
    return out


def model_panel(log=print) -> pd.DataFrame:
    """panel_monthly plus licensed series from data/external, for estimation on a machine that
    has them. Written to outputs/ (git-ignored), never to data/processed."""
    m = pd.read_csv(paths.PROCESSED / "panel_monthly.csv", index_col="date", parse_dates=True)
    ext = private.load(public_only=False, log=log)
    if ext is not None:
        m = m.join(ext[[c for c in ext.columns if c not in m.columns]], how="outer")
    out = paths.ROOT / "outputs"
    out.mkdir(exist_ok=True)
    m.to_csv(out / "panel_monthly_model.csv")
    return m


def build_all(log=print) -> dict:
    paths.PROCESSED.mkdir(parents=True, exist_ok=True)
    long = series_long()
    long.to_csv(paths.PROCESSED / "eurostat_long.csv", index=False)
    monthly = to_wide(long, "M")
    er = ergani.build(log)                     # ERGANI reports -> ergani_*.csv
    if er:
        e = er["monthly"][ERGANI_PANEL_COLS].add_prefix("ergani_")
        e.index = pd.to_datetime(e.index + "-01")
        monthly = monthly.join(e, how="outer")
    monthly = monthly.join(other_sources_monthly(log), how="outer")
    ss = derived.shortstay_monthly(log)
    if ss is not None:
        monthly = monthly.join(ss, how="outer")
    monthly = derived.add_real_monthly(monthly)
    monthly.index.name = "date"
    monthly.to_csv(paths.PROCESSED / "panel_monthly.csv")
    quarterly = derived.add_real_quarterly(to_wide(long, "Q"), monthly)
    quarterly.index.name = "date"
    quarterly.to_csv(paths.PROCESSED / "panel_quarterly.csv")
    cov = coverage(long)
    # days_since_last_period_end changes every day: keep it out of the file so that a run with
    # no new data leaves the processed files untouched (and makes no commit)
    cov.drop(columns=["days_since_last_period_end"]).to_csv(
        paths.PROCESSED / "series_catalog.csv", index=False)
    log(f"  processed: {long['series'].nunique()} series, {len(long)} obs")
    registry.build(log)
    res = {"long": long, "coverage": cov, "ergani": er}
    ol = oecd_long()
    if not ol.empty:
        ol.to_csv(paths.PROCESSED / "oecd_realtime_long.csv.gz", index=False,
                  compression={"method": "gzip", "mtime": 0})     # same data -> same bytes
        tri = oecd_growth_triangle(ol, "gdp")
        tri.to_csv(paths.PROCESSED / "oecd_gdp_growth_triangle.csv")
        fr = oecd_first_release(ol, "gdp")
        fr.to_csv(paths.PROCESSED / "oecd_gdp_first_release.csv", index=False)
        log(f"  OECD real-time: {ol['series'].nunique()} series, {ol['edition'].nunique()} editions")
        res.update(oecd=ol, first_release=fr)
    return res
