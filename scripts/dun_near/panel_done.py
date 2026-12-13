#!/usr/bin/env python3
"""List the Dun page sides read for the all-firms panel, for the dashboard's Dun bar (queue.py dun_progress).

  python3 scripts/dun_near/panel_done.py [--out data/dun/panel_done.csv]
Reads output/dun_panel/<year>/<STATE>/<vol>_rows.csv.gz and keeps each (vol, image, side) that has firm rows.
"""
import argparse, csv, glob, gzip
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT / "data" / "dun" / "panel_done.csv"))
a = ap.parse_args()
done = set()
for f in glob.glob(str(ROOT / "output" / "dun_panel" / "*" / "*" / "*_rows.csv.gz")):
    for r in csv.DictReader(gzip.open(f, "rt", encoding="utf-8")):
        if r.get("firm_name"):
            done.add((r["loc_id"], int(r["image"]), r.get("side") or ""))
with open(a.out, "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["vol", "image", "side"]); w.writerows(sorted(done))
print(f"{len(done)} page sides read for the panel -> {a.out}")
