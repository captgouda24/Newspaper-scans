#!/usr/bin/env python3
"""Inputs of the rail-arrival event study (notes/rail_event_2026-12-13.md), from a canonical build.

  python3 scripts/rail_event/prep.py <build_dir with prices/coverage/papers.parquet> <out_dir>

Writes into OUT:
  obs.parquet      issue x product: median log price of the issue's rows (scripts/descriptive_regs/prep.py
                   build_ma_panel rules: home tier, analysis_default == 1 (buy side), standard unit, price_check ok,
                   price_flag ok/inferred/guessed, > 4x from the product-decade median dropped, dressed hogs dropped),
                   plus the Chicago/NY benchmark (data/ref/chicago_benchmarks.csv; NBER Macrohistory via FRED) and the gap.
                   Rows flagged flag_years_ago_reprint or flag_duplicate_report are dropped first.
                   Prices on a gold basis (PRICE_BASIS=gold, the default when the build has price_gold): greenback-era
                   (1862-1878) currency prices divided by the month's gold price (build.py add_gold_columns), the
                   benchmark the same way, Confederate-currency and unknown-basis rows dropped. PRICE_BASIS=currency
                   reproduces the 2026-12-13 run (price_std_best and the benchmark as printed).
  issues.parquet   every READ issue (coverage, read == 1): has a local report, number of local quotes, number of the
                   nine products quoted (home tier, any side), home-market quotes and those on the farm buy side
                   (analysis_default == 1): has_buy, buy_share (issues with a home quote); town key
  towns.parquet    town key -> rail arrival bracket [L, U] (papers.rail_first_year_lower/upper; the lower year is
                   treated as inclusive, map lag: output/rail_arrival/README.md), replaced by the hand-read Wikipedia
                   year where one exists (output/rail_arrival/pilot_wiki_years.csv narrowed_year: L = U = year);
                   second railroad bracket; state, sources (ca / portal). Where data/rail_dates/town_rail_dates.csv
                   has the town (Poor's Manual / Railroad Gazette, scripts/rail_dates/match_segments.py), its year
                   replaces both (L = U = year; date_source poors_gazette, rail_date and rail_precision kept; rows
                   with use = 0, dated after the Atack bracket, are not used);
                   RAIL_EXACT_DATES=0 turns that off.
"""
import os, sys, re, numpy as np, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
from years import MARKET_YEAR_MIN as YEAR_MIN, MARKET_YEAR_MAX as YEAR_MAX  # noqa: E402  (1870-1922 until 2026-12-13)
bdir, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

STD9 = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
        "butter": "lb", "eggs": "doz", "hay": "ton"}


def tkey(town, st):
    k = town.fillna("").str.split(";").str[0].str.lower().str.replace(r"[^a-z]", "", regex=True)
    return (k + "_" + st.fillna("")).where((k != "") & st.notna())


papers = pd.read_parquet(bdir / "papers.parquet")
papers["town_key"] = tkey(papers.town, papers.state_abbr)
abbr = papers.dropna(subset=["state", "state_abbr"]).drop_duplicates("state").set_index("state").state_abbr

p = pd.read_parquet(bdir / "prices.parquet")
n0 = len(p)
BASIS = os.environ.get("PRICE_BASIS", "gold" if "price_gold" in p else "currency")
if BASIS == "gold" and "price_gold" not in p:
    sys.exit("PRICE_BASIS=gold needs a build with price_gold (scripts/dataset/build.py add_gold_columns)")
print("price basis", BASIS)
drop = (p.flag_years_ago_reprint.fillna(False).astype(bool) | p.flag_duplicate_report.fillna(False).astype(bool))
p = p[~drop].copy()
print("prices", n0, "dropped flagged (years-ago reprint / duplicate report)", int(drop.sum()))
p["source"] = np.where(p.lccn.str.match(r"^(adv|unl)"), "portal", "ca")
p["state"] = p.paper_state.map(abbr)
p["town_key"] = tkey(p.paper_town, p.state)

# ---- issue x product price panel
s = p[(p.place_tier == "home") & p["product"].isin(list(STD9)) & (p.analysis_default == 1)].copy()
s = s[s.unit_std == s["product"].map(STD9)]
s = s[~((s["product"] == "hogs_live") & (s.form.fillna("").astype(str) == "dressed"))]
s = s[(s.price_check == "ok") & s.price_flag.isin(["ok", "inferred", "guessed"]) & (s.price_std_best > 0)]
s = s[(s.year >= YEAR_MIN) & (s.year <= YEAR_MAX) & s.state.notna()]
s["usd_std"] = (s.price_gold if BASIS == "gold" else s.price_std_best).astype(float)
s = s[s.usd_std > 0]                                  # gold basis: Confederate-currency / unknown-basis rows drop
s["dec"] = s.date.astype(str).str[:3]
med = s.groupby(["product", "dec"]).usd_std.transform("median")
s = s[(s.usd_std / med).between(0.25, 4)]
s["date"] = s.date.astype(str).str[:10]
g = (s.groupby(["issue_id", "lccn", "date", "product", "town_key", "state", "source"])
      .agg(lp=("usd_std", lambda v: float(np.median(np.log(v)))), n_rows=("usd_std", "size")).reset_index())
bm = pd.read_csv(ROOT / "data/ref/chicago_benchmarks.csv")
if BASIS == "gold":                                   # Chicago Board of Trade cash prices are currency prices
    gold = pd.read_csv(ROOT / "data/ref/greenback_gold_monthly.csv", dtype={"ym": str}).set_index("ym").gold_premium
    bm["usd"] = bm.usd * 100.0 / bm.ym.map(gold).fillna(100.0)
bm["lchi"] = np.log(bm.usd)
g["ym"] = g.date.str[:7]
g["year"] = g.date.str[:4].astype(int)
g = g.merge(bm[["product", "ym", "lchi"]], on=["product", "ym"], how="left")
g["gap"] = g.lp - g.lchi
g.to_parquet(out / "obs.parquet", index=False)
print("obs", len(g), "issues", g.issue_id.nunique(), "towns", g.town_key.nunique(), "with benchmark", int(g.gap.notna().sum()))

# ---- read issues (newspaper side)
c = pd.read_parquet(bdir / "coverage.parquet")
c = c[(c.read == 1) | (c.read == True)].copy()  # noqa: E712
c = c.merge(papers[["lccn", "town_key"]], on="lccn", how="left")
c["date"] = c.date.astype(str).str[:10]
c["year"] = c.date.str[:4].astype(int)
c = c[(c.year >= YEAR_MIN) & (c.year <= YEAR_MAX)]
home = p[(p.place_tier == "home") & p["product"].isin(list(STD9))]
npr = home.groupby("issue_id")["product"].nunique()
c["n_products"] = c.issue_id.map(npr).fillna(0).astype(int)
# side of the market printed: home-market quotes of any good, and those on the farm BUY side (analysis_default)
hq = p[p.place_tier == "home"]
c["n_home"] = c.issue_id.map(hq.groupby("issue_id").size()).fillna(0).astype(int)
c["n_buy"] = c.issue_id.map(hq[hq.analysis_default == 1].groupby("issue_id").size()).fillna(0).astype(int)
c["has_buy"] = (c.n_buy > 0).astype(int)
c["buy_share"] = np.where(c.n_home > 0, c.n_buy / c.n_home.clip(lower=1), np.nan)
c["has_local"] = c.has_local_report.fillna(False).astype(bool).astype(int)
c["n_quotes"] = c.n_quotes.fillna(0)
c[["issue_id", "lccn", "source", "date", "year", "town_key", "has_local", "n_quotes", "n_products",
   "n_home", "n_buy", "has_buy", "buy_share"]
  ].to_parquet(out / "issues.parquet", index=False)
print("read issues", len(c), "with town", int(c.town_key.notna().sum()), "has local", int(c.has_local.sum()))

# ---- towns: rail bracket
pp = papers.dropna(subset=["town_key"])
pp = pp[pp.town_key.isin(set(g.town_key) | set(c.town_key.dropna()))]
w = pd.read_csv(ROOT / "output/rail_arrival/pilot_wiki_years.csv", dtype={"gnis_id": "Int64"})
wy = w.dropna(subset=["narrowed_year"]).drop_duplicates("gnis_id").set_index("gnis_id").narrowed_year


def first(x):
    x = x.dropna()
    return x.mode().iloc[0] if len(x) else np.nan


tw = pp.groupby("town_key").agg(town=("town", "first"), state=("state_abbr", "first"),
                                gnis=("rail_gnis_id", first), L=("rail_first_year_lower", first),
                                U=("rail_first_year_upper", first), exact=("rail_first_exact", first),
                                L2=("rail_second_year_lower", first), U2=("rail_second_year_upper", first),
                                sources=("source", lambda v: ",".join(sorted(set(v)))),
                                n_papers=("lccn", "nunique")).reset_index()
# towns the build could not match to GNIS (multi-town LoC places such as "O'Neill;O'Neill City"): first name, same state
nr = pd.read_csv(ROOT / "data/national/town_rail_arrival.csv.gz",
                 usecols=["gnis_id", "name", "state", "earliest_year_lower", "earliest_year_upper", "exact",
                          "second_rr_year_lower", "second_rr_year_upper"])
nr["town_key"] = tkey(nr.name, nr.state)
nr = nr.drop_duplicates("town_key", keep=False).set_index("town_key")
tw["gnis"] = pd.to_numeric(tw.gnis, errors="coerce").astype(object)
miss = tw.gnis.isna() & tw.town_key.isin(nr.index)
for a, b in [("gnis", "gnis_id"), ("L", "earliest_year_lower"), ("U", "earliest_year_upper"), ("exact", "exact"),
             ("L2", "second_rr_year_lower"), ("U2", "second_rr_year_upper")]:
    tw[a] = tw[a].astype(object)
    tw.loc[miss, a] = tw.loc[miss, "town_key"].map(nr[b]).values
print("towns matched to GNIS here by name + state", int(miss.sum()))
tw["date_source"] = np.where(tw.U.notna(), np.where(tw.exact.astype(str).isin(["True", "true", "1", "1.0"]), "atack_exact", "atack_bracket"), "none")  # noqa: E712
gi = pd.to_numeric(tw.gnis, errors="coerce").astype("Int64")
hit = gi.isin(wy.index)
tw.loc[hit, "L"] = gi[hit].map(wy).astype(float).values
tw.loc[hit, "U"] = tw.loc[hit, "L"]
tw.loc[hit, "date_source"] = "wikipedia"
# exact dates from Poor's Manual / the Railroad Gazette (data/rail_dates/town_rail_dates.csv, scripts/rail_dates/
# match_segments.py) win over the Atack bracket and the Wikipedia year where present: L = U = that year; the date and
# its precision are kept (rail_date, rail_precision) for timing finer than a year
tw["rail_date"], tw["rail_precision"] = None, None
RD = ROOT / "data/rail_dates/town_rail_dates.csv"
if RD.exists() and os.environ.get("RAIL_EXACT_DATES", "1") != "0":
    rd = pd.read_csv(RD, dtype={"gnis_id": str, "town_key": str})
    if "use" in rd:
        rd = rd[rd["use"].fillna(1).astype(int) == 1]      # use 0: dated after the Atack bracket (a later road?)
    rd = rd.dropna(subset=["rail_year"]).drop_duplicates("gnis_id").set_index("gnis_id")
    gs = tw.gnis.astype(str).str.replace(r"\.0$", "", regex=True)
    ex = gs.isin(rd.index)
    tw.loc[ex, "L"] = gs[ex].map(rd.rail_year).astype(float).values
    tw.loc[ex, "U"] = tw.loc[ex, "L"]
    tw.loc[ex, "rail_date"] = gs[ex].map(rd.rail_date).values
    tw.loc[ex, "rail_precision"] = gs[ex].map(rd.precision).values
    tw.loc[ex, "date_source"] = "poors_gazette"
    print("towns with an exact Poor's / Gazette date", int(ex.sum()))
tw["exact"] = tw.exact.astype(str)
tw["gnis"] = tw.gnis.astype(str)
tw.to_parquet(out / "towns.parquet", index=False)
print("towns", len(tw), tw.date_source.value_counts().to_dict())
