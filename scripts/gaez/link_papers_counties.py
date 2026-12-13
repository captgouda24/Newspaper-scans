"""Link newspapers (lccn) -> town -> historical county (AHCB version alive on 1 June of each year 1870-1925).

Inputs: data/dun_near/paper_towns.csv (branch claude/dun-near-papers; pass its path), data/gaez/counties/*.
Output: data/gaez/link/lccn_county_year.csv: lccn, town_key, town, town_state, lat, lon, year, county_id,
  county_version, county_name, county_fips (AHCB FIPS = the county's later/modern FIPS where one exists),
  in_state (county state equals the town's state). Only towns in KS NE IA OH MI MO.
Usage: python3 scripts/gaez/link_papers_counties.py <paper_towns.csv>
"""
import sys, os
import pandas as pd, geopandas as gpd

STATES = ["KS", "NE", "IA", "OH", "MI", "MO"]
t = pd.read_csv(sys.argv[1], dtype=str)
t = t[t.state.isin(STATES) & t.lat.notna()].copy()
t["lat"] = t.lat.astype(float); t["lon"] = t.lon.astype(float)
pts = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t.lon, t.lat), crs=4326).to_crs(5070)
V = gpd.read_file("data/gaez/counties/ahcb_versions.gpkg")
cy = pd.read_csv("data/gaez/counties/county_year.csv", dtype={"fips": str})
j = gpd.sjoin(pts, V[["id", "version", "state", "geometry"]].rename(columns={"state": "cstate"}), how="left", predicate="within")
# towns falling just outside any polygon (coast/river edges, simplification): nearest polygon within 5 km
miss = j[j.id.isna()].drop(columns=["id", "version", "cstate", "index_right"])
if len(miss):
    near = gpd.sjoin_nearest(miss, V[["id", "version", "state", "geometry"]].rename(columns={"state": "cstate"}),
                             how="left", max_distance=5000)
    j = pd.concat([j[j.id.notna()], near])
j = j.drop(columns="geometry").merge(cy, left_on=["id", "version"], right_on=["id", "version"], how="inner")
j = j[j.cstate == j.state_y] if "state_y" in j else j
rows = []
for r in j.itertuples():
    for l in str(r.lccns).split():
        rows.append((l, r.town_key, r.name_x, r.state_x, r.lat, r.lon, r.year, r.id, r.version, r.name_y, r.fips))
out = pd.DataFrame(rows, columns=["lccn", "town_key", "town", "town_state", "lat", "lon", "year", "county_id",
                                  "county_version", "county_name", "county_fips"])
out["in_state"] = out.county_id.str[:2].str.upper() == out.town_state
out = out.sort_values(["lccn", "year", "town_key"]).drop_duplicates()
os.makedirs("data/gaez/link", exist_ok=True)
out.to_csv("data/gaez/link/lccn_county_year.csv.gz", index=False)
print(len(t), "towns;", out.town_key.nunique(), "linked;", out.lccn.nunique(), "lccns;", (~out.in_state).sum(), "rows out of state")
print("towns unlinked:", sorted(set(t.town_key) - set(out.town_key))[:30])
