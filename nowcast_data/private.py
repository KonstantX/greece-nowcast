"""Series that cannot be fetched by the public pipeline, read from local files.

Two folders, both optional:

  data/external/   LICENSED or confidential data (e.g. S&P Global PMI). Git-ignored: never
                   committed, never in processed files that are published. Used only when the
                   model is run on a machine that has them (the person's PC, or a CI job that
                   restores them from private storage via a secret). The public site shows
                   only model outputs computed with them.
  data/manual/     PUBLIC data that must be downloaded by hand because the source blocks
                   automated clients (Bank of Greece website). Committed, with credit.

File format, one CSV per series: `data/<folder>/<series_id>.csv` with columns `date,value`
(date = first day of the month, YYYY-MM-DD; a `period` column YYYY-MM is accepted too).
A file `data/<folder>/<series_id>.meta` with free text (source, download date) is optional.

`load(public_only=True)` returns only data/manual series (safe for public files);
`load(public_only=False)` adds data/external (for model estimation on a private machine).
"""
from __future__ import annotations

import pandas as pd

from . import paths

EXTERNAL = paths.ROOT / "data" / "external"
MANUAL = paths.ROOT / "data" / "manual"

# Series expected in these folders (see nowcast_data/registry.py for the full description)
EXPECTED = {
    "pmi_manuf": EXTERNAL,        # HCOB/S&P Global Greece Manufacturing PMI (licensed)
    "bog_travel_receipts": MANUAL,  # Bank of Greece, BoP travel receipts (monthly)
    "bog_tourist_arrivals": MANUAL,  # Bank of Greece / border survey, non-resident arrivals
}


def _read(f) -> pd.Series:
    d = pd.read_csv(f)
    if "date" not in d.columns and "period" in d.columns:
        d["date"] = d["period"].astype(str) + "-01"
    s = pd.Series(pd.to_numeric(d["value"], errors="coerce").values,
                  index=pd.to_datetime(d["date"]), name=f.stem)
    return s.sort_index()


def load(public_only: bool = True, log=print) -> pd.DataFrame | None:
    folders = [MANUAL] if public_only else [MANUAL, EXTERNAL]
    cols = []
    for folder in folders:
        if folder.exists():
            cols += [_read(f) for f in sorted(folder.glob("*.csv"))]
    if not cols:
        return None
    w = pd.concat(cols, axis=1)
    w.index.name = "date"
    log(f"  local files: {', '.join(w.columns)}" + ("" if public_only else " (incl. licensed)"))
    return w


def status() -> dict[str, bool]:
    """series id -> whether its file is present on this machine."""
    return {sid: (folder / f"{sid}.csv").exists() for sid, folder in EXPECTED.items()}
