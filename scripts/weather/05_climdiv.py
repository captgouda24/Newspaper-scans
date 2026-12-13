"""NOAA nClimDiv climate-division monthly (1895-) -> division-month table and AHCB county-version x year aggregates.

Source: https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/climdiv-{el}dv-v1.0.0-20261207
(el = pcpn, tmpc, tmax, tmin, pdsi, phdi, pmdi, zndx; NOAA NCEI, public domain; Vose et al. 2014) and
CONUS_CLIMATE_DIVISIONS.shp.zip (344 divisions). Units converted: pcpn in -> mm, temperatures F -> C.
County values: area-weighted mean over the divisions overlapping each county polygon (EPSG:5070).
Outputs: data/weather/climdiv/climdiv_div_month_1895_1922.parquet (climdiv, year, month, 8 elements)
         data/weather/climdiv/county_year_climdiv.parquet (vid, year, cd_gs_ppt, cd_gs_tmean, cd_gs_tmax, cd_gs_tmin,
           cd_win_ppt (Oct y-1..Mar y), cd_jja_ppt, cd_jja_pdsi, cd_jja_pmdi, cd_jja_zndx)
Usage: python3 scripts/weather/05_climdiv.py <climdiv download dir>
"""
import sys, os, glob
import numpy as np, pandas as pd, geopandas as gpd

D = sys.argv[1]; OUT = "data/weather/climdiv"; os.makedirs(OUT, exist_ok=True)
EL = ["pcpn", "tmpc", "tmax", "tmin", "pdsi", "phdi", "pmdi", "zndx"]
recs = []
for e in EL:
    for line in open(f"{D}/climdiv-{e}dv.txt"):
        cd = int(line[:4]); y = int(line[6:10])
        if y > 1922: continue
        v = np.array(line[10:].split(), float)
        for m in range(12):
            recs.append((cd, y, m + 1, e, v[m]))
M = pd.DataFrame(recs, columns=["climdiv", "year", "month", "el", "v"])
M.loc[M.v <= -99, "v"] = np.nan
M.loc[(M.el == "pcpn") & (M.v < 0), "v"] = np.nan
M = M.pivot_table(index=["climdiv", "year", "month"], columns="el", values="v").reset_index()
M["pcpn"] *= 25.4
for t in ["tmpc", "tmax", "tmin"]:
    M[t] = (M[t] - 32) / 1.8
M.to_parquet(f"{OUT}/climdiv_div_month_1895_1922.parquet", index=False, compression="zstd")
print("div-months", len(M), M.climdiv.nunique())

def agg(g, months, f):
    return g[g.month.isin(months)].groupby(["climdiv", "year"]).agg(f)
gs = agg(M, range(4, 10), {"pcpn": "sum", "tmpc": "mean", "tmax": "mean", "tmin": "mean"})
gs.columns = ["cd_gs_ppt", "cd_gs_tmean", "cd_gs_tmax", "cd_gs_tmin"]
jja = agg(M, [6, 7, 8], {"pcpn": "sum", "pdsi": "mean", "pmdi": "mean", "zndx": "mean"})
jja.columns = ["cd_jja_ppt", "cd_jja_pdsi", "cd_jja_pmdi", "cd_jja_zndx"]
W = M.copy(); W["wy"] = np.where(W.month >= 10, W.year + 1, W.year)
win = W[W.month.isin([10, 11, 12, 1, 2, 3])].groupby(["climdiv", "wy"]).agg(cd_win_ppt=("pcpn", "sum"), cd_win_tmean=("tmpc", "mean"), n=("pcpn", "count"))
win = win[win.n == 6].drop(columns="n").rename_axis(["climdiv", "year"])
A = gs.join(jja).join(win).reset_index()

S = gpd.read_file(glob.glob(f"{D}/shp/**/*.shp", recursive=True)[0]).to_crs(5070)
S["climdiv"] = S.CLIMDIV.astype(int)
S["geometry"] = S.geometry.buffer(0)
V = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
ov = gpd.overlay(V[["vid", "geometry"]], S[["climdiv", "geometry"]], how="intersection", keep_geom_type=True)
ov["w"] = ov.geometry.area
ov = ov[["vid", "climdiv", "w"]]
cov = ov.groupby("vid").w.sum() / V.set_index("vid").area_sqkm.mul(1e6)
CY = pd.read_parquet("data/weather/geo/ahcb_county_year.parquet")
need = pd.concat([CY.loc[CY.year >= 1895, ["vid", "year"]],
                  pd.MultiIndex.from_product([V.vid[V.modern == 1], range(1895, 1923)], names=["vid", "year"]).to_frame(index=False)]).drop_duplicates()
x = need.merge(ov, on="vid").merge(A, on=["climdiv", "year"])
cols = [c for c in A.columns if c.startswith("cd_")]
out = []
for c in cols:
    ok = x[c].notna()
    num = (x.loc[ok, c] * x.loc[ok, "w"]).groupby([x.vid[ok], x.year[ok]]).sum()
    den = x.loc[ok, "w"].groupby([x.vid[ok], x.year[ok]]).sum()
    out.append((num / den).rename(c))
out = pd.concat(out, axis=1).reset_index()
out["cd_cover"] = out.vid.map(cov).clip(upper=1).astype("float32")
out[cols] = out[cols].astype("float32")
out.to_parquet(f"{OUT}/county_year_climdiv.parquet", index=False, compression="zstd")
print(len(out), out.describe().T.to_string())
