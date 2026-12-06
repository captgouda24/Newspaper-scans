"""Test the page crop in fetch_page_tiles.py on the 60 hand-labelled audit pages.

python3 -I scripts/efficiency/test_crop.py IMG_DIR OUT_CSV
For each page: fetches the raw 1600-px overview and info.json (about 1 request/s), computes the content box, and checks
that every hand-labelled ad (output/ads_recall/hand_boxes.csv) lies inside it. Reports tiles before and after the crop.
"""
import csv, importlib.util, json, os, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("fpt", os.path.join(ROOT, "scripts/ads/fetch_page_tiles.py"))
fpt = importlib.util.module_from_spec(spec); spec.loader.exec_module(fpt)
UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}


def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except Exception as e:
            time.sleep(3 * (k + 1))
    return None


img_dir, out_csv = sys.argv[1:3]
os.makedirs(img_dir, exist_ok=True)
pages = list(csv.DictReader(open(os.path.join(ROOT, "output/ads_recall/audit_pages.csv"))))
hand = {}
for r in csv.DictReader(open(os.path.join(ROOT, "output/ads_recall/hand_boxes.csv"))):
    hand.setdefault(r["page_id"], []).append([float(r[k]) for k in ("x0", "y0", "x1", "y1")])
rows, limit = [], fpt.MAX_PX / 0.8
for p in pages:
    pid = p.get("replaced_page_id") or p["page_id"]
    pid = p["page_id"]
    base = p["iiif_base"]
    path = os.path.join(img_dir, pid + ".jpg")
    if not os.path.exists(path):
        b = get(f"{base}/full/!1600,1600/0/default.jpg"); time.sleep(1)
        if not b:
            print(pid, "overview failed"); continue
        open(path, "wb").write(b)
    ij = os.path.join(img_dir, pid + ".info.json")
    if not os.path.exists(ij):
        b = get(f"{base}/info.json"); time.sleep(1)
        if not b:
            print(pid, "info failed"); continue
        open(ij, "wb").write(b)
    info = json.load(open(ij)); W, H = info["width"], info["height"]
    cb = fpt.content_box(path)
    before = fpt.n_tiles(W, limit) * fpt.n_tiles(H, limit)
    after = fpt.n_tiles(W * (cb[2] - cb[0]), limit) * fpt.n_tiles(H * (cb[3] - cb[1]), limit)
    cut = 0
    for x0, y0, x1, y1 in hand.get(pid, []):
        ix = max(0, min(x1, cb[2]) - max(x0, cb[0])) * max(0, min(y1, cb[3]) - max(y0, cb[1]))
        if ix < 0.95 * (x1 - x0) * (y1 - y0):
            cut += 1
    area = (cb[2] - cb[0]) * (cb[3] - cb[1])
    rows.append(dict(page_id=pid, year=p["year"], W=W, H=H, cx0=cb[0], cy0=cb[1], cx1=cb[2], cy1=cb[3], area=round(area, 3),
                     tiles_before=before, tiles_after=after, hand_ads=len(hand.get(pid, [])), ads_cut=cut))
    print(pid, cb, f"area {area:.2f} tiles {before}->{after} ads {len(hand.get(pid, []))} cut {cut}")
with open(out_csv, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
n = len(rows)
print(f"pages {n}; mean area kept {sum(r['area'] for r in rows)/n:.3f}; tiles {sum(r['tiles_before'] for r in rows)} -> "
      f"{sum(r['tiles_after'] for r in rows)}; hand ads {sum(r['hand_ads'] for r in rows)}, cut {sum(r['ads_cut'] for r in rows)}")
