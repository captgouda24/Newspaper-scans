"""Accuracy test for a new model on ads_page: compare its records with the hand-labelled ad boxes and with the
reference transcription of the same pages.
python3 -I scripts/models/compare_ads_page.py RESULTS_DIR [--params work/model_tests/ads_page/params.json]

RESULTS_DIR holds <page_id>/aNNN.json and page.json, as written by an ads_page task.
Reports, for the test pages:
  recall      share of hand-labelled ads (output/ads_recall/hand_boxes.csv) whose centre lies in one of the model's boxes,
              or whose box contains a model box centre (the loose rule in output/ads_page_test/summary.md)
  ads         number of ad records, model vs reference (output/ads_page_test/records, Claude, reviewed)
  items       items and priced items, model vs reference, on ads matched by box
  prices      share of the reference's price_cents values (per matched ad) that the model also has
Exit 0 always: the owner judges the result. Paste the printed summary into your report.
"""
import csv, json, os, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
args = sys.argv[1:]
params = os.path.join(ROOT, "work/model_tests/ads_page/params.json")
if "--params" in args:
    i = args.index("--params"); params = args[i + 1]; del args[i:i + 2]
res = args[0]
REF = os.path.join(ROOT, "output/ads_page_test/records")
HAND = os.path.join(ROOT, "output/ads_recall/hand_boxes.csv")
pages = [p["page_id"] for p in json.load(open(params))["pages"]]
ctr = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
inside = lambda p, b: b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def load(d, pid):
    out = []
    p = os.path.join(d, pid)
    if not os.path.isdir(p):
        return out
    for f in sorted(os.listdir(p)):
        if f.startswith("a") and f.endswith(".json"):
            try:
                out.append(json.load(open(os.path.join(p, f))))
            except Exception:
                pass
    return out


def box(r):
    b = r.get("bbox")
    return b if isinstance(b, list) and len(b) == 4 else None


hand = [r for r in csv.DictReader(open(HAND)) if r["page_id"] in pages]
tot = Counter()
for pid in pages:
    m, ref = load(res, pid), load(REF, pid)
    mb = [b for b in map(box, m) if b]
    for h in (x for x in hand if x["page_id"] == pid):
        hb = [float(h[k]) for k in ("x0", "y0", "x1", "y1")]
        tot["hand"] += 1
        tot["found"] += any(inside(ctr(hb), b) or inside(ctr(b), hb) for b in mb)
    tot["ads_model"] += len(m); tot["ads_ref"] += len(ref)
    for r in ref:
        rb = box(r)
        match = [x for x in m if box(x) and rb and (inside(ctr(rb), box(x)) or inside(ctr(box(x)), rb))]
        its_r = r.get("items") or []
        its_m = [i for x in match for i in (x.get("items") or [])]
        tot["items_ref"] += len(its_r); tot["items_model"] += len(its_m)
        tot["priced_ref"] += sum(1 for i in its_r if i.get("priced")); tot["priced_model"] += sum(1 for i in its_m if i.get("priced"))
        pr = Counter(i.get("price_cents") for i in its_r if i.get("price_cents") is not None)
        pm = Counter(i.get("price_cents") for i in its_m if i.get("price_cents") is not None)
        tot["prices_ref"] += sum(pr.values()); tot["prices_matched"] += sum((pr & pm).values())
pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"
print(f"pages {len(pages)} | recall of hand-labelled ads {tot['found']}/{tot['hand']} ({pct(tot['found'], tot['hand'])})")
print(f"ad records: model {tot['ads_model']}, reference {tot['ads_ref']}")
print(f"items on matched ads: model {tot['items_model']}, reference {tot['items_ref']}; priced: model {tot['priced_model']}, reference {tot['priced_ref']}")
print(f"reference prices reproduced: {tot['prices_matched']}/{tot['prices_ref']} ({pct(tot['prices_matched'], tot['prices_ref'])})")
