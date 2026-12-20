"""Extract AADE VAT by collection channel from monthly and annual tax reports."""

import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path("data/raw/aade")
months = [
    "ΙΑΝ",
    "ΦΕΒ",
    "ΜΑΡ",
    "ΑΠΡ",
    "ΜΑΙ",
    "ΙΟΥΝ",
    "ΙΟΥΛ",
    "ΑΥΓ",
    "ΣΕΠ",
    "ΟΚΤ",
    "ΝΟΕ",
    "ΔΕΚ",
]


def period(label):
    l = unicodedata.normalize("NFD", label.split("/")[-1].strip().upper())
    l = (
        "".join(k for k in l if not unicodedata.combining(k))
        .replace("M", "Μ")
        .replace("N", "Ν")
        .replace("O", "Ο")
    )
    m = next(
        (i for i, k in enumerate(months, 1) if l.startswith(k)),
        12 if "ΕΤΟ" in l else None,
    )
    if m and l[-4:].isdigit():
        return pd.Period(year=int(l[-4:]), month=m, freq="M")


def parse(text):
    """Match adjacent 11101 and 11102 rows in the historical PDF layouts.

    The first two amounts are previous and current EUR millions. The percentage
    is each row's share of the same total, so both implied totals must agree
    within the rounding tolerance. Thresholds identify these historical tables.
    """
    lines = [" ".join(l.split()) for l in text.splitlines() if l.strip()]
    out = []
    for j, l in enumerate(lines):
        if not re.search(r"11101\s*\)", l):
            continue
        for k in range(j + 1, min(len(lines) - 1, j + 9)):
            if not re.search(r"11102\s*\)", lines[k]):
                continue

            def values(i):
                for line in [lines[i], lines[i - 1], lines[i - 2], lines[i + 1]]:
                    matches = re.findall(
                        r"([\d.]+,\d+)\s+([\d.]+,\d+)\s+([\d,]+)%", line
                    )
                    if matches:
                        return [
                            float(v.replace(".", "").replace(",", "."))
                            for v in matches[-1]
                        ]

            a, b = values(j), values(k)
            if (
                a
                and b
                and a != b
                and a[1] > 300
                and b[1] > 100
                and a[2] > 0
                and b[2] > 0
                and abs((a[1] / a[2]) / (b[1] / b[2]) - 1) < 0.012
            ):
                out.append((a[:2], b[:2]))
    return out


def extract():
    f = pd.read_csv(ROOT / "files.csv")
    rev = f[f["set"] == "revenue"]
    for row in rev.itertuples():
        p = period(row.link_text)
        if p is None:
            raise ValueError(f"Unknown report month {row.link_text}")
        if p.year < 2019:
            continue
        text = (ROOT / "text/revenue" / Path(row.file).with_suffix(".txt")).read_text(
            encoding="utf-8"
        )
        yield p, parse(text), row.file


def build():
    """Monthly flows in EUR million. Annual reports supply the December residual."""
    records = {}
    for p, pairs, file in extract():
        if len(pairs) != 1 or p in records:
            raise ValueError(f"{file}: expected one unique VAT table for {p}")
        records[p] = (pairs[0], file)
    rows = []
    for p, (pair, file) in sorted(records.items()):
        tax, customs = pair
        upload = pd.Period(file[:7], freq="M")
        if upload <= p:
            raise ValueError(file)
        if p - 12 in records:
            last = records[p - 12][0]
            if any(abs(a[0] - b[1]) > 0.05 for a, b in zip(pair, last, strict=True)):
                raise ValueError(
                    f"{p}: prior-year VAT comparison revised; inspect before use"
                )
        values = [tax[1], customs[1], tax[0], customs[0]]
        if p.month == 12:
            prev = [row for row in rows if row[0].year == p.year]
            if len(prev) != 11:
                raise ValueError(f"{p}: missing monthly release")
            values = [
                round(x - sum(row[i + 1] for row in prev), 2)
                for i, x in enumerate(values)
            ]
            upload = max(upload, max(row[-2] for row in prev))
        if min(values) <= 0:
            raise ValueError(f"Non-positive monthly VAT in {file}")
        rows.append([p, *values, upload, file])
    return pd.DataFrame(
        rows,
        columns=[
            "period",
            "office",
            "customs",
            "office_previous_year",
            "customs_previous_year",
            "upload_month",
            "file",
        ],
    )


if __name__ == "__main__":
    table = build()
    table.to_csv("data/processed/aade_vat.csv", index=False, float_format="%.2f")
    print(len(table), "monthly VAT splits")
