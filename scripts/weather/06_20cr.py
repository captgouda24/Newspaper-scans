"""NOAA-CIRES-DOE 20th Century Reanalysis v3 monthly means -> CONUS subset 1836-1922 and AHCB county-version x year.

Source: https://downloads.psl.noaa.gov/Datasets/20thC_ReanV3/Monthlies/{2mSI-MO/air.2m,2mSI-MO/tmax.2m,2mSI-MO/tmin.2m,
sfcSI-MO/prate}.mon.mean.nc (ensemble mean, 1 deg, 1806-2015; NOAA PSL, free of charge, acknowledge "20th Century
Reanalysis V3 data provided by the NOAA/OAR/ESRL PSL, Boulder, Colorado, USA" and Slivinski et al. 2019).
NOTE: 1 deg reanalysis driven only by surface pressure observations; county values are smooth regional signals.
Outputs: data/weather/r20c/20crv3_conus_monthly_1836_1922.nc  (lat 24-50N, lon 234-294E; air, tmax, tmin in C;
           ppt in mm/month)
         data/weather/r20c/county_year_20cr.parquet (vid, year, r20_gs_ppt, r20_gs_tmean, r20_gs_tmax, r20_gs_tmin,
           r20_win_ppt, r20_jja_ppt) -- area-weighted over 1 deg cells overlapping each county
Usage: python3 scripts/weather/06_20cr.py <dir with the four .nc files>
"""
import sys, os
import numpy as np, pandas as pd, geopandas as gpd, xarray as xr
from shapely.geometry import box

D = sys.argv[1]; OUT = "data/weather/r20c"; os.makedirs(OUT, exist_ok=True)
sel = dict(time=slice("1835-10-01", "1922-12-31"), lat=slice(24, 50), lon=slice(234, 294))
ds = {}
for v, f in [("air", "air.2m.mon.mean.nc"), ("tmax", "tmax.2m.mon.mean.nc"), ("tmin", "tmin.2m.mon.mean.nc"), ("prate", "prate.mon.mean.nc")]:
    x = xr.open_dataset(f"{D}/{f}")[v].sel(**sel).load()
    if v == "prate":
        x = (x * x.time.dt.days_in_month * 86400).rename("ppt"); x.attrs = {"units": "mm/month"}
    else:
        x = (x - 273.15); x.attrs = {"units": "degC"}
    ds["ppt" if v == "prate" else v] = x.astype("float32")
X = xr.Dataset(ds)
X.attrs = {"source": "NOAA-CIRES-DOE 20CRv3 ensemble-mean monthly (PSL); subset by scripts/weather/06_20cr.py"}
X.to_netcdf(f"{OUT}/20crv3_conus_monthly_1836_1922.nc", encoding={k: {"zlib": True, "complevel": 5} for k in ds})
lat, lon = X.lat.values, X.lon.values
LA, LO = np.meshgrid(lat, lon, indexing="ij")
cells = gpd.GeoDataFrame({"ci": np.arange(LA.size)}, geometry=[box(x - 360 - .5, y - .5, x - 360 + .5, y + .5) for y, x in zip(LA.ravel(), LO.ravel())], crs=4326).to_crs(5070)
V = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
ov = gpd.overlay(V[["vid", "geometry"]], cells, how="intersection", keep_geom_type=True)
ov["w"] = ov.geometry.area
t = pd.DatetimeIndex(X.time.values)
def season(v, months, how, shift=False):
    a = X[v].values.reshape(len(t), -1)  # time x cell
    yy = np.where(shift & (t.month >= 10), t.year + 1, t.year)
    df = pd.DataFrame(a[np.isin(t.month, months)], index=yy[np.isin(t.month, months)])
    g = df.groupby(level=0)
    r = g.sum() if how == "sum" else g.mean()
    r = r[g.size() == len(months)]
    return r  # year x cell
res = {}
for name, v, months, how, sh in [("r20_gs_ppt", "ppt", range(4, 10), "sum", False), ("r20_gs_tmean", "air", range(4, 10), "mean", False),
                                 ("r20_gs_tmax", "tmax", range(4, 10), "mean", False), ("r20_gs_tmin", "tmin", range(4, 10), "mean", False),
                                 ("r20_jja_ppt", "ppt", [6, 7, 8], "sum", False), ("r20_win_ppt", "ppt", [10, 11, 12, 1, 2, 3], "sum", True)]:
    s = season(v, list(months), how, sh)
    a = s.values[:, ov.ci.values] * ov.w.values  # year x pair
    num = pd.DataFrame(a.T, index=ov.vid.values, columns=s.index).groupby(level=0).sum()
    den = ov.groupby("vid").w.sum()
    res[name] = num.div(den, axis=0).stack().rename_axis(["vid", "year"])
R = pd.DataFrame(res).reset_index()
CY = pd.read_parquet("data/weather/geo/ahcb_county_year.parquet")
need = pd.concat([CY.loc[CY.year >= 1836, ["vid", "year"]],
                  pd.MultiIndex.from_product([V.vid[V.modern == 1], range(1836, 1923)], names=["vid", "year"]).to_frame(index=False)]).drop_duplicates()
R = need.merge(R, on=["vid", "year"], how="inner")
R[list(res)] = R[list(res)].astype("float32")
R.to_parquet(f"{OUT}/county_year_20cr.parquet", index=False, compression="zstd")
print(len(R), R.describe().T.to_string())
