#!/usr/bin/env python3
"""For town-strip tasks (town_crops.py): a strip that starts in the middle of a listing often does not show its town
(the heading is above, or centred over other columns), and the reader writes `T|?|||||cont`. Give such a strip a town
before build_rows.py:
  1. the last town the reader itself named in the earlier strips of the same listing (strips are followed in reading
     order, and `town_hint` in <vol>_<img>_crops.json names the listing each strip was cut for). This catches a city
     heading the LoC OCR missed: e.g. Pittsburg, Kan. 1909, whose 500 lines the index put under tiny Piqua above it;
  2. otherwise the listing's own town from the index (town_hint).
Only a first line `T|?...|cont` or `T|(continued...)|...|cont` is changed (build_rows.py needs the last field to be
exactly "cont"). The original first lines are saved in <taskdir>/patch_towns.json, and rerunning starts from them.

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
crops.sort(key=lambda c: tuple(int(x) if x.isdigit() else x for x in CROP.search(c["file"]).groups()))
last_named = {}          # listing (town_hint) -> last town the reader named in it
n_hint = n_read = 0
for c in crops:
    t = os.path.join(W, c["file"].replace(".jpg", ".txt")); hint = c.get("town_hint", "")
    if not os.path.exists(t):
        continue
    L = open(t, encoding="utf-8").read().split("\n")
    if c["file"] in saved:
        L[0] = saved[c["file"]]                  # start from the reader's own first line
    first = L[0].split("|") if L and L[0].startswith("T|") else None
    # (first[1] == hint: a line written by the first version of this script, which used the index town alone)
    if first and hint and (first[1].strip() in ("?", "", hint) or first[1].startswith("(continued")) \
            and L[0].rstrip().split("|")[-1].strip().lower() == "cont":
        saved[c["file"]] = L[0]
        town = last_named.get(hint) or hint
        n_read += town != hint; n_hint += town == hint
        L[0] = f"T|{town}|||||cont"
        open(t, "w", encoding="utf-8").write("\n".join(L))
    for line in L:                               # the last town the reader named in this strip
        f = line.split("|")
        if line.startswith("T|") and len(f) > 1 and f[1].strip() not in ("?", "") and not f[1].startswith("(continued") \
                and not (len(f) > 6 and f[6].strip().lower() == "cont"):
            last_named[hint] = f[1].strip()
json.dump(saved, open(saved_f, "w"), indent=0)
print(f"patch_towns: {n_read + n_hint} strips given a town ({n_read} from the reader's earlier heading in the listing, "
      f"{n_hint} from the index)")
