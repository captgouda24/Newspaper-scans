#!/usr/bin/env python3
"""County market access by decade, 1870-1920, on 1890 county boundaries.

MA_o,t = sum_{d != o} tau_od,t^(-theta) * N_d,t        (Donaldson & Hornbeck 2016; Hornbeck & Rotemberg 2024)

Inputs (none committed; all are public replication data, see notes in output/market_access/README.md):
  --costs   DH (2015) RR_NetworkDatabase_DH_Oct2015/Data/Transportation_Costs_AllDecades/NSFtranspCost.dta
            (HF captgouda24/newspaper-ads-data maps/nber/DH2015.rar): county-to-county least-cost freight, $/ton,
            network of each decade 1830-1920, 1890 cost parameters and 1890 county definitions.
  --costid  Cost_ID_county.xlsx from the same folder (gis id -> ICPSR state/county, NHGIS codes, centroid).
  --hrdir   generate_prestructural/ from Hornbeck & Rotemberg (2024) replication package (Harvard Dataverse
            doi:10.7910/DVN/RTFFRU, generate_prestructural.zip): input/02896-00{11,15,18,20,22,24}-Data.dta
            = Haines ICPSR 2896 county files 1870, 1880, 1890, 1900, 1910, 1920 (totpop), and
            borderfix/Intersections1890_{year}.csv = area overlaps of decade-year counties with 1890 counties.
  --shp     US_county_1890.shp (DH NetworkComponents/County boundaries and centroids), for placing towns.

tau = 1 + c / Pbar with Pbar = $38.7/ton (HR 2024 calibrated average value per ton of shipped goods); theta 8.22
(DH 2016 baseline) and 3.05 (HR 2024 estimate). A "raw" DH-literal version raises c ($/ton) itself to -8.22.

Outputs (data/market_access/):
  county_ma_1870_1920.csv.gz   one row per 1890 county x decade
  county_pop_1890bounds.csv.gz population on 1890 boundaries by decade
  pair_cost_sample.csv.gz      bilateral freight cost among the price-sample counties, by decade
  town_county1890.csv          price town -> 1890 county (point in polygon)
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

DECADES = [1870, 1880, 1890, 1900, 1910, 1920]
HAINES = {1870: "0011", 1880: "0015", 1890: "0018", 1900: "0020", 1910: "0022", 1920: "0024"}
PBAR = 38.7
THETAS = {"822": 8.22, "305": 3.05}
ROOT = Path(__file__).resolve().parents[2]


def key(st, cty):
    st = pd.to_numeric(pd.Series(st), errors="coerce").fillna(-1)
    cty = pd.to_numeric(pd.Series(cty), errors="coerce").fillna(-1)
    return pd.Series(st).astype(int).astype(str).str.zfill(2).values + "_" + pd.Series(cty).astype(int).astype(str).str.zfill(4).values


def population(hrdir, ids):
    """County population on 1890 boundaries: area-weighted reallocation of each census's counties."""
    out = pd.DataFrame({"gisid": ids.gisid, "k": ids.k, "kn": ids.kn})
    for y in DECADES:
        h = pd.read_stata(hrdir / f"input/02896-{HAINES[y]}-Data.dta", convert_categoricals=False)
        h = h[(h.county > 0) & h.totpop.notna()]
        h = h.assign(k=key(h.state, h.county)).groupby("k", as_index=False)["totpop"].sum()
        if y == 1890:
            p = h.set_index("k").totpop
            # Oklahoma Territory 1890 counties have no ICPSR code in the DH key: match Haines state 53 by name
            hn = pd.read_stata(hrdir / f"input/02896-{HAINES[y]}-Data.dta", convert_categoricals=False)
            hn = hn[(hn.state == 53) & (hn.county > 0)]
            ok = dict(zip(hn.name.str.upper().str.strip(), hn.totpop))
            nok = ids[ids.ICPSRST.isna()].set_index("k").NHGISNAM.str.upper().map(ok).dropna()
            p = pd.concat([p, nok[~nok.index.duplicated()]])
        else:
            x = pd.read_csv(hrdir / f"borderfix/Intersections1890_{y}.csv",
                            usecols=["NHGISST", "NHGISCTY", "ICPSRST_1", "ICPSRCTY_1", f"Area{y}", "area_int"])
            x = x.dropna(subset=["NHGISST", "NHGISCTY", "ICPSRST_1", "ICPSRCTY_1"])
            x["k90"], x["ky"] = key(x.NHGISST, x.NHGISCTY), key(x.ICPSRST_1, x.ICPSRCTY_1)
            x["w"] = (x.area_int / x[f"Area{y}"]).clip(0, 1)
            x = x.merge(h.rename(columns={"k": "ky"}), on="ky", how="inner")
            p = (x.w * x.totpop).groupby(x.k90).sum()
            cov = h.totpop.sum()
            p.index = p.index.map(dict(zip(ids.kn, ids.k)))
            print(f"pop {y}: census total {cov:,.0f}, reallocated {p.sum():,.0f} ({p.sum() / cov:.3f})")
        out[f"pop{y}"] = out.k.map(p).fillna(0.0)
    return out


def load_costs(path, n):
    cols = ["gisid_origin", "gisid_destination"] + [f"cost{y}" for y in DECADES]
    C = {y: np.full((n, n), np.nan, dtype=np.float32) for y in DECADES}
    for ch in pd.read_stata(path, columns=cols, chunksize=1_000_000):
        o = ch.gisid_origin.to_numpy(int) - 1
        d = ch.gisid_destination.to_numpy(int) - 1
        for y in DECADES:
            C[y][o, d] = ch[f"cost{y}"].to_numpy(np.float32)
    return C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--costs", required=True)
    ap.add_argument("--costid", required=True)
    ap.add_argument("--hrdir", required=True, type=Path)
    ap.add_argument("--shp", required=True)
    ap.add_argument("--towns", default=ROOT / "output/rail_price_regs/towns.csv")
    ap.add_argument("--gnis", default=ROOT / "data/national/gazetteer_gnis_us.csv.gz")
    ap.add_argument("--out", default=ROOT / "data/market_access", type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    ids = pd.read_excel(a.costid).rename(columns={"gis id": "gisid"}).sort_values("gisid").reset_index(drop=True)
    n = len(ids)
    assert (ids.gisid.values == np.arange(1, n + 1)).all()
    ids["k"] = key(ids.ICPSRST, ids.ICPSRCTY)
    ids.loc[ids.ICPSRST.isna(), "k"] = "N" + key(ids.NHGISST, ids.NHGISCTY)[ids.ICPSRST.isna().values]
    ids["kn"] = key(ids.NHGISST, ids.NHGISCTY)
    assert ids.k.is_unique and ids.kn.is_unique
    pop = population(a.hrdir, ids)
    pop = pop.merge(ids[["gisid", "STATENAM", "NHGISNAM", "NHGISST", "NHGISCTY", "ICPSRST", "ICPSRCTY"]], on="gisid")
    pop.drop(columns=["k", "kn"]).to_csv(a.out / "county_pop_1890bounds.csv.gz", index=False, float_format="%.1f")

    C = load_costs(a.costs, n)
    off = ~np.eye(n, dtype=bool)
    chi = int(ids.index[(ids.STATENAM == "Illinois") & (ids.NHGISNAM == "Cook")][0])
    nyc = int(ids.index[(ids.STATENAM == "New York") & (ids.NHGISNAM == "New York")][0])
    N70 = pop.pop1870.to_numpy(float)
    rows = []
    for y in DECADES:
        c = C[y].astype(float)
        bad = np.isnan(c).sum()
        Ny = pop[f"pop{y}"].to_numpy(float)
        rec = {"gisid": ids.gisid, "year": y, "n_cost_missing": np.isnan(c).sum(1)}
        tau = 1 + c / PBAR
        for tag, th in THETAS.items():
            W = np.where(off & ~np.isnan(tau), tau ** -th, 0.0)
            rec[f"ma{tag}"] = W @ Ny
            rec[f"ma{tag}_pop1870"] = W @ N70
        Wr = np.where(off & ~np.isnan(c) & (c > 0), np.where(c > 0, c, 1) ** -8.22, 0.0)
        rec["ma822raw"] = Wr @ Ny
        rec["cost_chicago"] = c[:, chi]
        rec["cost_newyork"] = c[:, nyc]
        rows.append(pd.DataFrame(rec))
        print(f"{y}: missing cost cells {bad}, total pop {Ny.sum():,.0f}")
    ma = pd.concat(rows)
    for v in [c for c in ma.columns if c.startswith("ma")]:
        ma["ln" + v] = np.log(ma[v].where(ma[v] > 0))
    ma["lntau_chicago"] = np.log1p(ma.cost_chicago / PBAR)
    ma["lntau_newyork"] = np.log1p(ma.cost_newyork / PBAR)
    ma = ma.merge(ids[["gisid", "STATENAM", "NHGISNAM", "ICPSRST", "ICPSRCTY"]], on="gisid")
    ma = ma.merge(pop[["gisid"] + [f"pop{y}" for y in DECADES]], on="gisid")
    ma["pop_own"] = [getattr(r, f"pop{r.year}") for r in ma[["year"] + [f"pop{y}" for y in DECADES]].itertuples()]
    ma = ma.drop(columns=[f"pop{y}" for y in DECADES])
    ma.to_csv(a.out / "county_ma_1870_1920.csv.gz", index=False, float_format="%.6g")

    # towns -> 1890 county (point in polygon), then bilateral costs among sample counties
    import geopandas as gpd
    shp = gpd.read_file(a.shp)
    shp["kn"] = key(shp.NHGISST, shp.NHGISCTY)
    shp = shp.merge(ids[["kn", "gisid"]], on="kn", how="left")
    tw = pd.read_csv(a.towns)
    g = pd.read_csv(a.gnis, usecols=["gnis_id", "lat", "lon", "county"])
    tw = tw.merge(g, on="gnis_id", how="left")
    pts = gpd.GeoDataFrame(tw, geometry=gpd.points_from_xy(tw.lon, tw.lat), crs=4326).to_crs(shp.crs)
    j = gpd.sjoin(pts, shp[["gisid", "STATENAM", "NHGISNAM", "geometry"]], how="left", predicate="within")
    j = j.drop_duplicates("town_key")
    miss = j.gisid.isna()
    if miss.any():  # nearest polygon (coastline / lake-shore towns)
        nn = gpd.sjoin_nearest(pts[miss.values], shp[["gisid", "STATENAM", "NHGISNAM", "geometry"]], how="left")
        j.loc[miss, ["gisid", "STATENAM", "NHGISNAM"]] = nn.drop_duplicates("town_key")[["gisid", "STATENAM", "NHGISNAM"]].values
    tc = j[["town_key", "name", "state", "gnis_id", "lat", "lon", "county", "gisid", "STATENAM", "NHGISNAM"]].rename(
        columns={"county": "gnis_county", "NHGISNAM": "county1890", "STATENAM": "state1890"})
    tc["gisid"] = tc.gisid.astype(int)
    tc.to_csv(a.out / "town_county1890.csv", index=False)
    print(f"towns {len(tc)}, counties {tc.gisid.nunique()}, name mismatches "
          f"{(tc.gnis_county.str.lower() != tc.county1890.str.lower()).sum()}")
    s = np.sort(tc.gisid.unique()) - 1
    pr = []
    for y in DECADES:
        sub = C[y][np.ix_(s, s)]
        oo, dd = np.meshgrid(s, s, indexing="ij")
        pr.append(pd.DataFrame({"year": y, "gisid_o": oo.ravel() + 1, "gisid_d": dd.ravel() + 1, "cost": sub.ravel()}))
    pd.concat(pr).to_csv(a.out / "pair_cost_sample.csv.gz", index=False, float_format="%.5g")


if __name__ == "__main__":
    main()
