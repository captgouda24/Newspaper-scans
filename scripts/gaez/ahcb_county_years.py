"""Historical county polygons for KS NE IA OH MI MO, 1870-1922, from the Newberry Atlas of Historical County
Boundaries (AHCB; https://publications.newberry.org/ahcb/, free reuse with citation).

Outputs (data/gaez/counties/):
  ahcb_versions.gpkg   one polygon per county version (ID, VERSION) alive at any 1 June 1870-1922, EPSG:5070
  county_year.csv      year, state, id, version, name, fips, area_sqkm, cnty_type  (status on 1 June of each year)
Usage: python3 scripts/gaez/ahcb_county_years.py <dir with {ST}_AtlasHCB.zip unzipped as {ST}/>
"""
import sys, os, glob
import geopandas as gpd, pandas as pd

STATES = ["KS", "NE", "IA", "OH", "MI", "MO"]
YEARS = range(1870, 1923)
src = sys.argv[1]
out = "data/gaez/counties"
os.makedirs(out, exist_ok=True)
rows, vers = [], []
for st in STATES:
    shp = glob.glob(f"{src}/{st}/{st}_AtlasHCB/{st}_Historical_Counties/*.shp")[0]
    g = gpd.read_file(shp)
    g = g[g.STATE == st].to_crs(5070)
    keep = set()
    for y in YEARS:
        d = y * 10000 + 601
        s = g[(g.START_N <= d) & (g.END_N >= d)]
        for r in s.itertuples():
            rows.append((y, st, r.ID, r.VERSION, r.NAME, r.FIPS, r.geometry.area / 1e6, r.CNTY_TYPE))
            keep.add((r.ID, r.VERSION))
    v = g[[ (i, ver) in keep for i, ver in zip(g.ID, g.VERSION)]]
    vers.append(v[["ID", "VERSION", "STATE", "NAME", "FIPS", "START_N", "END_N", "CNTY_TYPE", "CHANGE", "geometry"]])
    print(st, len(v), "versions")
cy = pd.DataFrame(rows, columns=["year", "state", "id", "version", "name", "fips", "area_sqkm", "cnty_type"])
cy.to_csv(f"{out}/county_year.csv", index=False, float_format="%.1f")
V = pd.concat(vers)
V.columns = [c.lower() if c != "geometry" else c for c in V.columns]
V = gpd.GeoDataFrame(V, geometry="geometry", crs=5070)
V["geometry"] = V.geometry.simplify(50)   # 50 m tolerance, keeps the file small; fine for county zonal means
V.to_file(f"{out}/ahcb_versions.gpkg", driver="GPKG")
print(cy.groupby(["state"]).year.agg(["min", "max"]), cy.groupby(["year", "state"]).size().unstack().loc[[1870, 1880, 1890, 1900, 1910, 1920]])
