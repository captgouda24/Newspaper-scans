"""Inverse-distance interpolation of GHCN-D (+ GHCN-M v4 where GHCN-D lacks the station-year) station-year measures to AHCB county versions, 1850-1922.

For each year and measure, stations with a valid value that year are used; each county version alive on 1 June
(plus modern versions) gets the 1/d^2-weighted mean (d floored at 5 km, d to the county representative point) of
the up to 8 nearest stations within 200 km. No elevation/lapse-rate adjustment. Quality flags per measure group
(p = gs_ppt, j = jja_ppt, w = win_ppt, t = gs_tmean [daily or GHCN-M TAVG], d = daily-only tmax/tmin/degree days, wt = win_tmean): n stations used, n within 50 km, nearest distance (km).
Output: data/weather/ghcnd/county_year_ghcnd_idw.parquet
Usage: python3 scripts/weather/08_ghcnd_county.py
"""
import numpy as np, pandas as pd, geopandas as gpd
from scipy.spatial import cKDTree
from pyproj import Transformer

K, RMAX, DMIN = 8, 200_000, 5_000
V = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
CY = pd.read_parquet("data/weather/geo/ahcb_county_year.parquet")
SY = pd.read_parquet("data/weather/ghcnd/station_year.parquet").set_index(["sid", "year"])
# GHCN-M v4 fills station-years (ppt, mean temperature) that GHCN-D lacks; same 11-character station ids
SM = pd.read_parquet("data/weather/ghcnm/station_year_ghcnm.parquet").set_index(["sid", "year"])
SY = SY.combine_first(SM[[c for c in SM.columns]]).reset_index()
ST = pd.concat([pd.read_csv("data/weather/ghcnd/stations_pre1923.csv"), pd.read_csv("data/weather/ghcnm/stations_ghcnm.csv")]).drop_duplicates("sid").set_index("sid")
tr = Transformer.from_crs(4326, 5070, always_xy=True)
ST["x"], ST["y"] = tr.transform(ST.lon.values, ST.lat.values)
SY = SY.join(ST[["x", "y"]], on="sid")
Vi = V.set_index("vid")
modern = list(V.vid[V.modern == 1])
groups = {"p": ["gs_ppt"], "j": ["jja_ppt"], "w": ["win_ppt"], "t": ["gs_tmean"], "d": ["gs_tmax", "gs_tmin", "gdd10_29", "edd29"], "wt": ["win_tmean"]}
out = []
for y in range(1850, 1923):
    vids = sorted(set(CY.vid[CY.year == y]) | set(modern))
    q = np.c_[Vi.loc[vids, "cx"].values, Vi.loc[vids, "cy"].values]
    res = pd.DataFrame({"vid": vids, "year": y})
    for gname, cols in groups.items():
        s = SY[(SY.year == y)].dropna(subset=cols)
        if len(s) == 0:
            for c in cols: res[c] = np.nan
            res[f"n_{gname}"] = 0; res[f"n50_{gname}"] = 0; res[f"dist_{gname}"] = np.nan
            continue
        tree = cKDTree(np.c_[s.x.values, s.y.values])
        k = min(K, len(s))
        d, i = tree.query(q, k=k)
        if k == 1: d, i = d[:, None], i[:, None]
        ok = d <= RMAX
        w = np.where(ok, 1 / np.maximum(d, DMIN) ** 2, 0)
        ws = w.sum(1)
        for c in cols:
            v = s[c].values[i]
            res[c] = np.where(ws > 0, (w * v).sum(1) / np.where(ws > 0, ws, 1), np.nan)
        res[f"n_{gname}"] = ok.sum(1)
        res[f"n50_{gname}"] = (d <= 50_000).sum(1)
        res[f"dist_{gname}"] = d[:, 0] / 1000
    out.append(res)
    print(y, flush=True) if y % 10 == 0 else None
R = pd.concat(out, ignore_index=True)
for c in R.columns:
    if R[c].dtype == "float64": R[c] = R[c].astype("float32")
    if c.startswith("n"): R[c] = R[c].astype("int8")
R.to_parquet("data/weather/ghcnd/county_year_ghcnd_idw.parquet", index=False, compression="zstd")
print(len(R)); print(R.groupby(R.year // 10 * 10)[["gs_ppt", "gs_tmean"]].apply(lambda x: x.notna().mean()).to_string())
