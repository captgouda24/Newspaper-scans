#!/usr/bin/env python3
"""Long county x census-year x crop panel (acres, bushels) for wheat, corn, oats, 1840-1920, from the ICPSR 35206
files fetched by fetch_haines_ag.py. Output is a LOCAL working file (ICPSR terms: do not commit or upload it).

Usage: build_haines_panel.py [--src work/crops/icpsr35206] [--out work/crops/haines_county_crops_1840_1920.csv]
Crop year = census year - 1 (e.g. 1880 census reports the 1879 harvest). 1840-1870: bushels only.
"""
import argparse, pandas as pd

# dataset -> (census year, {crop: (acres var, bushels var)})
SPEC = {
    2: (1840, {"wheat": (None, "WHEAT"), "corn": (None, "CORN"), "oats": (None, "OATS")}),
    3: (1850, {"wheat": (None, "WHEAT"), "corn": (None, "CORN"), "oats": (None, "OATS")}),
    4: (1860, {"wheat": (None, "WHEAT"), "corn": (None, "CORN"), "oats": (None, "OATS")}),
    5: (1870, {"wheat": (None, ["SWHEAT", "WWHEAT"]), "corn": (None, "CORN"), "oats": (None, "OATS")}),
    6: (1880, {"wheat": ("WHEATAC", "WHEAT"), "corn": ("CORNAC", "CORN"), "oats": ("OATSAC", "OATS")}),
    7: (1890, {"wheat": ("WHEATAC", "WHEAT"), "corn": ("CORNAC", "CORN"), "oats": ("OATSAC", "OATS")}),
    8: (1900, {"wheat": ("WHEATAC", "WHEAT"), "corn": ("CORNAC", "CORN"), "oats": ("OATSAC", "OATS")}),
    9: (1910, {"wheat": ("WHEATAC", "WHEAT"), "corn": ("CORNAC", "CORN"), "oats": ("OATSAC", "OATS")}),
    10: (1920, {"wheat": ("VAR151", "VAR152"), "corn": ("VAR147", "VAR148"), "oats": ("VAR149", "VAR150")}),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="work/crops/icpsr35206")
    ap.add_argument("--out", default="work/crops/haines_county_crops_1840_1920.csv")
    a = ap.parse_args()
    out = []
    for ds, (yr, crops) in SPEC.items():
        d = pd.read_stata(f"{a.src}/35206-{ds:04d}-Data.dta", convert_categoricals=False)
        d.columns = [c.upper() for c in d.columns]
        d = d[d.COUNTY > 0]
        for crop, (ac, bu) in crops.items():
            b = d[bu].sum(axis=1, min_count=1) if isinstance(bu, list) else d[bu]
            x = pd.DataFrame({"census_year": yr, "crop_year": yr - 1, "icpsr_state": d.STATE, "county_code": d.COUNTY,
                              "name": d.NAME.astype(str).str.strip(), "crop": crop,
                              "acres": d[ac] if ac else pd.NA, "bushels": b})
            out.append(x)
    p = pd.concat(out)
    p.to_csv(a.out, index=False)
    print(len(p), p.groupby(["census_year", "crop"]).bushels.count().unstack().to_string())


if __name__ == "__main__":
    main()
