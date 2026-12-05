"""Build a town gazetteer for a region from USGS GNIS (2021-08-25 archive, includes historical places).
Usage: python scripts/maps/01_gazetteer.py <center lat> <center lon> <radius mi> <STATE codes...>
Writes data/maps/gazetteer_gnis_<tag>.csv (populated places within radius). Raw state files are
re-downloadable (URLs + sha256 in data/MANIFEST.md); only the regional extract is committed."""
import sys, os, io, hashlib, urllib.request
import pandas as pd
sys.path.insert(0, "scripts"); from common import haversine_mi
lat0, lon0, rad = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]); states = sys.argv[4:]
URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Archive/MainDomestic/{}_Features_20210825.txt"
raw = os.environ.get("RAWDIR", "/tmp/gnis"); os.makedirs(raw, exist_ok=True)
out = []
for st in states:
    fn = f"{raw}/{st}_Features_20210825.txt"
    if not os.path.exists(fn): urllib.request.urlretrieve(URL.format(st), fn)
    print(st, hashlib.sha256(open(fn, "rb").read()).hexdigest()[:16], os.path.getsize(fn))
    d = pd.read_csv(fn, sep="|", dtype=str, encoding="utf-8")
    d = d[d.FEATURE_CLASS == "Populated Place"]
    out.append(d)
d = pd.concat(out)
d["lat"] = pd.to_numeric(d.PRIM_LAT_DEC); d["lon"] = pd.to_numeric(d.PRIM_LONG_DEC)
d = d[(d.lat != 0)]
d["dist_center_mi"] = haversine_mi(lat0, lon0, d.lat.values, d.lon.values).round(1)
d = d[d.dist_center_mi <= rad]
d = d[["FEATURE_ID", "FEATURE_NAME", "STATE_ALPHA", "COUNTY_NAME", "lat", "lon", "dist_center_mi"]]
d.columns = ["gnis_id", "name", "state", "county", "lat", "lon", "dist_center_mi"]
tag = os.environ.get("TAG", "region")
os.makedirs("data/maps", exist_ok=True)
d.sort_values("dist_center_mi").to_csv(f"data/maps/gazetteer_gnis_{tag}.csv", index=False)
print(len(d), "populated places")
