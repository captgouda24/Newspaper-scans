"""Compare ads_page outputs of two arms page by page: ads matched by box, priced items, price values.

python3 -I scripts/efficiency/live_compare.py REF_DIR TEST_DIR LABEL DISAGREE_OUT.tsv [PAGE_IDS...]
REF_DIR/TEST_DIR: <page_id>/aNNN.json. Ads are matched one-to-one by box overlap (IoU >= 0.2, or one box's centre
inside the other), best first. For matched ads, price values (price_cents of priced items) are compared as multisets.
"""
import collections, glob, json, os, sys


def load(d, pid):
    return [json.load(open(f)) for f in sorted(glob.glob(os.path.join(d, pid, "a*.json")))]


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - ix
    return ix / u if u > 0 else 0


def cin(a, b):
    cx, cy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def prices(r):
    return collections.Counter(round(float(i["price_cents"]), 2) for i in r.get("items") or [] if i.get("priced") and i.get("price_cents") is not None)


ref, test, label, dis = sys.argv[1:5]
pids = sys.argv[5:] or sorted(os.path.basename(p) for p in glob.glob(os.path.join(test, "*")) if os.path.isdir(p))
T = collections.Counter(); rows = []
out = open(dis, "a")
for pid in pids:
    R, X = load(ref, pid), load(test, pid)
    cand = sorted(((iou(r["bbox"], x["bbox"]), i, j) for i, r in enumerate(R) for j, x in enumerate(X)
                   if iou(r["bbox"], x["bbox"]) >= 0.2 or cin(r["bbox"], x["bbox"]) or cin(x["bbox"], r["bbox"])), reverse=True)
    mr, mx, pairs = set(), set(), []
    for s, i, j in cand:
        if i in mr or j in mx:
            continue
        mr.add(i); mx.add(j); pairs.append((i, j))
    pm = pmis = 0
    for i, j in pairs:
        a, b = prices(R[i]), prices(X[j])
        m = sum((a & b).values()); pm += m; d = sum((a - b).values()) + sum((b - a).values()); pmis += d
        if d:
            out.write(f"{label}\t{pid}\tprice_mismatch\t{R[i]['ad_id']}|{X[j]['ad_id']}\tref_only={dict(a-b)} test_only={dict(b-a)}\t{R[i]['full_text'][:80]!r}\n")
    for i, r in enumerate(R):
        if i not in mr:
            out.write(f"{label}\t{pid}\tmissing_in_test\t{r['ad_id']}\t{r['format']} {r['bbox']}\t{r['full_text'][:80]!r}\n")
    for j, x in enumerate(X):
        if j not in mx:
            out.write(f"{label}\t{pid}\textra_in_test\t{x['ad_id']}\t{x['format']} {x['bbox']}\t{x['full_text'][:80]!r}\n")
    pr = lambda L: sum(1 for r in L for i in r.get("items") or [] if i.get("priced"))
    row = dict(page=pid, ref_ads=len(R), test_ads=len(X), matched=len(pairs), missing=len(R) - len(pairs), extra=len(X) - len(pairs),
               ref_priced=pr(R), test_priced=pr(X), prices_matched=pm, prices_mismatched=pmis)
    rows.append(row); T.update({k: v for k, v in row.items() if k != "page"})
    print(label, "\t".join(f"{k}={v}" for k, v in row.items()))
print(label, "TOTAL", "\t".join(f"{k}={v}" for k, v in T.items()))
