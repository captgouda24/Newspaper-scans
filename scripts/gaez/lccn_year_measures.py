"""Merge-ready file for the price panel: one row per (lccn, year), 1870-1925, papers in KS NE IA OH MI MO.

Columns: lccn, year, town_key, town, county_id, county_version, county_name, county_fips,
  soil (nccpi, nccpi_corn, nccpi_smallgrain, nccpi_soy), GAEZ v4 (gaez_*), suitability (suit_corn/wheat/oats),
  county-year weather (from the best available weather file) and potential yields (yhat_corn/wheat/oats),
  plus rail_year_upper/lower (town rail arrival, data/national/town_rail_arrival.csv.gz on main, by GNIS id) when known.
Papers printed in two towns (multi-town lccns) keep one row per town; the analysis can average or pick.
Merge: rows.parquet (branch claude/analysis-panel) on (lccn, year).
Output: data/gaez/link/lccn_year_measures.csv.gz
"""
import os
import pandas as pd

L = pd.read_csv("data/gaez/link/lccn_county_year.csv.gz", dtype={"county_fips": str})
key = ["county_id", "county_version"]
soil = pd.read_csv("data/gaez/panel/county_soil.csv").rename(columns={"id": "county_id", "version": "county_version"})
gz = pd.read_csv("data/gaez/panel/county_gaez_v4.csv").rename(columns={"id": "county_id", "version": "county_version"})
su = pd.read_csv("data/gaez/panel/suitability_county.csv").rename(columns={"id": "county_id", "version": "county_version"}).drop(columns="state")
wf = "data/gaez/panel/county_year_weather_1870_1920.csv.gz"
wf = wf if os.path.exists(wf) else "data/gaez/panel/county_year_weather.csv.gz"
W = pd.read_csv(wf).rename(columns={"id": "county_id", "version": "county_version"})
W = W.drop(columns=[c for c in W.columns if c.endswith("_sq")])
py = pd.read_csv("data/gaez/panel/potential_yield_county_year.csv.gz").rename(columns={"id": "county_id", "version": "county_version"})
py = py.pivot_table(index=["year"] + key, columns="crop", values="yhat_bu_ac").add_prefix("yhat_").reset_index()
out = (L.merge(soil, on=key, how="left").merge(gz.drop(columns="n_cells"), on=key, how="left").merge(su, on=key, how="left")
        .merge(W, on=["year"] + key, how="left").merge(py, on=["year"] + key, how="left"))
ra = "data/national/town_rail_arrival.csv.gz"
if os.path.exists(ra):
    r = pd.read_csv(ra, usecols=["gnis_id", "earliest_year_upper", "earliest_year_lower"], dtype={"gnis_id": str})
    r = r.drop_duplicates("gnis_id").rename(columns={"earliest_year_upper": "rail_year_upper", "earliest_year_lower": "rail_year_lower"})
    out["gnis_id"] = out.town_key.str.extract(r"^G(\d+)$")[0]
    out = out.merge(r, on="gnis_id", how="left")
out.to_csv("data/gaez/link/lccn_year_measures.csv.gz", index=False, float_format="%.4g")
print(out.shape, "weather from", wf, "; share with weather:", out.gs_pcpn.notna().mean().round(3) if "gs_pcpn" in out else None,
      "; with rail year:", out.get("rail_year_upper", pd.Series(dtype=float)).notna().mean().round(3))
