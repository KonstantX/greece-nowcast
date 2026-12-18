"""Rebuild calendar/releases.csv from ELSTAT's published calendar (+ rule-based dates).

    python scripts/build_calendar.py              # this year and next
    python scripts/build_calendar.py 2026 2027
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nowcast_data import release_calendar  # noqa: E402

if __name__ == "__main__":
    years = [int(a) for a in sys.argv[1:]] or None
    release_calendar.build(years)
