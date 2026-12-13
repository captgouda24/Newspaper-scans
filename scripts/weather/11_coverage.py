"""Coverage by decade: stations with valid growing-season values and county-year shares by source/quality.
Output: data/weather/coverage_by_decade.csv, data/weather/coverage_by_state_decade.csv"""
import pandas as pd, numpy as np
D = pd.read_parquet("data/weather/ghcnd/station_year.parquet")
M = pd.read_parquet("data/weather/ghcnm/station_year_ghcnm.parquet")
H = pd.read_parquet("data/weather/county_year.parquet")
H = H[H.year >= 1830]
dec = lambda y: y // 10 * 10
rows = {}
rows["ghcnd_stn_gs_ppt"] = D.dropna(subset=["gs_ppt"]).groupby(dec(D.year)).sid.nunique()
rows["ghcnd_stn_daily_temp"] = D.dropna(subset=["edd29"]).groupby(dec(D.year)).sid.nunique()
U = D.set_index(["sid", "year"]).combine_first(M.set_index(["sid", "year"])).reset_index()
rows["all_stn_gs_ppt"] = U.dropna(subset=["gs_ppt"]).groupby(dec(U.year)).sid.nunique()
rows["all_stn_gs_tmean"] = U.dropna(subset=["gs_tmean"]).groupby(dec(U.year)).sid.nunique()
rows["mean_stn_per_year_gs_ppt"] = U.dropna(subset=["gs_ppt"]).groupby("year").size().groupby(dec).mean().round(0)
rows["county_years"] = H.groupby(dec(H.year)).size()
for c, lab in [("gs_ppt", "gs_ppt"), ("gs_tmean", "gs_tmean"), ("gdd10_29", "dd"), ("pdsi", "pdsi")]:
    rows[f"share_{lab}"] = H[c].notna().groupby(dec(H.year)).mean().round(3)
rows["share_ppt_stn_within50km"] = (H.g_n50_p > 0).groupby(dec(H.year)).mean().round(3)
rows["share_temp_stn_within50km"] = (H.g_n50_t > 0).groupby(dec(H.year)).mean().round(3)
rows["share_dd_stn_within50km"] = (H.g_n50_d > 0).groupby(dec(H.year)).mean().round(3)
rows["median_dist_ppt_km"] = H.g_dist_p.groupby(dec(H.year)).median().round(0)
rows["median_dist_dd_km"] = H.g_dist_d.groupby(dec(H.year)).median().round(0)
C = pd.DataFrame(rows).rename_axis("decade")
C.to_csv("data/weather/coverage_by_decade.csv")
print(C.T.to_string())
S = H[H.year < 1900].assign(decade=dec(H.year)).groupby(["state_terr", "decade"]).agg(
    county_years=("vid", "size"), share_ppt=("gs_ppt", lambda x: x.notna().mean()), share_stn50_ppt=("g_n50_p", lambda x: (x > 0).mean()),
    share_stn50_dd=("g_n50_d", lambda x: (x > 0).mean())).round(3)
S.to_csv("data/weather/coverage_by_state_decade.csv")
