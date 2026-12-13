"""Town x commodity x month panel of local farm prices with rail distances (for notes/analysis/rail_distance.md).

Usage: python scripts/rail/rail_distance_panel.py <prices.parquet> <town_rail_dist.csv.gz> <lccn_year_measures.csv.gz> <out_dir>
Writes <out_dir>/panel_buy.parquet and panel_sell.parquet: one row per town (paper town, state) x product x
year-month: median log price across all of the town's papers' quotes that month (grades and papers pooled),
n quotes, share of quotes in stale reprints, rail distances of the town in that year (1911 network after 1911),
Chicago/NY benchmark, county, state, soil/suitability (six states).
"""
import sys, os, numpy as np, pandas as pd

prices_pq, dist_csv, gaez_csv, out = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
STD = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
       "butter": "lb", "eggs": "doz"}
cols = ["lccn", "paper_town", "paper_county", "paper_state", "paper_lat", "paper_lon", "date", "year", "product",
        "form", "unit_std", "price_std_best", "price_flag", "price_check", "price_side", "analysis_default",
        "place_tier", "flag_stale_reprint", "flag_spike", "reader_model", "side_labelled", "good_class"]
p = pd.read_parquet(prices_pq, columns=cols)
p = p[(p.place_tier == "home") & p["product"].isin(list(STD))]
p = p[p.unit_std == p["product"].map(STD)]
p = p[~((p["product"] == "hogs_live") & (p.form.fillna("").astype(str) == "dressed"))]
p = p[(p.price_check == "ok") & p.price_flag.isin(["ok", "inferred", "guessed"]) & (p.price_std_best > 0)]
p = p[(p.year >= 1870) & (p.year <= 1922)]
p["lp"] = np.log(p.price_std_best.astype(float))
p["ym"] = pd.to_datetime(p.date).dt.strftime("%Y-%m")

bench = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "..", "data", "ref", "chicago_benchmarks.csv"))
bench = bench[bench.usd > 0].assign(lchi=lambda d: np.log(d.usd))[["product", "ym", "lchi"]]

dist = pd.read_csv(dist_csv)
# nearest of the ten interior terminal markets (New York kept separately as rail_mi_new_york)
TEN = ["chicago", "kansas_city", "omaha", "st_louis", "minneapolis", "milwaukee", "toledo", "detroit",
       "cincinnati", "buffalo"]
R10 = dist[[f"rail_mi_{m}" for m in TEN]].to_numpy()
dist["rail_mi_nearest"] = R10.min(axis=1)
dist["nearest_market"] = np.array(TEN)[np.nan_to_num(R10, posinf=1e9).argmin(axis=1)]
g = pd.read_csv(gaez_csv, usecols=["lccn", "year", "nccpi", "nccpi_corn", "nccpi_smallgrain", "suit_corn",
                                   "suit_wheat", "suit_oats", "edd29", "gs_pcpn", "lbda_pdsi"])
g = g.groupby(["lccn", "year"], as_index=False).mean()

for side in ["buy", "sell"]:
    s = p[p.analysis_default == 1] if side == "buy" else p[p.price_side == "sell"]
    s = s.copy()
    # trim gross outliers: > 3x from the product-year median (unit slips that passed price_check)
    med = s.groupby(["product", "year"]).lp.transform("median")
    s = s[(s.lp - med).abs() <= np.log(3)]
    s["dyear"] = s.year.clip(upper=1911)
    s = s.merge(dist.rename(columns={"year": "dyear"}), on=["lccn", "dyear"], how="left")
    s = s.merge(g, on=["lccn", "year"], how="left")
    s["town"] = s.paper_town.fillna("") + ", " + s.paper_state.fillna("")
    s["county"] = s.paper_county.fillna("") + ", " + s.paper_state.fillna("")
    s["stale"] = s.flag_stale_reprint.fillna(False).astype(float)
    s["labelled"] = (s.side_labelled.fillna(False) | (s.good_class == "farm")).astype(float)
    dcols = [c for c in dist.columns if c not in ("lccn", "year", "nearest_market")]
    gcols = [c for c in g.columns if c not in ("lccn", "year")]
    agg = {"lp": "median", "stale": "mean", "labelled": "mean", "lccn": "nunique", "paper_lat": "first",
           "paper_lon": "first", "county": "first", "paper_state": "first", "nearest_market": "first"}
    agg.update({c: "median" for c in dcols + gcols})
    s["n"] = 1; agg["n"] = "sum"
    m = s.groupby(["town", "product", "ym", "year"], as_index=False).agg(agg).rename(columns={"lccn": "n_papers"})
    m = m.merge(bench, on=["product", "ym"], how="left")
    m["gap"] = m.lp - m.lchi
    m["decade"] = (m.year // 10 * 10).clip(upper=1910)
    m.to_parquet(f"{out}/panel_{side}.parquet", index=False)
    print(side, "quotes", len(s), "town-months", len(m), "towns", m.town.nunique(),
          "with Chicago rail dist", int(np.isfinite(m.rail_mi_chicago).sum()))
