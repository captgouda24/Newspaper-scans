"""Build the click-through viewer of the transcription eval (static page + data.json + one stitched JPEG per issue).

  python3 scripts/markets/local_llm/build_viewer.py OUT_DIR      (needs Pillow)

Per issue: the production zooms stacked into one image (img/<id>.jpg, offsets in data.json), and the rows of each
reader aligned to the Opus gold: same (commodity+grade, price), same commodity with a different price, missing, extra.
"""
import collections, csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_transcribe as st  # noqa: E402
from common import EVAL, ISSUES, IMG  # noqa: E402
from PIL import Image  # noqa: E402

OUT = sys.argv[1]
os.makedirs(os.path.join(OUT, "img"), exist_ok=True)
READERS = [("opus", "claude_cli_opus", "Opus 5.5 (gold)"), ("prod", "queue_ref", "Production queue"),
           ("qwen4", "qwen_qwen4-35b-a3b", "Qwen4-35B-A3B"), ("sonnet", "claude_cli_sonnet", "Sonnet 5.5"),
           ("haiku", "claude_cli_haiku", "Haiku 5.5")]
MAXLONG = 1300
sample = {r["task_id"]: r for r in csv.DictReader(open(EVAL / "sample.csv"))}
split = {r["task_id"]: r["split"] for r in csv.DictReader(open(EVAL / "split.csv"))}
st.REF_TAG = "claude_cli_opus"

# hand-check verdicts (unblinded) keyed by (issue, commodity)
checks = collections.defaultdict(list)
for d in ("blind_check_qwen4", "blind_check_queue"):
    p = EVAL / d
    if not (p / "verdicts.jsonl").exists():
        continue
    key = {j["item"]: j for j in map(json.loads, open(p / "key.jsonl"))}
    items = {j["item"]: j for j in map(json.loads, open(p / "items.jsonl"))}
    other = "Qwen4" if d.endswith("qwen4") else "Production"
    for v in map(json.loads, open(p / "verdicts.jsonl")):
        it, k = items[v["item"]], key[v["item"]]
        vd = v["verdict"]
        if vd in ("A", "B"):
            side = k["A"] if vd == "A" else ("model" if k["A"] == "ref" else "ref")
            vd = "Opus right" if side == "ref" else f"{other} right"
        checks[it["issue"]].append({"vs": other, "commodity": it["commodity"], "grade": it["grade"],
                                    "opus": it["A"] if k["A"] == "ref" else it["B"],
                                    "other": it["B"] if k["A"] == "ref" else it["A"],
                                    "verdict": vd, "print": v.get("print_says"), "note": v.get("note")})


def rowsof(iss):
    out = []
    for r in (iss or {}).get("reports") or []:
        if r.get("distant"):
            continue
        for w in r.get("rows") or []:
            out.append({"c": st.norm(w.get("commodity_text")) + "|" + st.norm(w.get("grade_text")),
                        "p": st.pnorm(w.get("price_text")), "com": w.get("commodity_text") or "",
                        "grade": w.get("grade_text") or "", "price": w.get("price_text") or "",
                        "unit": w.get("per_text") or "", "page": r.get("page_seq")})
    return out


issues = []
for tid in sorted(sample):
    if not (ISSUES / tid / "zooms.json").exists():
        continue
    prm = json.load(open(ISSUES / tid / "params.json"))
    zooms = json.load(open(ISSUES / tid / "zooms.json"))
    # stitched image
    ims, offs, y = [], [], 0
    for z in zooms:
        im = Image.open(IMG / z["path"]).convert("L")
        f = min(1.0, MAXLONG / max(im.size))
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
        ims.append(im); offs.append({"y": y, "w": im.width, "h": im.height, "page": z["page_seq"], "box": z["box"],
                                     "kind": z["kind"]}); y += im.height
    W = max(i.width for i in ims)
    sheet = Image.new("L", (W, y), 255)
    for im, o in zip(ims, offs):
        sheet.paste(im, (0, o["y"]))
    sheet.save(os.path.join(OUT, "img", f"{tid}.jpg"), quality=68, optimize=True, progressive=True)
    # readers
    got = {k: st.load_issue(tid, tag) for k, tag, _ in READERS}
    R = {k: rowsof(v) for k, v in got.items()}
    gold = R["opus"]
    table = [{"com": g["com"], "grade": g["grade"], "page": g["page"], "cells": {"opus": [g["price"], g["unit"], "gold"]}}
             for g in gold]
    scores = {}
    for k, tag, _ in READERS[1:]:
        rows = list(R[k]); used = set()
        for t, g in zip(table, gold):                       # exact match first
            for j, x in enumerate(rows):
                if j not in used and x["c"] == g["c"] and x["p"] == g["p"]:
                    t["cells"][k] = [x["price"], x["unit"], "same"]; used.add(j); break
        import re as _re
        for t, g in zip(table, gold):                       # gold "?" filled in consistently
            if k in t["cells"] or "?" not in g["p"]:
                continue
            pat = _re.compile("^" + _re.escape(g["p"]).replace(r"\?", "[0-9]") + "$")
            for j, x in enumerate(rows):
                if j not in used and x["c"] == g["c"] and pat.match(x["p"]):
                    t["cells"][k] = [x["price"], x["unit"], "fill"]; used.add(j); break
        for t, g in zip(table, gold):                       # then same commodity, other price
            if k in t["cells"]:
                continue
            for j, x in enumerate(rows):
                if j not in used and x["c"] == g["c"]:
                    t["cells"][k] = [x["price"], x["unit"], "diff"]; used.add(j); break
        for j, x in enumerate(rows):                        # extras
            if j not in used:
                table.append({"com": x["com"], "grade": x["grade"], "page": x["page"], "cells": {k: [x["price"], x["unit"], "extra"]}})
        if got[k] is None:
            scores[k] = None
        else:
            gk = collections.Counter((x["c"], x["p"]) for x in gold); rk = collections.Counter((x["c"], x["p"]) for x in R[k])
            m = sum((gk & rk).values()); n = len(gold) + len(R[k])
            scores[k] = round(200 * m / n) if n else 100
    dist = {k: [r.get("heading") or r.get("market_place") or "" for r in (v or {}).get("reports") or [] if r.get("distant")]
            for k, v in got.items()}
    notes = {k: (v or {}).get("notes") for k, v in got.items()}
    pg = prm["pages"][0]
    issues.append({"id": tid, "paper": pg.get("paper", ""), "date": pg.get("pub_date", ""), "state": pg.get("state", ""),
                   "set": sample[tid]["set"], "split": split.get(tid, ""), "orig": sample[tid]["reader"],
                   "img": f"img/{tid}.jpg", "zooms": offs, "rows": table, "scores": scores, "distant": dist,
                   "notes": notes, "missing": [k for k, v in got.items() if v is None], "checks": checks.get(tid, [])})
json.dump({"readers": [{"key": k, "name": n} for k, _, n in READERS], "issues": issues},
          open(os.path.join(OUT, "data.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(len(issues), "issues")
