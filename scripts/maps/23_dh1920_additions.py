"""Rail added between 1911 and 1920 in the Donaldson-Hornbeck / Hornbeck-Rotemberg network database
(Component_6), measured against the DH 1911 layer and Atack's InOpBy<=1911 lines.
Method: sample points every 250 m along each 1920 line; a point is "new" if it lies more than BUF m from every
point sampled (every 250 m) along the 1911 lines. A 1920 line piece is new if >= 80% of its points are new.
Output: data/national/dh1920_new_vs_1911.gpkg (new pieces, with state) and output/maps/dh1920_additions_by_state.csv.
Usage: python scripts/maps/23_dh1920_additions.py DH_NETWORKCOMPONENTS_DIR ATACK_SHP STATES_SHP"""
import sys, os, numpy as np, pandas as pd, geopandas as gpd, shapely
from scipy.spatial import cKDTree
D, ATACK, STATES = sys.argv[1:4]; BUF, STEP = 1500, 250
d11 = f"{D}/1910" if os.path.isdir(f"{D}/1910") else f"{D}/1911"
g11 = gpd.read_file(f"{d11}/Component_6_1911.shp").to_crs(5070)
g20 = gpd.read_file(f"{D}/1920/Component_6_1920.shp").to_crs(5070).explode(index_parts=False).reset_index(drop=True)
at = gpd.read_file(ATACK).to_crs(5070)
yc = [c for c in at.columns if c.lower() == "inopby"][0]
at = at[pd.to_numeric(at[yc], errors="coerce") <= 1911]
def sample(geoms):
    pts = []
    for g in geoms:
        if g is None or g.is_empty: continue
        n = max(2, int(g.length // STEP) + 1)
        pts.append(shapely.get_coordinates(shapely.line_interpolate_point(g, np.linspace(0, g.length, n))))
    return np.vstack(pts)
old = cKDTree(sample(list(g11.geometry.explode()) + list(at.geometry.explode())))
share = []
for g in g20.geometry:
    p = sample([g]); d, _ = old.query(p, distance_upper_bound=BUF); share.append(float(np.mean(~np.isfinite(d))))
g20["new_share"] = share; g20["miles"] = g20.length / 1609.344
new = g20[(g20.new_share >= 0.8) & (g20.length > 1000)].copy()
st = gpd.read_file(STATES).to_crs(5070)
new["state"] = gpd.sjoin(gpd.GeoDataFrame(geometry=new.geometry.representative_point(), crs=5070), st[["STUSPS", "geometry"]], how="left").STUSPS.values
new.to_file("data/national/dh1920_new_vs_1911.gpkg", driver="GPKG")
s = new.groupby("state").miles.sum().sort_values(ascending=False).round(1)
s.to_csv("output/maps/dh1920_additions_by_state.csv")
print("DH1911 mi", round(g11.length.sum()/1609.344), "DH1920 mi", round(g20.miles.sum()), "new pieces", len(new), "new mi", round(new.miles.sum()))
print(s.head(20).to_string())
