"""Fetch one Sanborn sheet (or a region of it) from LoC IIIF.
Usage: python3 scripts/sanborn/00_fetch_sheet.py ITEM_PREVIEW_IIIF SHEET OUT.jpg [--region x,y,w,h] [--pct 100]
ITEM_PREVIEW_IIIF: the 'service:gmd:...:NNNNN_YYYY-0001' id from metadata Preview_url (sheet 1); SHEET replaces the last 4 digits.
loc.gov's front blocks curl's user agent; this uses python-urllib, which works. Prints width height."""
import sys, json, re, time, argparse, urllib.request
ap = argparse.ArgumentParser(); ap.add_argument("sid"); ap.add_argument("sheet", type=int); ap.add_argument("out")
ap.add_argument("--region", default="full"); ap.add_argument("--pct", default="100")
a = ap.parse_args()
sid = re.sub(r"-\d{4}$", f"-{a.sheet:04d}", a.sid.split("/full/")[0].replace("https://tile.loc.gov/image-services/iiif/", ""))
base = "https://tile.loc.gov/image-services/iiif/" + sid
H = {"User-Agent": "python-urllib/3"}
def get(u):
    for k in range(6):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=300).read()
        except Exception as e: err = e; time.sleep(5 * (k + 1))
    raise RuntimeError(f"{u}: {err}")
info = json.loads(get(base + "/info.json"))
size = "full" if a.pct == "100" else f"pct:{a.pct}"
open(a.out, "wb").write(get(f"{base}/{a.region}/{size}/0/default.jpg"))
print(info["width"], info["height"], base)
