"""Download DYPA monthly registered-unemployment press releases on a PC and store their text.

    python scripts/fetch_dypa.py [--cache DIR] [--repo DIR]

dypa.gov.gr refuses cloud machines and GitHub's runners, so this runs on a normal PC, normally
through scripts/update_dypa.cmd (double-click), which then pushes the result to main. It uses
only the standard library plus pypdf, so it runs with -I from a temporary worktree.

The site has no fixed archive address that we could verify from the cloud, so the script
looks for the releases itself: it reads the statistics pages listed in START (and the pages
they link to that look like statistics pages, up to MAX_PAGES), and keeps every PDF link under
/storage/statistika-stoikheia/ whose name or link text is about registered unemployment
(transliterated "anergh"/"anerg", or Greek "ανεργ"). Known release URLs in SEED are always
tried, and more can be listed by hand in data/raw/dypa/extra_urls.txt (one URL per line).

Storage, as for the ERGANI and AADE files: the PDFs as published go in --cache (outside git;
only new links are downloaded). In the repository (--repo) we keep

  data/raw/dypa/files.csv       one row per file: URL, link text, local name, sha256, size,
                                first seen, and the month it reports if the text could be read
  data/raw/dypa/text/*.txt      text of every PDF (pypdf, plain mode)

nowcast_data/dypa.py turns the text into data/processed/dypa_monthly.csv.
Exit code 0 when at least one listing page or seed could be read, 1 otherwise.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://www.dypa.gov.gr"
START = ["/", "/statistika-stoikheia", "/statistika", "/meletes-analyseis",
         "/statistika-stoikheia/meletes-analyseis", "/ereuna-kai-statistika", "/deltia-typou"]
SEED = [
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stixia-eggegrammenhs-anergias-oktobrios-2023.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghrammenis-anerghias-noemvrios-2023.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stixia-eggegrammenhs-anergias-februarios-2024-1.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghrammenis-anerghias-martios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghrammenis-anerghias-aprilios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/statistika-stoikhia-eghgheghramenis-anerghias-tis-dypa-maios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/meletes-analyseis/dt-statistika-stoikhia-eghgheghramenis-anerghias-dypa-iounios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghramenis-anerghias-dypa-septemvrios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghrammenis-anerghias-dypa-oktwvrios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghramenis-anerghias-dypa-noemvrios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghramenis-anerghias-dypa-dekemvrios-2024.pdf",
    "https://www.dypa.gov.gr/storage/statistika-stoikheia/dt-statistika-stoikhia-eghgheghrammenis-anerghias-dypa-ianoyarios-2025-1.pdf",
]
MAX_PAGES = 60
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/pdf,*/*;q=0.8",
    "Accept-Language": "el-GR,el;q=0.9,en;q=0.8",
}
A_RE = re.compile(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', re.I | re.S)
PDF_OK = re.compile(r"anergh|anerg|ανεργ", re.I)
PAGE_OK = re.compile(r"statistik|statistic|meletes|deltia|anerg|στατιστ", re.I)
INDEX_COLS = ["url", "link_text", "file", "sha256", "bytes", "first_seen", "period"]


def get(url: str) -> bytes:
    """Python first; if the site refuses it, Windows PowerShell."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except Exception as e:  # noqa: BLE001
        if sys.platform != "win32":
            raise
        first = e
    tmp = Path.home() / "AppData" / "Local" / "Temp" / "dypa_download.tmp"
    cmd = ("$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing "
           f"-UserAgent 'Mozilla/5.0' -Uri '{url}' -OutFile '{tmp}'")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, text=True)
    if r.returncode != 0 or not tmp.exists():
        raise RuntimeError(f"{url}: {first}; PowerShell: {r.stderr.strip()[:300]}")
    data = tmp.read_bytes()
    tmp.unlink()
    return data


def same_site(url: str) -> bool:
    return urllib.parse.urlparse(url).netloc.split(":")[0].endswith("dypa.gov.gr")


def discover() -> tuple[dict[str, str], int]:
    """PDF links (url -> link text) found by walking the statistics pages; pages read."""
    todo, seen, pdfs, read = [BASE + p for p in START], set(), {}, 0
    while todo and len(seen) < MAX_PAGES:
        page = todo.pop(0)
        if page in seen:
            continue
        seen.add(page)
        try:
            body = get(page).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"  page not read: {page} ({str(e)[:80]})")
            continue
        read += 1
        for href, text in A_RE.findall(body):
            url = urllib.parse.urljoin(page, html.unescape(href))
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()
            if not same_site(url):
                continue
            path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
            if path.lower().endswith(".pdf"):
                if "/storage/" in path and (PDF_OK.search(path) or PDF_OK.search(text)):
                    pdfs.setdefault(url, text)
            elif PAGE_OK.search(path) and url not in seen:
                todo.append(url.split("?")[0])
    return pdfs, read


def local_name(url: str) -> str:
    name = urllib.parse.unquote(urllib.parse.urlparse(url).path).rsplit("/", 1)[-1]
    return re.sub(r"[^A-Za-z0-9.-]+", "_", name)


def pdf_text(path: Path) -> str:
    from pypdf import PdfReader
    return "\n\f".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, default=root)
    ap.add_argument("--cache", type=Path, default=root / "data" / "raw" / "dypa" / "files")
    a = ap.parse_args()
    sys.path.insert(0, str(a.repo))
    from nowcast_data.dypa import parse_text  # stdlib-only parser

    out = a.repo / "data" / "raw" / "dypa"
    index_path = out / "files.csv"
    old = {}
    if index_path.exists():
        with index_path.open(encoding="utf-8", newline="") as f:
            old = {r["url"]: r for r in csv.DictReader(f)}
    pdfs, pages = discover()
    print(f"  {pages} statistics page(s) read, {len(pdfs)} release link(s) found")
    extra = out / "extra_urls.txt"
    seeds = SEED + ([u.strip() for u in extra.read_text(encoding="utf-8").splitlines() if u.strip()]
                    if extra.exists() else [])
    for u in seeds + list(old):
        pdfs.setdefault(u, old.get(u, {}).get("link_text", ""))
    today = dt.date.today().isoformat()
    rows, new, ok = [], 0, pages > 0
    for url, text in sorted(pdfs.items()):
        name = local_name(url)
        cached = a.cache / name
        if not cached.exists():
            try:
                data = get(url)
            except Exception as e:  # noqa: BLE001
                if url in old:
                    rows.append(old[url])
                else:
                    print(f"    could not download {name}: {str(e)[:100]}")
                continue
            if not data.startswith(b"%PDF"):
                print(f"    not a PDF: {name}")
                continue
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
            new += 1
            print(f"    new: {name}")
        ok = True
        data = cached.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        txt = out / "text" / (name[:-4] + ".txt")
        if not txt.exists() or old.get(url, {}).get("sha256") != sha:
            txt.parent.mkdir(parents=True, exist_ok=True)
            try:
                txt.write_text(pdf_text(cached), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                print(f"    could not read text of {name}: {e}")
                continue
        period = parse_text(txt.read_text(encoding="utf-8")).get("period", "")
        if not period:
            print(f"    text not recognised as a monthly release: {name}")
        rows.append(dict(url=url, link_text=text, file=name, sha256=sha, bytes=len(data),
                         first_seen=old.get(url, {}).get("first_seen") or today, period=period))
    rows.sort(key=lambda r: (r["period"] or "9999", r["file"]))
    out.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, INDEX_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    months = sorted(r["period"] for r in rows if r["period"])
    span = f"{months[0]} to {months[-1]}" if months else "none"
    print(f"DYPA: {new} new file(s); {len(rows)} in the index; months {span}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
