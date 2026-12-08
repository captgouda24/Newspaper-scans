#!/usr/bin/env python3
"""Merge a town-strip task with a full-page read of the cities' page sides (city_sides.py): on every page side read in
full, the full-page rows (towns from the tested 1900-24 town step, town_index.py + assign_towns.py) replace the strip
rows; elsewhere the strip rows stay. Keeps target towns only (the strip task's target_names.csv / targets.csv).

  python3 scripts/dun_near/merge_city.py STRIP_TASKDIR CITY_TASKDIR --out MERGED_rows_target.csv
"""
import argparse, csv, re
from pathlib import Path


def tn(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strip"); ap.add_argument("city"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    sd, cd = Path(a.strip), Path(a.city)
    tg = {tn(r["town"]) for f in ("targets.csv", "target_names.csv") if (sd / f).exists() for r in csv.DictReader(open(sd / f))}
    sides = {(r["image"], r["side"]) for r in csv.DictReader(open(cd / "sides.csv"))}
    srows = list(csv.DictReader(open(sd / "rows.csv"))); crows = list(csv.DictReader(open(cd / "rows.csv")))
    keep = [dict(r, source="strip") for r in srows if (str(int(r["image"])), r["side"]) not in sides]
    keep += [dict(r, source="full_page") for r in crows]      # assign_towns.py --replace already put the town in `town`
    out = [r for r in keep if r["firm_name"] and tn(r["town"]) in tg]
    F = list(dict.fromkeys(k for r in out for k in r))
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, F, extrasaction="ignore", restval=""); w.writeheader(); w.writerows(out)
    n_s = sum(r["source"] == "strip" for r in out)
    print(f"{len(sides)} page sides read in full ({len(crows)} rows) | merged target rows {len(out)}: {n_s} from strips, "
          f"{len(out) - n_s} from full pages -> {a.out}")

if __name__ == "__main__":
    main()
