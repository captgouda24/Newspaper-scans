#!/usr/bin/env python3
"""Page sides to read in full for the big towns (cities), whose headings the LoC OCR often misses, so town strips
alone mislabel or skip them (Kansas 1909/1910 pilot: Topeka, Atchison, Leavenworth, Salina...).

A city is a target town with a full-width city heading in one of the editions, or a printed population of at least
--min-pop in at least two of the heading indexes given (--edition and --pop-index; single OCR readings are noisy). In each edition the city's listing lies between the last trusted heading
alphabetically before it and the first after it (whether or not its own heading was read): every page side from the
one holding the heading before to the one holding the heading after is listed.

  python3 scripts/dun_near/city_sides.py --state KANSAS --names A/target_names.csv B/target_names.csv \
      --edition VOL=INDEX_HEADINGS.csv.gz ... [--min-lines 150] --out city_sides.csv
"""
import argparse, bisect, csv, gzip, re
from collections import defaultdict


def nm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True); ap.add_argument("--names", nargs="+", required=True)
    ap.add_argument("--edition", nargs="+", required=True); ap.add_argument("--min-lines", type=int, default=150)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pop-index", nargs="*", default=[], help="more heading indexes (any years): a target town whose "
                    "heading gives a population of at least --min-pop in any of them is a city")
    ap.add_argument("--min-pop", type=int, default=2500)
    ap.add_argument("--pad", type=int, default=1, help="extra page sides read before and after each city span")
    a = ap.parse_args()
    names = {nm(r["town"]) for f in a.names for r in csv.DictReader(open(f)) if r["state"] == a.state}
    eds = {}
    for e in a.edition:
        vol, f = e.split("=")
        eds[vol] = [r for r in csv.DictReader(gzip.open(f, "rt")) if r["state"] == a.state and r.get("section") != "banks"
                    and r["kind"] in ("town", "wide", "missing_name")]
    cities = set()
    for vol, hs in eds.items():             # a full-width city heading in one of these editions
        for r in hs:
            if r["town"] and nm(r["town"]) in names and r["kind"] == "wide":
                cities.add(nm(r["town"]))
    big = defaultdict(set)                  # population >= min-pop in at least two books (single OCR readings are noisy)
    for f in a.pop_index + [e.split("=")[1] for e in a.edition]:
        for r in csv.DictReader(gzip.open(f, "rt")):
            if r["state"] == a.state and nm(r["town"]) in names and r.get("population"):
                try:
                    if int(r["population"].replace(",", "")) >= a.min_pop:
                        big[nm(r["town"])].add(f)
                except ValueError:
                    pass
    cities |= {t for t, fs in big.items() if len(fs) >= 2}
    rows = []
    for vol, hs in eds.items():
        order = sorted({(int(r["image"]), r["side"]) for r in hs})
        tr = sorted([(nm(r["town"]), int(r["image"]), r["side"]) for r in hs if r["town"] and r.get("alpha_ok", "1") == "1"])
        keys = [t[0] for t in tr]
        for c in sorted(cities):
            i = bisect.bisect_left(keys, c)
            before = tr[i - 1] if i > 0 else None
            j = bisect.bisect_right(keys, c)
            after = tr[j] if j < len(tr) else None
            if not before or not after:
                continue
            a0, a1 = (before[1], before[2]), (after[1], after[2])
            span = [s for s in order if a0 <= s <= a1]
            if len(span) > 6:          # implausible: an out-of-order heading; keep the 6 sides after the one before
                span = span[:6]
            # pad one side each way: big listings start before the neighbour's heading side or run on past the next one
            # (KS 1909/1910: Coffeyville, Salina and Wichita were cut short without this)
            if span and a.pad:
                k = order.index(span[0]); m = order.index(span[-1])
                span = order[max(0, k - a.pad):k] + span + order[m + 1:m + 1 + a.pad]
            for img, side in span:
                rows.append(dict(vol=vol, city=c, image=img, side=side, before=before[0], after=after[0]))
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["vol", "city", "image", "side", "before", "after"]); w.writeheader(); w.writerows(rows)
    per = defaultdict(set)
    for r in rows:
        per[r["vol"]].add((r["image"], r["side"]))
    print(f"{len(cities)} cities: {sorted(cities)}")
    for v, s in per.items():
        print(f"{v}: {len(s)} page sides to read in full")


if __name__ == "__main__":
    main()
