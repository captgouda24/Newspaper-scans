"""Assemble the county-year crop yield panel (historical county versions) from the sources we have.

Sources: data/gaez/crops/hornbeck_census_1910_1920.csv (census 1909, 1919 harvests; IA KS NE),
         data/gaez/crops/nass_1866_1925.csv.gz (county: NE corn 1910-25, OH 1918-24, MO 1919-25; SURVEY)
         data/gaez/crops/ks_board_county_year.csv if present (Kansas Board of Agriculture, by county name)
Output: data/gaez/panel/county_year_yields.csv: year, id, version, state, crop (corn/wheat/oats), acres, bushels,
        yield_bu_ac, source
"""
import os
import pandas as pd, numpy as np

cy = pd.read_csv("data/gaez/counties/county_year.csv", dtype={"fips": str})
cy["fips"] = cy.fips.str.zfill(5)
out = []
# census via Hornbeck: "1910" = 1909 harvest. Boundaries are 1910 counties -> version alive in 1910 (1 June)
h = pd.read_csv("data/gaez/crops/hornbeck_census_1910_1920.csv")
h["fips"] = h.fips.astype(int).astype(str).str.zfill(5)
for crop, a, b in [("corn", "corn_grain_a", "corn_grain_y"), ("wheat", "wheat_a", "wheat_y"), ("oats", "oats_a", "oats_y")]:
    t = h[["fips", "year", a, b]].rename(columns={a: "acres", b: "bushels"})
    t["harvest"] = t.year - 1
    t = t.merge(cy[cy.year == 1910][["fips", "id", "version", "state"]], on="fips")
    out.append(t.assign(crop=crop, source="census_hornbeck").drop(columns="year").rename(columns={"harvest": "year"}))
# NASS county survey estimates
n = pd.read_csv("data/gaez/crops/nass_1866_1925.csv.gz", dtype=str)
n = n[(n.AGG_LEVEL_DESC == "COUNTY") & (n.SOURCE_DESC == "SURVEY") & (n.REFERENCE_PERIOD_DESC == "YEAR")]
n = n[~n.COUNTY_CODE.isin(["998", "999"])]
n["VALUE"] = pd.to_numeric(n.VALUE.str.replace(",", ""), errors="coerce")
n["crop"] = n.COMMODITY_DESC.str.lower()
keepdesc = {"CORN, GRAIN - ACRES HARVESTED": "acres", "CORN, GRAIN - PRODUCTION, MEASURED IN BU": "bushels",
            "WHEAT - ACRES HARVESTED": "acres", "WHEAT - PRODUCTION, MEASURED IN BU": "bushels",
            "OATS - ACRES HARVESTED": "acres", "OATS - PRODUCTION, MEASURED IN BU": "bushels"}
n = n[n.SHORT_DESC.isin(keepdesc)].assign(var=lambda d: d.SHORT_DESC.map(keepdesc))
n["fips"] = n.STATE_FIPS_CODE.str.zfill(2) + n.COUNTY_CODE.str.zfill(3)
n["year"] = n.YEAR.astype(int)
n = n.pivot_table(index=["fips", "year", "crop"], columns="var", values="VALUE", aggfunc="sum").reset_index()
n = n.merge(cy[["fips", "year", "id", "version", "state"]], on=["fips", "year"])
out.append(n.assign(source="nass_county"))
# Kansas Board of Agriculture (if extracted): matched by county name to the version alive that year
kb = "data/gaez/crops/ks_board_county_year.csv"
if os.path.exists(kb):
    k = pd.read_csv(kb)
    if {"year", "county", "crop", "acres", "bushels"} <= set(k.columns):
        k = k[k.flag.isna()] if "flag" in k else k   # drop rows the extractor flagged
        if "county_std" in k:
            k["county"] = k.county_std
        k["crop"] = k.crop.str.lower().str.replace("_", " ").replace({"winter wheat": "wheat", "spring wheat": "wheat"})
        k = k.groupby(["year", "county", "crop"], as_index=False)[["acres", "bushels"]].sum(min_count=1)
        k["name"] = k.county.str.upper().str.replace(r"[^A-Z ]", "", regex=True).str.strip()
        c2 = cy[cy.state == "KS"].assign(name=lambda d: d.name.str.upper().str.replace(r"[^A-Z ]", "", regex=True).str.strip())
        k = k.merge(c2[["year", "name", "id", "version", "state", "fips"]], on=["year", "name"])
        out.append(k.drop(columns=["county", "name"]).assign(source="ks_board"))
P = pd.concat(out, ignore_index=True)
P = P[(P.acres > 0) & (P.bushels > 0)]
P["yield_bu_ac"] = P.bushels / P.acres
P = P[P.yield_bu_ac.between(0.5, 120)]
cols = ["year", "id", "version", "state", "fips", "crop", "acres", "bushels", "yield_bu_ac", "source"]
P[cols].sort_values(["crop", "year", "id"]).to_csv("data/gaez/panel/county_year_yields.csv", index=False, float_format="%.2f")
print(P.groupby(["source", "state", "crop"]).year.agg(["min", "max", "count"]).to_string())
