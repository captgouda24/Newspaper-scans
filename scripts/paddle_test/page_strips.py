"""Cut full page images into vertical strips at column gutters, for full-page Paddle OCR (screening test).

python3 scripts/paddle_test/page_strips.py LONG_SIDE PAGE.jpg ...  -> PAGE_strip<k>.jpg next to each page
The page is scaled to LONG_SIDE px, then cut at the emptiest pixel columns near every STRIP_W px (about two newspaper
columns), so no printed line is split. paddle_ocr.py then bands each strip to its pixel budget.
"""
import sys
import numpy as np
from PIL import Image

STRIP_W = 650
L = int(sys.argv[1])
for p in sys.argv[2:]:
    im = Image.open(p).convert("RGB")
    s = L / max(im.size)
    if s < 1:
        im = im.resize((round(im.size[0] * s), round(im.size[1] * s)), Image.Resampling.LANCZOS)
    w, h = im.size
    ink = (255 - np.asarray(im.convert("L"), dtype=np.float32))[int(h * 0.1):int(h * 0.95)].mean(axis=0)
    n = max(1, round(w / STRIP_W))
    cuts, x = [0], 0
    for k in range(1, n):
        t = k * w // n
        lo, hi = max(x + 100, t - w // (5 * n)), min(w - 100, t + w // (5 * n))
        x = lo + int(np.argmin(np.convolve(ink, np.ones(9) / 9, "same")[lo:hi]))
        cuts.append(x)
    cuts.append(w)
    for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
        im.crop((a, 0, b, h)).save(p[:-4] + f"_strip{k}.jpg", quality=92)
    print(p, im.size, n, "strips")
