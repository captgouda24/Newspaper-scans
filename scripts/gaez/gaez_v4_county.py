"""FAO GAEZ v4 crop suitability and attainable yield (1961-1990 CRU TS 3.2 baseline climate, rain-fed) averaged over
historical county versions (AHCB) for KS NE IA OH MI MO.

Source: public bucket gaez-v4-data (https://storage.googleapis.com/gaez-v4-data/data/res05/CRUTS32/Hist/6190{L,H}/...),
FAO/IIASA GAEZ v4, licence CC BY-NC-SA 3.0 IGO (GAEZ v4 Model Documentation). Our county means are derived data under the
same licence (attribution: FAO & IIASA, GAEZ v4).
Layers: sx = suitability index (0-10000), yl = attainable yield (kg DW/ha); L = low input, H = high input; r = rain-fed;
crops mze (maize), whe (wheat), oat (oats). Low-input rain-fed is the closest analogue to 1870-1920 farming.
Output: data/gaez/panel/county_gaez_v4.csv (id, version, gaez_<layer>_<crop>, n_cells)
Usage: python3 scripts/gaez/gaez_v4_county.py <download dir>
"""
import sys, os, urllib.request
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.mask import mask
from rasterio.windows import from_bounds

dl = sys.argv[1]; os.makedirs(dl, exist_ok=True)
BASE = "https://storage.googleapis.com/gaez-v4-data/data/res05/CRUTS32/Hist/"
LAYERS = [("6190L", "sxLr"), ("6190H", "sxHr"), ("6190L", "ylLr"), ("6190H", "ylHr")]
CROPS = ["mze", "whe", "oat"]
V = gpd.read_file("data/gaez/counties/ahcb_versions.gpkg").to_crs(4326)
bounds = V.total_bounds + np.array([-0.5, -0.5, 0.5, 0.5])
res = V[["id", "version"]].copy()
for folder, lay in LAYERS:
    for c in CROPS:
        name = f"{lay}_{c}.tif"; p = os.path.join(dl, f"{folder}_{name}")
        if not os.path.exists(p):
            urllib.request.urlretrieve(BASE + f"{folder}/{name}", p)
        with rasterio.open(p) as r:
            nod = r.nodata
            vals, ns = [], []
            for geom in V.geometry:
                try:
                    a, _ = mask(r, [geom], crop=True, all_touched=False, filled=False)
                except ValueError:
                    vals.append(np.nan); ns.append(0); continue
                a = a[0].compressed() if np.ma.isMaskedArray(a) else a[0].ravel()
                a = a[(a >= 0) & (a != nod)] if nod is not None else a[a >= 0]
                if a.size == 0:   # small county: no cell centre inside, use touched cells
                    a, _ = mask(r, [geom], crop=True, all_touched=True, filled=False)
                    a = a[0].compressed() if np.ma.isMaskedArray(a) else a[0].ravel()
                    a = a[(a >= 0) & (a != nod)] if nod is not None else a[a >= 0]
                vals.append(a.mean() if a.size else np.nan); ns.append(a.size)
        res[f"gaez_{lay}_{c}"] = vals
        res["n_cells"] = ns
        print(lay, c, np.nanmean(vals))
os.makedirs("data/gaez/panel", exist_ok=True)
res.to_csv("data/gaez/panel/county_gaez_v4.csv", index=False, float_format="%.1f")
