"""Cut a segmentation run's annotated image into overlapping reading tiles and list the footprint ids on each.
Usage: python3 scripts/sanborn/12_tiles.py SEGDIR [--w 2000 --h 1300 --overlap 150]
Writes SEGDIR/tiles/tile_rRcC.jpg and SEGDIR/tiles/index.json {tile: [fids whose centre lies in the tile core]}."""
import json, os, argparse
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
ap = argparse.ArgumentParser(); ap.add_argument("seg"); ap.add_argument("--w", type=int, default=2000); ap.add_argument("--h", type=int, default=1300); ap.add_argument("--overlap", type=int, default=150)
a = ap.parse_args(); im = Image.open(os.path.join(a.seg, "annotated.jpg")); J = json.load(open(os.path.join(a.seg, "footprints.json")))
ox, oy = J["offset"]; os.makedirs(os.path.join(a.seg, "tiles"), exist_ok=True); idx = {}
for r, y in enumerate(range(0, im.height, a.h)):
    for c, x in enumerate(range(0, im.width, a.w)):
        box = (max(0, x - a.overlap), max(0, y - a.overlap), min(im.width, x + a.w + a.overlap), min(im.height, y + a.h + a.overlap))
        f = [p["fid"] for p in J["footprints"] if x <= p["bbox"][0] - ox + p["bbox"][2] / 2 < x + a.w and y <= p["bbox"][1] - oy + p["bbox"][3] / 2 < y + a.h]
        if not f: continue
        n = f"tile_r{r}c{c}.jpg"; im.crop(box).save(os.path.join(a.seg, "tiles", n), quality=88); idx[n] = dict(box=box, fids=f)
json.dump(idx, open(os.path.join(a.seg, "tiles", "index.json"), "w"), indent=0)
print({k: len(v["fids"]) for k, v in idx.items()})
