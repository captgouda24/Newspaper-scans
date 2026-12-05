"""Download a full-resolution image from a IIIF Image API 2 service by stitching tiles.
Usage: python scripts/maps/03_fetch_iiif.py <iiif service base url> <out.jpg> [tile=1536]"""
import sys, io, json, time, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (academic research; historical maps)"}
get = lambda u, t: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t)
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
base, out = sys.argv[1], sys.argv[2]; T = int(sys.argv[3]) if len(sys.argv) > 3 else 1536
info = json.load(get(base + "/info.json", 60))
W, H = info["width"], info["height"]; im = Image.new("RGB", (W, H))
# never request tiles larger than the server's tile size: some servers (e.g. Rumsey/LUNA, 1536 px) silently
# return a downscaled image for larger regions, which leaves black strips and distorts the stitch
T = min(T, *[t.get("width", T) for t in info.get("tiles", [])]) if info.get("tiles") else T
for y in range(0, H, T):
    for x in range(0, W, T):
        w, h = min(T, W - x), min(T, H - y)
        for k in range(8):
            try:
                b = get(f"{base}/{x},{y},{w},{h}/full/0/default.jpg", 120).read()
                t = Image.open(io.BytesIO(b)).convert("RGB")
                if t.size != (w, h): raise ValueError(f"tile {x},{y} returned {t.size}, expected {(w, h)}")
                break
            except Exception as e:
                if k == 7: raise
                time.sleep(5 * (k + 1))
        im.paste(t, (x, y))
im.save(out, quality=92); print(W, H, out)
