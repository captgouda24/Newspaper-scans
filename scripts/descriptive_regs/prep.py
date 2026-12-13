#!/usr/bin/env python3
"""Inputs for the 2026-12-13 re-run of the standard descriptive regressions (notes/descriptive_regs_2026-12-13.md).

From a fresh canonical build (scripts/dataset/build.py -> prices.parquet, papers.parquet) this writes, into OUT:

  prices_<sample>.parquet   the canonical prices with the paper columns filled for the portal papers (Advantage
                            Archives `adv*`, UNL `unl*`; the canonical build takes paper metadata from ca_titles.csv
                            only, so their paper_town/state/lat/lon are empty there) and a `source` column
                            (ca / portal), for samples all, ne (Nebraska), ne_ca, ne_portal
  papers_all.parquet        papers with lat/lon, CA + portal (input of scripts/rail/rail_network_distance.py)
  lccns_missing.csv         lccns with home-tier quotes of the eight products that have no row in
                            data/rail_distance/town_rail_dist.csv.gz (rail distances to compute)
  ma_panel.csv.gz           issue x product log prices in the format of output/rail_price_regs/panel.csv.gz (input of
                            scripts/market_access/ma_price_regs.py and, through it, scripts/passthrough/passthrough.py),
                            built from the canonical rows (see build_ma_panel)
  town_county1890.csv       town -> 1890 county (DH gisid), for every price town: the 2026-12-08 point-in-polygon
                            placement where the town had one, else a state + county-name match to the DH 1890 counties

Usage: python3 scripts/descriptive_regs/prep.py <build_dir> <out_dir>
"""
import sys, re, numpy as np, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
bdir, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

ABBR = {"Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Connecticut": "CT",
        "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Idaho": "ID",
        "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
        "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
        "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
        "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
        "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
        "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
        "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
        "Wisconsin": "WI", "Wyoming": "WY", "Alaska": "AK", "Hawaii": "HI", "Puerto Rico": "PR"}

p = pd.read_parquet(bdir / "prices.parquet")
papers = pd.read_parquet(bdir / "papers.parquet")
pt = pd.read_csv(ROOT / "data/portal/reading_titles.csv", dtype=str)
pt["town"] = pt.city.str.title()
pt["county"] = pt.county.str.title()
pt["lat"], pt["lon"] = pd.to_numeric(pt.lat), pd.to_numeric(pt.lon)
p["source"] = np.where(p.lccn.str.match(r"^(adv|unl)"), "portal", "ca")
port = pt.set_index("lccn")
m = p.source == "portal"
for c, s in [("paper_title", "title"), ("paper_town", "town"), ("paper_county", "county"), ("paper_state", "state"),
             ("paper_lat", "lat"), ("paper_lon", "lon")]:
    p.loc[m, c] = p.loc[m, "lccn"].map(port[s]).values
print("portal quotes", int(m.sum()), "of which with paper state", int(p.loc[m, "paper_state"].notna().sum()))
# Reprinted old market reports ("Twenty-Four Years Ago", "One year ago", "Ravenna 43 Years Ago"): their prices are
# dated by the issue, not by the year they belong to, so they are dropped here (2026-12-13; the build keeps them).
ago = (p.heading.fillna("").str.contains(r"\byears? ago\b|\bago (?:this week|today)\b", case=False, regex=True)
       | p.section.fillna("").str.contains(r"\byears? ago\b", case=False, regex=True))
print("dropped 'years ago' reprint rows", int(ago.sum()), "issues", p.loc[ago, "issue_id"].nunique(),
      "analysis_default", int((ago & (p.analysis_default == 1)).sum()),
      "Nebraska", int((ago & (p.paper_state == "Nebraska")).sum()))
p[ago][["issue_id", "lccn", "date", "heading", "section", "commodity_text", "price_text", "product", "analysis_default"]
       ].to_csv(out / "dropped_years_ago.csv", index=False)
p = p[~ago].copy()
# town names: portal cities are lower case in reading_titles; CA towns in Nebraska carry LoC's spelling
ca_ne = set(p.loc[(p.source == "ca") & (p.paper_state == "Nebraska"), "paper_town"].dropna())
pn = set(p.loc[m, "paper_town"].dropna())
print("portal towns", len(pn), "also a CA price town", len(pn & ca_ne), sorted(pn & ca_ne)[:40])

for name, sel in [("all", slice(None)), ("ne", p.paper_state == "Nebraska"),
                  ("ne_ca", (p.paper_state == "Nebraska") & (p.source == "ca")),
                  ("ne_portal", (p.paper_state == "Nebraska") & (p.source == "portal"))]:
    s = p[sel]
    s.to_parquet(out / f"prices_{name}.parquet", index=False)
    print(name, len(s), "quotes", s.lccn.nunique(), "papers")

# papers with coordinates, CA + portal (for the rail distances)
pp = papers[["lccn", "lat", "lon"]].copy() if "lat" in papers else papers.reset_index()[["lccn", "lat", "lon"]]
pp = pd.concat([pp, pt[["lccn", "lat", "lon"]]]).drop_duplicates("lccn")
pp.to_parquet(out / "papers_all.parquet", index=False)
STD = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
       "butter": "lb", "eggs": "doz"}
need = set(p.loc[(p.place_tier == "home") & p["product"].isin(list(STD)), "lccn"].unique())
have = set(pd.read_csv(ROOT / "data/rail_distance/town_rail_dist.csv.gz", usecols=["lccn"]).lccn.unique())
miss = sorted(need - have)
pd.DataFrame({"lccn": miss}).to_csv(out / "lccns_missing.csv", index=False)
print("lccns needing rail distance", len(need), "missing", len(miss))


# ---------------------------------------------------------------- MA / pass-through panel
def build_ma_panel(p):
    """The issue x product panel of output/rail_price_regs/panel.csv.gz, rebuilt from the canonical rows.

    2026-12-08 rules (scripts/rail/rail_price_regs.py load_prices): nine products in their standard unit (wheat, corn,
    oats, potatoes $/bu; hogs, cattle $/cwt; butter $/lb; eggs $/doz; hay $/ton), price_flag ok/inferred/guessed,
    price_check ok, selling rows dropped, rows > 4x from the product-decade median dropped, one observation = median
    log price of an issue's rows for a product. Canonical equivalents: the reading in use; home-tier quotes; the
    buy side = analysis_default == 1 (as in the 2026-12-09 population regressions and the rail-distance panel);
    price_std_best (the standard-unit price, with high/medium repairs). Town = paper town + state."""
    STD9 = dict(STD, hay="ton")
    s = p[(p.place_tier == "home") & p["product"].isin(list(STD9)) & (p.analysis_default == 1)].copy()
    s = s[s.unit_std == s["product"].map(STD9)]
    s = s[~((s["product"] == "hogs_live") & (s.form.fillna("").astype(str) == "dressed"))]
    s = s[(s.price_check == "ok") & s.price_flag.isin(["ok", "inferred", "guessed"]) & (s.price_std_best > 0)]
    s = s[(s.year >= 1870) & (s.year <= 1922) & s.paper_state.notna()]
    s["usd_std"] = s.price_std_best.astype(float)
    s["dec"] = s.date.astype(str).str[:3]
    med = s.groupby(["product", "dec"]).usd_std.transform("median")
    s = s[(s.usd_std / med).between(0.25, 4)]
    s["guessed"] = s.price_flag == "guessed"
    s["issue"] = s.issue_id
    s["date"] = s.date.astype(str).str[:10]
    g = (s.groupby(["issue", "lccn", "date", "product", "paper_town", "paper_state", "paper_county", "source"])
          .agg(lp=("usd_std", lambda v: float(np.median(np.log(v)))), n_rows=("usd_std", "size"),
               guessed=("guessed", "max"), lat=("paper_lat", "first"), lon=("paper_lon", "first")).reset_index())
    g["state"] = g.paper_state.map(ABBR)
    g["town_key"] = g.paper_town.str.lower().str.replace(r"[^a-z]", "", regex=True) + "_" + g.state
    g["name"] = g.paper_town
    bm = pd.read_csv(ROOT / "data/rail_price_regs/chicago_benchmarks.csv")
    bm["lchi"] = np.log(bm.usd)
    g["ym"] = g.date.str[:7]
    g = g.merge(bm[["product", "ym", "lchi"]], on=["product", "ym"], how="left")
    g["gap"] = g.lp - g.lchi
    return g


def norm(x):
    x = str(x).lower().replace("saint ", "st ").replace("st. ", "st ")
    return re.sub(r"[^a-z]", "", x)


g = build_ma_panel(p)
# towns -> DH 1890 county
old = pd.read_csv(ROOT / "data/market_access/town_county1890.csv")
ids = pd.read_csv(ROOT / "data/market_access/county_ma_1870_1920.csv.gz", usecols=["gisid", "STATENAM", "NHGISNAM"]
                  ).drop_duplicates("gisid")
ids["k"] = ids.STATENAM.map(norm) + "|" + ids.NHGISNAM.map(norm)
kk = ids.drop_duplicates("k", keep=False).set_index("k").gisid
tw = g.groupby("town_key").agg(name=("name", "first"), state=("state", "first"), paper_state=("paper_state", "first"),
                               county=("paper_county", "first"), lat=("lat", "median"), lon=("lon", "median")).reset_index()
# 2026-12-08 placement by (town name, state)
old["k2"] = old.name.map(norm) + "_" + old.state
o = old.drop_duplicates("k2").set_index("k2")
tw["k2"] = tw.name.map(norm) + "_" + tw.state
tw["gisid"] = tw.k2.map(o.gisid)
tw["match"] = np.where(tw.gisid.notna(), "pip_2026-12-08", "")
# else: the paper's county name (first of "A;B") in the 1890 county list of its state
first_cty = tw.county.fillna("").str.split(";").str[0].str.replace(r" County$", "", regex=True)
nm = tw.paper_state.map(norm) + "|" + first_cty.map(norm)
fill = tw.gisid.isna() & nm.isin(kk.index)
tw.loc[fill, "gisid"] = nm[fill].map(kk)
tw.loc[fill, "match"] = "county_name"
tw["county1890"] = tw.gisid.map(ids.set_index("gisid").NHGISNAM)
tw["state1890"] = tw.gisid.map(ids.set_index("gisid").STATENAM)
print("towns", len(tw), "placed", int(tw.gisid.notna().sum()), tw.match.value_counts().to_dict())
tw.drop(columns=["k2"]).to_csv(out / "town_county1890.csv", index=False)
g.to_csv(out / "ma_panel.csv.gz", index=False, float_format="%.6g")
print("ma panel obs", len(g), "issues", g.issue.nunique(), "towns", g.town_key.nunique())
