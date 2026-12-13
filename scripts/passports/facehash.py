"""Tiny appearance signature per face crop (24x24 greyscale, mean/std-normalised) so that assemble.py can spot
the same glued photo seen again on a later frame (a description page re-filmed under a short attachment) and
stop it from being assigned to the next application.  usage: python3 facehash.py ROLL OUTDIR
writes data/passports/rolls/RRRR_facehash.json.gz  {crop_name: [576 int8 values]}"""
import gzip, json, os, sys

import numpy as np
from PIL import Image

roll, out = sys.argv[1], sys.argv[2]
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "passports", "rolls")
res = {}
for f in sorted(os.listdir(os.path.join(out, "faces"))):
    im = Image.open(os.path.join(out, "faces", f)).convert("L")
    w, h = im.size  # crop has margins: take the central face box
    im = im.crop((int(w * .25), int(h * .3), int(w * .75), int(h * .8))).resize((24, 24))
    a = np.asarray(im, dtype=np.float32)
    a = (a - a.mean()) / (a.std() + 1e-6)
    res[f] = np.clip(np.round(a * 32), -127, 127).astype(int).ravel().tolist()
with gzip.open(os.path.join(D, f"{roll}_facehash.json.gz"), "wt") as fh:
    json.dump(res, fh)
print(roll, len(res))
