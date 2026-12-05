"""Download a full-resolution image from a IIIF Image API 2 service by stitching tiles.
Usage: python scripts/maps/03_fetch_iiif.py <iiif service base url> <out.jpg> [tile=1536]"""
import sys, io, json, time, urllib.request
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
base, out = sys.argv[1], sys.argv[2]; T = int(sys.argv[3]) if len(sys.argv) > 3 else 1536
info = json.load(urllib.request.urlopen(base + "/info.json", timeout=60))
W, H = info["width"], info["height"]; im = Image.new("RGB", (W, H))
for y in range(0, H, T):
    for x in range(0, W, T):
        w, h = min(T, W - x), min(T, H - y)
        for k in range(4):
            try:
                b = urllib.request.urlopen(f"{base}/{x},{y},{w},{h}/full/0/default.jpg", timeout=120).read(); break
            except Exception as e: time.sleep(5 * (k + 1))
        im.paste(Image.open(io.BytesIO(b)).convert("RGB"), (x, y))
im.save(out, quality=92); print(W, H, out)
