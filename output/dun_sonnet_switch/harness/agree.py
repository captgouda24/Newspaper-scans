# line-level agreement between the Sonnet reader (+validator/fix) and the production Opus reader on one page side
import csv, difflib, json, re, subprocess, sys
from pathlib import Path
SON, OPU, ED, LOC = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
BR = Path(__file__).resolve().parents[3]
for D in (SON, OPU):
    subprocess.run([sys.executable, str(BR / "scripts/dun/build_rows.py"), str(D), "--edition", ED, "--loc-id", LOC,
                    "--towns-from-index"], capture_output=True)
norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower()); nt = lambda s: re.sub(r"[^a-z]", "", (s or "").lower())
F = ["firm_name", "line_of_trade", "capital_rating_code", "credit_rating_code"]
def eq(f, a, b):
    if f == "line_of_trade": return nt(a) == nt(b)
    if f == "firm_name": return norm(a) == norm(b)
    return (a or "") == (b or "")
S = list(csv.DictReader(open(SON / "rows.csv"))); O = list(csv.DictReader(open(OPU / "rows.csv")))
tot = {"sonnet_rows": len(S), "opus_rows": len(O), "paired": 0, **{f: 0 for f in F}}
dis = []
for col in "12345":
    A = [r for r in S if r["column"] == col]; B = [r for r in O if r["column"] == col]
    sm = difflib.SequenceMatcher(None, [norm(r["firm_name"]) for r in A], [norm(r["firm_name"]) for r in B], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for i, j in zip(range(i1, i2), range(j1, j2)):
                tot["paired"] += 1
                for f in F:
                    ok = eq(f, A[i][f], B[j][f]); tot[f] += ok
                    if not ok: dis.append(dict(kind=f, col=col, seg=A[i]["segment"], seg_o=B[j]["segment"], sonnet=A[i][f], opus=B[j][f], firm=A[i]["firm_name"], firm_o=B[j]["firm_name"]))
        else:
            for i in range(i1, i2): dis.append(dict(kind="only_sonnet", col=col, seg=A[i]["segment"], firm=A[i]["firm_name"], sonnet=f'{A[i]["line_of_trade"]} {A[i]["capital_rating_code"]} {A[i]["credit_rating_code"]}'))
            for j in range(j1, j2): dis.append(dict(kind="only_opus", col=col, seg=B[j]["segment"], firm=B[j]["firm_name"], opus=f'{B[j]["line_of_trade"]} {B[j]["capital_rating_code"]} {B[j]["credit_rating_code"]}'))
print(LOC, json.dumps(tot))
json.dump({"totals": tot, "disagreements": dis}, open(SON.parent / f"{LOC}_agree.json", "w"), indent=1, ensure_ascii=False)
for d in dis: print("  ", json.dumps(d, ensure_ascii=False))
