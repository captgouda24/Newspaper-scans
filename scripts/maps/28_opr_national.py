"""Combine OPR county road-mileage shard outputs (work/national/opr/opr<year>_leaf*.json) into one table keyed by
county FIPS. Names are matched within state to the NBER/Census county list (exact after normalization, else
difflib >= 0.85). Improved miles by type are kept as JSON; improved_total falls back to the sum of types.
Output: data/national/opr_county_<year>.csv and a list of unmatched rows on stdout.
Usage: python scripts/maps/28_opr_national.py <year> [<year> ...]"""
import sys, glob, json, re, difflib, pandas as pd
ST = {"Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT",
      "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Idaho": "ID", "Illinois": "IL",
      "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
      "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
      "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
      "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
      "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
      "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
      "Indian Territory": "OK", "Oklahoma Territory": "OK", "Arizona Territory": "AZ", "New Mexico Territory": "NM"}
def norm(s):
    s = s.lower().replace("saint ", "st ").replace("st.", "st ").replace("ste.", "ste ")
    s = re.sub(r"\b(county|parish|co)\b", "", s); return re.sub(r"[^a-z]", "", s)
cp = pd.read_csv("data/raw/census/cencounts.csv", dtype={"fips": str})
cp = cp[~cp.fips.str.endswith("000")].copy(); cp["st"] = cp.name.str[:2]; cp["key"] = cp.name.str[3:].map(norm)
# historical county names -> FIPS (renamed/merged counties); defunct counties (Swanson OK, Boreman/Meyer SD) stay unmatched
ALIAS = {("PA", "center"): "42027", ("WA", "chehalis"): "53027", ("NV", "ormsby"): "32510", ("VA", "alexandria"): "51013",
         ("SD", "washabaugh"): "46071", ("MT", "deerlodge"): "30023", ("VA", "princessanne"): "51810", ("VA", "norfolk"): "51550",
         ("VA", "nansemond"): "51800", ("VA", "elizabethcity"): "51650", ("VA", "warwick"): "51700"}
for year in sys.argv[1:]:
    rows = []
    for f in sorted(glob.glob(f"work/national/opr/opr{year}_leaf*.json")):
        J = json.load(open(f))
        for r in J["rows"]:
            stn = r["state"].strip().title().replace("Of", "of")
            st = ST.get(stn)
            imp = {k.lower(): v for k, v in (r.get("improved") or {}).items() if v is not None and not any(w in k.lower() for w in ("toll", "dragged"))}
            tot_imp = r.get("improved_total_mi")
            if tot_imp is None and imp: tot_imp = sum(imp.values())
            rows.append(dict(year=int(year), state=stn, st=st, county=r["county"], total_mi=r.get("total_mi"),
                             improved_mi=tot_imp if tot_imp is not None else 0.0, improved_by_type=json.dumps(imp),
                             pct_improved_printed=r.get("pct_improved"), page=r.get("page"), shard=f.split("/")[-1]))
    D = pd.DataFrame(rows).drop_duplicates(["st", "county", "total_mi"])
    fips, how = [], []
    for r in D.itertuples():
        c = cp[cp.st == r.st]; k = norm(r.county); m = c[c.key == k]
        if (r.st, k) in ALIAS: fips.append(ALIAS[(r.st, k)]); how.append("alias"); continue
        if len(m) == 1: fips.append(m.fips.iat[0]); how.append("exact"); continue
        g = difflib.get_close_matches(k, list(c.key), n=1, cutoff=0.85)
        if g: fips.append(c[c.key == g[0]].fips.iat[0]); how.append("fuzzy")
        else: fips.append(None); how.append("none")
    D["fips"] = fips; D["fips_match"] = how
    D["share_improved"] = (D.improved_mi / D.total_mi).where(D.total_mi > 0).clip(0, 1)
    D.to_csv(f"data/national/opr_county_{year}.csv", index=False)
    print(year, len(D), "rows;", (D.fips_match == "none").sum(), "unmatched:", D[D.fips_match == "none"][["st", "county"]].values.tolist()[:40])
    print("  states:", D.st.nunique(), "national improved share:", round(D.improved_mi.sum() / D.total_mi.sum(), 4))
