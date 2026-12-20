"""DYPA (public employment service, formerly OAED) monthly registered unemployment.

Source: the monthly press release "Στατιστικά στοιχεία εγγεγραμμένης ανεργίας ΔΥΠΑ" (PDF, about
the 20th of the following month) on dypa.gov.gr. The site refuses cloud machines and GitHub's
runners, so scripts/update_dypa.cmd (double-click on a PC) downloads the PDFs, keeps them on the
PC and pushes their text to data/raw/dypa/text/ with an index data/raw/dypa/files.csv.

This module reads the text of each release:

    dypa_registered        total registered in the DYPA register (σύνολο εγγεγραμμένων)
    dypa_longterm          registered for 12 months or more
    dypa_benefit           unemployment benefit recipients paid in the month (επιδοτούμενοι)
    dypa_benefit_seasonal  of which seasonal tourism workers (εποχικοί τουριστικών επαγγελμάτων)

All persons, not seasonally adjusted (strong tourism seasonality: use y/y changes). The
registered total counts everyone in the register, so it is about twice the LFS number of
unemployed. Output: data/processed/dypa_monthly.csv (values plus the press-release date, which
gives real-time availability) and panel columns.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import paths          # stdlib only: scripts/fetch_dypa.py imports parse_text on a bare PC

RAW = paths.ROOT / "data" / "raw" / "dypa"
LAG = 22

MONTHS = {
    "ΙΑΝΟΥΑΡ": 1, "ΦΕΒΡΟΥΑΡ": 2, "ΜΑΡΤ": 3, "ΑΠΡΙΛ": 4, "ΜΑΪ": 5, "ΜΑΙ": 5, "ΙΟΥΝ": 6,
    "ΙΟΥΛ": 7, "ΑΥΓΟΥΣΤ": 8, "ΣΕΠΤΕΜΒΡ": 9, "ΟΚΤΩΒΡ": 10, "ΝΟΕΜΒΡ": 11, "ΔΕΚΕΜΒΡ": 12,
}
_ACCENTS = str.maketrans("ΆΈΉΊΌΎΏάέήίόύώϊϋΐΰ", "ΑΕΗΙΟΥΩαεηιουωιυιυ")
NUM = r"(\d{1,3}(?:[ ]?[.][ ]?\d{3})+|\d+)"     # 915.889, '2 66.328' (stray spaces from the PDF)


def _upper(s: str) -> str:
    return s.translate(_ACCENTS).upper()


def _num(s: str) -> int:
    return int(re.sub(r"[ .]", "", s))


def parse_text(text: str) -> dict:
    """Headline numbers from one press release (empty dict when it is not one)."""
    t = re.sub(r"[ \t\u00a0]+", " ", text)
    flat = re.sub(r"\s+", " ", t)
    up = _upper(flat)
    out: dict = {}
    m = re.search(r"ΕΓΓΕΓΡΑΜΜΕΝΗΣ ΑΝΕΡΓΙΑΣ(?: ΔΥΠΑ| ΤΗΣ ΔΥΠΑ)?,? ([Α-Ω]+) (20\d\d)", up)
    if m:
        mon = next((v for k, v in MONTHS.items() if m.group(1).startswith(k)), None)
        if mon:
            out["period"] = f"{m.group(2)}-{mon:02d}"
    pats = {
        "dypa_registered": r"ΣΥΝΟΛΟ ΤΩΝ ΕΓΓΕΓΡΑΜΜΕΝΩΝ[^.]{0,120}?ΑΝΗΛΘΕ ΣΕ " + NUM,
        "dypa_longterm": r"ΑΠΟ ΑΥΤΑ " + NUM + r" ?\(ΠΟΣΟΣΤΟ[^)]*\) ?ΑΤΟΜΑ ΕΙΝΑΙ ΕΓΓΕΓΡΑΜΜΕΝΑ[^.]{0,80}?(?:ΙΣΟ|ΠΕΡΙΣΣΟΤΕΡΟ)",
        "dypa_benefit": r"ΣΥΝΟΛΟ ΤΩΝ ΕΠΙΔΟΤΟΥΜΕΝΩΝ ΑΝΕΡΓΩΝ.{0,900}?ΑΝΕΡΧΕΤΑΙ ΣΕ " + NUM + " ΑΤΟΜΑ",
        "_shortterm": r"ΚΑΙ " + NUM + r" ?\(ΠΟΣΟΣΤΟ[^)]*\) ?ΕΙΝΑΙ ΕΓΓΕΓΡΑΜΜΕΝΑ[^.]{0,80}?ΜΙΚΡΟΤΕΡΟ",
        "dypa_benefit_seasonal": NUM + r" ?\(ΠΟΣΟΣΤΟ[^)]*\) ?ΕΙΝΑΙ ΕΠΟΧΙΚΟΙ ΤΟΥΡΙΣΤΙΚΩΝ",
    }
    for k, p in pats.items():
        m = re.search(p, up)
        if m:
            out[k] = _num(m.group(1))
    short = out.pop("_shortterm", None)
    if "dypa_longterm" not in out and short is not None and "dypa_registered" in out:
        out["dypa_longterm"] = out["dypa_registered"] - short
    m = re.search(r"ΑΘΗΝΑ,? (\d{1,2})[./](\d{1,2})[./](20\d\d)", up)
    if m:
        out["release_date"] = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return out


def parse_all(text_dir: Path | None = None):
    import pandas as pd

    text_dir = text_dir or RAW / "text"
    rows = []
    for f in sorted(text_dir.glob("*.txt")):
        r = parse_text(f.read_text(encoding="utf-8", errors="replace"))
        if "period" in r and "dypa_registered" in r:
            r["file"] = f.name
            rows.append(r)
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows)
    # the latest release wins if a month was published twice (corrections)
    d = d.sort_values(["period", "release_date"], na_position="first").drop_duplicates("period", keep="last")
    d["date"] = pd.to_datetime(d["period"] + "-01")
    return d.set_index("date").drop(columns="period")


def processed(log=print):
    d = parse_all()
    if d.empty:
        return None
    d.to_csv(paths.PROCESSED / "dypa_monthly.csv")
    cols = [c for c in ["dypa_registered", "dypa_longterm", "dypa_benefit", "dypa_benefit_seasonal"]
            if c in d.columns]
    log(f"  dypa: {len(cols)} series, {d.index.min():%Y-%m} to {d.index.max():%Y-%m} ({len(d)} releases)")
    return d[cols].astype(float)
