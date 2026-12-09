"""County corn/wheat/oats acres and production in bushels (_a = acres, _y = bushels) and farm values for 1910 and 1920 censuses, KS NE IA (+ other Plains
states in the file), at 1910 county boundaries, from Hornbeck (2012, AER) Dust Bowl replication data.

Source: Harvard Dataverse doi:10.7910/DVN/CLRPAV, file AER_2009_1347_Data_Code.rar (datafile 2328562), CC0 1.0.
Census "1910" crop figures are for the 1909 harvest, "1920" for 1919.
Usage: python3 scripts/gaez/hornbeck_crops.py <path to AER_2009_1347_Data_Code.rar>
Output: data/gaez/crops/hornbeck_census_1910_1920.csv
"""
import sys, os, io
import libarchive, pandas as pd

buf = io.BytesIO()
with libarchive.file_reader(sys.argv[1]) as a:
    for e in a:
        if e.pathname.endswith("DustBowl_All_base1910.dta"):
            for b in e.get_blocks():
                buf.write(b)
buf.seek(0)
d = pd.read_stata(buf)
d = d[d.year.isin([1910, 1920]) & d.corn_grain_a.notna()]
keep = ["state", "fips", "name", "year", "county_acres", "farmland", "cropland_harvested",
        "corn_grain_a", "corn_grain_y", "wheat_a", "wheat_y", "oats_a", "oats_y"]
keep += ["value_landbuildings", "value_land", "value_buildings", "value_crops"]   # $ totals
d = d[d.state.isin([19, 20, 31])]   # IA KS NE (file also has other Plains states)
d = d[[c for c in dict.fromkeys(keep) if c in d.columns]]
os.makedirs("data/gaez/crops", exist_ok=True)
d.to_csv("data/gaez/crops/hornbeck_census_1910_1920.csv", index=False)
print(d.shape, d.groupby(["state", "year"]).size().to_dict())
print(d.describe().T[["mean", "min", "max"]])
