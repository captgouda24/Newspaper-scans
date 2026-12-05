"""Hand-check pack: sample buildings, write crops (polygon outline + 10-ft grid) and a review sheet.
Usage: python3 scripts/sanborn/30_handcheck_pack.py avoca IMG_DIR --n 32 --seed 7
IMG_DIR holds the crops used for segmentation: bd_<edition>.jpg (offset 2240,1440 within sheet 3)."""
import argparse, os, pandas as pd, numpy as np
from PIL import Image, ImageDraw
from shapely import wkt as W
ap = argparse.ArgumentParser(); ap.add_argument("town"); ap.add_argument("imgdir")
ap.add_argument("--n", type=int, default=32); ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--x0", type=int, default=2240); ap.add_argument("--y0", type=int, default=1440); ap.add_argument("--ppf", type=float, default=5.82)
a = ap.parse_args(); D = f"output/sanborn/{a.town}"; H = "output/sanborn/handcheck"; os.makedirs(H, exist_ok=True)
B = pd.read_csv(f"{D}/buildings.csv", dtype={"edition": str})
comm = B[B.use_class.isin(["retail", "services", "amusement", "auto", "hotel", "vacant"])]
auto = B[B.use_class == "auto"]
rest = B[~B.index.isin(comm.index)]
rng = np.random.default_rng(a.seed)
pick = list(auto.index) + list(rng.choice(comm.drop(auto.index).index, 20, replace=False)) + list(rng.choice(rest.index, a.n - 20 - len(auto), replace=False))
S = B.loc[pick].sort_values(["edition", "block", "fid"])
ims = {ed: Image.open(os.path.join(a.imgdir, f"bd_{ed}.jpg")).convert("RGB") for ed in S.edition.unique()}
rows = []
for _, x in S.iterrows():
    g = W.loads(x.polygon_wkt); minx, miny, maxx, maxy = g.bounds
    pad = 60; box = (int(minx - a.x0 - pad), int(miny - a.y0 - pad), int(maxx - a.x0 + pad), int(maxy - a.y0 + pad))
    c = ims[x.edition].crop(box); d = ImageDraw.Draw(c)
    pts = [(px - a.x0 - box[0], py - a.y0 - box[1]) for px, py in (g.exterior.coords if g.geom_type == "Polygon" else g.convex_hull.exterior.coords)]
    d.line(pts + [pts[0]], fill=(0, 90, 255), width=2)
    step = a.ppf * 10   # 10-ft ruler ticks along the top and left edges
    for k in range(int(c.width / step) + 1): d.line([(k * step, 0), (k * step, 12 if k % 5 else 24)], fill=(255, 0, 0), width=2)
    for k in range(int(c.height / step) + 1): d.line([(0, k * step), (12 if k % 5 else 24, k * step)], fill=(255, 0, 0), width=2)
    c = c.resize((c.width * 2, c.height * 2)) if max(c.size) < 500 else c
    fn = f"{x.edition}_b{x.block}_f{x.fid}.jpg"; c.save(os.path.join(H, fn), quality=85)
    rows.append(dict(crop=fn, building_id=x.building_id, edition=x.edition, block=x.block, address=x.address,
        use_raw=x.use_raw, use_class=x.use_class, material=x.material, cv_material=x.cv_material, stories=x.stories,
        footprint_sqft_cv=x.footprint_sqft, ok_use="", ok_material="", ok_stories="", hand_sqft="", reviewer_notes=""))
pd.DataFrame(rows).to_csv(f"{H}/handcheck_{a.town}.csv", index=False); print(len(rows), "crops ->", H)
