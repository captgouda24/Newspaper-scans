#!/usr/bin/env python3
"""Second-reading check for the small-model Dun pipeline: read every crop twice (once as fetched, once enlarged 1.3x) and
flag the lines where the two readings differ. How many of the real disagreements with the reference does that catch?
Usage: dun_two_reads.py <reference rows.csv> <pipeline out dir (first reading, with raw/)> <second reading raw dir> [--images 299,300]
The second-reading dir holds the model's .txt files for the same crop names. A firm line is "confirmed" when the second
reading has a line in the same crop with the same firm name (letters and digits only), capital code and credit code."""
import collections, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dun_agree import align, load, norm   # noqa: E402

args = [x for x in sys.argv[1:] if not x.startswith("--")]
images = set(sys.argv[sys.argv.index("--images") + 1].split(",")) if "--images" in sys.argv else None
G, R = load(args[0], images), load(str(Path(args[1]) / "rows.csv"), images)
pat = re.compile(r"_(\d{4})_([LR])_c(\d)_s(\d)\.txt$")
def lines(d):
    out = collections.defaultdict(set)
    for f in sorted(Path(d).rglob("*_c?_s?.txt")):
        m = pat.search(f.name)
        if not m: continue
        for l in f.read_text(encoding="utf-8").split("\n"):
            p = l.split("|")
            if p[0] == "F" and len(p) >= 6: out[(int(m.group(1)), m.group(2), int(m.group(3)))].add((norm(p[2]), p[4].strip(), p[5].strip()))
    return out
A, B = lines(Path(args[1]) / "raw"), lines(args[2])
n = flagged = bad = caught = 0
for key in sorted(set(G) | set(R)):
    g, r = G.get(key, []), R.get(key, [])
    for i, j in align(g, r):
        x, y = g[i], r[j]; n += 1
        t = (norm(y["firm_name"]), y["capital_rating_code"], y["credit_rating_code"])
        confirmed = t in B.get(key, set())
        wrong = (norm(x["firm_name"]), x["capital_rating_code"], x["credit_rating_code"]) != t
        flagged += not confirmed; bad += wrong; caught += wrong and not confirmed
print(f"rows {n}; disagree with the reference on name/capital/credit: {bad} ({100 * bad / max(1, n):.2f}%)")
print(f"lines where the two readings differ: {flagged} ({100 * flagged / max(1, n):.1f}% of rows); they hold {caught} of the {bad} disagreements ({100 * caught / max(1, bad):.0f}%)")
print(f"rows confirmed by both readings: {n - flagged}; of those {bad - caught} disagree with the reference ({100 * (bad - caught) / max(1, n - flagged):.2f}%)")
