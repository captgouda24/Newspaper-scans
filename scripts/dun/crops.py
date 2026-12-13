#!/usr/bin/env python3
"""Make transcription crops for one LoC Dun Reference Book image (a two-page microfilm spread, 1900-1924).
Usage: python3 scripts/dun/crops.py <loc_id e.g. jan1910v167p1> <image number e.g. 300> <outdir>
Fetches the spread at 50% via IIIF to find the two printed pages and columns, then fetches every crop at full resolution;
splits splits each into 5 equal columns
(Dun's 1900s layout) and each column into 3 overlapping vertical segments. Writes
<outdir>/<id>_<img>_{L,R}_c{1..5}_s{1..3}.jpg and crops.json with the full-resolution IIIF region of each crop.
No paid services; only tile.loc.gov."""
import io, json, sys, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
ident, img, out = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
base = f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{ident}:{img:04d}"
im = Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(base + "/full/pct:50/0/default.jpg", headers={"User-Agent": "newspaper-scans-dun/0.1"}), timeout=120).read())).convert("L")
a = np.asarray(im).astype(float); H, W = a.shape
# adaptive ink threshold: reels differ in paper brightness and ink density (e.g. 1905 paper ~230, 1910 ~200)
_mid = a[int(H * .15):int(H * .85), int(W * .05):int(W * .95)]
_paper = np.percentile(_mid, 50); _dark = np.percentile(_mid, 2)
INK = _paper - 0.45 * (_paper - _dark)
ink = (a < INK)
def span(mask_1d, thr):
    idx = np.where(mask_1d > thr)[0]; return (int(idx[0]), int(idx[-1])) if len(idx) else None
meta = []
MIN_COL_PX = 360   # at 50%: below this column width (1918-24 reels ~310px; 1900-17 ~400px), crops are written at full resolution
for side, (x0, x1) in (("L", (0, W // 2)), ("R", (W // 2, W))):
    # restrict to paper: smooth brightness, paper is light; the film border is near-black
    from PIL import ImageFilter
    blur = np.asarray(im.crop((x0, 0, x1, H)).filter(ImageFilter.BoxBlur(40))).astype(float)
    paper = blur > 0.6 * _paper   # adaptive: film border is near-black, paper is bright relative to this reel
    pr = span(paper.mean(1), 0.5); pc = span(paper.mean(0), 0.5)
    if not pr or not pc: continue
    sub = ink[:, x0:x1].copy(); sub[~paper] = False
    m = 30; sub[:pr[0] + m] = False; sub[pr[1] - m:] = False; sub[:, :pc[0] + m] = False; sub[:, pc[1] - m:] = False
    # text rows/cols: dense small print gives ink fraction well above the background speckle
    rows = np.convolve(sub.mean(1), np.ones(25) / 25, "same"); cols = np.convolve(sub.mean(0), np.ones(25) / 25, "same")
    ys = span(rows, 0.04)
    # horizontal extent: ignore narrow ink runs (page-edge lines, binding shadow); text columns are ~400px wide at 50%
    on = cols > 0.04; runs = []; st = None
    for x, v in enumerate(list(on) + [False]):
        if v and st is None: st = x
        if not v and st is not None: runs.append((st, x - 1)); st = None
    merged = []
    for r in runs:   # the margin trade-symbol strip sits ~60px left of the names: merge runs closer than 70px
        if merged and r[0] - merged[-1][1] < 70: merged[-1] = (merged[-1][0], r[1])
        else: merged.append(r)
    runs = [r for r in merged if r[1] - r[0] >= 80]
    xs = (runs[0][0], runs[-1][1]) if runs else None
    if not ys or not xs: continue
    top, bot = ys; left, right = xs[0] + x0, xs[1] + x0
    print(side, "text box (50% px):", left, top, right, bot, "ink<", int(INK))
    if (right - left) < 0.25 * W or (bot - top) < 0.4 * H: continue   # map, blank, or title page: skip
    cw = (right - left) / 5; sh = (bot - top) / 3
    for c in range(5):
        cx0 = int(left + c * cw - 0.06 * cw); cx1 = int(left + (c + 1) * cw + 0.06 * cw)
        for s in range(3):
            sy0 = int(top + s * sh - 0.04 * sh); sy1 = int(top + (s + 1) * sh + 0.04 * sh)
            cx0c, cx1c, sy0c, sy1c = max(cx0, 0), min(cx1, W), max(sy0, 0), min(sy1, H)
            name = f"{ident}_{img:04d}_{side}_c{c+1}_s{s+1}.jpg"
            if True:
                # always full resolution (2026-12-06): at 50% the model misread clean ratings ("H 3" as "H 4", "H" as
                # "K") on the 1910 gold page; full-resolution crops scored 100% on names, ratings and towns
                # (notes/efficiency.md sections 25-26). Earlier, only narrow (1918-24) columns were fetched in full.
                import time; time.sleep(0.4)   # tile.loc.gov allows about 150 requests/min
                u = f"{base}/{2*cx0c},{2*sy0c},{2*(cx1c-cx0c)},{2*(sy1c-sy0c)}/full/0/default.jpg"
                for _a in range(4):
                    try:
                        Image.open(io.BytesIO(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "newspaper-scans-dun/0.1"}), timeout=120).read())).convert("L").save(out / name, quality=90); break
                    except Exception:
                        if _a == 3: raise
                        import time; time.sleep(3 * (_a + 1))
            meta.append(dict(file=name, side=side, column=c + 1, segment=s + 1,
                             iiif_full_res=f"{base}/{2*cx0c},{2*sy0c},{2*(cx1c-cx0c)},{2*(sy1c-sy0c)}/full/0/default.jpg"))
json.dump(meta, open(out / f"{ident}_{img:04d}_crops.json", "w"), indent=1)
print(len(meta), "crops ->", out)
