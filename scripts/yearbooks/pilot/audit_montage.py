#!/usr/bin/env python3
"""Stack audit contact sheets 3 per image (audit/montage/mNN.jpg) for hand classification."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE
import os
sub = os.environ.get("SHEETS", "sheets")
sheets = sorted((CACHE / "audit" / sub).glob("*.jpg"))
lo, hi = int(sys.argv[1]), int(sys.argv[2])
sel = [s for s in sheets if lo <= int(s.name[:3]) < hi]
for k in range(0, len(sel), 3):
    grp = sel[k:k + 3]
    ims = [Image.open(s) for s in grp]
    m = Image.new("RGB", (1240, sum(i.size[1] + 22 for i in ims)), "white")
    y = 0; d = ImageDraw.Draw(m)
    for s, im in zip(grp, ims):
        d.rectangle([0, y, 1240, y + 20], fill="yellow"); d.text((4, y + 4), s.stem, fill="black")
        m.paste(im, (0, y + 22)); y += im.size[1] + 22
    out = CACHE / "audit" / "montage" / f"{sub}_{grp[0].stem[:3]}.jpg"
    m.save(out, quality=80); print(out)
