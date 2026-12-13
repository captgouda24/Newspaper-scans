"""Screening test: on full pages that hold a local report one reader missed, does the keyword screen find it in
Paddle's text where it did not in LoC's?

python3 -I scripts/paddle_test/screen_eval.py WORK_DIR RESULTS_DIR OUT.json
Uses WORK_DIR/paddle_pages.jsonl (Paddle text of page_sNN_strip<k>.jpg) and loc_text.jsonl (LoC page lines).
LoC hit: a market_like candidate (locate.candidates + screen.market_like, as the feeder uses) overlapping the report box.
Paddle hit: Paddle text has no coordinates, so its lines get pseudo-positions (strip = column, line order = y), and a
hit is a market_like candidate holding at least half of the report's price numbers.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets")); sys.path.insert(0, HERE)
import locate, screen          # noqa: E402
from evaluate import nums, text_values, pkey, ov   # noqa: E402

W, R, OUT = sys.argv[1:4]
S = json.load(open(os.path.join(W, "sample.json")))
PP = {}
for l in open(os.path.join(W, "paddle_pages.jsonl")):
    d = json.loads(l); PP[d["img"]] = d
LT = {}
for l in open(os.path.join(W, "loc_text.jsonl")):
    d = json.loads(l)
    if "lines" in d:
        LT[d["img"]] = d
res = []
for s in S:
    for seq in s.get("pages", []):
        iid = s["issue"]; page = f"data/{iid}/page_s{seq:02d}.jpg"
        strips = sorted([k for k in PP if k.startswith(page[:-4] + "_strip")], key=lambda k: int(re.search(r"strip(\d+)", k).group(1)))
        if not strips:
            continue
        reps = []
        for rid in (iid, iid + "_R"):
            fp = os.path.join(R, rid, "issue.json")
            if os.path.exists(fp):
                d = json.load(open(fp))
                rr = [r for r in d["reports"] if not r.get("distant") and r.get("rows") and r["page_seq"] == seq and r.get("bbox")]
                if rr:
                    reps = rr; break
        if iid == "ML_sn84020107_19140316e1":
            reps = [dict(bbox=[0.026, 0.86, 0.2, 0.96], rows=[], heading="Beatrice local block (test file)")]
        truth_vals = [v for r in reps for w in r["rows"] for v in pkey(w.get("price_text"))]
        # LoC screen
        L = [dict(x0=a, y0=b, x1=c, y1=d_, t=t) for a, b, c, d_, t in LT[page]["lines"]] if page in LT else []
        lc = [c for c in locate.candidates(L) if screen.market_like(c)]
        loc_hit = any(ov(c["bbox"], r["bbox"]) > 0 for c in lc for r in reps)
        loc_any = any(locate.HEAD.search(c.get("heading") or "") or True for c in lc if any(ov(c["bbox"], r["bbox"]) > 0 for r in reps))
        # Paddle screen on pseudo-lines
        PL, n = [], len(strips)
        for k, sp in enumerate(strips):
            for i, t in enumerate([t for t in PP[sp]["text"].split("\n") if t.strip()]):
                PL.append(dict(x0=k / n, x1=k / n + 0.9 / n, y0=i * 0.004, y1=i * 0.004 + 0.003, t=t))
        pc = [c for c in locate.candidates(PL) if screen.market_like(c)]
        need = max(1, len(truth_vals) // 2)
        pad_hit_cands = [c for c in pc if sum(v in text_values(c["text"]) for v in truth_vals) >= need] if truth_vals else \
            [c for c in pc if re.search(r"beatrice|poultry and produce|furnished", c["text"], re.I)]
        ptxt = "\n".join(PP[sp]["text"] for sp in strips); ltxt = LT.get(page, {}).get("text", "")
        pv, lv = text_values(ptxt), text_values(ltxt)
        res.append(dict(issue=iid, page_seq=seq, kind=s["kind"], truth_rows=sum(len(r["rows"]) for r in reps),
                        truth_heading=reps[0].get("heading") if reps else None, truth_in_feeder_regions=s.get("truth_in_regions"),
                        loc_screen_hit=loc_hit, loc_market_like_candidates=len(lc),
                        paddle_screen_hit=bool(pad_hit_cands), paddle_market_like_candidates=len(pc),
                        truth_vals=len(truth_vals), vals_in_paddle_page=sum(v in pv for v in truth_vals),
                        vals_in_loc_page=sum(v in lv for v in truth_vals),
                        paddle_secs=round(sum(PP[sp]["secs"] for sp in strips), 1),
                        paddle_hit_text=pad_hit_cands[0]["text"][:400] if pad_hit_cands else None))
json.dump(res, open(OUT, "w"), indent=1)
for r in res:
    print({k: v for k, v in r.items() if k != "paddle_hit_text"})
