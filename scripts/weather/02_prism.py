"""PRISM AN 4 km monthly (ppt, tmax, tmin, tmean) 1895-1922 -> AHCB county-version x month means.

Source: https://data.prism.oregonstate.edu/time_series/us/an/netcdf/4km/{var}/monthly/{YYYY}/prism_{var}_us_25m_{YYYYMM}.zip
(PRISM Group, Oregon State University, https://prism.oregonstate.edu; "All data ... may be freely reproduced and
distributed", cite PRISM). Each zip is kept in <staging>/{var}/ for upload to HF, then deleted by the caller.

County means: every 4 km cell is assigned to the county versions whose polygon contains the cell centre
(versions with no centre: nearest cell). Degree days are computed per cell from monthly mean tmax/tmin with a
single-sine daily cycle (Baskerville-Emin), times days in month, then averaged: gdd10_29 = DD(10)-DD(29),
edd29 = DD(29). This ignores day-to-day variance, so it understates EDD; the GHCN-D daily values are the reference.
Also counts PRISM input stations (from the .stn.csv in each zip) per county-month for ppt and tmax.

Outputs: data/weather/prism/prism_county_month.parquet (vid, year, month, ppt mm, tmax/tmin/tmean C, gdd10_29,
edd29 degC-days, n_cells, nstn_ppt, nstn_tmax), for every version alive on 1 June of the year plus modern versions.
Usage: python3 scripts/weather/02_prism.py <staging dir> [first_year last_year]
"""
import sys, os, io, time, zipfile, calendar, urllib.request
import numpy as np, pandas as pd, geopandas as gpd, xarray as xr, scipy.sparse as sp
from scipy.spatial import cKDTree

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
BASE = "https://data.prism.oregonstate.edu/time_series/us/an/netcdf/4km/{v}/monthly/{y}/prism_{v}_us_25m_{y}{m:02d}.zip"
VARS = ["ppt", "tmax", "tmin", "tmean"]
stage = sys.argv[1]
y0, y1 = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (1895, 1922)
OUT = "data/weather/prism"
os.makedirs(OUT, exist_ok=True)

def fetch(v, y, m):
    os.makedirs(f"{stage}/{v}", exist_ok=True)
    p = f"{stage}/{v}/prism_{v}_us_25m_{y}{m:02d}.zip"
    if not os.path.exists(p):
        for k in range(5):
            try:
                req = urllib.request.Request(BASE.format(v=v, y=y, m=m), headers={"User-Agent": UA})
                b = urllib.request.urlopen(req, timeout=120).read()
                open(p + ".part", "wb").write(b); os.replace(p + ".part", p); break
            except Exception as e:
                print("retry", v, y, m, e, flush=True); time.sleep(30 * (k + 1))
        time.sleep(0.5)
    z = zipfile.ZipFile(p)
    nc = [n for n in z.namelist() if n.endswith(".nc")][0]
    d = xr.open_dataset(io.BytesIO(z.read(nc)), engine="h5netcdf")
    a = d["Band1"].values.astype(np.float64)
    stn = None
    sc = [n for n in z.namelist() if n.endswith(".stn.csv")]
    if sc:
        stn = pd.read_csv(io.BytesIO(z.read(sc[0])), skiprows=1)
    return d.lat.values, d.lon.values, a, stn

V = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
CY = pd.read_parquet("data/weather/geo/ahcb_county_year.parquet")
lat, lon, a, _ = fetch("tmax", 1895, 7)
LON, LAT = np.meshgrid(lon, lat)
valid = np.isfinite(a).ravel()
idx = np.flatnonzero(valid)
pts = gpd.GeoSeries(gpd.points_from_xy(LON.ravel()[idx], LAT.ravel()[idx]), crs=4326).to_crs(5070)
P = gpd.GeoDataFrame({"cell": idx}, geometry=pts)
j = gpd.sjoin(P, V[["vid", "geometry"]].reset_index(names="vi"), predicate="within")
pairs = j[["vi", "cell"]].drop_duplicates()
miss = sorted(set(range(len(V))) - set(pairs.vi))
tree = cKDTree(np.c_[pts.x.values, pts.y.values])
_, nn = tree.query(np.c_[V["cx"].values[miss], V["cy"].values[miss]])
pairs = pd.concat([pairs, pd.DataFrame({"vi": miss, "cell": idx[nn]})])
# versions whose centroid is outside the PRISM grid (AK, HI, ...) -> drop if nearest cell > 50 km
d_nn, _ = tree.query(np.c_[V["cx"].values, V["cy"].values])
far = set(np.flatnonzero(d_nn > 50000)) & set(miss)
pairs = pairs[~pairs.vi.isin(far)]
ncell = a.size
W = sp.csr_matrix((np.ones(len(pairs)), (pairs.vi.values, pairs.cell.values)), shape=(len(V), ncell))
n_cells = np.asarray(W.sum(1)).ravel()
Wn = sp.diags(1 / np.where(n_cells > 0, n_cells, 1)) @ W
print("versions", len(V), "with cells", (n_cells > 0).sum(), "nearest-cell fallbacks", len(miss) - len(far), flush=True)
cell_lat, cell_lon = lat, lon

def sine_dd(tmin, tmax, b):
    m = (tmax + tmin) / 2; amp = (tmax - tmin) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        th = np.arcsin(np.clip((b - m) / np.where(amp > 0, amp, np.nan), -1, 1))
        dd = ((m - b) * (np.pi / 2 - th) + amp * np.cos(th)) / np.pi
    dd = np.where(tmin >= b, m - b, np.where(tmax <= b, 0.0, dd))
    return dd

def stn_count(stn):
    if stn is None or len(stn) == 0:
        return np.zeros(len(V))
    la = stn.filter(regex="(?i)^lat").iloc[:, 0].values; lo = stn.filter(regex="(?i)^lon").iloc[:, 0].values
    iy = np.clip(np.round((la - cell_lat[0]) / (cell_lat[1] - cell_lat[0])).astype(int), 0, len(cell_lat) - 1)
    ix = np.clip(np.round((lo - cell_lon[0]) / (cell_lon[1] - cell_lon[0])).astype(int), 0, len(cell_lon) - 1)
    c = np.bincount(iy * len(cell_lon) + ix, minlength=ncell)
    return W @ c

alive = CY.groupby("year").vid.apply(set).to_dict()
modern = set(V.vid[V.modern == 1])
part = f"{OUT}/_parts"; os.makedirs(part, exist_ok=True)
for y in range(y0, y1 + 1):
    if os.path.exists(f"{part}/{y}.parquet"):
        continue
    keep = V.vid.isin(alive.get(y, set()) | modern).values & (n_cells > 0)
    res = []
    for m in range(1, 13):
        arr = {}; st = {}
        for v in VARS:
            _, _, x, stn = fetch(v, y, m); arr[v] = x.ravel(); st[v] = stn
        nd = calendar.monthrange(y, m)[1]
        dd10 = sine_dd(arr["tmin"], arr["tmax"], 10.0) * nd
        dd29 = sine_dd(arr["tmin"], arr["tmax"], 29.0) * nd
        out = {"vid": V.vid.values[keep], "year": y, "month": m}
        for k, x in [("ppt", arr["ppt"]), ("tmax", arr["tmax"]), ("tmin", arr["tmin"]), ("tmean", arr["tmean"]),
                     ("gdd10_29", dd10 - dd29), ("edd29", dd29)]:
            out[k] = (Wn @ np.nan_to_num(x))[keep]
        out["n_cells"] = n_cells[keep].astype(int)
        out["nstn_ppt"] = stn_count(st["ppt"])[keep].astype(int)
        out["nstn_tmax"] = stn_count(st["tmax"])[keep].astype(int)
        res.append(pd.DataFrame(out))
    df = pd.concat(res)
    for k in ["ppt", "tmax", "tmin", "tmean", "gdd10_29", "edd29"]:
        df[k] = df[k].astype("float32")
    df.to_parquet(f"{part}/{y}.parquet", index=False)
    print(y, len(df), "rows", time.strftime("%H:%M:%S"), flush=True)
pd.concat([pd.read_parquet(f"{part}/{y}.parquet") for y in range(1895, 1923) if os.path.exists(f"{part}/{y}.parquet")]
          ).to_parquet(f"{OUT}/prism_county_month.parquet", index=False, compression="zstd")
print("DONE")
