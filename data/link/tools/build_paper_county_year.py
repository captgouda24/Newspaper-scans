"""Every market_local paper (Chronicling America lccns and portal title ids) -> town -> historical county, per year.

Inputs (paths as arguments):
  --papers    canonical dataset papers table (HF captgouda24/newspaper-ads-data market_local/dataset/latest/papers.parquet,
              built by scripts/dataset/build.py): town, LoC county, state, coordinates (LoC title coordinates with
              data/ref/ca_title_coord_fixes.csv; portal titles from data/portal/reading_titles.csv)
  --coverage  canonical dataset coverage table (which papers are in the market_local scope or read; years held)
  --ahcb      Newberry Atlas of Historical County Boundaries, US_HistCounties.shp (US_AtlasHCB_Counties.zip,
              https://publications.newberry.org/ahcb/downloads/gis/; free reuse with citation)
  --gnis      USGS GNIS populated places (claude/maps data/national/gazetteer_gnis_us.csv.gz) for the few papers
              with no coordinates (town from the title)
Method (as scripts/gaez/link_papers_counties.py, extended to every state): the paper's point in the AHCB county
version alive on 1 June of each year; a point in no polygon takes the nearest polygon alive that year within 5 km.
Years: every year from the paper's first to last year held (issues in CA or the portal index), at most 1925.
Output: data/link/paper_county_year.csv.gz
"""
import argparse, re
import pandas as pd, geopandas as gpd, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--papers"); ap.add_argument("--coverage"); ap.add_argument("--ahcb"); ap.add_argument("--gnis")
ap.add_argument("--out", default="data/link/paper_county_year.csv.gz")
a = ap.parse_args()

ST = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
      "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
      "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY",
      "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
      "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
      "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND",
      "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
      "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
      "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
      "Puerto Rico": "PR", "Virgin Islands": "VI"}
# AHCB state/territory name -> modern state(s) it became
TERR = {"Dakota Territory": ("ND", "SD"), "Indian Territory": ("OK",), "Oklahoma Territory": ("OK",),
        "Alaska District": ("AK",), "Alaska Territory": ("AK",), "Alaska Department": ("AK",),
        "Hawaii Territory": ("HI",), "Hawaii Annexation": ("HI",), "Deseret": ("UT",), "Mexican Cession": ("CA",),
        "Unorganized Federal Territory": ()}


def terr_states(s):
    if s in TERR:
        return TERR[s]
    s2 = re.sub(r" Territory$", "", s)
    return (ST.get(s2, ""),)


cov = pd.read_parquet(a.coverage, columns=["lccn", "source", "year", "in_scope", "read", "has_local_report",
                                            "market_city_paper"])
g = cov.groupby("lccn").agg(cov_source=("source", "first"), y0=("year", "min"), y1=("year", "max"),
                            n_in_scope=("in_scope", "sum"), n_read=("read", "sum"),
                            n_local=("has_local_report", "sum"), market_city=("market_city_paper", "max"))
g = g[(g.n_in_scope > 0) | (g.n_read > 0)].reset_index()
P = pd.read_parquet(a.papers)
P = P[["lccn", "source", "title", "town", "county", "state", "state_abbr", "lat", "lon", "coord_fixed",
       "first_year_held", "last_year_held"]].rename(columns={"source": "site", "county": "loc_county"})
d = g.merge(P, on="lccn", how="left")
EXTRA = {   # LoC records not in the papers table (loc.gov item JSON, 2026-12-17); SN* are upper-case duplicates of sn*
    "2010218501": ("The Inter-mountain farmer (Salt Lake City, Utah)", "Salt Lake City", "Salt Lake", "Utah"),
    "sn93070024": ("Indian Progress (Wind River, Wyo.)", "Fort Washakie", "Fremont", "Wyoming")}
for i in d.index[d.title.isna()]:
    l = d.at[i, "lccn"]
    if l.lower() in set(P.lccn) and l != l.lower():
        r0 = P[P.lccn == l.lower()].iloc[0]
        for c in ["title", "town", "loc_county", "state", "state_abbr", "lat", "lon", "first_year_held", "last_year_held"]:
            d.at[i, c] = r0[c]
    elif l in EXTRA:
        d.loc[i, ["title", "town", "loc_county", "state"]] = list(EXTRA[l])
d["state"] = d.state.fillna("")
d["state_abbr"] = d.state_abbr.fillna(d.state.map(ST))
d["coord_source"] = np.where(d.lat.notna(), np.where(d.coord_fixed.fillna(False).astype(bool), "title_fixed", "title"), "")

# papers without coordinates: town from the title "(Town, St.)" or the title itself, GNIS by town + state
gn = pd.read_csv(a.gnis, dtype=str)
gn["k"] = gn.name.str.lower().str.replace(r"[^a-z]", "", regex=True) + "|" + gn.state
gn = gn.drop_duplicates("k").set_index("k")
for i in d.index[d.lat.isna()]:
    t = str(d.at[i, "town"] or "")
    if not t or t == "nan":
        m = re.match(r"(?:The )?([A-Z][a-z]+(?: [A-Z][a-z]+)?)", str(d.at[i, "title"] or ""))
        t = m.group(1) if m else ""
    k = re.sub(r"[^a-z]", "", t.lower()) + "|" + str(d.at[i, "state_abbr"])
    if k in gn.index:
        d.loc[i, ["lat", "lon", "town"]] = [float(gn.at[k, "lat"]), float(gn.at[k, "lon"]), gn.at[k, "name"]]
        d.at[i, "coord_source"] = "gnis_title_town"

# coordinates whose AHCB state is not the paper's (multi-town LoC records geocoded to another town, e.g. Julesburg,
# Colo. placed at Big Springs, Neb.; Emmons County Record, D.T., at Williamsport, Ind.): re-geocode each listed town
# in the paper's state (title state first) with GNIS
ABBR = {"ala": "AL", "ariz": "AZ", "ark": "AR", "cal": "CA", "calif": "CA", "colo": "CO", "conn": "CT", "del": "DE",
        "d.c": "DC", "fla": "FL", "ga": "GA", "ill": "IL", "ind": "IN", "ia": "IA", "iowa": "IA", "kan": "KS",
        "kans": "KS", "ky": "KY", "la": "LA", "me": "ME", "md": "MD", "mass": "MA", "mich": "MI", "minn": "MN",
        "miss": "MS", "mo": "MO", "mont": "MT", "neb": "NE", "nebr": "NE", "nev": "NV", "n.h": "NH", "n.j": "NJ",
        "n.m": "NM", "n.mex": "NM", "n.y": "NY", "n.c": "NC", "n.d": "ND", "n. dak": "ND", "ohio": "OH", "okla": "OK",
        "ok": "OK", "or": "OR", "ore": "OR", "oreg": "OR", "pa": "PA", "r.i": "RI", "s.c": "SC", "s.d": "SD",
        "s. dak": "SD", "tenn": "TN", "tex": "TX", "texas": "TX", "utah": "UT", "vt": "VT", "va": "VA", "wash": "WA",
        "w. va": "WV", "w.va": "WV", "wis": "WI", "wyo": "WY", "i.t": "OK", "o.t": "OK", "ind. ter": "OK",
        "okla. ter": "OK"}
ABBR.update({k.lower(): v for k, v in ST.items()})


def title_states(t):
    out = []
    for par in re.findall(r"\(([^()]*)\)", str(t or "")) + re.findall(r"\[([^\[\]]*)\]", str(t or "")):
        for part in re.split(r"[;,\[\]]", par):
            k = part.strip().lower().rstrip(".").strip()
            if k in ABBR:
                out.append(ABBR[k])
    return list(dict.fromkeys(out))


d["title_states"] = d.title.map(title_states)
Vs = gpd.read_file(a.ahcb, columns=["STATE_TERR", "START_N", "END_N"])
Vs = Vs[(Vs.START_N <= 19250601) & (Vs.END_N >= 18300601)].to_crs(5070)


def point_states(df):
    g_ = gpd.GeoDataFrame(df[["lccn"]], geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326).to_crs(5070)
    jj_ = gpd.sjoin(g_, Vs, how="left", predicate="within")
    return jj_.groupby("lccn").STATE_TERR.agg(lambda s: {x for v in s.dropna() for x in terr_states(v)})


has = d[d.lat.notna()]
ps = point_states(has)
d["point_ok"] = [(l not in ps.index) or bool(ps[l] & (set(ts) | {sa})) if la == la else True
                 for l, ts, sa, la in zip(d.lccn, d.title_states, d.state_abbr, d.lat)]
bad = d.index[~d.point_ok]
for i in bad:
    m_ = re.search(r"\(\[?([^,()\[\]]+)", str(d.at[i, "title"] or ""))      # the title's town first
    towns = ([m_.group(1).strip()] if m_ else []) + [t.strip() for t in str(d.at[i, "town"] or "").split(";") if t.strip()]
    sts = list(dict.fromkeys(d.at[i, "title_states"] + [d.at[i, "state_abbr"]]))
    hit = None
    for st in sts:
        for t in towns:
            k = re.sub(r"[^a-z]", "", t.lower()) + "|" + str(st)
            if k in gn.index:
                hit = (float(gn.at[k, "lat"]), float(gn.at[k, "lon"]), gn.at[k, "name"], st); break
        if hit:
            break
    if hit:
        d.loc[i, ["lat", "lon", "town"]] = list(hit[:3]); d.at[i, "state_abbr"] = hit[3]
        d.at[i, "coord_source"] = "gnis_regeocoded"
    else:
        d.at[i, "coord_source"] = d.at[i, "coord_source"] + ";state_mismatch"
print("coordinates in another state:", len(bad), "re-geocoded:", (d.coord_source == "gnis_regeocoded").sum())
print(d.loc[bad, ["lccn", "title", "town", "state_abbr", "coord_source"]].to_string())

# coordinates in the wrong same-name town (LoC geocoder: "Rich Hill, Mo." placed in Livingston Co., not Bates;
# Pomeroy, O. placed at Columbus): where GNIS has the title's town (or a listed town) in the paper's state AND in one
# of LoC's place-of-publication counties, and the paper's point is over 10 km from it, use the GNIS point
nmc = lambda x: re.sub(r"[^a-z]", "", str(x).lower().replace("saint", "st").replace("county", ""))
gn2 = pd.read_csv(a.gnis, dtype=str)
gn2["k"] = gn2.name.str.lower().str.replace(r"[^a-z]", "", regex=True) + "|" + gn2.state + "|" + gn2.county.map(nmc)
gn2 = gn2.drop_duplicates("k").set_index("k")
nfix = 0
for i in d.index[d.lat.notna() & d.loc_county.notna()]:
    m_ = re.search(r"\(\[?([^,()\[\]]+)", str(d.at[i, "title"] or ""))
    towns = ([m_.group(1).strip()] if m_ else []) + [t.strip() for t in str(d.at[i, "town"] or "").split(";") if t.strip()]
    cnts = [nmc(c) for c in str(d.at[i, "loc_county"]).split(";")]
    for t in towns:
        hit = None
        for c in cnts:
            k = re.sub(r"[^a-z]", "", t.lower()) + "|" + str(d.at[i, "state_abbr"]) + "|" + c
            if k in gn2.index:
                hit = gn2.loc[k]; break
        if hit is not None:
            la, lo_ = float(hit.lat), float(hit.lon)
            dist = 6371 * np.hypot(np.radians(la - d.at[i, "lat"]),
                                   np.radians(lo_ - d.at[i, "lon"]) * np.cos(np.radians(la)))
            if dist > 10:
                d.loc[i, ["lat", "lon", "town"]] = [la, lo_, hit["name"]]
                d.at[i, "coord_source"] = "gnis_loc_county"; nfix += 1
            break
print("re-placed in LoC's county via GNIS:", nfix)

d["y0"] = d[["y0", "first_year_held"]].min(axis=1).astype(int)
d["y1"] = d[["y1", "last_year_held"]].max(axis=1).clip(upper=1925).astype(int)
d.loc[d.y0 > d.y1, "y0"] = d.y1
pts = d[d.lat.notna()].copy()
pts = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=4326)

V = gpd.read_file(a.ahcb)
lo, hi = int(d.y0.min()) * 10000 + 601, 19250601
V = V[(V.START_N <= hi) & (V.END_N >= lo)][["ID", "VERSION", "NAME", "FIPS", "STATE_TERR", "CNTY_TYPE",
                                             "START_N", "END_N", "geometry"]]
V = V.to_crs(5070); pts = pts.to_crs(5070)
j = gpd.sjoin(pts[["lccn", "geometry"]], V, how="inner", predicate="within").drop(columns="index_right")

rows = []
pidx = pts.set_index("lccn")
jj = {k: v for k, v in j.groupby("lccn")}
for r in d.itertuples():
    for y in range(r.y0, r.y1 + 1):
        rows.append((r.lccn, y))
Y = pd.DataFrame(rows, columns=["lccn", "year"])
Y["date_n"] = Y.year * 10000 + 601
m = Y.merge(j.drop(columns="geometry"), on="lccn", how="left")
m = m[(m.START_N <= m.date_n) & (m.END_N >= m.date_n)]
m["method"] = "within"
# several polygons alive (overlapping claims, e.g. disputed or attached areas): prefer CNTY_TYPE County, then smaller
m = m.merge(V[["ID", "VERSION"]].assign(area=V.geometry.area), on=["ID", "VERSION"])
m = m.sort_values(["lccn", "year", "area"]).drop_duplicates(["lccn", "year"])
miss = Y.merge(m[["lccn", "year"]], how="left", indicator=True)
miss = miss[(miss._merge == "left_only") & miss.lccn.isin(pidx.index)].drop(columns="_merge")
near = []
for y, grp in miss.groupby("year"):
    Vy = V[(V.START_N <= y * 10000 + 601) & (V.END_N >= y * 10000 + 601)]
    pg = gpd.GeoDataFrame(grp, geometry=pidx.loc[grp.lccn].geometry.values, crs=5070)
    nn = gpd.sjoin_nearest(pg, Vy, how="inner", max_distance=5000, distance_col="dist_m")
    near.append(nn.drop(columns=["geometry", "index_right"]).drop_duplicates(["lccn", "year"]))
if near:
    nn = pd.concat(near); nn["method"] = "nearest_5km"
    m = pd.concat([m, nn])
out = Y.merge(m[["lccn", "year", "ID", "VERSION", "NAME", "FIPS", "STATE_TERR", "CNTY_TYPE", "method"]],
              on=["lccn", "year"], how="left")
out = out.merge(d[["lccn", "site", "cov_source", "title", "town", "state_abbr", "loc_county", "lat", "lon",
                   "coord_source", "n_in_scope", "n_read", "n_local", "market_city"]], on="lccn", how="left")
out["method"] = out.method.fillna(pd.Series(np.where(out.lat.isna(), "no_coordinates", "no_county_polygon"), index=out.index))
out["county_state"] = out.STATE_TERR.fillna("")
out = out.merge(d[["lccn", "title_states"]], on="lccn", how="left")
out["in_state"] = [bool(s) and bool(set(terr_states(s)) & (set(ts) | {st})) for s, st, ts in
                   zip(out.STATE_TERR.fillna(""), out.state_abbr, out.title_states)]
nm = lambda s: re.sub(r"[^a-z]", "", str(s).lower().replace("saint", "st").replace("county", ""))
out["loc_county_agrees"] = [bool(a_) and nm(b_) in {nm(x) for x in a_.split(";")}
                            for a_, b_ in zip(out.loc_county.fillna(""), out.NAME.fillna(""))]
out["multi_town"] = out.town.fillna("").str.contains(";")
out = out.rename(columns={"state_abbr": "town_state", "ID": "county_id", "VERSION": "county_version",
                          "NAME": "county_name", "FIPS": "county_fips", "CNTY_TYPE": "county_type",
                          "site": "source_site", "cov_source": "source"})
out["county_version"] = out.county_version.astype("Int64")
cols = ["lccn", "source", "source_site", "title", "town", "town_state", "lat", "lon", "coord_source", "year",
        "county_id", "county_version", "county_name", "county_fips", "county_state", "county_type", "in_state",
        "method", "loc_county", "loc_county_agrees", "multi_town", "market_city", "n_in_scope", "n_read", "n_local"]
out = out[cols].sort_values(["lccn", "year"])
out.to_csv(a.out, index=False, float_format="%.6f")
pp = out.groupby("lccn").agg(ok=("county_id", lambda s: s.notna().all()), any_=("county_id", lambda s: s.notna().any()),
                             read=("n_read", "first"), loc=("n_local", "first"))
print("papers", len(pp), "all years linked", pp.ok.sum(), "some years", pp.any_.sum())
print("read papers", (pp.read > 0).sum(), "linked", ((pp.read > 0) & pp.any_).sum(),
      "| with local", (pp["loc"] > 0).sum(), "linked", ((pp["loc"] > 0) & pp.any_).sum())
print("rows", len(out), out.method.value_counts().to_dict())
print("in_state", out.in_state.mean(), "loc county agrees", out[out.county_id.notna()].loc_county_agrees.mean())
