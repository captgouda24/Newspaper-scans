"""Cut a georeferenced map into overlapping tiles for vision shards; writes tile index CSV with lon/lat bounds.
Usage: python scripts/maps/06_make_tiles.py <image> <transform.json> <map_id> <x0> <y0> <ncols> <nrows> <outdir> [tw=1300 th=1000 step_x=1200 step_y=900]"""
import sys, os, pandas as pd
from PIL import Image
sys.path.insert(0, "scripts/maps"); from georef_apply import Georef
Image.MAX_IMAGE_PIXELS = None
img, tf, mid = sys.argv[1:4]; x0, y0, nc, nr = map(int, sys.argv[4:8]); out = sys.argv[8]
tw, th, sx, sy = (map(int, sys.argv[9:13]) if len(sys.argv) > 12 else (1300, 1000, 1200, 900))
im = Image.open(img); g = Georef(tf); os.makedirs(out, exist_ok=True); rows = []
for r in range(nr):
    for c in range(nc):
        x, y = x0 + c * sx, y0 + r * sy; tid = f"{mid}_r{r}c{c}"
        im.crop((x, y, x + tw, y + th)).save(f"{out}/{tid}.jpg", quality=92)
        lon, lat = g.pix2ll([x, x + tw, x, x + tw], [y, y, y + th, y + th])
        rows.append(dict(tile_id=tid, map_id=mid, x0=x, y0=y, x1=x + tw, y1=y + th,
                         lon_min=min(lon), lon_max=max(lon), lat_min=min(lat), lat_max=max(lat)))
pd.DataFrame(rows).to_csv(f"{out}/{mid}_tiles.csv", index=False); print(len(rows), "tiles")
