"""Download the Bank of Greece monthly balance of payments file into data/manual/.

    python scripts/fetch_bog.py

The Bank of Greece website refuses many automated clients (HTTP 403), so this tries with a
browser-like request. It works from a normal PC; whether it works from GitHub's runners is
tested in the workflow. The file is replaced only when its content changed. Exit code 0 when the
file is current, 1 when the download was refused.
"""
import hashlib
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nowcast_data import bog_bop  # noqa: E402

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9,el;q=0.8",
    "Referer": "https://www.bankofgreece.gr/en/statistics/external-sector/balance-of-payments/main-components",
}


def main() -> int:
    r = requests.get(bog_bop.URL, headers=HEADERS, timeout=120)
    if r.status_code != 200 or not r.content.startswith(b"PK"):
        print(f"Bank of Greece: HTTP {r.status_code}, {len(r.content)} bytes (not the Excel file)")
        return 1
    f = bog_bop.FILE
    if f.exists() and hashlib.sha256(f.read_bytes()).digest() == hashlib.sha256(r.content).digest():
        print("Bank of Greece: unchanged")
        return 0
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(r.content)
    w = bog_bop.parse(f)
    print(f"Bank of Greece: saved, data to {w.index.max():%Y-%m}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
