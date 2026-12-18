"""Download new data and rebuild the processed panels.

    python scripts/update_data.py                       # everything: all Eurostat datasets, OECD, ERGANI
    python scripts/update_data.py --datasets sts_inpr_m prc_hicp_minr   # only these Eurostat datasets
    python scripts/update_data.py --no-eurostat --no-oecd               # only check ERGANI
    python scripts/update_data.py --process-only

Files are stored only when their data changed (see nowcast_data/vintages.py). The scheduled
GitHub workflow calls scripts/scheduled_update.py, which decides from the release calendar
what to fetch and then calls the functions used here.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nowcast_data import ergani, panel, paths, vintages  # noqa: E402


def fetch(eurostat: list[str] | None | bool = None, oecd: bool = True, ergani_check: bool = True,
          log=print) -> dict:
    """eurostat: None/True = all catalog datasets, a list = only those, False/[] = none.
    Returns what changed."""
    out = {"eurostat": [], "oecd": [], "ergani": 0}
    v = vintages.new_vintage_id()
    log(f"vintage {v}")
    if eurostat is not False and eurostat != []:
        rows = vintages.download_eurostat(v, None if eurostat in (None, True) else eurostat, log=log)
        out["eurostat"] = [r["dataset"] for r in rows if r.get("stored")]
        failed = [r["dataset"] for r in rows if not r["ok"]]
        if failed:
            log(f"failed: {', '.join(failed)} (previous copy of these is used)")
        if out["eurostat"]:
            vintages.update_release_log(rows[0]["vintage"], log=log)
    if oecd:
        rows = vintages.download_oecd(v, log=log)
        out["oecd"] = [r["dataset"] for r in rows if r.get("stored")]
    if ergani_check:
        try:
            new = ergani.download_new(log=log)
            out["ergani"] = len(new)
            log(f"ERGANI: {len(new)} new report(s)")
        except Exception as e:                       # the page is down or changed: keep going
            log(f"ERGANI: could not check for new reports ({e})")
    return out


def process(log=print) -> None:
    res = panel.build_all(log)
    cov = res["coverage"]
    missing = cov[cov["n_obs"] == 0]["series"].tolist()
    log(f"series with data: {(cov['n_obs'] > 0).sum()}/{len(cov)}"
        + (f"; empty: {', '.join(missing)}" if missing else ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="+", help="only these Eurostat datasets")
    ap.add_argument("--no-eurostat", action="store_true")
    ap.add_argument("--no-oecd", action="store_true")
    ap.add_argument("--no-ergani", action="store_true")
    ap.add_argument("--process-only", action="store_true")
    a = ap.parse_args()
    print(f"project root: {paths.ROOT}")
    if not a.process_only:
        fetch(False if a.no_eurostat else a.datasets, oecd=not a.no_oecd, ergani_check=not a.no_ergani)
    process()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
