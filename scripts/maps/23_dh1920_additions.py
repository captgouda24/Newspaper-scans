"""Rail added between 1911 and 1920 in the Donaldson-Hornbeck / Hornbeck-Rotemberg network database
(Component_6), measured as 1920 line length lying more than BUF m from both the DH 1911 layer and
Atack's InOpBy<=1911 lines. Output: data/national/dh1920_new_vs_1911.gpkg (new pieces), per-state
miles in output/maps/dh1920_additions_by_state.csv.
Usage: python scripts/maps/23_dh1920_additions.py DH_NETWORKCOMPONENTS_DIR ATACK_SHP STATES_SHP"""
import sys, geopandas as gpd, pandas as pd
from shapely.ops import unary_union
D, ATACK, STATES = sys.argv[1:4]
BUF = 1500
g11 = gpd.read_file(f"{D}/{'1910' if __import__('os').path.isdir(D+'/1910') else '1911'}/Component_6_1911.shp").to_crs(5070)
g20 = gpd.read_file(f"{D}/1920/Component_6_1920.shp").to_crs(5070)
at = gpd.read_file(ATACK).to_crs(5070)
yr = [c for c in at.columns if c.lower() == "inopby"][0]
at = at[pd.to_numeric(at[yr], errors="coerce") <= 1911]
old = pd.concat([g11.geometry, at.geometry])
buf = gpd.GeoDataFrame(geometry=old.buffer(BUF), crs=5070).dissolve()
new = gpd.overlay(g20[["geometry"]], buf, how="difference")
new = new.explode(index_parts=False)
new = new[new.length > 2000]   # ignore slivers < 2 km
new["miles"] = new.length / 1609.34
st = gpd.read_file(STATES).to_crs(5070)
nm = [c for c in st.columns if c.upper() in ("STUSPS", "STATE_ABBR", "STUSAB", "NAME")][0]
new = gpd.sjoin(new, st[[nm, "geometry"]], predicate="intersects", how="left").drop(columns="index_right")
new = new[~new.index.duplicated()]
new.to_file("data/national/dh1920_new_vs_1911.gpkg", driver="GPKG")
s = new.groupby(nm).miles.sum().sort_values(ascending=False).round(1)
s.to_csv("output/maps/dh1920_additions_by_state.csv")
print("1911 DH miles", round(g11.length.sum()/1609.34), "1920 DH miles", round(g20.length.sum()/1609.34))
print("1920 pieces >1.5km from any 1911 line:", len(new), "miles", round(new.miles.sum()))
print(s.head(25).to_string())
