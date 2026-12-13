#!/usr/bin/env python3
"""Score market_local issue files against the collaborators' finished issues (rows matched by commodity+grade and price text,
as scripts/markets/local_test/scoreT.py does). Usage: market_score.py <reference results dir> <arm dir> [--verbose]
Only issues present in the arm dir are scored (issues the OCR screen skipped have no model work to compare).
Two measures: `exact` is the project's own (same commodity+grade letters and same price text; made to compare two readers
following the same card, so "$6,50" against "$6.50", "35—40c" against "35-40c" or "OATS" + "Oats" against "Oats" all
count as misses). `loose` asks whether the figures were read: the price's digits and fractions agree (punctuation,
currency signs and the range mark ignored) and the commodity's first word agrees (first four letters)."""
import collections, json, re, sys
from pathlib import Path
ref, arm = Path(sys.argv[1]), Path(sys.argv[2]); V = "--verbose" in sys.argv
def npz(s): return re.sub(r"\s+", "", (s or "").lower().replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4")).replace("cents", "c").replace("cts", "c").replace("$", "").rstrip(".,;c")
def ckey(x): return "".join(sorted(re.findall(r"[a-z]+", ((x.get("commodity_text") or "") + " " + (x.get("grade_text") or "")).lower())))
def rows(R, strict=True):
    return [(ckey(x), npz(x.get("price_text"))) for r in R.get("reports", []) if not r.get("distant") for x in r.get("rows") or []]
def digits(s):
    s = (s or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    s = re.sub(r"\s*(?:@|to|—|–|-|a)\s*(?=[\d.$])", "@", s)
    return re.sub(r"[^0-9/@]", "", s).strip("@")
def cwords(x): return {w[:4] for w in re.findall(r"[a-z]{3,}", ((x.get("commodity_text") or "") + " " + (x.get("grade_text") or "") + " " + (x.get("section") or "")).lower())}
def first(x):
    w = re.findall(r"[a-z]{3,}", (x.get("commodity_text") or "").lower()); return w[0][:4] if w else ""
def loose(Rj, Aj):
    R = [x for r in Rj.get("reports", []) if not r.get("distant") for x in r.get("rows") or []]
    A = [x for r in Aj.get("reports", []) if not r.get("distant") for x in r.get("rows") or []]
    used = set(); both = price = 0
    for x in R:
        d = digits(x.get("price_text")); f = first(x)
        c = [i for i, y in enumerate(A) if i not in used and digits(y.get("price_text")) == d]
        best = next((i for i in c if f and f in cwords(A[i])), None)
        if best is not None: used.add(best); both += 1; price += 1
        elif c: used.add(c[0]); price += 1
    return both, price
T = collections.Counter()
for af in sorted(arm.glob("*/issue.json")):
    rf = ref / af.parent.name / "issue.json"
    if not rf.exists(): continue
    Rj, Aj = json.load(open(rf)), json.load(open(af)); R, A = rows(Rj), rows(Aj)
    rr, ra = collections.Counter(R), collections.Counter(A); exact = sum((rr & ra).values())
    pr, pa = collections.Counter(p for _, p in R), collections.Counter(p for _, p in A); price = sum((pr & pa).values())
    lb, lp = loose(Rj, Aj); T["loose"] += lb; T["loose_price_only"] += lp
    T["issues"] += 1; T["ref_rows"] += len(R); T["arm_rows"] += len(A); T["exact"] += exact; T["price_any_commodity"] += price
    rl, al = sum(1 for r in Rj["reports"] if not r.get("distant")), sum(1 for r in Aj["reports"] if not r.get("distant"))
    T["ref_local_reports"] += rl; T["arm_local_reports"] += al; T["issues_local_agree"] += (rl > 0) == (al > 0)
    T["ref_distant"] += len(Rj["reports"]) - rl; T["arm_distant"] += len(Aj["reports"]) - al
    if V and (R or A): print(f"{af.parent.name:26s} ref {len(R):3d} arm {len(A):3d} exact {exact:3d} loose {lb:3d} price {lp:3d}  local reports ref {rl} arm {al}")
T = dict(T); n = max(1, T.get("ref_rows", 0)); m = max(1, T.get("arm_rows", 0))
T["recall_exact"] = round(T.get("exact", 0) / n, 3); T["precision_exact"] = round(T.get("exact", 0) / m, 3)
T["recall_loose"] = round(T.get("loose", 0) / n, 3); T["precision_loose"] = round(T.get("loose", 0) / m, 3); T["recall_loose_price"] = round(T.get("loose_price_only", 0) / n, 3)
T["recall_price"] = round(T.get("price_any_commodity", 0) / n, 3); T["precision_price"] = round(T.get("price_any_commodity", 0) / m, 3)
print(json.dumps(T))
