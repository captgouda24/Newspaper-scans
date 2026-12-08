#!/usr/bin/env python3
"""For town-strip tasks (town_crops.py): a strip that starts in the middle of a listing often does not show its town
(the heading is above, or centred over other columns), and the reader writes `T|?|||||cont`. The strip's own town is
known from the index (`town_hint` in <vol>_<img>_crops.json), so put it in that first T| line before build_rows.py.
Only a first line `T|?...|cont` or `T|(continued...)|...|cont` is changed, (build_rows.py needs the last field to be exactly "cont").

  python3 scripts/dun_near/patch_towns.py TASKDIR
"""
import glob, json, os, sys
W = sys.argv[1]; n = 0
for cj in glob.glob(os.path.join(W, "crops", "*_crops.json")):
    for c in json.load(open(cj)):
        t = os.path.join(W, c["file"].replace(".jpg", ".txt"))
        if not c.get("town_hint") or not os.path.exists(t):
            continue
        L = open(t, encoding="utf-8").read().split("\n")
        if L and L[0].startswith("T|"):
            f = L[0].split("|")
            if (f[1].strip() in ("?", "") or f[1].startswith("(continued")) and L[0].rstrip().endswith("cont"):
                L[0] = f"T|{c['town_hint']}|||||cont"; n += 1
                open(t, "w", encoding="utf-8").write("\n".join(L))
print(f"patch_towns: {n} strips given their town from the index")
