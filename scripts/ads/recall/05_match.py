"""Match hand-labelled ads to Newspaper Navigator boxes and American Stories layout detections; write tables.

python3 -I scripts/ads/recall/05_match.py output/ads_recall

Inputs (in that dir): audit_pages.csv, hand_boxes.csv, nn_boxes.csv, as_layout_detections.csv
A hand ad counts as FOUND by a detector box if the ad's centre lies inside the box and the box covers >= 50% of the
ad's area (so one big box over several ads finds each of them; a box over only part of an ad does not).
Strict variant: IoU >= 0.5 with one box.
A detector box is a FALSE POSITIVE if < 30% of its area lies inside the union of hand ad boxes.
A box MERGES ads if it contains the centres of >= 2 hand ads. An ad is CUT if >= 2 boxes each cover >= 15% of it
with none covering >= 90%, or if its best box covers 15-50% of it.
Writes match_table.csv (one row per hand ad), detector_boxes_eval.csv, recall_tables.csv; prints summary numbers.
"""
import csv, os, sys, collections
import numpy as np
d = sys.argv[1]
R = lambda f: list(csv.DictReader(open(os.path.join(d, f))))
pages = {r["page_id"]: r for r in R("audit_pages.csv")}
hand = [r for r in R("hand_boxes.csv") if r["page_id"] in pages]
nn = [r for r in R("nn_boxes.csv") if r["page_id"] in pages]
asd = [r for r in R("as_layout_detections.csv") if r["page_id"] in pages and r["label"] == "cartoon_or_advertisement"]
box = lambda r: tuple(float(r[k]) for k in ("x0", "y0", "x1", "y1"))
area = lambda b: max(0, b[2] - b[0]) * max(0, b[3] - b[1])
inter = lambda a, b: area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
iou = lambda a, b: inter(a, b) / (area(a) + area(b) - inter(a, b) + 1e-12)
ctr = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
inside = lambda p, b: b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]

DETS = {"nn": [(r["page_id"], box(r), float(r["score"]), r["nn_id"]) for r in nn]}
AS_THR = [0.05, 0.10, 0.25, 0.50]
for t in AS_THR:
    DETS[f"as{t:.2f}"] = [(r["page_id"], box(r), float(r["score"]), f"as{i}") for i, r in enumerate(asd) if float(r["score"]) >= t]


def size_bin(a):
    return "a<0.5%" if a < .005 else "b0.5-2%" if a < .02 else "c2-8%" if a < .08 else "d>=8%"


by_page_h = collections.defaultdict(list)
for h in hand:
    by_page_h[h["page_id"]].append(h)
rows = []
for h in hand:
    hb = box(h); c = ctr(hb); A = area(hb)
    row = dict(page_id=h["page_id"], ad_no=h["ad_no"], year=pages[h["page_id"]]["year"], kind=pages[h["page_id"]]["kind"],
               type=h["type"], label=h["label"], area_frac=round(A, 5), size_bin=size_bin(A))
    for name, dets in DETS.items():
        pd_ = [x for x in dets if x[0] == h["page_id"]]
        covs = [(inter(hb, x[1]) / A, x) for x in pd_]
        found = any(cv >= 0.5 and inside(c, x[1]) for cv, x in covs)
        strict = any(iou(hb, x[1]) >= 0.5 for _, x in covs)
        big = [cv for cv, _ in covs if cv >= 0.15]
        best = max([cv for cv, _ in covs], default=0)
        cut = (len(big) >= 2 and best < 0.9) or (0.15 <= best < 0.5)
        merged = any(inside(c, x[1]) and sum(inside(ctr(box(o)), x[1]) for o in by_page_h[h["page_id"]]) >= 2
                     for cv, x in covs if cv >= 0.5)
        row[f"{name}_found"] = int(found); row[f"{name}_iou50"] = int(strict)
        row[f"{name}_cut"] = int(cut); row[f"{name}_in_merged_box"] = int(found and merged)
        row[f"{name}_best_cov"] = round(best, 3)
    row["nn_or_as0.10_found"] = int(row["nn_found"] or row["as0.10_found"])
    rows.append(row)
with open(os.path.join(d, "match_table.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# detector boxes: FP and merges
drows = []
for name in ["nn", "as0.10", "as0.25"]:
    for pid, b, s, did in DETS[name]:
        hs = [box(h) for h in by_page_h[pid]]
        # fraction of box inside union of hand boxes (raster at 1/400 resolution)
        g = 400; m = np.zeros((g, g), bool)
        for hb in hs:
            m[int(hb[1] * g):int(np.ceil(hb[3] * g)), int(hb[0] * g):int(np.ceil(hb[2] * g))] = True
        sub = m[int(b[1] * g):int(np.ceil(b[3] * g)), int(b[0] * g):int(np.ceil(b[2] * g))]
        fin = float(sub.mean()) if sub.size else 0.0
        n_ctr = sum(inside(ctr(hb), b) for hb in hs)
        drows.append(dict(detector=name, page_id=pid, box_id=did, score=round(s, 4), x0=round(b[0], 4), y0=round(b[1], 4),
                          x1=round(b[2], 4), y1=round(b[3], 4), frac_in_hand_ads=round(fin, 3),
                          false_positive=int(fin < 0.3), n_ad_centres=n_ctr, merges_ads=int(n_ctr >= 2)))
with open(os.path.join(d, "detector_boxes_eval.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(drows[0])); w.writeheader(); w.writerows(drows)

# recall tables
CORE = {"display", "card", "classified"}
out = []
def add(group, key, sub):
    n = len(sub)
    if not n: return
    r = dict(group=group, key=key, n_ads=n)
    for name in ["nn", "as0.05", "as0.10", "as0.25", "as0.50", "nn_or_as0.10"]:
        r[f"{name}_recall"] = round(sum(x[f"{name}_found"] for x in sub) / n, 3)
    r["nn_recall_iou50"] = round(sum(x["nn_iou50"] for x in sub) / n, 3)
    r["as0.10_recall_iou50"] = round(sum(x["as0.10_iou50"] for x in sub) / n, 3)
    out.append(r)
for scope, S in [("all", rows), ("core", [x for x in rows if x["type"] in CORE])]:
    add(scope, "overall", S)
    for y in sorted({x["year"] for x in S}): add(scope + ":year", y, [x for x in S if x["year"] == y])
    for t in sorted({x["type"] for x in S}): add(scope + ":type", t, [x for x in S if x["type"] == t])
    for b in sorted({x["size_bin"] for x in S}): add(scope + ":size", b, [x for x in S if x["size_bin"] == b])
    for k in sorted({x["kind"] for x in S}): add(scope + ":page_kind", k, [x for x in S if x["kind"] == k])
with open(os.path.join(d, "recall_tables.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
for r in out:
    print(r)
for name in ["nn", "as0.10", "as0.25"]:
    D = [x for x in drows if x["detector"] == name]
    print(name, "boxes", len(D), "FP", sum(x["false_positive"] for x in D), "merging", sum(x["merges_ads"] for x in D))
for name in ["nn", "as0.10"]:
    print(name, "cut ads", sum(x[f"{name}_cut"] for x in rows), "found-in-merged-box", sum(x[f"{name}_in_merged_box"] for x in rows))
