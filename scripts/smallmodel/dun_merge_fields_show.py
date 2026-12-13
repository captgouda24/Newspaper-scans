#!/usr/bin/env python3
"""Print the lines a field-wise merge variant changes against the current merge, with both readings and the truth.
Usage: dun_merge_fields_show.py MODE [--prior F] [--half test] [--task0197]
Graded items: truth = the person's answer (else Opus unaided, marked "opus"). Task 0197: truth = the collaborator's row
(aligned with dun_agree.align within the printed column) for rows that differ between the two rebuilt rows.csv files
(dun_merge_fields_eval.py rebuild must have been run for line and MODE)."""
import csv, json, sys
from pathlib import Path
S = Path(__file__).resolve().parent; sys.path.insert(0, str(S))
import dun_merge_fields_eval as E, dun_agree as da  # noqa: E402

mode = sys.argv[1]; prior = E.args_prior()
F4 = E.F4
def fmt(d): return " | ".join(d[f] for f in F4)
def ok(o, t): return all(E.same(f, o[f], t[f]) for f in F4)

if "--half" in sys.argv:
    h = sys.argv[sys.argv.index("--half") + 1]
    T, _ = E.truths(); base, _ = E.trace("line", E.dmf.PRIOR, E.TASKS30); new, _ = E.trace(mode, prior, E.TASKS30)
    for iid, t in sorted(T.items()):
        if E.half(iid) != h: continue
        k = tuple(t["key"]); o0, o1 = E.f4(base[k][4]), E.f4(new[k][4])
        if o0 == o1: continue
        tr = t["people"] or t["opus"]; src = "people" if t["people"] else "opus"
        tag = "FIX" if ok(o1, tr) and not ok(o0, tr) else "BREAK" if ok(o0, tr) and not ok(o1, tr) else "both-ok" if ok(o0, tr) else "both-wrong"
        print(f"{iid} {tag} rule={t['rule']} pa={t['pa']:.2f} pb={t['pb']:.2f}\n   A:   {fmt(t['A'])}\n   B:   {fmt(t['B'])}\n"
              f"   old: {fmt(o0)}\n   new: {fmt(o1)}\n   {src}: {fmt(tr)}" + (f"\n   opus: {fmt(t['opus'])}" if src == "people" else ""))

if "--task0197" in sys.argv:
    import difflib, re
    base, _ = E.trace("line", E.dmf.PRIOR, [E.T0197]); new, _ = E.trace(mode, prior, [E.T0197])
    G = da.load(E.REF0197, None)
    def rf(r): return dict(name=r["firm_name"], trade=r["line_of_trade"], cap=r["capital_rating_code"], cred=r["credit_rating_code"])
    for k, (la, pa, lb, pb, keep) in sorted(new.items()):
        old = base[k][4]
        if old == keep: continue
        m = re.search(r"_(\d{4})_([LR])_c(\d)_s\d$", k[1]); col = G.get((int(m.group(1)), m.group(2), int(m.group(3))), [])
        A, B, o0, o1 = E.f4(la), E.f4(lb), E.f4(old), E.f4(keep)
        best, ref = 0, None
        for r in col:
            q = max(difflib.SequenceMatcher(None, E.nn(r["firm_name"]), E.nn(x["name"])).ratio() for x in (A, B))
            if q > best: best, ref = q, rf(r)
        if best < 0.8: ref = None
        tagx = "?" if ref is None else "FIX" if ok(o1, ref) and not ok(o0, ref) else "BREAK" if ok(o0, ref) and not ok(o1, ref) else "both-ok" if ok(o0, ref) else "both-wrong"
        print(f"0197 {k[1][-14:]} #{k[2]} {tagx} rule={E.dm.by_rule(la, lb)} pa={pa:.2f} pb={pb:.2f}\n   A:   {fmt(A)}\n   B:   {fmt(B)}\n"
              f"   old: {fmt(o0)}\n   new: {fmt(o1)}\n   ref: {fmt(ref) if ref else '(no reference row found)'}")
