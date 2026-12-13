#!/usr/bin/env python3
"""Steps 3-4 of Dun-near-papers: which pages hold the target towns, how many, and what reading them costs.

Input: town_pages.csv from map_towns.py (one row per Dun town heading, with its GNIS match, band 0/15/30 and the OCR line
count `n_lines` under the heading) and <vol>_pages.csv from book_index.py (one row per printed page: lines on it).

A target town's listing runs from its heading (image, side) to `last_image`. The page sides to read are the union of
those spans. Firm lines are estimated from `n_lines` (OCR text lines in the town's columns; firm entries are slightly
fewer, because headings and population lines are counted too, and slightly more where OCR merged lines).

  python3 scripts/dun_near/estimate.py data/dun_near/town_pages.csv --pages-dir data/dun_near/book_index \
      [--cost-side 0.50] [--out output/dun_near/estimate.csv] [--pick STATE:YEAR:N ...]

--pick prints the N images of a state and year with the most target-town lines (pilot selection).
"""
import argparse, collections, csv
from pathlib import Path


def sides_of(r, side_list):
    """Page sides (image, side) from a heading to the end of its listing, given the volume's ordered side list."""
    a = (int(r["image"]), r["side"]); b_img = int(r["last_image"] or r["image"])
    try:
        i = side_list.index(a)
    except ValueError:
        return {a}
    out = set()
    for s in side_list[i:]:
        if s[0] > b_img:
            break
        out.add(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("town_pages"); ap.add_argument("--pages-dir", required=True)
    ap.add_argument("--cost-side", type=float, default=0.50, help="USD per printed page side (Sonnet reader, 1900-24)")
    ap.add_argument("--out", default=None); ap.add_argument("--pick", nargs="*", default=[])
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.town_pages)))
    sides = {}
    for vol in {r["vol"] for r in rows}:
        f = Path(a.pages_dir) / f"{vol}_pages.csv"
        sides[vol] = sorted({(int(p["image"]), p["side"]) for p in csv.DictReader(open(f))}) if f.exists() else []
    agg = collections.defaultdict(lambda: dict(towns=0, paper=0, lines=0, sides=set(), all_sides=set()))
    img_lines = collections.Counter()
    for r in rows:
        st = r["state"]; yr = r["year"]
        k = (yr, st, "focus" if r["focus"] == "1" else "other")
        sp = sides_of(r, sides[r["vol"]])
        agg[k]["all_sides"] |= {(r["vol"],) + s for s in sp}
        if r["band"] == "":
            continue
        g = agg[k]; g["towns"] += 1; g["paper"] += r["paper_town"] == "1"
        g["lines"] += int(r["n_lines"] or 0); g["sides"] |= {(r["vol"],) + s for s in sp}
        img_lines[(st, yr, r["vol"], int(r["image"]))] += int(r["n_lines"] or 0)
    out = []
    for (yr, st, grp), g in sorted(agg.items()):
        out.append(dict(year=yr, state=st, group=grp, target_towns=g["towns"], paper_towns=g["paper"],
                        firm_lines_est=g["lines"], sides_target=len(g["sides"]), sides_state=len(g["all_sides"]),
                        usd_target=round(len(g["sides"]) * a.cost_side, 2)))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, list(out[0])); w.writeheader(); w.writerows(out)
    tot = collections.defaultdict(lambda: [0, 0, 0])
    for o in out:
        t = tot[(o["year"], o["group"])]; t[0] += o["target_towns"]; t[1] += o["firm_lines_est"]; t[2] += o["sides_target"]
    for (yr, grp), (n, l, s) in sorted(tot.items()):
        print(f"{yr} {grp:5s} target towns {n:6d}  firm lines ~{l:7d}  page sides {s:5d}  ~${s * a.cost_side:,.0f}")
    for p in a.pick:
        st, yr, n = p.split(":")
        best = sorted([(v, k) for k, v in img_lines.items() if k[0] == st and k[1] == yr], reverse=True)[:int(n)]
        print("pick", st, yr, [(k[2], k[3], v) for v, k in best])


if __name__ == "__main__":
    main()
