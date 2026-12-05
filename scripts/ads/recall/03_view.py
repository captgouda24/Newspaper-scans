"""Helper for hand annotation: render a page (or a region of it) with a page-fraction grid.

python3 -I scripts/ads/recall/03_view.py PAGE.jpg OUT.jpg [X0 Y0 X1 Y1] [--boxes CSV PAGE_ID]
Region in page fractions (default whole page); output long side 1600 px; grid every 0.05 (labels every 0.1).
--boxes draws the boxes of CSV rows with that page_id (columns x0,y0,x1,y1; optional label) in red, for checking.
"""
import sys, csv
from PIL import Image, ImageDraw, ImageFont
Image.MAX_IMAGE_PIXELS = None
a = sys.argv[1:]
boxes = []
if "--boxes" in a:
    i = a.index("--boxes"); f, pid = a[i + 1], a[i + 2]; a = a[:i] + a[i + 3:]
    boxes = [r for r in csv.DictReader(open(f)) if r["page_id"] == pid]
src, out = a[0], a[1]
X0, Y0, X1, Y1 = map(float, a[2:6]) if len(a) >= 6 else (0, 0, 1, 1)
im = Image.open(src).convert("RGB"); W, H = im.size
crop = im.crop((int(X0 * W), int(Y0 * H), int(X1 * W), int(Y1 * H)))
s = 1600 / max(crop.size); crop = crop.resize((int(crop.size[0] * s), int(crop.size[1] * s)), Image.LANCZOS)
d = ImageDraw.Draw(crop); cw, ch = crop.size
F = ImageFont.load_default(size=22)
tx = lambda x: (x - X0) / (X1 - X0) * cw; ty = lambda y: (y - Y0) / (Y1 - Y0) * ch
for k in range(0, 21):
    v = k / 20; col = (0, 120, 255) if k % 2 == 0 else (150, 200, 255)
    if X0 <= v <= X1:
        d.line([(tx(v), 0), (tx(v), ch)], fill=col, width=1)
        if k % 2 == 0: d.text((tx(v) + 2, 2), f"{v:.1f}", fill=(255, 0, 255), font=F)
    if Y0 <= v <= Y1:
        d.line([(0, ty(v)), (cw, ty(v))], fill=col, width=1)
        if k % 2 == 0: d.text((2, ty(v) + 2), f"{v:.1f}", fill=(255, 0, 255), font=F)
for b in boxes:
    x0, y0, x1, y1 = (float(b[k]) for k in ("x0", "y0", "x1", "y1"))
    d.rectangle([tx(x0), ty(y0), tx(x1), ty(y1)], outline=(255, 0, 0), width=3)
    d.text((tx(x0) + 4, ty(y0) + 4), b.get("ad_no", b.get("label", ""))[:20], fill=(255, 0, 0), font=F)
crop.save(out, quality=85)
