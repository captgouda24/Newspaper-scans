#!/usr/bin/env python3
"""Test the town-strip reading against a full-page reading of the same images: for each target town (targets.csv from
town_crops.py), are the same firms found, with the same capital and credit codes?

  python3 scripts/dun_near/compare_strips.py STRIP_TASKDIR FULL_TASKDIR
Both task dirs hold rows.csv from build_rows.py. Also writes STRIP_TASKDIR/rows_target.csv: the strip rows of the
target towns only (the rows a production run keeps).
"""
import csv, re, sys
from collections import Counter, defaultdict
from pathlib import Path


def n(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def tn(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def main():
    sd, fd = Path(sys.argv[1]), Path(sys.argv[2])
    tg = {tn(r["town"]) for r in csv.DictReader(open(sd / "targets.csv"))}
    if (sd / "target_names.csv").exists():      # the union of target names over editions (town_crops --names-from)
        tg |= {tn(r["town"]) for r in csv.DictReader(open(sd / "target_names.csv"))}
    srows = list(csv.DictReader(open(sd / "rows.csv"))); frows = list(csv.DictReader(open(fd / "rows.csv")))
    keep = [r for r in srows if tn(r["town"]) in tg and r["firm_name"]]
    with open(sd / "rows_target.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(srows[0])); w.writeheader(); w.writerows(keep)
    S, F = defaultdict(Counter), defaultdict(Counter)
    for r in keep:
        S[tn(r["town"])][(n(r["firm_name"]), r["capital_rating_code"], r["credit_rating_code"])] += 1
    for r in frows:
        if tn(r["town"]) in tg and r["firm_name"]:
            F[tn(r["town"])][(n(r["firm_name"]), r["capital_rating_code"], r["credit_rating_code"])] += 1
    tot = Counter(); bad = []
    for t in sorted(tg):
        f, s = F[t], S[t]
        fn = Counter(k[0] for k in f.elements()); sn = Counter(k[0] for k in s.elements())
        tot["full"] += sum(f.values()); tot["strip"] += sum(s.values())
        tot["name_both"] += sum((fn & sn).values()); tot["exact_both"] += sum((f & s).values())
        if abs(sum(f.values()) - sum(s.values())) > 2:
            bad.append((t, sum(f.values()), sum(s.values())))
    print(f"target towns {len(tg)} | full-read rows {tot['full']} | strip rows {tot['strip']} | "
          f"names in both {tot['name_both']} ({tot['name_both'] / max(tot['full'], 1):.3f} of full) | "
          f"name+codes in both {tot['exact_both']} ({tot['exact_both'] / max(tot['full'], 1):.3f})")
    if bad:
        print("towns with different counts (full, strip):", bad[:20])


if __name__ == "__main__":
    main()
