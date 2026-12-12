#!/usr/bin/env python3
"""Held-out model test for Dun transcription.
build-gold <page_dir> : merge goldA and goldB rows (built with build_rows.py) into gold_draft.csv and list disagreements
                        in disagreements.csv. After adjudication edit gold_draft.csv -> gold.csv.
score <page_dir> <run> [<run> ...] : score runs against <page_dir>/gold.csv; prints per-field correct/total.
summary <dir1> <dir2> : pooled accuracy by model family with Wilson 95% lower bounds.
Rows are matched within each column by normalised firm name (sequence alignment), so a missed or extra line
does not shift every later row."""
import csv, sys, re, json, math, difflib, subprocess
from pathlib import Path
FIELDS = ["firm_name", "line_of_trade", "capital_rating_code", "credit_rating_code", "town"]
def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
def nt(s): return re.sub(r"[^a-z]", "", (s or "").lower())
def rows(d): return list(csv.DictReader(open(Path(d) / "rows.csv")))
def align(G, R):
    """pairs (g_index, r_index) matching rows of one column by firm name."""
    sm = difflib.SequenceMatcher(None, [norm(g["firm_name"]) for g in G], [norm(r["firm_name"]) for r in R], autojunk=False)
    pairs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            pairs += list(zip(range(i1, i2), range(j1, j2)))
    return pairs
def eq(f, a, b):
    if f == "line_of_trade": return nt(a) == nt(b)
    if f in ("firm_name", "town"): return norm(a) == norm(b)
    return (a or "") == (b or "")
def bycol(rs): 
    d = {}
    for r in rs: d.setdefault(r["column"], []).append(r)
    return d
cmd = sys.argv[1]
if cmd == "build-gold":
    P = Path(sys.argv[2]); A, B = bycol(rows(P / "goldA")), bycol(rows(P / "goldB"))
    draft, dis = [], []
    for col in sorted(A):
        Ga, Gb = A[col], B.get(col, [])
        pairs = dict(align(Ga, Gb)); used = set(pairs.values())
        for i, a in enumerate(Ga):
            j = pairs.get(i)
            out = dict(a); out["gold_status"] = "agree"
            if j is None: out["gold_status"] = "only_A"; dis.append({"column": col, "field": "row", "A": a["firm_name"], "B": "", "crop_segment": a["segment"]})
            else:
                b = Gb[j]
                for f in FIELDS[:4]:
                    if not eq(f, a[f], b[f]):
                        out["gold_status"] = "disagree"; dis.append({"column": col, "field": f, "A": a[f], "B": b[f], "firm_A": a["firm_name"], "crop_segment": a["segment"]})
            draft.append(out)
        for j, b in enumerate(Gb):
            if j not in used: dis.append({"column": col, "field": "row", "A": "", "B": b["firm_name"], "crop_segment": b["segment"]})
    keys = list(draft[0].keys())
    with open(P / "gold_draft.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(draft)
    with open(P / "disagreements.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["column", "field", "A", "B", "firm_A", "crop_segment"]); w.writeheader(); w.writerows(dis)
    print(f"gold draft rows {len(draft)}; agreements {sum(1 for d in draft if d['gold_status']=='agree')}; disagreements {len(dis)}")
elif cmd == "score":
    P = Path(sys.argv[2]); G = bycol(list(csv.DictReader(open(P / "gold.csv"))))
    res = {}
    for run in sys.argv[3:]:
        R = bycol(rows(P / run)); c = {f: 0 for f in FIELDS}; n = 0; matched = 0; excl = {f: 0 for f in FIELDS}
        for col, Gc in G.items():
            Rc = R.get(col, []); n += len(Gc)
            for i, j in align(Gc, Rc):
                matched += 1
                for f in FIELDS:
                    if Gc[i][f] == "<?>": excl[f] += 1; continue   # unreadable even at full resolution: not scored
                    c[f] += eq(f, Gc[i][f], Rc[j][f])
        for f in FIELDS: excl[f] += sum(1 for Gc in G.values() for g in Gc if g[f] == "<?>") - excl[f]   # count exclusions on unmatched rows too
        res[run] = {"gold_rows": n, "found": matched, **c, "excluded": excl}
        print(run, json.dumps(res[run]))
    json.dump(res, open(P / "scores.json", "w"), indent=1)
elif cmd == "summary":
    def wilson_lo(k, n, z=1.96):
        if n == 0: return 0
        p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)); return (c - m) / d
    tot = {}
    for P in sys.argv[2:]:
        for run, s in json.load(open(Path(P) / "scores.json")).items():
            fam = re.sub(r"\d+$", "", run); t = tot.setdefault(fam, {"gold_rows": 0, "found": 0, **{f: 0 for f in FIELDS}})
            for k in t: t[k] += s[k]
            for f, e in s.get("excluded", {}).items(): t.setdefault("ex_" + f, 0); t["ex_" + f] += e
    print(f"{'model':10} {'rows':>6} " + " ".join(f"{f[:12]:>22}" for f in ["found"] + FIELDS))
    for fam, t in tot.items():
        n = t["gold_rows"]
        def d(f): return n - t.get("ex_" + f, 0) if f != "found" else n
        print(f"{fam:10} {n:>6} " + " ".join(f"{t[f]/d(f):>8.2%} (lo {wilson_lo(t[f], d(f)):.1%})" for f in ["found"] + FIELDS))
