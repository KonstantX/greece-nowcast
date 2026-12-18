"""Folder layout. The project root is the repository root (override with NOWCAST_ROOT)."""
from pathlib import Path
import os

ROOT = Path(os.environ.get("NOWCAST_ROOT", Path(__file__).resolve().parents[1]))
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
EUROSTAT_RAW = RAW / "eurostat"
OECD_RAW = RAW / "oecd"
MANIFEST = RAW / "manifest.csv"
RELEASE_LOG = RAW / "release_log.csv"
CALENDAR = ROOT / "calendar"
