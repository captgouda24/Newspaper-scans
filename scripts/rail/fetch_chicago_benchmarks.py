#!/usr/bin/env python3
"""Download NBER Macrohistory monthly big-city prices (via FRED) used as the distant benchmark in rail_price_regs.py.

Writes data/rail_price_regs/chicago_benchmarks.csv: product, ym (YYYY-MM), usd (dollars per our standard unit),
series_id, note. Source: NBER Macrohistory Database, chapter 4 (prices), hosted on FRED (fred.stlouisfed.org,
public; fredgraph.csv endpoint needs no key). Hay has no NBER series. Butter and eggs are New York wholesale.
"""
import csv, io, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "rail_price_regs" / "chicago_benchmarks.csv"
# series id, product, factor to $ per standard unit, description
SERIES = [
    ("M04F1AUS16980M260NNBR", "wheat", 0.01, "Wholesale wheat, Chicago, cents/bu"),
    ("M04005US16980M280NNBR", "corn", 1.0, "Wholesale corn, Chicago, $/bu"),
    ("M04074US16980M261NNBR", "oats", 0.01, "Wholesale oats, Chicago, cents/bu"),
    ("M04008US16980M275NNBR", "hogs_live", 1.0, "Wholesale hogs, Chicago, $/cwt"),
    ("M04007US16980M287NNBR", "cattle", 1.0, "Wholesale cattle, Chicago, $/cwt"),
    ("M04032US16980M237NNBR", "potatoes", 0.6, "Wholesale potatoes, Chicago, $/cwt -> $/bu (60 lb)"),
    ("M0428AUS000NYM267NNBR", "butter", 0.01, "Wholesale creamery butter, New York, cents/lb"),
    ("M0443AUS000NYM263NNBR", "eggs", 0.01, "Wholesale fresh eggs, New York, cents/doz (1890-1913)"),
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for sid, prod, fac, desc in SERIES:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
        txt = urllib.request.urlopen(url, timeout=60).read().decode()
        for r in csv.DictReader(io.StringIO(txt)):
            d, v = r.get("observation_date") or r.get("DATE"), r[sid]
            if not v or v == "." or not ("1865" <= d[:4] <= "1925"):
                continue
            rows.append({"product": prod, "ym": d[:7], "usd": round(float(v) * fac, 5), "series_id": sid, "note": desc})
        print(sid, prod, sum(1 for r in rows if r["series_id"] == sid), file=sys.stderr)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["product", "ym", "usd", "series_id", "note"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT}: {len(rows)} rows")


if __name__ == "__main__":
    main()
