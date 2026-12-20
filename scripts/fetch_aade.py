"""Download AADE (Independent Authority for Public Revenue) statistics on a PC and store what we read.

    python scripts/fetch_aade.py [--cache DIR] [--repo DIR]

aade.gr refuses cloud machines and GitHub's runners (HTTP 403), so this runs on a normal PC,
normally through scripts/update_aade.cmd (double-click), which then pushes the result to main.
It uses only the standard library plus pypdf, so it runs with -I from a temporary worktree.

Three sets of files, each listed on an aade.gr page:

  budget    Στοιχεία Εκτέλεσης Προϋπολογισμού ΑΑΔΕ: AADE operating budget and spending, PDF, from 2017
  revenue   Εκθέσεις για την εξέλιξη και διακύμανση των φορολογικών εσόδων: monthly revenue
            reports vs targets, PDF, from 2015, published months late
  kpis      Παρακολούθηση Φορολογικής και Τελωνειακής Διοίκησης: monthly KPI workbook (collection,
            arrears, audits, refunds), xlsx/xls, from 2013

Storage, as for the ERGANI reports: the files as published go in --cache (outside git; only new
links are downloaded). In the repository (--repo) we keep

  data/raw/aade/files.csv          one row per file: set, link text, URL, local name, sha256,
                                   size, first seen (date we first downloaded it)
  data/raw/aade/text/<set>/*.txt   text of every PDF (pypdf, layout mode)
  data/raw/aade/xlsx/<set>/*       the workbooks themselves (small)

Exit code 0 when every page could be read, 1 when aade.gr refused the listing pages.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.aade.gr"
PAGES = {
    "budget": "/shediasmos-apologismos/statistika/stoiheia-ektelesis-proypologismoy-aade",
    "revenue": "/shediasmos-apologismos/statistika/ektheseis-gia-tin-exelixi-kai-diakymansi-ton-forologikon-esodon",
    "kpis": "/open-data-kpis",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/pdf,application/vnd.openxmlformats-"
              "officedocument.spreadsheetml.sheet,*/*;q=0.8",
    "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
}
LINK_RE = re.compile(r'<a\b[^>]*href="([^"]*/sites/default/files/[^"]+\.(?:pdf|xlsx?))"[^>]*>(.*?)</a>',
                     re.I | re.S)
INDEX_COLS = ["set", "link_text", "url", "file", "sha256", "bytes", "first_seen"]
MAX_XLSX = 5_000_000


def get(url: str) -> bytes:
    """Python first; if aade.gr refuses it, Windows PowerShell (the route that works for the
    Bank of Greece file)."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except Exception as e:  # noqa: BLE001
        if sys.platform != "win32":
            raise
        first = e
    tmp = Path.home() / "AppData" / "Local" / "Temp" / "aade_download.tmp"
    cmd = ("$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing "
           f"-UserAgent 'Mozilla/5.0' -Uri '{url}' -OutFile '{tmp}'")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        raise RuntimeError(f"{url}: {first}; PowerShell: {r.stderr.strip()[:300]}")
    data = tmp.read_bytes()
    tmp.unlink()
    return data


def local_name(url: str) -> str:
    """'…/files/2026-05/tax_admin_2026 March ΑΝΑΡΤΗΣΗ.xlsx' -> '2026-05_tax_admin_2026_March_ANARTHSH.xlsx'
    (ASCII only, so git and every OS agree on it)."""
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    folder, name = path.split("/")[-2:]
    greek = dict(zip("ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩΆΈΉΊΌΎΏαβγδεζηθικλμνξοπρσςτυφχψωάέήίόύώ",
                     "ABGDEZH8IKLMNXOPRSTYFXYOAEHIOYOabgdezh8iklmnxoprsstyfxyoaehioyo"))
    name = "".join(greek.get(c, c) for c in name)
    stem, ext = name.rsplit(".", 1)
    stem = re.sub(r"[^A-Za-z0-9.-]+", "_", stem).strip("_.")
    return f"{folder}_{stem}.{ext.lower()}"


def list_links(set_: str) -> list[tuple[str, str]]:
    page = get(BASE + PAGES[set_]).decode("utf-8", "replace")
    out, seen = [], set()
    for href, text in LINK_RE.findall(page):
        url = urllib.parse.urljoin(BASE, html.unescape(href))
        # A site-wide navigation link also appears on all three statistical pages.
        if urllib.parse.urlparse(url).path.endswith("/2020-10/ATT01682.pdf"):
            continue
        if urllib.parse.urlparse(url).hostname not in {"www.aade.gr","aade.gr"}:
            continue
        if url in seen:
            continue
        seen.add(url)
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()
        out.append((url, text))
    return out


def normalize_text(text: str) -> str:
    """Keep the original column layout without platform-dependent blank lines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip(" \t") for line in text.split("\n")).strip("\n") + "\n"


def pdf_text(path: Path) -> str:
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=300)
        if r.returncode == 0:
            return r.stdout.decode("utf-8", "replace")
    from pypdf import PdfReader
    return "\n\f".join(p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(path)).pages)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, default=root)
    ap.add_argument("--cache", type=Path, default=root / "data" / "raw" / "aade" / "files")
    a = ap.parse_args()
    out = a.repo / "data" / "raw" / "aade"
    index_path = out / "files.csv"
    old = {}
    if index_path.exists():
        with index_path.open(encoding="utf-8", newline="") as f:
            old = {r["url"]: r for r in csv.DictReader(f)}
    today = dt.date.today().isoformat()
    rows, refused, new = [], [], 0
    for set_ in PAGES:
        try:
            links = list_links(set_)
        except Exception as e:  # noqa: BLE001
            print(f"  {set_}: listing page refused ({e})")
            refused.append(set_)
            rows += [r for r in old.values() if r["set"] == set_]
            continue
        print(f"  {set_}: {len(links)} files listed")
        for url, text in links:
            name = local_name(url)
            cached = a.cache / set_ / name
            if not cached.exists():
                try:
                    data = get(url)
                except Exception as e:  # noqa: BLE001
                    print(f"    could not download {name}: {e}")
                    if url in old:
                        rows.append(old[url])
                    continue
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(data)
                new += 1
                print(f"    new: {name}")
            data = cached.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if name.endswith(".pdf"):
                txt = out / "text" / set_ / (name[:-4] + ".txt")
                if not txt.exists() or old.get(url, {}).get("sha256") != sha:
                    txt.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        txt.write_text(normalize_text(pdf_text(cached)), encoding="utf-8", newline="")
                    except Exception as e:  # noqa: BLE001
                        print(f"    could not read text of {name}: {e}")
            elif len(data) <= MAX_XLSX:
                dest = out / "xlsx" / set_ / name
                if not dest.exists() or dest.read_bytes() != data:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
            first = old.get(url, {}).get("first_seen") or today
            rows.append(dict(set=set_, link_text=text, url=url, file=name, sha256=sha,
                             bytes=len(data), first_seen=first))
    rows.sort(key=lambda r: (r["set"], r["file"]))
    out.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, INDEX_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"AADE: {new} new file(s); {len(rows)} in the index")
    return 1 if len(refused) == len(PAGES) else 0


if __name__ == "__main__":
    sys.exit(main())
