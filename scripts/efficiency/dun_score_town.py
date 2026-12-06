"""Town agreement for a Dun calibration run (score_gold.py ignores town).

python3 -I scripts/efficiency/dun_score_town.py GOLD_ROWS.csv RESULTS_rows.csv
Matches firms by normalised name within column (same rule as score_gold.py) and reports the share of matched gold
rows whose town agrees (normalised, ignoring 'continued' markers and gold rows whose town is not on the page).
"""
import csv, difflib, re, sys

norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
gold = list(csv.DictReader(open(sys.argv[1])))
res = [r for r in csv.DictReader(open(sys.argv[2])) if r.get("side") == "L" and r.get("column") in ("1", "2") and str(r.get("image")).lstrip("0") == "300"]
ok = n = 0; bad = []
for col in ("1", "2"):
    G = [g for g in gold if g["column"] == col]; R = [r for r in res if r["column"] == col]
    names = [norm(r["firm_name"]) for r in R]; used = set()
    for g in G:
        c = [i for i, x in enumerate(names) if i not in used and x == norm(g["firm_name"])]
        if not c:
            cl = difflib.get_close_matches(norm(g["firm_name"]), [x if i not in used else "\0" for i, x in enumerate(names)], n=1, cutoff=0.8)
            c = [names.index(cl[0])] if cl else []
        if not c:
            continue
        i = c[0]; used.add(i)
        if "not on this page" in g["town"]:
            continue
        n += 1
        if norm(g["town"]) == norm(R[i]["town"]):
            ok += 1
        else:
            bad.append((g["town"], R[i]["town"]))
print(f"town agreement {ok}/{n} = {ok/max(1,n):.1%}; mismatches (gold, run): {sorted(set(bad))[:8]}")
