"""Rebuild the archived release table from verified public PDFs and ERGANI."""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

R = Path("data/processed/vintages")
REF = pd.Timestamp("2026-12-18")


def fetch(row, cache, offline):
    """Refuse substituted PDFs so later corrections cannot silently change the study."""
    pdf = cache / (row.name + ".pdf")
    if pdf.exists():
        content = pdf.read_bytes()
    elif offline:
        raise FileNotFoundError(pdf)
    else:
        with urlopen(row.url, timeout=60) as response:
            content = response.read()
    if hashlib.sha256(content).hexdigest() != row.sha256:
        raise ValueError(f"{pdf}: checksum mismatch, check the source edition")
    if not pdf.exists():
        pdf.write_bytes(content)
    return subprocess.check_output(
        ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"]
    ).decode("utf8")


def date(t):
    s = re.search("Piraeus,? *(.*)", t[:800], re.IGNORECASE)[1]
    return pd.to_datetime(
        " ".join(s.split()).replace(",", "").replace(" - ", "-"), dayfirst=True
    )


def num(x):
    return int(x.replace(",", "").replace(".", ""))


def build(cache, offline):
    cache.mkdir(parents=True, exist_ok=True)
    records = []

    def add(c, d, p, y, source, timing):
        records.append(
            (c, pd.Timestamp(d), pd.Period(p, "M"), float(y), source, timing)
        )

    def sources(kind):
        return pd.read_csv(R / (kind + "_sources.csv")).itertuples(index=False)

    for row in sources("tour"):
        n = row.name
        t = fetch(row, cache, offline)
        d = date(t)
        a = [
            re.findall(r"\d{1,3}(?:[.,]\d{3})+", x)
            for x in t.splitlines()
            if x.strip().startswith("Total ")
        ]
        a = [i for i in a if len(i) >= 6]
        assert len(a) == 2
        z = list(map(num, a[1]))
        p = pd.Period(n[4:], "M")
        for i in range(2):
            assert z[i] + z[i + 2] == z[i + 4], (n, z)
            add("nights", d, p - 12 + 12 * i, z[i + 4], n, "printed")
    pc = pd.read_csv("data/raw/elstat_vehicles/releases_long.csv").query(
        "variable=='pcars_new'"
    )
    for row in sources("car"):
        n = row.name
        t = fetch(row, cache, offline)
        p = pd.Period(n[3:], "M")
        d = date(t)
        assert d.to_period("M") in [p + 1, p + 2]
        z = pc.loc[pc.release == n[3:]]
        if len(z):
            for r in z.itertuples():
                add("veh_pcars_new", d, r.period, r.value, n, "printed")
        else:
            s = next(
                x for x in t.splitlines() if re.search("Passenger", x, re.IGNORECASE)
            )
            vals = s.lower().split("cars")[-1].strip().split()
            if p.year <= 2015:
                for i in range(3):
                    add(
                        "veh_pcars_new",
                        d,
                        p - 12 * i,
                        num(vals[2 * i]) - num(vals[2 * i + 1]),
                        n,
                        "printed",
                    )
            else:
                for i in range(3):
                    total, new, used = map(num, vals[3 * i : 3 * i + 3])
                    assert total == new + used, (n, vals)
                    add("veh_pcars_new", d, p - 24 + 12 * i, new, n, "printed")
    e = pd.read_csv("data/processed/ergani_releases_long.csv").query(
        "variable=='balance' and table=='I'"
    )
    for r in e.itertuples():
        d = pd.Period(r.report_period, "M").end_time.normalize() + pd.Timedelta(days=49)
        add("ergani_balance", d, r.period, r.value, r.file, "49 days")
    for row in sources("survey"):
        n, url = row.name, row.url
        t = fetch(row, cache, offline)
        a = re.search(r"(?im)^\s*EL\s+(?:1. )?I", t)
        if not a:
            raise ValueError(n)
        p = pd.Period(re.search(r"20\d\d_\d\d", url)[0].replace("_", "-"), "M")
        d = p.end_time.normalize()
        timing = "month end"
        dt = re.search(r"(\d{1,2} [A-Za-z]+ 20\d\d)", t[:800])
        if dt and pd.Timestamp(dt[0]) >= p.start_time:
            d = pd.Timestamp(dt[0])
            timing = "printed"
        for c, x in zip(
            ["conf_ind", "conf_serv", "conf_cons", "conf_retail", "conf_constr"],
            t[a.start() :].strip().splitlines()[:5],
        ):
            nums = re.findall(r"-?\d+\.\d+", x)
            assert len(nums) == 15, (n, c)
            for j, y in enumerate(nums[-12:]):
                add(c, d, p - 11 + j, y, n, timing)
    v = pd.DataFrame(
        records, columns=["series", "date", "period", "value", "source", "timing"]
    )
    assert (v.date <= REF).all() and (v.date.dt.to_period("M") >= v.period).all()
    assert not v.duplicated(["series", "date", "period"]).any()
    v = v.sort_values(["date", "period", "series"])

    return v.reset_index(drop=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("outputs/vintage_pdfs"))
    parser.add_argument(
        "--offline", action="store_true", help="Require PDFs in the cache"
    )
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    table = build(args.cache, args.offline)
    dest = R / "releases.csv"
    if args.check:
        original = pd.read_csv(dest, parse_dates=["date"])
        original.period = pd.PeriodIndex(original.period, freq="M")
        pd.testing.assert_frame_equal(original, table, check_exact=True)
    else:
        table.to_csv(dest, index=False)
    print(len(table), "published observations")
