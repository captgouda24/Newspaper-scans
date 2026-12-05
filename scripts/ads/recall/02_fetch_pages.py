"""Fetch full page images for the audit sample from tile.loc.gov IIIF (~1 request/s).

python3 -I scripts/ads/recall/02_fetch_pages.py output/ads_recall/sample_pages.csv OUTDIR [MAXPX]
Saves OUTDIR/{page_id}.jpg at long side MAXPX (default 3000): {iiif_base}/full/!MAXPX,MAXPX/0/default.jpg
"""
import csv, os, sys, time, urllib.request
UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}
rows = list(csv.DictReader(open(sys.argv[1])))
out = sys.argv[2]; mx = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
os.makedirs(out, exist_ok=True)
for i, r in enumerate(rows):
    path = os.path.join(out, r["page_id"] + ".jpg")
    if os.path.exists(path):
        continue
    url = f"{r['iiif_base']}/full/!{mx},{mx}/0/default.jpg"
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as resp:
                data = resp.read()
            open(path, "wb").write(data)
            print(i + 1, r["page_id"], len(data) // 1024, "KB", flush=True)
            break
        except Exception as e:
            print("  retry", k + 1, e, flush=True); time.sleep(5 * 2 ** k)
    time.sleep(1.0)
