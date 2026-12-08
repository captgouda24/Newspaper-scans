#!/usr/bin/env python3
"""Score a dun_refbook_pages calibration run against the gold set.
Usage: python3 scripts/dun/score_gold.py <gold_dir> <results_dir>
Gold: <gold_dir>/answers/gold_rows.csv (Jan 1910 Iowa p.16, left page columns 1-2; two-pass hand check).
Results: <results_dir>/rows.csv from build_rows.py. Only rows from the gold crops (side L, columns 1-2) are scored.
Matching: firm names normalised (case, spaces, punctuation), within column; greedy in order.
Last stdout line is JSON. Pass thresholds (justified in notes/dun_plan.md): row recall >= 0.97, firm name >= 0.95,
capital code >= 0.97, credit code >= 0.95, town >= 0.97 (shares of gold rows; town on rows whose town is on the page). Local Tesseract OCR reaches about 0.79/0.67 on codes,
two careful vision passes agreed 100% on codes, so the bar separates careful transcription from OCR-grade output."""
import csv, json, re, sys, difflib
from pathlib import Path
gold_dir, res_dir = Path(sys.argv[1]), Path(sys.argv[2])
def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
def nt(s): return re.sub(r"[^a-z]", "", (s or "").lower())
gold = list(csv.DictReader(open(gold_dir / "answers" / "gold_rows.csv")))
import json as _j
_pf = gold_dir / "params.json"   # the gold page's image (default: the Jan 1910 Iowa calibration page, image 300)
GOLD_COLS = sorted({g["column"] for g in gold})   # the columns the gold covers (1-2 on the Jan 1910 page)
GOLD_IMG = str((_j.load(open(_pf)).get("images") or [300])[0] if _pf.exists() else 300)
rf = res_dir / "rows.csv"
if not rf.exists():
    print(json.dumps({"pass": False, "error": f"missing {rf}"})); sys.exit(1)
res = [r for r in csv.DictReader(open(rf)) if r.get("side") == "L" and r.get("column") in GOLD_COLS and str(r.get("image")).lstrip("0") == GOLD_IMG]
out = {}
tot = dict(rows=len(gold), matched=0, name=0, trade=0, cap=0, cred=0, town=0, town_n=0)
used = set(); extra = 0
for col in GOLD_COLS:
    G = [g for g in gold if g["column"] == col]; Rr = [r for r in res if r["column"] == col]
    names = [norm(r["firm_name"]) for r in Rr]; used = set()
    for g in G:
        cand = [i for i, n in enumerate(names) if i not in used and n == norm(g["firm_name"])]
        if not cand:
            close = difflib.get_close_matches(norm(g["firm_name"]), [n if i not in used else "\0" for i, n in enumerate(names)], n=1, cutoff=0.8)
            cand = [names.index(close[0])] if close else []
            # find the first unused index with that name
            if close: cand = [i for i, n in enumerate(names) if n == close[0] and i not in used][:1]
        if not cand: continue
        i = cand[0]; used.add(i); r = Rr[i]; tot["matched"] += 1
        tot["name"] += norm(r["firm_name"]) == norm(g["firm_name"])
        tot["trade"] += nt(r["line_of_trade"]) == nt(g["line_of_trade"])
        tot["cap"] += r["capital_rating_code"] == g["capital_rating_code"]
        tot["cred"] += r["credit_rating_code"] == g["credit_rating_code"]
        if "not on this page" not in g["town"]:   # towns: added 2026-12-06 (a run with 101 rows under the wrong town passed)
            tot["town_n"] += 1; tot["town"] += norm(r["town"]) == norm(g["town"])
    extra += len(Rr) - len(used)
n = tot["rows"]
acc = {k: round(tot[k] / n, 4) for k in ("matched", "name", "trade", "cap", "cred")}
acc["town"] = round(tot["town"] / max(1, tot["town_n"]), 4)
ok = acc["matched"] >= 0.97 and acc["name"] >= 0.95 and acc["cap"] >= 0.97 and acc["cred"] >= 0.95 and acc["town"] >= 0.97
res_j = {"pass": ok, "gold_rows": n, "row_recall": acc["matched"], "firm_name": acc["name"], "line_of_trade": acc["trade"],
         "capital_code": acc["cap"], "credit_code": acc["cred"], "town": acc["town"], "extra_rows_not_in_gold": extra,
         "thresholds": {"row_recall": 0.97, "firm_name": 0.95, "capital_code": 0.97, "credit_code": 0.95, "town": 0.97}}
print(json.dumps(res_j)); sys.exit(0 if ok else 1)
