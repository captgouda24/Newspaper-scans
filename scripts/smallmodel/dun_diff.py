#!/usr/bin/env python3
"""Show where a rows.csv disagrees with the Dun gold set (same matching as scripts/dun/score_gold.py).
Usage: dun_diff.py <gold_dir> <results_dir> [max lines]"""
import csv, re, sys, difflib
from pathlib import Path
gold = list(csv.DictReader(open(Path(sys.argv[1]) / "answers" / "gold_rows.csv")))
res = [r for r in csv.DictReader(open(Path(sys.argv[2]) / "rows.csv")) if r["side"] == "L" and r["column"] in ("1", "2") and str(r["image"]).lstrip("0") == "300"]
mx = int(sys.argv[3]) if len(sys.argv) > 3 else 60
def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
n = 0
for col in ("1", "2"):
    G = [g for g in gold if g["column"] == col]; R = [r for r in res if r["column"] == col]
    names = [norm(r["firm_name"]) for r in R]; used = set()
    for g in G:
        cand = [i for i, x in enumerate(names) if i not in used and x == norm(g["firm_name"])]
        if not cand:
            close = difflib.get_close_matches(norm(g["firm_name"]), [x if i not in used else "\0" for i, x in enumerate(names)], n=1, cutoff=0.8)
            cand = [i for i, x in enumerate(names) if close and x == close[0] and i not in used][:1]
        if not cand:
            if n < mx: print(f"MISSING c{col}: {g['firm_name']} | {g['line_of_trade']} | {g['capital_rating_code']} {g['credit_rating_code']}")
            n += 1; continue
        i = cand[0]; used.add(i); r = R[i]
        bad = [f for f, a, b in (("name", norm(r["firm_name"]), norm(g["firm_name"])), ("cap", r["capital_rating_code"], g["capital_rating_code"]),
                                 ("cred", r["credit_rating_code"], g["credit_rating_code"])) if a != b]
        if bad:
            if n < mx: print(f"{'+'.join(bad):9} c{col} gold: {g['firm_name']} | {g['line_of_trade']} | {g['capital_rating_code']} {g['credit_rating_code']}   got: {r['firm_name']} | {r['line_of_trade']} | {r['capital_rating_code']} {r['credit_rating_code']}")
            n += 1
    ex = [R[i] for i in range(len(R)) if i not in used]
    for r in ex[:8]:
        if n < mx: print(f"EXTRA c{col}: {r['firm_name']} | {r['line_of_trade']} | {r['capital_rating_code']} {r['credit_rating_code']}")
print("disagreements:", n)
