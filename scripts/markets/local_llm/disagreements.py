"""List row disagreements between a run and the reference, for hand-checking against the zoom images.

  python3 -I scripts/markets/local_llm/disagreements.py RUN_TAG [--n 30] [--seed 3] [--out OUT.jsonl]

Per sampled issue: rows only in the reference, rows only in the model (by commodity+grade, price), paired where the
commodity matches but the price differs, plus the zoom image paths (work/local_llm/eval/...).
"""
import argparse, collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ISSUES, RUNS, IMG, clean  # noqa: E402
from score_transcribe import rows, repair, parse_any  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("tag"); ap.add_argument("--n", type=int, default=30)
ap.add_argument("--seed", type=int, default=3); ap.add_argument("--out")
a = ap.parse_args()
out = []
for f in sorted((RUNS / a.tag).glob("*.json")):
    tid = f.stem; rec = json.load(open(f))
    ref = json.load(open(ISSUES / tid / "ref.json"))
    got = parse_any(repair(clean(rec.get("text") or "")), tid) or {"reports": []}
    R, G = rows(ref), rows(got)
    rk = collections.Counter((x["c"], x["p"]) for x in R); gk = collections.Counter((x["c"], x["p"]) for x in G)
    only_r = [x for x in R if (rk - gk)[(x["c"], x["p"])] > 0]
    only_g = [x for x in G if (gk - rk)[(x["c"], x["p"])] > 0]
    if not only_r and not only_g:
        continue
    pairs, used = [], set()
    for x in only_r:
        for j, y in enumerate(only_g):
            if j not in used and y["c"] == x["c"]:
                pairs.append({"commodity": x["raw"].get("commodity_text"), "grade": x["raw"].get("grade_text"),
                              "ref_price": x["raw"].get("price_text"), "model_price": y["raw"].get("price_text"),
                              "ref_unit": x["raw"].get("per_text"), "model_unit": y["raw"].get("per_text")})
                used.add(j); break
    pr = {(p["commodity"], p["ref_price"]) for p in pairs}
    zooms = [str(IMG / z["path"]) for z in json.load(open(ISSUES / tid / "zooms.json"))]
    out.append({"id": tid, "zooms": zooms, "price_diffs": pairs,
                "ref_only": [(x["raw"].get("commodity_text"), x["raw"].get("grade_text"), x["raw"].get("price_text"))
                             for x in only_r if (x["raw"].get("commodity_text"), x["raw"].get("price_text")) not in pr][:25],
                "model_only": [(y["raw"].get("commodity_text"), y["raw"].get("grade_text"), y["raw"].get("price_text"))
                               for j, y in enumerate(only_g) if j not in used][:25]})
random.Random(a.seed).shuffle(out)
out = out[:a.n]
if a.out:
    with open(a.out, "w") as fh:
        for o in out: fh.write(json.dumps(o, ensure_ascii=False) + "\n")
print(len(out), "issues with disagreements")
for o in out[:3]:
    print(json.dumps(o, ensure_ascii=False)[:1500])
