"""Blind hand-check set: price disagreements and one-sided rows between a model run and the Opus gold, shuffled
and labelled A/B at random so the judge cannot tell which reading is Opus's.

  python3 -I scripts/markets/local_llm/blind_check.py MODEL_TAG --ref claude_cli_opus --n 40 --out DIR
Writes DIR/items.jsonl (what the judge sees) and DIR/key.jsonl (which side is which; not shown to the judge).
"""
import argparse, collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ISSUES, RUNS, IMG  # noqa: E402
import score_transcribe as st  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("tag"); ap.add_argument("--ref", default="claude_cli_opus")
ap.add_argument("--n", type=int, default=40); ap.add_argument("--seed", type=int, default=5); ap.add_argument("--out")
a = ap.parse_args()
rng = random.Random(a.seed)
cands = []
names = sorted(p.name for p in ISSUES.iterdir()) if a.tag == "queue_ref" else sorted(f.stem for f in (RUNS / a.tag).glob("*.json"))
for tid in names:
    R, G = st.load_issue(tid, a.ref), st.load_issue(tid, a.tag)
    if not R or not G:
        continue
    rr, gg = st.rows(R), st.rows(G)
    by_c = collections.defaultdict(list)
    for y in gg:
        by_c[y["c"]].append(y)
    gk = collections.Counter((y["c"], y["p"]) for y in gg)
    for x in rr:
        if gk[(x["c"], x["p"])]:
            continue
        alt = [y for y in by_c.get(x["c"], []) if y["p"] != x["p"]]
        w = x["raw"]
        if alt:
            cands.append({"id": tid, "kind": "price", "commodity": w.get("commodity_text"), "grade": w.get("grade_text"),
                          "ref": w.get("price_text"), "model": alt[0]["raw"].get("price_text"), "page": x["page"]})
        else:
            cands.append({"id": tid, "kind": "row_only_in_ref", "commodity": w.get("commodity_text"),
                          "grade": w.get("grade_text"), "ref": w.get("price_text"), "model": None, "page": x["page"]})
    rk = collections.Counter((x["c"], x["p"]) for x in rr); rc = {x["c"] for x in rr}
    for y in gg:
        if not rk[(y["c"], y["p"])] and y["c"] not in rc:
            w = y["raw"]
            cands.append({"id": tid, "kind": "row_only_in_model", "commodity": w.get("commodity_text"),
                          "grade": w.get("grade_text"), "ref": None, "model": w.get("price_text"), "page": y["page"]})
# balance kinds: half price disagreements, quarter each one-sided
byk = collections.defaultdict(list)
for c in cands:
    byk[c["kind"]].append(c)
for v in byk.values():
    rng.shuffle(v)
pick = byk["price"][: a.n // 2] + byk["row_only_in_ref"][: a.n // 4] + byk["row_only_in_model"][: a.n - a.n // 2 - a.n // 4]
rng.shuffle(pick)
os.makedirs(a.out, exist_ok=True)
with open(os.path.join(a.out, "items.jsonl"), "w") as fi, open(os.path.join(a.out, "key.jsonl"), "w") as fk:
    for k, c in enumerate(pick, 1):
        swap = rng.random() < 0.5
        A, B = (c["model"], c["ref"]) if swap else (c["ref"], c["model"])
        zooms = [str(IMG / z["path"]) for z in json.load(open(ISSUES / c["id"] / "zooms.json")) if z["page_seq"] == c["page"]]
        fi.write(json.dumps({"item": k, "issue": c["id"], "page": c["page"], "images": zooms, "commodity": c["commodity"],
                             "grade": c["grade"], "A": A, "B": B,
                             "question": "Which reading of this row's price matches the print? (A, B, both wrong, unreadable). "
                                         "A null side means that reader did not record this row at all: is the row really "
                                         "printed in a LOCAL market report (then the null side missed it)?"}, ensure_ascii=False) + "\n")
        fk.write(json.dumps({"item": k, "A": "model" if swap else "ref", "kind": c["kind"]}) + "\n")
print(len(cands), "candidates;", collections.Counter(c["kind"] for c in cands), "->", len(pick), "items")
