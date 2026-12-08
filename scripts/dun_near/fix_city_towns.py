"""Relabel towns on city sides read in full, following the printed reading order of wide bands.

On city pages a big town's listing runs inside a horizontal band across all five columns: a wide heading (LEAVENWORTH,
WICHITA) sits at the same height in every column, and the reading order is band by band (columns 1-5 above the heading,
then columns 1-5 below it). build_rows.py carries towns column by column (c1 s1-s3, then c2 ...), and the reader's
"T|NAME|...|cont" guesses at the top of a column often name the wrong town, so rows above a wide heading in columns 2-5
were filed under the city below it (1909 Lawrence under Leavenworth, 1910 Wichita under Wellington).

This pass works only from the reader's own text and the crop boxes (no model calls):
  * the y of every T/F line = crop top + (line index + 0.5) / lines in the crop * crop height;
  * a wide heading = the same town named by a non-continuation T line in 2 or more columns of a side within 700 px;
  * rows are walked band by band (band edges at each column's own heading y, else the median), columns left to right;
  * the current town changes only at real headings (T lines not marked "cont"); "?"/named "cont" lines are ignored,
    except at the start of a run of sides, where nothing is carried in yet;
  * the last town of a side carries into the next side when the two are consecutive in sides.csv.

Usage: fix_city_towns.py TASKDIR   (reads TASKDIR/rows.csv, crops/*_crops.json, *.txt, sides.csv; keeps
       rows_readertowns.csv; rewrites rows.csv; writes fix_city_towns.csv with every changed row).
"""
import csv, json, re, sys, statistics
from pathlib import Path

W = Path(sys.argv[1])
rows = list(csv.DictReader(open(W / "rows.csv", encoding="utf-8")))
fields = list(rows[0].keys())
sides = [(int(r["image"]), r["side"]) for r in csv.DictReader(open(W / "sides.csv"))]
crops = {}
for jf in sorted((W / "crops").glob("*_crops.json")):
    for c in json.load(open(jf)):
        m = re.search(r"_(\d{4})_([LR])_c(\d)_s(\d)\.jpg$", c["file"])
        box = [int(v) for v in re.search(r"/(\d+),(\d+),(\d+),(\d+)/full", c["iiif_full_res"]).groups()]
        crops[(int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4)))] = (c["file"], box)


def last_above(key):
    """Town named by the last T line of the crop above in the same column (None if there is none)."""
    up = (key[0], key[1], key[2], key[3] - 1)
    if up not in crops: return None
    p = W / crops[up][0].replace(".jpg", ".txt")
    if not p.exists(): return None
    ts = [l.split("|")[1].strip() for l in open(p, encoding="utf-8") if l.startswith("T|")]
    return ts[-1] if ts else None


def parse(key):
    """Items of one crop: (kind, y, town or firm, is_real_heading, fields)."""
    f, box = crops[key]
    p = W / f.replace(".jpg", ".txt")
    if not p.exists(): return []
    L = [l.rstrip("\n") for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]
    out = []
    for i, l in enumerate(L):
        y = box[1] + (i + 0.5) / len(L) * box[3]
        q = l.split("|") + [""] * 7
        if q[0] == "T":
            name = q[1].strip(); cont = "cont" in (q[5].strip().lower(), q[6].strip().lower())   # the reader writes "|||cont" with 5 or 6 fields
            # segments 2-3 overlap the crop above by about 4 lines, so a heading on their first line is the reader
            # restating the town carried in (it is read as a real heading in the crop above if it is one)
            restated = i == 0 and key[3] > 1 and name == last_above(key)
            out.append(("T", y, name, bool(name) and name != "?" and not cont and not restated, q))
        elif q[0] == "F":
            out.append(("F", y, q[2].strip(), False, q))
    return out


changed = []; carry = None; prev = None; towninfo = {}
by_crop = {}
for i, r in enumerate(rows):
    by_crop.setdefault((int(r["image"]), r["side"], int(r["column"]), int(r["segment"])), []).append(i)

for (img, side) in sides:
    keys = sorted(k for k in crops if k[:2] == (img, side))
    items = {k: parse(k) for k in keys}
    # every T/F line as (column, segment, index, y, kind, name, real, top, fields); top = first line of a column, where
    # the reader often restates (or invents) a heading for the text carried in from above
    lines = [(k[2], k[3], j, y, kind, name, real, j == 0 and k[3] == 1, q, k)
             for k, it in items.items() for j, (kind, y, name, real, q) in enumerate(it)]
    # (1) wide headings: a real heading for town X in one column (not at a column top), and X named (heading or
    #     "cont") at about the same height in at least one other column: the reader repeats a full-width heading in
    #     every column it crosses. The boundary in each column is the position (segment, line) of that mention.
    wide = []
    for c0, s0, j0, y0, kind0, x0, real0, top0, _, _ in lines:
        if kind0 != "T" or not real0 or top0 or any(abs(y0 - m) < 400 for m, _, _ in wide): continue
        percol = {c0: (s0, j0, y0)}
        for c, sg, j, y, kind, x, real, top, _, _ in lines:
            if kind == "T" and x == x0 and c != c0 and abs(y - y0) <= 700 and (c not in percol or abs(y - y0) < abs(percol[c][2] - y0)):
                percol[c] = (sg, j, y)
        if len(percol) >= 2: wide.append((statistics.median(v[2] for v in percol.values()), x0, percol))
    # (2) carried-in band: a city carried in from the previous page fills a band across all columns, closed by a rule;
    #     below it 3+ columns restart with small towns at the same height, 20+ lines below the top, with nothing but
    #     continuation lines (or a restated heading at the column top) above
    top_y = min((crops[k][1][1] for k in keys), default=0)
    first = {}
    for c, sg, j, y, kind, x, real, top, _, _ in sorted(lines, key=lambda t: (t[0], t[1], t[2])):
        if kind == "T" and real and not top and c not in first: first[c] = (sg, j, y)
    cand = [(v[2], c) for c, v in first.items() if v[2] > top_y + 1000]
    # The band is closed by a rule; the first heading below it comes right after the rule in some columns and a few
    # lines later in others (where the previous column's small town runs on), so the boundary is the earliest of
    # those headings and only columns whose first heading is about there are cut at the heading itself.
    best = []
    for y0, _ in sorted(cand):
        grp = [(y, c) for y, c in cand if y0 <= y <= y0 + 700]
        if len(grp) > len(best): best = grp
    carried = []
    if len(best) >= 3:
        y_rule = min(y for y, _ in best)
        # the band above the rule is the carried-in city only: any real heading well above the rule means it is not one
        if any(kind == "T" and real and not top and y < y_rule - 150 for c, sg, j, y, kind, x, real, top, _, _ in lines):
            best = []
    if len(best) >= 3:
        carried = [(y_rule, "(end of carried-in band)", {c: first[c] for y, c in best if y <= y_rule + 100})]
    heads_only = [w for w in wide if not carried or abs(w[0] - carried[0][0]) >= 400]

    def order(bounds):
        def band(c, sg, j, y):
            b = 0
            for med, name, percol in bounds:
                if c in percol:
                    s0, j0, _ = percol[c]
                    b += sg > s0 or (sg == s0 and j >= j0)
                else:
                    b += y >= med - 60
            return b
        sq = sorted(((band(c, sg, j, y), c, sg, j) + t for t in lines for c, sg, j, y in [t[:4]]), key=lambda t: t[:4])
        names = [t[9] for t in sq if t[8] == "T" and t[10]]
        inv = sum(1 for x, y2 in zip(names, names[1:]) if y2.replace(" ", "") < x.replace(" ", ""))
        return inv, sq

    # choose the wide headings that make the real headings alphabetical (fewest inversions; a heading repeated in 3+
    # columns is kept when it adds none). A carried-in band is kept on geometry alone. With no band at all the side
    # keeps the reader's towns.
    from itertools import combinations
    best_score, best_set = None, None
    for n in range(len(heads_only) + 1):
        for sub in combinations(heads_only, n):
            inv, _ = order(sorted(carried + list(sub)))
            score = 2 * inv - sum(1 for w in sub if len(w[2]) >= 3)
            if best_score is None or score < best_score: best_score, best_set = score, sorted(carried + list(sub))
    wide = best_set
    if not wide:
        last = [rows[i]["town"] for k in sorted(by_crop) if k[:2] == (img, side) for i in by_crop[k]]
        carry = last[-1] if last else carry; prev = (img, side); continue
    _, sq = order(wide)
    run_start = prev is None or not (prev == (img, "L") and side == "R" or prev[1] == "R" and side == "L" and img == prev[0] + 1)
    town = None if run_start else carry
    seq = []
    for t in sq:
        b, (c, sg, j, y, kind, name, real, top, q, k) = t[0], t[4:]
        if kind == "T" and top and carried and b == 0 and c > 1: real = False   # column top inside a carried-in band
        seq.append((b, c, y, sg, j, kind, name, real, q, k))
    fmap = {}
    for b, col, y, seg, j, kind, name, real, q, k in seq:
        if kind == "T":
            if real:
                town = name
                if q[2].strip(): towninfo[name] = (q[2].strip(), q[4].strip().replace(",", ""), q[5].strip())
            elif town is None and name and name != "?":
                town = name
            continue
        fmap.setdefault(k, []).append((name, town))
    for k, fl in fmap.items():
        idx = by_crop.get(k, []); ptr = 0
        for ri in idx:
            r = rows[ri]
            while ptr < len(fl) and fl[ptr][0] != r["firm_name"]: ptr += 1
            if ptr >= len(fl): break
            t = fl[ptr][1]; ptr += 1
            if t and t != r["town"]:
                changed.append(dict(image=img, side=side, column=k[2], segment=k[3], firm_name=r["firm_name"], old=r["town"], new=t))
                r["town"] = t
                if t in towninfo:
                    r["county"], r["town_population_if_given"], r["banking_note"] = towninfo[t]
    carry = town; prev = (img, side)
    if wide: print(f"{img}{side}: wide headings " + ", ".join(f"{n}@{int(m)}" for m, n, _ in wide))

import shutil
if not (W / "rows_readertowns.csv").exists(): shutil.copy(W / "rows.csv", W / "rows_readertowns.csv")
with open(W / "rows.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)
with open(W / "fix_city_towns.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["image", "side", "column", "segment", "firm_name", "old", "new"]); w.writeheader(); w.writerows(changed)
from collections import Counter
print(f"{len(changed)} of {len(rows)} rows relabelled")
for (o, n), c in Counter((c["old"], c["new"]) for c in changed).most_common(15): print(f"  {o} -> {n}: {c}")
