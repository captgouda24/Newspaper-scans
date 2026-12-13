"""Tree-ring / blended summer drought indices -> AHCB county-version x year, 1800-1922.

Sources (NOAA NCEI Paleoclimatology, https://www.ncei.noaa.gov/pub/data/paleo/drought/; US Gov, cite the authors):
  LBDP-v3/LBDA-v3.nc            Living Blended Drought Atlas v3, JJA PMDI, 0.5 deg; tree-ring recon (Cook et al. 2010)
                                <=1899, instrumental (nClimGrid) >=1900.
  LBDA2010/LBDA_PMDI_JJA_Recons.txt (+ _cal-ver_stats.txt for coordinates)  LBDA v1 (Cook et al. 2010) pure tree-ring
                                JJA PMDI reconstruction 0-2005, 0.5 deg, 11,396 points.
  NAmericanDroughtAtlas.v2/NADAv2-2008.nc   NADA v2a (Cook et al. 2004/2008), JJA PDSI reconstruction, 2.5 deg grid.
0.5 deg products: area-weighted mean of the cells overlapping each county polygon (cell boxes x polygons, EPSG:5070).
NADA: inverse-distance (power 2) mean of the 4 nearest valid grid points to the county centroid (2.5 deg is coarser
than any county). Output: data/weather/paleo/county_year_pdsi.parquet (vid, year, lbda3_pmdi, lbda1_pmdi, nada_pdsi).
Usage: python3 scripts/weather/04_paleo.py <paleo download dir>
"""
import sys, os
import numpy as np, pandas as pd, geopandas as gpd, xarray as xr
from shapely.geometry import box
from scipy.spatial import cKDTree

D = sys.argv[1]; OUT = "data/weather/paleo"; os.makedirs(OUT, exist_ok=True)
Y0, Y1 = 1800, 1922
V = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
CY = pd.read_parquet("data/weather/geo/ahcb_county_year.parquet")
need = CY[["vid", "year"]]
need = pd.concat([need, pd.MultiIndex.from_product([V.vid[V.modern == 1], range(Y0, Y1 + 1)], names=["vid", "year"]).to_frame(index=False)]).drop_duplicates()
years = np.arange(Y0, Y1 + 1)

def area_weights(lat, lon):
    """cells (lat_i, lon_j) at 0.5 deg -> overlay weights with county polygons"""
    LA, LO = np.meshgrid(lat, lon, indexing="ij")
    cells = gpd.GeoDataFrame({"ci": np.arange(LA.size)},
                             geometry=[box(x - .25, y - .25, x + .25, y + .25) for y, x in zip(LA.ravel(), LO.ravel())], crs=4326).to_crs(5070)
    ov = gpd.overlay(V[["vid", "geometry"]], cells, how="intersection", keep_geom_type=True)
    ov["w"] = ov.geometry.area
    return ov[["vid", "ci", "w"]]

def grid_to_county(arr, w):
    """arr: (ncell, nyear) values; w: vid, ci, w -> DataFrame vid x year weighted mean over valid cells"""
    a = arr[w.ci.values]  # (npair, ny)
    ok = np.isfinite(a)
    ww = w.w.values[:, None] * ok
    num = pd.DataFrame(np.where(ok, a, 0) * ww).groupby(w.vid.values).sum()
    den = pd.DataFrame(ww).groupby(w.vid.values).sum()
    r = num / den.replace(0, np.nan)
    r.columns = years
    return r.stack(future_stack=True).rename_axis(["vid", "year"])

# LBDA v3
d = xr.open_dataset(f"{D}/LBDA-v3.nc", decode_times=False)
t = d.time.values.astype(int)
P = d.PMDI.sel(time=[float(y) for y in years]).transpose("lat", "lon", "time").values
w3 = area_weights(d.lat.values, d.lon.values)
s3 = grid_to_county(P.reshape(-1, len(years)), w3).rename("lbda3_pmdi")
print("lbda3", s3.notna().mean(), flush=True)

# LBDA v1 recon text
st = pd.read_csv(f"{D}/LBDA_PMDI_JJA_Recons_cal-ver_stats.txt", sep=r"\s+")
r = pd.read_csv(f"{D}/LBDA_PMDI_JJA_Recons.txt", sep=r"\s+", header=None, skiprows=1, index_col=0)
r = r.loc[Y0:Y1]
assert len(r.columns) == len(st)
lat1 = np.round(np.sort(st.LAT.unique()), 2); lon1 = np.round(np.sort(st.LON.unique()), 2)
grid = np.full((len(lat1), len(lon1), len(years)), np.nan)
ii = np.searchsorted(lat1, np.round(st.LAT.values, 2)); jj = np.searchsorted(lon1, np.round(st.LON.values, 2))
vals = r.reindex(years).values.T  # (npt, ny)
vals = np.where(vals <= -99, np.nan, vals)
grid[ii, jj] = vals
w1 = area_weights(lat1, lon1)
s1 = grid_to_county(grid.reshape(-1, len(years)), w1).rename("lbda1_pmdi")
print("lbda1", s1.notna().mean(), flush=True)

# NADA v2a
n = xr.open_dataset(f"{D}/NADAv2-2008.nc", decode_times=False)
N = n.PDSI.sel(time=years).transpose("lat", "lon", "time").values
LA, LO = np.meshgrid(n.lat.values, n.lon.values, indexing="ij")
ok = np.isfinite(N).all(axis=2).ravel()
pts = gpd.GeoSeries(gpd.points_from_xy(LO.ravel()[ok], LA.ravel()[ok]), crs=4326).to_crs(5070)
tree = cKDTree(np.c_[pts.x, pts.y])
dist, idx = tree.query(np.c_[V["cx"].values, V["cy"].values], k=4)
wt = 1 / np.maximum(dist, 1000) ** 2
NV = N.reshape(-1, len(years))[ok]
vals = (NV[idx] * wt[:, :, None]).sum(1) / wt.sum(1)[:, None]
vals[dist[:, 0] > 300_000] = np.nan
sn = pd.DataFrame(vals, index=V.vid.values, columns=years).stack(future_stack=True).rename_axis(["vid", "year"]).rename("nada_pdsi")
out = need.set_index(["vid", "year"]).join([s3, s1, sn]).reset_index()
for c in ["lbda3_pmdi", "lbda1_pmdi", "nada_pdsi"]:
    out[c] = out[c].astype("float32")
out.to_parquet(f"{OUT}/county_year_pdsi.parquet", index=False, compression="zstd")
print(out.describe().T.to_string())
print(out[["lbda3_pmdi", "lbda1_pmdi", "nada_pdsi"]].corr().to_string())
