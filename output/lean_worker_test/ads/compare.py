"""Compare one ads_page run with collaborator records.
python3 -I compare.py REF_DIR RUN_DIR
An ad matches if its box centre falls in the other's box (either direction), one-to-one, greedy by centre distance.
Prices: multiset of non-null price_cents per matched ad pair."""
import json, sys, glob
from collections import Counter

def load(d):
    out = []
    for f in sorted(glob.glob(d + "/a*.json")):
        r = json.load(open(f))
        out.append(r)
    return out

def cen(b): return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
def inside(p, b): return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]
def prices(r): return Counter(i.get("price_cents") for i in r.get("items") or [] if i.get("price_cents") is not None)

ref, run = load(sys.argv[1]), load(sys.argv[2])
pairs = []
for i, a in enumerate(ref):
    for j, b in enumerate(run):
        if inside(cen(b["bbox"]), a["bbox"]) or inside(cen(a["bbox"]), b["bbox"]):
            ca, cb = cen(a["bbox"]), cen(b["bbox"])
            pairs.append(((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2, i, j))
pairs.sort(); ui, uj, M = set(), set(), []
for _, i, j in pairs:
    if i not in ui and j not in uj:
        ui.add(i); uj.add(j); M.append((i, j))
pm = pmiss = pext = 0
for i, j in M:
    A, B = prices(ref[i]), prices(run[j])
    pm += sum((A & B).values()); pmiss += sum((A - B).values()); pext += sum((B - A).values())
pref = sum(sum(prices(r).values()) for r in ref); prun = sum(sum(prices(r).values()) for r in run)
print(json.dumps(dict(ref_ads=len(ref), run_ads=len(run), ads_matched=len(M), ads_missing=len(ref) - len(M),
                      ads_extra=len(run) - len(M), ref_prices=pref, run_prices=prun, prices_matched=pm,
                      prices_missing_in_matched=pmiss, prices_extra_in_matched=pext)))
