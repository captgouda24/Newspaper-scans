#!/usr/bin/env python3
"""prep.py <holdout.jsonl> <crops root> <out root>: image variants for the speed/accuracy test."""
import json, sys, os
import numpy as np
from PIL import Image
recs = [json.loads(l) for l in open(sys.argv[1])]; root, out = sys.argv[2], sys.argv[3]
def cut_rows(im, k):
    """k-1 cut rows near the even split points, each at the row with least ink (between text lines)."""
    g = 255 - np.asarray(im.convert("L"), dtype=np.float32); prof = g.sum(1)
    prof = np.convolve(prof, np.ones(5) / 5, mode="same"); H = im.height; cuts = []
    for i in range(1, k):
        c = H * i // k; w = int(H * 0.06); lo, hi = max(1, c - w), min(H - 1, c + w)
        cuts.append(lo + int(np.argmin(prof[lo:hi])))
    return cuts
for r in recs:
    name = os.path.basename(r["image"])[:-4]; im = Image.open(os.path.join(root, r["image"])).convert("RGB")
    for tag, s in (("full", 1.0), ("s85", .85), ("s70", .70), ("s55", .55)):
        os.makedirs(f"{out}/{tag}", exist_ok=True)
        (im if s == 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)).save(f"{out}/{tag}/{name}.jpg", quality=93)
    for k, tag in ((2, "half"), (3, "third")):
        os.makedirs(f"{out}/{tag}", exist_ok=True); ys = [0] + cut_rows(im, k) + [im.height]
        for i in range(k): im.crop((0, ys[i], im.width, ys[i + 1])).save(f"{out}/{tag}/{name}__{i}.jpg", quality=93)
print(len(recs), "crops")
