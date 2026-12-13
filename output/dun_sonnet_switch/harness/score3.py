# heldout_eval.py alignment scoring of the three gold pages (as cheap_models.py dun_score)
import csv, difflib, json, re, subprocess, sys
from pathlib import Path
S = Path(sys.argv[1]); BR = Path(__file__).resolve().parents[3]
PAGES = {"jan1905v147p2": ((2, 3), "data/dun/model_test/gold_jan1905v147p2_0171_L_c2-3.csv"),
         "jan1910v167p1": ((1, 2), "work/gold/dun_refbook_pages/answers/gold_rows.csv"),
         "jan1920v207p1": ((2, 3), "data/dun/model_test/gold_jan1920v207p1_0317_L_c2-3.csv")}
F = ["firm_name", "line_of_trade", "capital_rating_code", "credit_rating_code", "town"]
norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower()); nt = lambda s: re.sub(r"[^a-z]", "", (s or "").lower())
def eq(f, a, b):
    if f == "line_of_trade": return nt(a) == nt(b)
    if f in ("firm_name", "town"): return norm(a) == norm(b)
    return (a or "") == (b or "")
def align(G, R):
    sm = difflib.SequenceMatcher(None, [norm(g["firm_name"]) for g in G], [norm(r["firm_name"]) for r in R], autojunk=False)
    pairs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1): pairs += list(zip(range(i1, i2), range(j1, j2)))
    return pairs
tot = {"gold": 0, "found": 0, **{f: 0 for f in F}, "town_n": 0}
for loc, (cols, gp) in PAGES.items():
    gold = list(csv.DictReader(open(BR / gp))); rows = list(csv.DictReader(open(S / loc / "rows.csv")))
    s = {"gold": len(gold), "found": 0, **{f: 0 for f in F}, "town_n": 0}; errs = []
    for col in cols:
        G = [g for g in gold if str(g["column"]) == str(col)]; R = [r for r in rows if r["column"] == str(col) and r["side"] == "L"]
        for gi, ri in align(G, R):
            s["found"] += 1; g, r = G[gi], R[ri]
            for f in F:
                if g.get(f) == "<?>": continue
                if f == "town":
                    if "not on this page" in g["town"] or "continued from" in g["town"]: continue
                    s["town_n"] += 1
                ok = eq(f, g.get(f), r.get(f)); s[f] += ok
                if not ok: errs.append((col, f, g.get(f), r.get(f), g["firm_name"]))
    print(loc, json.dumps(s))
    for e in errs: print("   ", e)
    for k in tot: tot[k] += s[k]
print("TOTAL", json.dumps(tot), {f: round(tot[f] / (tot["town_n"] if f == "town" else tot["gold"]), 4) for f in F})
