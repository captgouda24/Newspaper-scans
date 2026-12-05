"""National town gazetteer: USGS GNIS populated places (2021-08-25 archive), contiguous US + DC.
Usage: python scripts/maps/21_national_gazetteer.py <dir with ST_Features_20210825.txt> data/national/gazetteer_gnis_us.csv.gz"""
import sys, glob, pandas as pd
EXCL = {"AK", "HI", "AS", "GU", "MP", "PR", "VI", "UM", "FM", "MH", "PW"}
parts = []
for f in sorted(glob.glob(sys.argv[1] + "/*_Features_20210825.txt")):
    st = f.split("/")[-1][:2]
    if st in EXCL: continue
    d = pd.read_csv(f, sep="|", dtype=str, encoding="utf-8", on_bad_lines="skip")
    d = d[d.FEATURE_CLASS == "Populated Place"]
    parts.append(d[["FEATURE_ID", "FEATURE_NAME", "STATE_ALPHA", "COUNTY_NAME", "STATE_NUMERIC", "COUNTY_NUMERIC", "PRIM_LAT_DEC", "PRIM_LONG_DEC"]])
G = pd.concat(parts); G.columns = ["gnis_id", "name", "state", "county", "state_fips", "county_fips", "lat", "lon"]
G["lat"] = pd.to_numeric(G.lat); G["lon"] = pd.to_numeric(G.lon); G = G[(G.lat != 0) & G.lat.notna()]
G["county_fips5"] = G.state_fips.str.zfill(2) + G.county_fips.str.zfill(3)
G.drop(columns=["state_fips", "county_fips"]).to_csv(sys.argv[2], index=False, compression="gzip")
print(len(G), "populated places;", G.state.nunique(), "states")
