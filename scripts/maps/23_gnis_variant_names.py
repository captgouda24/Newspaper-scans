"""Variant (non-official, often historical) names of the national gazetteer's populated places, from the USGS GNIS
AllNames topical gazetteer (archive 2021-08-25):
https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Archive/TopicalGazetteers/AllNames.zip
e.g. GNIS 1064836 Highland, Highland Co., Ohio <- "New Lexington" (Raup Ohio Place Names file). Used by
scripts/markets/market_place_lookup.py for market towns printed under an old name.
Usage: python scripts/maps/23_gnis_variant_names.py AllNames_20210825.txt data/national/gazetteer_gnis_variants.csv.gz"""
import csv, gzip, sys
ids = {r["gnis_id"] for r in csv.DictReader(gzip.open("data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8"))}
out = csv.writer(gzip.open(sys.argv[2], "wt", newline="", encoding="utf-8"))
out.writerow(["gnis_id", "variant", "citation"])
n = 0
with open(sys.argv[1], encoding="utf-8-sig", errors="replace") as f:
    next(f)                                          # FEATURE_ID|FEATURE_NAME|FEATURE_NAME_OFFICIAL|CITATION|DATE_CREATED
    for line in f:
        p = line.rstrip("\n").split("|")
        if len(p) < 4 or p[0] not in ids or p[2] == "Y":
            continue
        out.writerow([p[0], p[1], p[3][:160]])
        n += 1
print(n, "variant names")
