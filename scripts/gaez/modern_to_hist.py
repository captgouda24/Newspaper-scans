"""Area crosswalk modern counties -> historical county versions (AHCB), and modern-county measures moved onto
historical counties.

Modern counties = AHCB versions current at 2000-12-31 (same FIPS as nClimDiv / SSURGO survey areas).
Outputs (data/gaez/counties/): xwalk_modern_hist.csv (id, version, modern_fips, share_of_hist_area, share_of_modern_area)
Usage: python3 scripts/gaez/modern_to_hist.py <ahcb dir>
"""
import sys, glob
import pandas as pd, geopandas as gpd

STATES = ["KS", "NE", "IA", "OH", "MI", "MO"]
src = sys.argv[1]
mods = []
for st in STATES:
    g = gpd.read_file(glob.glob(f"{src}/{st}/{st}_AtlasHCB/{st}_Historical_Counties/*.shp")[0])
    g = g[(g.STATE == st) & (g.START_N <= 20001231) & (g.END_N >= 20001231)].to_crs(5070)
    mods.append(g[["FIPS", "NAME", "geometry"]])
M = gpd.GeoDataFrame(pd.concat(mods), crs=5070).rename(columns={"FIPS": "modern_fips", "NAME": "modern_name"})
M["geometry"] = M.geometry.simplify(50)
M["m_area"] = M.area
V = gpd.read_file("data/gaez/counties/ahcb_versions.gpkg")
V["h_area"] = V.area
x = gpd.overlay(V[["id", "version", "h_area", "geometry"]], M, how="intersection", keep_geom_type=True)
x["a"] = x.area
x["share_of_hist"] = x.a / x.h_area
x["share_of_modern"] = x.a / x.m_area
x = x[x.share_of_hist > 0.001]
out = x[["id", "version", "modern_fips", "modern_name", "share_of_hist", "share_of_modern"]]
out.to_csv("data/gaez/counties/xwalk_modern_hist.csv", index=False, float_format="%.5f")
cov = out.groupby(["id", "version"]).share_of_hist.sum()
print(len(out), "pairs;", len(cov), "versions; hist area covered: min %.3f median %.3f" % (cov.min(), cov.median()))
print(cov[cov < 0.95])
