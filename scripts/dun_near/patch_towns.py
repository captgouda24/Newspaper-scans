#!/usr/bin/env python3
"""For town-strip tasks (town_crops.py): a strip that starts in the middle of a listing often does not show its town
(the heading is above, or centred over other columns), and the reader writes `T|?|||||cont`. Give such a strip a town
before build_rows.py:
  1. if the strip directly continues the previous strip in reading order (the next piece of the same column, or the
     top of a column right after a strip that reached the bottom of the previous column), the last town the reader
     itself named there. This keeps a city heading the LoC OCR missed (e.g. Pittsburg, Kan. 1909, which the index put
     under tiny Piqua above it) for the rest of the city's listing;
  2. otherwise the listing's town from the index (`town_hint` in <vol>_<img>_crops.json).
Only a first line `T|?...|cont` or `T|(continued...)|...|cont` is changed (build_rows.py needs the last field to be
exactly "cont"). The reader's original first lines are saved in <taskdir>/patch_towns.json; reruns start from them.

  python3 scripts/dun_near/patch_towns.py TASKDIR
"""
import glob, json, os, re, sys

W = sys.argv[1]
CROP = re.compile(r"_(\d{4})_([LR])_c(\d)_s(\d)\.jpg$")
saved_f = os.path.join(W, "patch_towns.json")
saved = json.load(open(saved_f)) if os.path.exists(saved_f) else {}
crops = []
for cj in glob.glob(os.path.join(W, "crops", "*_crops.json")):
    crops += json.load(open(cj))
key = lambda c: tuple(int(x) if x.isdigit() else x for x in CROP.search(c["file"]).groups())
crops.sort(key=key)
prev, prev_named = None, ""
n_hint = n_read = 0
for c in crops:
    t = os.path.join(W, c["file"].replace(".jpg", ".txt")); hint = c.get("town_hint", "")
    if not os.path.exists(t):
        prev = None; continue
    L = open(t, encoding="utf-8").read().split("\n")
    if c["file"] in saved:
        L[0] = saved[c["file"]]
    img, side, col, seg = key(c)
    cont = False
    if prev is not None:
        pi, ps, pc, pg = key(prev)
        same_col = (pi, ps, pc) == (img, side, col) and c.get("joins_prev")
        next_col = prev.get("at_bottom") and c.get("at_top") and seg == 1 and (
            (pi, ps, pc + 1) == (img, side, col) or ((pi, ps) != (img, side) and col == 1 and (img - pi) in (0, 1)))
        cont = bool(same_col or next_col)
    f = L[0].split("|") if L and L[0].startswith("T|") else None
    if f and (f[1].strip() in ("?", "", hint) or f[1].startswith("(continued")) \
            and L[0].rstrip().split("|")[-1].strip().lower() == "cont":
        saved[c["file"]] = L[0]
        town = (prev_named if cont and prev_named else "") or hint
        if town:
            n_read += town != hint; n_hint += town == hint
            L[0] = f"T|{town}|||||cont"
            open(t, "w", encoding="utf-8").write("\n".join(L))
    for line in L:          # the last town in effect at the bottom of this strip
        g = line.split("|")
        if line.startswith("T|") and len(g) > 1 and g[1].strip() not in ("?", "") and not g[1].startswith("(continued"):
            prev_named = g[1].strip()
    prev = c
json.dump(saved, open(saved_f, "w"), indent=0)
print(f"patch_towns: {n_read + n_hint} strips given a town ({n_read} carried from the strip before, {n_hint} from the index)")
