"""Extract corn/wheat/oats area, production and yield, years <= 1925, for KS NE IA OH MI MO (state and county level)
from the keyless USDA NASS Quick Stats bulk file (https://www.nass.usda.gov/datasets, qs.crops_YYYYMMDD.txt.gz).
Public domain. Usage: python3 scripts/gaez/nass_extract.py <qs.crops_*.txt.gz>
Output: data/gaez/crops/nass_1866_1925.csv.gz
"""
import sys, gzip, csv, os
STATES = {"KS", "NE", "IA", "OH", "MI", "MO"}
CROPS = {"CORN", "WHEAT", "OATS"}
os.makedirs("data/gaez/crops", exist_ok=True)
with gzip.open(sys.argv[1], "rt", encoding="latin-1") as f, gzip.open("data/gaez/crops/nass_1866_1925.csv.gz", "wt", newline="") as o:
    r = csv.reader(f, delimiter="\t"); h = next(r); ix = {c: i for i, c in enumerate(h)}
    keep = ["SOURCE_DESC", "COMMODITY_DESC", "SHORT_DESC", "STATISTICCAT_DESC", "UNIT_DESC", "AGG_LEVEL_DESC",
            "STATE_ALPHA", "STATE_FIPS_CODE", "COUNTY_CODE", "COUNTY_NAME", "ASD_DESC", "YEAR", "REFERENCE_PERIOD_DESC", "VALUE"]
    w = csv.writer(o); w.writerow(keep); n = 0
    for row in r:
        if (row[ix["STATE_ALPHA"]] in STATES and row[ix["COMMODITY_DESC"]] in CROPS and row[ix["YEAR"]].isdigit()
                and int(row[ix["YEAR"]]) <= 1925 and row[ix["STATISTICCAT_DESC"]] in ("AREA HARVESTED", "AREA PLANTED", "PRODUCTION", "YIELD")):
            w.writerow([row[ix[k]] for k in keep]); n += 1
print(n, "rows")
