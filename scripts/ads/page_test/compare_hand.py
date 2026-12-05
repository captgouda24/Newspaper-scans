"""Compare ads_page records with the hand-labelled boxes of the recall audit.

python3 -I scripts/ads/page_test/compare_hand.py PARAMS.json RECORDS_DIR output/ads_recall/hand_boxes.csv OUT_CSV_PREFIX

A hand ad is FOUND if some ads_page box contains its centre and covers >= 50% of its area (the recall-audit rule).
FOUND_LOOSE: its centre lies in some ads_page box, or some ads_page box's centre lies in it (tolerates loose boxes
and an ad recorded as several parts or a block).
An ads_page record is EXTRA if its centre lies in no hand box and no hand box centre lies in it.
Writes <prefix>_hand_match.csv and <prefix>_records_match.csv.
"""
import csv, json, os, sys
params, rec_dir, hand_csv, prefix = sys.argv[1:5]
pages = [p["page_id"] for p in json.load(open(params))["pages"]]
area = lambda b: max(0, b[2] - b[0]) * max(0, b[3] - b[1])
inter = lambda a, b: area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
ctr = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
inside = lambda p, b: b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]
hand = [r for r in csv.DictReader(open(hand_csv)) if r["page_id"] in pages]
recs = []
for pid in pages:
    d = os.path.join(rec_dir, pid)
    for f in sorted(os.listdir(d)):
        if f.startswith("a"):
            r = json.load(open(os.path.join(d, f)))
            recs.append(r)
H, Rm = [], []
for h in hand:
    hb = tuple(float(h[k]) for k in ("x0", "y0", "x1", "y1"))
    mine = [r for r in recs if r["page_id"] == h["page_id"]]
    best, found, loose, who = 0, 0, 0, ""
    for r in mine:
        b = r["bbox"]; cov = inter(hb, b) / area(hb)
        if cov > best: best, who = cov, r["ad_id"].split("_")[-1]
        if inside(ctr(hb), b) and cov >= 0.5: found = 1
        if inside(ctr(hb), b) or inside(ctr(b), hb): loose = 1
    H.append(dict(page_id=h["page_id"], ad_no=h["ad_no"], type=h["type"], label=h["label"], found=found, found_loose=loose,
                  best_cov=round(best, 3), best_record=who))
for r in recs:
    b = r["bbox"]
    hs = [h for h in hand if h["page_id"] == r["page_id"]]
    hbs = [tuple(float(h[k]) for k in ("x0", "y0", "x1", "y1")) for h in hs]
    matched = [h["ad_no"] for h, hb in zip(hs, hbs) if inside(ctr(b), hb) or inside(ctr(hb), b)]
    Rm.append(dict(page_id=r["page_id"], ad_id=r["ad_id"].split("_")[-1], format=r["format"], found_in=r["found_in"],
                   advertiser=r["advertiser"]["name"], hand_ads=" ".join(matched), extra=int(not matched)))
for name, rows in (("hand_match", H), ("records_match", Rm)):
    with open(f"{prefix}_{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(f"hand ads {len(H)}: found {sum(h['found'] for h in H)}, loose {sum(h['found_loose'] for h in H)}; records {len(Rm)}, extra {sum(r['extra'] for r in Rm)}")
for pid in pages:
    hh = [h for h in H if h["page_id"] == pid]; rr = [r for r in Rm if r["page_id"] == pid]
    print(pid, len(hh), sum(h["found"] for h in hh), sum(h["found_loose"] for h in hh), len(rr), sum(r["extra"] for r in rr))
