"""Download everything into a new, never-overwritten vintage folder and keep a manifest.

Layout
  data/raw/eurostat/<vintage>/<dataset>.json.gz   raw JSON-stat as served by Eurostat
  data/raw/oecd/<vintage>/<name>.csv.gz           OECD revisions database extracts
  data/raw/<source>/<vintage>/catalog.json        the catalog used for that run
  data/raw/manifest.csv                           one row per file (hash, size, Eurostat 'updated')
  data/raw/release_log.csv                        first time each (series, period) was seen

<vintage> is the Athens-time timestamp of the run, e.g. 2026-12-18T0942, so two runs never collide.

Compact storage: a file is written only when its data differ from the last stored copy of the
same dataset (compared on `data_sha256`, a hash of the observations and flags, not of the raw
bytes, because Eurostat stamps every response with a new 'updated' time). Unchanged downloads get
a manifest row with stored=False and point to the file that still holds those data. A vintage
folder therefore holds only the datasets that changed in that run; reading "the data as of a date"
takes, for each dataset, the newest stored copy on or before that date.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

from zoneinfo import ZoneInfo

import pandas as pd

from . import catalog, paths, sources

MANIFEST_FIELDS = ["vintage", "source", "dataset", "file", "url", "sha256", "bytes",
                   "n_obs", "source_updated", "ok", "error", "data_sha256", "stored"]
ATHENS = ZoneInfo("Europe/Athens")


def new_vintage_id(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(ATHENS)
    return now.strftime("%Y-%m-%dT%H%M")


def data_hash(df: pd.DataFrame) -> str:
    """Hash of the observations (all dimensions, value, status), independent of row order."""
    cols = sorted(df.columns)
    csv_text = df[cols].astype(str).sort_values(cols).to_csv(index=False)
    return hashlib.sha256(csv_text.encode()).hexdigest()


def read_manifest() -> pd.DataFrame:
    if not paths.MANIFEST.exists():
        return pd.DataFrame(columns=MANIFEST_FIELDS)
    m = pd.read_csv(paths.MANIFEST, dtype=str, keep_default_na=False)
    for c in MANIFEST_FIELDS:
        if c not in m.columns:
            m[c] = ""
    return m


def last_stored(source: str) -> dict[str, dict]:
    """dataset -> manifest row of its newest stored file."""
    m = read_manifest()
    m = m[(m["source"] == source) & (m["ok"] == "True") & (m["stored"] != "False")]
    return {d: g.iloc[-1].to_dict() for d, g in m.groupby("dataset")}


def migrate_manifest(log=print) -> None:
    """Add data_sha256/stored to a manifest written by an older version of this code."""
    if not paths.MANIFEST.exists():
        return
    m = pd.read_csv(paths.MANIFEST, dtype=str, keep_default_na=False)
    if "data_sha256" in m.columns:
        return
    shas = []
    for r in m.itertuples():
        f = paths.ROOT / r.file if r.file else None
        if r.ok == "True" and f is not None and f.exists():
            raw = gzip.decompress(f.read_bytes())
            df = (sources.jsonstat_to_long(raw) if r.source == "eurostat"
                  else sources.oecd_csv_to_long(raw))
            shas.append(data_hash(df))
        else:
            shas.append("")
    m["data_sha256"] = shas
    m["stored"] = m["ok"].map(lambda x: "True" if x == "True" else "False")
    m[MANIFEST_FIELDS].to_csv(paths.MANIFEST, index=False)
    log(f"  manifest migrated ({len(m)} rows)")


def _vintage_dir(source_dir: Path, vintage: str) -> Path:
    d = source_dir / vintage
    if d.exists():  # same minute: add seconds rather than overwrite
        d = source_dir / (vintage + dt.datetime.now(ATHENS).strftime("%S"))
    d.mkdir(parents=True, exist_ok=False)
    return d


class _LazyVintage:
    """Creates the vintage folder (and its catalog.json) only when the first file is stored."""

    def __init__(self, source_dir: Path, vintage: str, catalog_json: dict):
        self.source_dir, self.vintage, self.catalog_json, self.dir = source_dir, vintage, catalog_json, None

    def path(self, name: str) -> Path:
        if self.dir is None:
            self.dir = _vintage_dir(self.source_dir, self.vintage)
            (self.dir / "catalog.json").write_text(json.dumps(self.catalog_json, indent=1))
        return self.dir / name

    @property
    def name(self) -> str:
        return self.dir.name if self.dir is not None else self.vintage


def _write_once(path: Path, data: bytes) -> None:
    with open(path, "xb") as f:  # 'x' refuses to overwrite
        f.write(gzip.compress(data))


def _append_manifest(rows: list[dict]) -> None:
    migrate_manifest()
    new = not paths.MANIFEST.exists()
    paths.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with open(paths.MANIFEST, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, restval="")
        if new:
            w.writeheader()
        w.writerows(rows)


def _store(lazy: _LazyVintage, source: str, name: str, ext: str, url: str, raw: bytes,
           df: pd.DataFrame, updated: str, prev: dict | None) -> dict:
    dsha = data_hash(df)
    row = dict(source=source, dataset=name, url=url, sha256=hashlib.sha256(raw).hexdigest(),
               bytes=len(raw), n_obs=len(df), source_updated=updated, ok=True, error="",
               data_sha256=dsha)
    if prev is not None and prev.get("data_sha256") == dsha:
        row.update(file=prev["file"], stored=False)
    else:
        f = lazy.path(f"{name}.{ext}.gz")
        _write_once(f, raw)
        row.update(file=f.relative_to(paths.ROOT).as_posix(), stored=True)
    return row


def download_eurostat(vintage: str, datasets: dict | list | None = None, log=print) -> list[dict]:
    """Download the given datasets (default: all in the catalog). Returns manifest rows."""
    if datasets is None:
        datasets = catalog.DATASETS
    elif not isinstance(datasets, dict):
        datasets = {d: catalog.DATASETS[d] for d in datasets}
    lazy = _LazyVintage(paths.EUROSTAT_RAW, vintage,
                        {"geo": catalog.GEO, "datasets": catalog.DATASETS, "series": catalog.SERIES})
    migrate_manifest(log)
    prev = last_stored("eurostat")
    rows = []
    for ds, filt in datasets.items():
        try:
            url, raw = sources.eurostat_fetch(ds, catalog.GEO, filt)
            df = sources.jsonstat_to_long(raw)
            row = _store(lazy, "eurostat", ds, "json", url, raw, df,
                         sources.eurostat_updated(raw), prev.get(ds))
            log(f"  eurostat {ds:<18} {len(df):>7} obs  updated {row['source_updated']}"
                + ("" if row["stored"] else "  (data unchanged, not stored)"))
        except Exception as e:
            row = dict(source="eurostat", dataset=ds, ok=False, error=str(e)[:300], stored=False)
            log(f"  eurostat {ds:<18} FAILED: {row['error'][:120]}")
        rows.append(row)
    for r in rows:
        r["vintage"] = lazy.name
    _append_manifest(rows)
    return rows


def download_oecd(vintage: str, keys: dict | None = None, log=print) -> list[dict]:
    """OECD revisions database extracts. Each extract holds every edition, so a new file is
    stored only when a new edition (or a correction) arrives."""
    keys = keys or catalog.OECD_REVISIONS["keys"]
    flow = catalog.OECD_REVISIONS["flow"]
    lazy = _LazyVintage(paths.OECD_RAW, vintage, catalog.OECD_REVISIONS)
    migrate_manifest(log)
    prev = last_stored("oecd")
    rows = []
    for name, key in keys.items():
        try:
            url, raw = sources.oecd_fetch(flow, key)
            df = sources.oecd_csv_to_long(raw)
            row = _store(lazy, "oecd", name, "csv", url, raw, df, str(df["EDITION"].max()),
                         prev.get(name))
            log(f"  oecd     {name:<18} {len(df):>7} obs  editions {df['EDITION'].nunique()}"
                f" ({df['EDITION'].min()}-{df['EDITION'].max()})"
                + ("" if row["stored"] else "  (unchanged, not stored)"))
        except Exception as e:
            row = dict(source="oecd", dataset=name, ok=False, error=str(e)[:300], stored=False)
            log(f"  oecd     {name:<18} FAILED: {row['error'][:120]}")
        rows.append(row)
    for r in rows:
        r["vintage"] = lazy.name
    _append_manifest(rows)
    return rows


# ----------------------------------------------------------------------------- reading back
def list_vintages(source: str = "eurostat") -> list[str]:
    base = paths.RAW / source
    if not base.exists():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir())


def vintage_date(v: str) -> pd.Timestamp:
    return pd.Timestamp(v[:10])


def load_eurostat_dataset(ds: str, as_of=None, vintage: str | None = None) -> tuple[str, pd.DataFrame]:
    """Long frame of one dataset from a given vintage, or the latest vintage on/before as_of
    that contains it (so a failed download falls back to the previous snapshot)."""
    vs = list_vintages("eurostat")
    if vintage:
        vs = [vintage]
    elif as_of is not None:
        vs = [v for v in vs if vintage_date(v) <= pd.Timestamp(as_of)]
    for v in reversed(vs):
        f = paths.EUROSTAT_RAW / v / f"{ds}.json.gz"
        if f.exists():
            return v, sources.jsonstat_to_long(gzip.decompress(f.read_bytes()))
    raise FileNotFoundError(f"no stored vintage of {ds}" + (f" on/before {as_of}" if as_of else ""))


def load_oecd(name: str, vintage: str | None = None) -> pd.DataFrame:
    vs = [vintage] if vintage else list_vintages("oecd")
    for v in reversed(vs):
        f = paths.OECD_RAW / v / f"{name}.csv.gz"
        if f.exists():
            return sources.oecd_csv_to_long(gzip.decompress(f.read_bytes()))
    raise FileNotFoundError(f"no stored OECD extract {name}")


def select_series(df: pd.DataFrame, sel: dict) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    for k, v in sel.items():
        if k not in df.columns:
            return df.iloc[0:0]
        m &= df[k] == v
    out = df.loc[m, ["period", "value", "status"]].dropna(subset=["value"])
    return out.sort_values("period").reset_index(drop=True)


# ----------------------------------------------------------------------------- release log
def update_release_log(vintage: str, log=print) -> int:
    """Record, for every catalog series, the periods seen for the first time in `vintage`.
    The first time a series is logged, all its history is 'seeded' (first_seen is then not a
    real release date and is ignored when measuring publication lags)."""
    first_run = not paths.RELEASE_LOG.exists()
    old = (pd.read_csv(paths.RELEASE_LOG, dtype=str) if not first_run
           else pd.DataFrame(columns=["series", "period"]))
    known = set(zip(old["series"], old["period"]))
    known_series = set(old["series"])  # a series added to the catalog later is seeded too
    new_rows, cache = [], {}
    for s in catalog.SERIES:
        f = paths.EUROSTAT_RAW / vintage / f"{s['ds']}.json.gz"
        if not f.exists():
            continue
        if s["ds"] not in cache:
            cache[s["ds"]] = sources.jsonstat_to_long(gzip.decompress(f.read_bytes()))
        obs = select_series(cache[s["ds"]], s["sel"])
        for p, v in zip(obs["period"], obs["value"]):
            if (s["id"], p) not in known:
                new_rows.append(dict(series=s["id"], period=p, first_seen=vintage,
                                     first_value=v, seeded=s["id"] not in known_series))
    if new_rows:
        pd.DataFrame(new_rows).to_csv(paths.RELEASE_LOG, mode="a", header=first_run, index=False)
    log(f"  release log: {len(new_rows)} new (series, period) entries"
        + (" (seeded history on first run)" if first_run else ""))
    return len(new_rows)
