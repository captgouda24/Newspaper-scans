"""Fetch full page images for the audit sample from tile.loc.gov IIIF (~1 request/s).

python3 -I scripts/ads/recall/02_fetch_pages.py output/ads_recall/sample_pages.csv OUTDIR [MAXPX]
Saves OUTDIR/{page_id}.jpg at long side MAXPX (default 3000): {iiif_base}/full/!MAXPX,MAXPX/0/default.jpg
A main-sample page whose image 404s is replaced by the first reserve page (same year and kind) that fetches.
Writes audit_pages.csv (the 60 audited pages, with replaced_page_id) next to sample_pages.csv.
"""
import csv, os, sys, time, urllib.request, urllib.error
UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}
src = sys.argv[1]; out = sys.argv[2]; mx = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
rows = list(csv.DictReader(open(src)))
os.makedirs(out, exist_ok=True)


def fetch(r):
    path = os.path.join(out, r["page_id"] + ".jpg")
    if os.path.exists(path):
        return True
    url = f"{r['iiif_base']}/full/!{mx},{mx}/0/default.jpg"
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as resp:
                data = resp.read()
            open(path, "wb").write(data)
            print(r["page_id"], len(data) // 1024, "KB", flush=True)
            time.sleep(1.0)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print(r["page_id"], "404", flush=True); time.sleep(1.0)
                return False
            print("  retry", k + 1, e, flush=True); time.sleep(5 * 2 ** k)
        except Exception as e:
            print("  retry", k + 1, e, flush=True); time.sleep(5 * 2 ** k)
    return False


audit, used = [], set()
for r in [x for x in rows if x["reserve"] == "0"]:
    if fetch(r):
        audit.append(dict(r, replaced_page_id="")); continue
    for res in [x for x in rows if x["reserve"] == "1" and x["year"] == r["year"] and x["kind"] == r["kind"]]:
        if res["page_id"] in used:
            continue
        used.add(res["page_id"])
        if fetch(res):
            audit.append(dict(res, replaced_page_id=r["page_id"])); break
    else:
        print("NO REPLACEMENT for", r["page_id"])
with open(os.path.join(os.path.dirname(src), "audit_pages.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(audit[0])); w.writeheader(); w.writerows(audit)
print(len(audit), "audit pages")
