"""Calendar-driven data update, run by .github/workflows/update-data.yml.

    python scripts/scheduled_update.py plan            # standard library only: is anything due today?
    python scripts/scheduled_update.py run             # fetch what is due, rebuild processed files
    python scripts/scheduled_update.py run --sweep     # also check every dataset for unscheduled updates

`plan` reads calendar/releases.csv and data/raw/manifest.csv and decides, without touching
any website:
  * due Eurostat datasets: those fed by a release dated within the last WINDOW_DAYS days
    (today included) whose new data we have not stored yet;
  * sweep: Mondays. Every Eurostat dataset is checked against Eurostat's table of contents
    (one request) for unscheduled updates and revisions; the OECD revisions database is checked
    for a new monthly edition; the ERGANI page is checked for new reports.
  * ERGANI: Mondays and Thursdays (one page request; reports come out with no fixed date).
  * Other sources (`extras`), each with its own rule:
      ipto             Mondays and Thursdays: all new days of IPTO's daily load files
      ecb              weekdays from the 25th to the 5th (BSI ~day 28, MIR ~day 35), and the sweep
      elstat_vehicles  ELSTAT calendar ("Issuing of motor vehicle licences") until stored
      elstat_turnover  ELSTAT calendar ("Evolution of turnover of enterprises") until stored
      mof_budget       Ministry of Finance calendar (preliminary ~15th, final ~25th) until stored
      gtrends          once a month, from the 2nd, if this month's download is missing
      eurocontrol      daily flights at Greek airports: Mondays and Thursdays until last month's
                       days are stored (the yearly file is refreshed early each month)
      bis              house prices (quarterly): with the Monday sweep
      ember            daily wholesale electricity price: Mondays and Thursdays
      golden_visa      Ministry of Migration monthly annex: with the Monday sweep
      ecfin_bcs        Commission survey detail: from the 20th to the 5th, until the previous
                       or current month's release is stored (published ~2 days before month end)
If nothing is due, the workflow stops there, in seconds.

`run` then asks Eurostat's table of contents when each due dataset was last updated, downloads
only datasets updated since we last fetched them, stores only those whose Greek data changed,
logs which calendar release each new file belongs to (data/raw/release_events.csv), and
rebuilds data/processed if anything changed.

In GitHub Actions, `plan` and `run` write their results to $GITHUB_OUTPUT.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("NOWCAST_ROOT", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CALENDAR = ROOT / "calendar" / "releases.csv"
MANIFEST = ROOT / "data" / "raw" / "manifest.csv"
EVENTS = ROOT / "data" / "raw" / "release_events.csv"
EXTRA_DATASETS = {"elstat_vehicles", "elstat_turnover", "mof_budget"}     # calendar datasets not on Eurostat
ATHENS = ZoneInfo("Europe/Athens")
WINDOW_DAYS = 10
SWEEP_WEEKDAYS = {0}          # Monday
ERGANI_WEEKDAYS = {0, 3}      # Monday, Thursday
TOC_URL = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s[:10])


def last_fetch(source: str = "eurostat") -> dict[str, dt.date]:
    """dataset -> date of the last successful download (stored or not)."""
    out = {}
    for r in _read_csv(MANIFEST):
        if r["source"] == source and r["ok"] == "True":
            out[r["dataset"]] = max(out.get(r["dataset"], dt.date.min), _date(r["vintage"]))
    return out


def last_stored(source: str = "eurostat") -> dict[str, str]:
    """dataset -> vintage (YYYY-MM-DDTHHMM, Athens time) of the newest stored copy."""
    out = {}
    for r in _read_csv(MANIFEST):
        if r["source"] == source and r["ok"] == "True" and r.get("stored", "True") != "False":
            out[r["dataset"]] = max(out.get(r["dataset"], ""), r["vintage"])
    return out


def due_releases(today: dt.date) -> list[dict]:
    """Calendar releases in the look-back window whose data we have not stored since the
    release time. (A download after the release that brought no new Greek data does not count:
    Eurostat may take a few days to pick up ELSTAT's figures.)"""
    stored = last_stored()
    due = []
    for r in _read_csv(CALENDAR):
        if not r["datasets"]:
            continue
        d = _date(r["date"])
        if not (today - dt.timedelta(days=WINDOW_DAYS) <= d <= today):
            continue
        released = f"{r['date']}T{(r.get('time_athens') or '12:00').replace(':', '')}"
        pending = [ds for ds in r["datasets"].split()
                   if ds not in EXTRA_DATASETS and stored.get(ds, "") < released]
        if pending:
            due.append({**r, "pending": pending})
    return due


_MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                        "august", "september", "october", "november", "december"], 1)}


def _ref_month(ref: str) -> str | None:
    """'July 2026' -> '2026-07'."""
    parts = ref.strip().lower().split()[:2]      # 'September 2027 and 3rd quarter 2027' too
    if len(parts) == 2 and parts[0] in _MONTHS and parts[1].isdigit():
        return f"{parts[1]}-{_MONTHS[parts[0]]:02d}"
    return None


def extra_stored(ds: str, r: dict) -> bool:
    """Has the release in calendar row r already been stored? (standard library only)"""
    ref = _ref_month(r["reference_period"])
    if ds == "elstat_vehicles":
        return ref in {x["release"] for x in _read_csv(ROOT / "data/raw/elstat_vehicles/releases_long.csv")}
    if ds == "elstat_turnover":
        return ref in {x["release"] for x in _read_csv(ROOT / "data/raw/elstat_turnover/releases_long.csv")}
    if ds == "mof_budget":
        kind = "prosorino" if "prelim" in r["release"].lower() else "oristiko"
        return (ref, kind) in {(x["period"], x["kind"]) for x in _read_csv(ROOT / "data/raw/mof_budget/bulletins.csv")}
    return True


def eurocontrol_last_day() -> dt.date:
    """Last day in the stored EUROCONTROL airport files (standard library only)."""
    import gzip
    files = sorted((ROOT / "data" / "raw" / "eurocontrol").glob("airport_traffic_*.csv.gz"))
    if not files:
        return dt.date(2000, 1, 1)
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(files[-1].read_bytes()).decode())))
    return max((_date(r["FLT_DATE"][:10]) for r in rows), default=dt.date(2000, 1, 1))


def extras_due(today: dt.date, sweep: bool) -> list[str]:
    out = set()
    for r in _read_csv(CALENDAR):
        d = _date(r["date"])
        if not (today - dt.timedelta(days=WINDOW_DAYS) <= d <= today):
            continue
        for ds in set(r["datasets"].split()) & EXTRA_DATASETS:
            if not extra_stored(ds, r):
                out.add(ds)
    if sweep or today.weekday() in ERGANI_WEEKDAYS:
        out.add("ipto")
    if sweep or (today.weekday() < 5 and (today.day >= 25 or today.day <= 5)):
        out.add("ecb")
    if sweep or today.weekday() in ERGANI_WEEKDAYS:
        last_month = today.replace(day=1) - dt.timedelta(days=1)
        if eurocontrol_last_day() < last_month:
            out.add("eurocontrol")
    if sweep:
        out.add("bis")
        out.add("golden_visa")
    if sweep or today.weekday() in ERGANI_WEEKDAYS:
        out.add("ember")
    gt = ROOT / "data" / "raw" / "gtrends"
    if today.day >= 2 and not any(gt.glob(f"{today:%Y-%m}-*.csv")):
        out.add("gtrends")
    if today.day >= 20 or today.day <= 5:
        bcs = ROOT / "data" / "raw" / "ecfin_bcs"
        prev = (today.replace(day=1) - dt.timedelta(days=1))
        want = f"{today:%Y-%m}" if today.day >= 20 else f"{prev:%Y-%m}"
        if not (bcs / f"{want}.csv.gz").exists():
            out.add("ecfin_bcs")
    return sorted(out)


def plan(today: dt.date, force_sweep: bool = False) -> dict:
    due = due_releases(today)
    datasets = sorted({ds for r in due for ds in r["pending"]})
    sweep = force_sweep or today.weekday() in SWEEP_WEEKDAYS
    ergani = sweep or today.weekday() in ERGANI_WEEKDAYS
    extras = extras_due(today, sweep)
    return dict(today=today.isoformat(), run=bool(datasets or sweep or ergani or extras),
                datasets=datasets, sweep=sweep, ergani=ergani, extras=extras,
                releases=[f"{r['date']} {r['source']}: {r['release']} ({r['reference_period']})" for r in due])


def _gh_output(**kw) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    lines = [f"{k}={json.dumps(v) if not isinstance(v, str) else v}" for k, v in kw.items()]
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------------- run (needs pandas)
def eurostat_toc() -> dict[str, dt.date]:
    """dataset code -> 'last update of data' from Eurostat's table of contents."""
    import io

    import pandas as pd
    import requests
    r = requests.get(TOC_URL, timeout=120)
    r.raise_for_status()
    toc = pd.read_csv(io.StringIO(r.text), sep="\t", dtype=str, keep_default_na=False)
    toc.columns = [c.strip().strip('"') for c in toc.columns]
    out = {}
    for code, upd in zip(toc["code"].str.strip(), toc["last update of data"].str.strip()):
        try:
            out[code] = dt.datetime.strptime(upd, "%d.%m.%Y").date()
        except ValueError:
            pass
    return out


def run(p: dict, log=print) -> dict:
    from nowcast_data import catalog, vintages
    import update_data

    today = _date(p["today"])
    candidates = set(p["datasets"]) | (set(catalog.DATASETS) if p["sweep"] else set())
    to_fetch: list[str] = []
    if candidates:
        try:
            toc = eurostat_toc()
        except Exception as e:                         # TOC down: fall back to fetching the due ones
            log(f"Eurostat table of contents unavailable ({e}); fetching due datasets directly")
            toc = None
        fetched = last_fetch()
        for ds in sorted(candidates):
            if toc is None:
                ok = ds in p["datasets"]
            else:
                upd = toc.get(ds)
                # updated on/after our last download (same day counts: it may have come later)
                ok = upd is None or upd >= fetched.get(ds, dt.date.min)
            log(f"  {ds:<18} Eurostat updated {toc.get(ds) if toc else '?'}, "
                f"last fetched {fetched.get(ds, '-')}: {'fetch' if ok else 'skip'}")
            if ok:
                to_fetch.append(ds)

    oecd = False
    if p["sweep"]:
        eds = [r["source_updated"] for r in _read_csv(MANIFEST)
               if r["source"] == "oecd" and r["dataset"] == "gdp" and r["ok"] == "True"]
        oecd = not eds or max(eds) < today.strftime("%Y%m")
        log(f"  OECD revisions: latest stored edition {max(eds) if eds else '-'}: "
            f"{'check for a new one' if oecd else 'up to date'}")

    changed = update_data.fetch(to_fetch or False, oecd=oecd, ergani_check=p["ergani"], log=log)
    log_release_events(changed["eurostat"], today)
    changed["extras"] = update_data.fetch_extras(p.get("extras", []), log=log)

    need_soffice = False
    if changed["ergani"]:
        idx = _read_csv(ROOT / "data" / "raw" / "ergani" / "reports.csv")
        need_soffice = any(r["file"].lower().endswith(".doc") for r in idx[-changed["ergani"]:])
    anything = bool(changed["eurostat"] or changed["oecd"] or changed["ergani"] or changed["extras"])
    summary = ", ".join(filter(None, [
        f"Eurostat: {' '.join(changed['eurostat'])}" if changed["eurostat"] else "",
        "OECD new edition" if changed["oecd"] else "",
        f"ERGANI: {changed['ergani']} new report(s)" if changed["ergani"] else "",
        " ".join(changed["extras"])])) or "no new data"
    log(f"result: {summary}")
    return dict(changed=anything, need_soffice=need_soffice, summary=summary)


def log_release_events(datasets: list[str], today: dt.date) -> None:
    """Tag each newly stored dataset with the calendar release(s) it most likely carries."""
    if not datasets:
        return
    rows = []
    vintage = max(r["vintage"] for r in _read_csv(MANIFEST) if r["dataset"] in datasets)
    for r in _read_csv(CALENDAR):
        d = _date(r["date"])
        if not (today - dt.timedelta(days=WINDOW_DAYS) <= d <= today):
            continue
        for ds in set(r["datasets"].split()) & set(datasets):
            rows.append(dict(vintage=vintage, dataset=ds, release_date=r["date"], source=r["source"],
                             release=r["release"], reference_period=r["reference_period"]))
    for ds in set(datasets) - {x["dataset"] for x in rows}:
        rows.append(dict(vintage=vintage, dataset=ds, release_date="", source="",
                         release="unscheduled update or revision", reference_period=""))
    new = not EVENTS.exists()
    with open(EVENTS, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "run"])
    ap.add_argument("--sweep", action="store_true", help="check every source, whatever the day")
    ap.add_argument("--date", help="pretend today is this date (YYYY-MM-DD), for testing")
    a = ap.parse_args()
    today = _date(a.date) if a.date else dt.datetime.now(ATHENS).date()
    p = plan(today, a.sweep)
    if a.mode == "plan":
        print(json.dumps(p, indent=1, ensure_ascii=False))
        _gh_output(run=str(p["run"]).lower())
        return 0
    print("plan: " + json.dumps({k: p[k] for k in ("datasets", "sweep", "ergani", "extras")}))
    for r in p["releases"]:
        print("  due: " + r)
    res = run(p)
    if res["changed"]:
        from update_data import process
        if not res["need_soffice"]:
            process()
    _gh_output(changed=str(res["changed"]).lower(), need_soffice=str(res["need_soffice"]).lower(),
               summary=res["summary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
