"""Rough co-op entry table (first look; data/coops/coop_entry.csv from the co-op-cards work supersedes it when it exists).

T947 grain cards (data/coops/t947_cards.csv.gz, regex parse of NARA's OCR) and Grain Dealers' Journal "organized"
items (data/coops/gdj_coop_items_focus.csv.gz). Town names are validated against GNIS populated places of the state
(the card's town field, else the first one or two words of the co-op's name: "Bode Farmers Elevator Co." -> Bode).
Entry year of a town = T947's earliest organized year (grain co-ops, organized 1880-1925), else GDJ's first
"organized" item. Output: output/coop_event/coop_entry_rough.csv (town x state).
  python3 output/coop_event/code/coop_entry_rough.py GNIS.csv.gz
"""
import sys, re
import pandas as pd

ST = {"Illinois": "IL", "North Dakota": "ND", "Nebraska": "NE", "Kansas": "KS", "Iowa": "IA", "Minnesota": "MN",
      "Missouri": "MO", "Indiana": "IN", "Montana": "MT", "Oklahoma": "OK", "Michigan": "MI", "Ohio": "OH",
      "South Dakota": "SD", "Oregon": "OR", "Wisconsin": "WI", "Washington": "WA", "Idaho": "ID", "Colorado": "CO",
      "Texas": "TX", "Wyoming": "WY", "Kentucky": "KY", "Tennessee": "TN", "Pennsylvania": "PA", "New York": "NY",
      "California": "CA", "Utah": "UT", "Arkansas": "AR", "Virginia": "VA", "Maryland": "MD", "New Mexico": "NM"}
key = lambda s: re.sub(r"[^a-z]", "", str(s).lower())
gn = pd.read_csv(sys.argv[1], dtype=str)
gn["k"] = gn.name.map(key) + "|" + gn.state
gn = gn.drop_duplicates("k").set_index("k")

t = pd.read_csv("data/coops/t947_cards.csv.gz", dtype=str)
t = t[t.grain_flag == "1"].copy()
t["st"] = t.state.map(ST)
t["org"] = pd.to_numeric(t.organized_year, errors="coerce")
t["out"] = pd.to_numeric(t.out_year, errors="coerce")
t = t[t.st.notna() & t.org.between(1880, 1925)]


def town_of(r):
    for c in [r.town, " ".join(str(r["name"]).split()[:1]), " ".join(str(r["name"]).split()[:2])]:
        k = key(c) + "|" + r.st
        if c and k in gn.index and len(key(c)) > 2:
            return gn.at[k, "name"]
    return None


t["gtown"] = t.apply(town_of, axis=1)
print("T947 grain cards organized 1880-1925:", len(t), "town found in GNIS:", t.gtown.notna().sum())
t = t[t.gtown.notna()]
T = t.groupby(["gtown", "st"]).agg(t947_year=("org", "min"), t947_n=("org", "size"),
                                   t947_out_first=("out", "min"), t947_county=("county", "first"),
                                   t947_name=("name", "first")).reset_index()
g = pd.read_csv("data/coops/gdj_coop_items_focus.csv.gz", dtype=str)
g = g[g.kw_organized == "1"].copy()
g["yr"] = pd.to_numeric(g.year, errors="coerce")
g["k"] = g.town.map(key) + "|" + g.state
g = g[g.k.isin(gn.index)]
g["gtown"] = g.k.map(gn.name)
G = g.groupby(["gtown", "state"]).agg(gdj_year=("yr", "min"), gdj_n=("yr", "size")).reset_index().rename(columns={"state": "st"})
E = T.merge(G, on=["gtown", "st"], how="outer")
E["entry_year"] = E.t947_year.fillna(E.gdj_year).astype(int)
E["entry_source"] = E.t947_year.notna().map({True: "t947", False: "gdj"})
E["gap_t947_gdj"] = E.gdj_year - E.t947_year
E = E.merge(gn.reset_index()[["k", "lat", "lon", "county"]].rename(columns={"county": "gnis_county"}),
            left_on=E.gtown.map(key) + "|" + E.st, right_on="k", how="left").drop(columns="k")
E = E.rename(columns={"gtown": "town", "st": "state"}).sort_values(["state", "town"])
E.to_csv("output/coop_event/coop_entry_rough.csv", index=False)
both = E.dropna(subset=["t947_year", "gdj_year"])
print("towns:", len(E), "T947:", E.t947_year.notna().sum(), "GDJ:", E.gdj_year.notna().sum(), "both:", len(both),
      "within +-1 yr:", round((both.gap_t947_gdj.abs() <= 1).mean(), 3))
print(E.groupby("state").size().to_dict())
