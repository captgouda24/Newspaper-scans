"""Small-grain season weather per historical county-year, 1871-1920 (PRISM county-months from 1895, station-based
county-months before), for the wheat/oats yield models.

  sg_pcpn   Apr-Jun precipitation (in)      sg_tmax  Apr-Jun mean tmax (F)
  sg_gdd    Apr-Jun GDD 10-29C              sg_edd   Apr-Jun EDD above 29C (calibrated sine method, gaez_dd.dd_month,
                                                      monthly sd from data/gaez/weather/dd_calibration.csv)
  fw_pcpn   precipitation Oct (previous year) - Mar (in), soil moisture for winter wheat
Output: data/gaez/panel/county_year_weather_smallgrain.csv.gz (year, id, version, source, vars)
"""
import sys, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from gaez_dd import dd_month

NDAYS = {1: 31, 2: 28, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}
cal = pd.read_csv("data/gaez/weather/dd_calibration.csv")
SIG = {(int(r.month), r.measure): r.sd_fit for r in cal[cal.month > 0].itertuples()}
st = pd.read_csv("data/gaez/weather/station_county_month_1870_1920.csv.gz")
pr = pd.read_csv("data/gaez/weather/prism_county_month_1895_1920.csv.gz")
st = st[st.year < 1895][["id", "version", "year", "month", "tmax", "tmin", "ppt"]].assign(source="station")
M = pd.concat([st, pr.assign(source="prism")], ignore_index=True)
cy = pd.read_csv("data/gaez/counties/county_year.csv")[["year", "id", "version"]]
# growing months
g = M[M.month.between(4, 6)].copy()
g["gdd"] = [np.nan] * len(g); g["edd"] = np.nan
for m in (4, 5, 6):
    ix = g.month == m
    g.loc[ix, "gdd"] = dd_month(g.loc[ix, "tmin"].values, g.loc[ix, "tmax"].values, SIG[(m, "gdd")], NDAYS[m], 10, 29)
    g.loc[ix, "edd"] = dd_month(g.loc[ix, "tmin"].values, g.loc[ix, "tmax"].values, SIG[(m, "edd")], NDAYS[m], 29, 999)
S = g.groupby(["id", "version", "year"]).agg(sg_pcpn=("ppt", lambda x: x.sum(min_count=3) / 25.4), sg_tmax=("tmax", "mean"),
                                             sg_gdd=("gdd", "sum"), sg_edd=("edd", "sum"), source=("source", "first"),
                                             n=("tmax", "count")).reset_index()
S = S[S.n == 3].drop(columns="n")
S["sg_tmax"] = S.sg_tmax * 1.8 + 32
# fall-winter precipitation: Oct-Dec of year-1 + Jan-Mar of year, by county id (version may change across years;
# use id + month data from either version alive then)
f = M[(M.month >= 10) | (M.month <= 3)].copy()
f["cy"] = np.where(f.month >= 10, f.year + 1, f.year)
F = f.groupby(["id", "cy"]).agg(fw_pcpn=("ppt", lambda x: x.sum(min_count=6) / 25.4), nm=("ppt", "count")).reset_index()
F = F[F.nm >= 6].rename(columns={"cy": "year"}).drop(columns="nm")
S = S.merge(F, on=["id", "year"], how="left").merge(cy, on=["year", "id", "version"])
S.to_csv("data/gaez/panel/county_year_weather_smallgrain.csv.gz", index=False, float_format="%.3f")
print(S.shape, S.year.min(), S.year.max(), S.isna().mean().round(3).to_dict())
