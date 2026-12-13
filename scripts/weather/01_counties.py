"""Historical (and modern) county geography for the weather panels, from the Newberry Library Atlas of Historical
County Boundaries, national generalised file (US_AtlasHCB_Counties_Gen001.zip, CC BY-NC-SA 2.5, cite the Newberry).

Outputs (data/weather/geo/):
  ahcb_versions.parquet   GeoParquet, one row per county version alive on 1 June of any year 1800-1922, plus the
                          versions current on 2000-12-31 (`modern`=1), EPSG:5070, simplified 250 m.
                          Columns: vid (= ID|VERSION), id, version, name, state_terr, fips, cnty_type, start_n, end_n,
                          area_sqkm, cx, cy (EPSG:5070 centroid, m), lon, lat (centroid), modern.
  ahcb_county_year.parquet  year, vid, id, version, state_terr, fips, cnty_type  (status on 1 June, 1800-1922)
Usage: python3 scripts/weather/01_counties.py <path to US_HistCounties_Gen001.shp>
"""
import sys
import geopandas as gpd, pandas as pd, numpy as np

g = gpd.read_file(sys.argv[1])
g = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
g = g.to_crs(5070)
g["geometry"] = g.geometry.buffer(0)
g["vid"] = g.ID + "|" + g.VERSION.astype(int).astype(str)
rows = []
for y in range(1800, 1923):
    d = y * 10000 + 601
    s = g[(g.START_N <= d) & (g.END_N >= d)]
    rows.append(pd.DataFrame({"year": y, "vid": s.vid.values, "id": s.ID.values, "version": s.VERSION.astype(int).values,
                              "state_terr": s.STATE_TERR.values, "fips": s.FIPS.values, "cnty_type": s.CNTY_TYPE.values}))
cy = pd.concat(rows, ignore_index=True)
modern = set(g.loc[g.END_N >= 20001231, "vid"])
keep = set(cy.vid) | modern
V = g[g.vid.isin(keep)].copy()
V["modern"] = V.vid.isin(modern).astype(int)
V["area_sqkm"] = V.geometry.area / 1e6
c = V.geometry.representative_point()
V["cx"], V["cy"] = c.x, c.y
ll = gpd.GeoSeries(c, crs=5070).to_crs(4326)
V["lon"], V["lat"] = ll.x, ll.y
V["geometry"] = V.geometry.simplify(250)
V = V.rename(columns={"ID": "id", "VERSION": "version", "NAME": "name", "STATE_TERR": "state_terr", "FIPS": "fips",
                      "CNTY_TYPE": "cnty_type", "START_N": "start_n", "END_N": "end_n"})
V["version"] = V.version.astype(int)
V = V[["vid", "id", "version", "name", "state_terr", "fips", "cnty_type", "start_n", "end_n", "area_sqkm", "cx", "cy",
       "lon", "lat", "modern", "geometry"]].reset_index(drop=True)
V.to_parquet("data/weather/geo/ahcb_versions.parquet", compression="zstd")
cy.to_parquet("data/weather/geo/ahcb_county_year.parquet", compression="zstd", index=False)
print("versions kept", len(V), "modern", V.modern.sum(), "county-years", len(cy))
print(cy.groupby(cy.year // 10 * 10).vid.nunique().to_string())
print(cy.cnty_type.value_counts().to_string())
