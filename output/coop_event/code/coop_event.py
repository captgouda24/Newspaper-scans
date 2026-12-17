"""Co-op entry and local grain prices: FIRST LOOK (not a result). See notes/coop_event_first_look.md.

Inputs: the canonical market_local prices table (HF market_local/dataset/latest/prices.parquet; built by
scripts/dataset/build.py with commodities.py's iter_rows/standardize/parse_price, the rescue re-read superseding,
place tiers and price_side.py), data/link/paper_county_year.csv.gz (paper -> town -> county), and a co-op entry table
(data/coops/coop_entry.csv if present, else output/coop_event/coop_entry_rough.csv).
  python3 output/coop_event/code/coop_event.py PRICES.parquet
Outputs in output/coop_event/: town_year_panel.csv.gz, event_towns.csv, estimates.csv, counts.csv, figures.
"""
import sys, os, re
import numpy as np, pandas as pd
import pyfixest as pf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = "output/coop_event"
FOCUS = ["IA", "KS", "NE", "OH", "MI", "MN", "ND", "SD"]
K = range(-5, 6)
key = lambda s: re.sub(r"[^a-z]", "", str(s).lower())

cols = ["lccn", "issue_id", "date", "year", "product", "unit_std", "place_tier", "price_side", "price_side_conf",
        "analysis_default", "in_band", "price_std_best", "price_gold", "chicago_usd_gold", "grade", "variety",
        "flag_stale_reprint", "flag_years_ago_reprint", "flag_duplicate_report", "flag_spike", "report_note",
        "heading", "market_place"]
p = pd.read_parquet(sys.argv[1], columns=cols)
p = p[p["product"].isin(["wheat", "corn"]) & (p.unit_std == "bu") & (p.place_tier == "home")
      & p.in_band.fillna(False) & ~p.flag_stale_reprint.fillna(False) & ~p.flag_years_ago_reprint.fillna(False)
      & ~p.flag_duplicate_report.fillna(False) & ~p.flag_spike.fillna(False) & (p.price_gold > 0)
      & p.year.between(1870, 1922)].copy()
p["buy"] = (p.price_side == "buy") & p.price_side_conf.isin(["high", "medium"])
p["lr_chi"] = np.log(p.price_gold / p.chicago_usd_gold)
p["lp"] = np.log(p.price_gold)

L = pd.read_csv("data/link/paper_county_year.csv.gz", dtype={"lccn": str, "county_fips": str})
Lp = L.sort_values("year").groupby("lccn").tail(1)[["lccn", "town", "town_state", "lat", "lon"]]
Ly = L[["lccn", "year", "county_id", "county_name"]]
p = p.merge(Lp, on="lccn", how="inner").merge(Ly, on=["lccn", "year"], how="left")
p["town1"] = p.town.astype(str).str.split(";").str[0]
p["tkey"] = p.town1.map(key) + "|" + p.town_state

ent_f = "data/coops/coop_entry.csv" if os.path.exists("data/coops/coop_entry.csv") else f"{OUT}/coop_entry_rough.csv"
E = pd.read_csv(ent_f)
E["tkey"] = E.town.map(key) + "|" + E.state
E = E.drop_duplicates("tkey")


def town_year(d, side):
    """one row per town x year x product: mean over issues of the issue's median log price ratio"""
    if side == "buy":
        d = d[d.buy]
    else:
        d = d[d.price_side != "sell"]
    iss = d.groupby(["tkey", "town_state", "product", "year", "issue_id"]).agg(lr_chi=("lr_chi", "median"),
                                                                             lp=("lp", "median")).reset_index()
    ty = iss.groupby(["tkey", "town_state", "product", "year"]).agg(lr_chi=("lr_chi", "mean"), lp=("lp", "mean"),
                                                                    n_issues=("issue_id", "size")).reset_index()
    # state-mean outcome: own log price minus the mean of the OTHER towns of the state that year
    s = ty.groupby(["town_state", "product", "year"]).agg(S=("lp", "sum"), N=("lp", "size")).reset_index()
    ty = ty.merge(s, on=["town_state", "product", "year"])
    ty["lr_state"] = np.where(ty.N > 1, ty.lp - (ty.S - ty.lp) / (ty.N - 1).clip(lower=1), np.nan)
    return ty.drop(columns=["S", "N"])


rows, counts, panels = [], [], []
# variants: buy side (main); not-sell side (buy + unknown); buy side with entry from T947 only and, where GDJ also has
# an "organized" item, the two within +-1 year (towns with a GDJ-only or disagreeing date are dropped, not controls)
for side in ["buy", "notsell", "buy_t947agree"]:
    ty = town_year(p, "buy" if side == "buy_t947agree" else side)
    ty = ty.merge(E[["tkey", "entry_year", "entry_source", "t947_year", "gdj_year"]], on="tkey", how="left")
    if side == "buy_t947agree":
        bad = ty.entry_year.notna() & (ty.t947_year.isna() | ((ty.gdj_year - ty.t947_year).abs() > 1))
        ty = ty[~bad]
    ty["et"] = ty.year - ty.entry_year
    ty = ty[ty.town_state.isin(FOCUS)]
    for prod in ["wheat", "corn"]:
        d = ty[ty["product"] == prod].copy()
        # event towns: an observation in [-5,-1] and one in [0,5]
        pre = d[d.et.between(-5, -1)].groupby("tkey").size()
        post = d[d.et.between(0, 5)].groupby("tkey").size()
        ev = sorted(set(pre.index) & set(post.index))
        never = d[d.entry_year.isna()].tkey.unique()
        d["treated"] = d.tkey.isin(ev)
        s = d[(d.treated & d.et.between(-5, 5)) | d.entry_year.isna()].copy()
        for k in K:
            s[f"e{k + 5}"] = ((s.et == k) & s.treated).astype(int)
        terms = " + ".join(f"e{k + 5}" for k in K if k != -1)
        panels.append(s.assign(side=side))
        s["state_year"] = s.town_state + "_" + s.year.astype(str)
        # specs: log(local/Chicago) with town + year FE (main); the same with town + state-by-year FE (relative to
        # the state mean that year); log local minus the leave-one-out state-year mean of other towns, town + year FE
        for y, fe in [("lr_chi", "tkey + year"), ("lr_chi_sy", "tkey + state_year"), ("lr_state", "tkey + year")]:
            yv = "lr_chi" if y == "lr_chi_sy" else y
            ss = s.dropna(subset=[yv]).copy()
            if y == "lr_chi_sy":
                ss["lr_chi_sy"] = ss.lr_chi
            if ss.treated.sum() == 0:
                continue
            m = pf.feols(f"{y} ~ {terms} | {fe}", data=ss, vcov={"CRV1": "tkey"})
            t = m.tidy()
            for k in K:
                nm = f"e{k + 5}"
                n_k = int(ss[nm].sum()) if k != -1 else int(((ss.et == -1) & ss.treated).sum())
                towns_k = ss[(ss.et == k) & ss.treated].tkey.nunique()
                if k == -1:
                    rows.append((side, prod, y, k, 0.0, np.nan, np.nan, n_k, towns_k))
                else:
                    rows.append((side, prod, y, k, t.loc[nm, "Estimate"], t.loc[nm, "Std. Error"],
                                 t.loc[nm, "Pr(>|t|)"], n_k, towns_k))
            # pooled post-entry average (k=0..5 vs k<=-2), same FE
            ss2 = ss.copy(); ss2["post"] = (ss2.treated & (ss2.et >= 0)).astype(int)
            m2 = pf.feols(f"{y} ~ post | {fe}", data=ss2, vcov={"CRV1": "tkey"}).tidy()
            rows.append((side, prod, y, "post_pooled", m2.loc["post", "Estimate"], m2.loc["post", "Std. Error"],
                         m2.loc["post", "Pr(>|t|)"], int(ss2.post.sum()), int(ss.loc[ss.treated].tkey.nunique())))
        counts.append(dict(side=side, product=prod, event_towns=len(ev), control_towns=len(never),
                           towns_with_entry_and_prices=d[d.entry_year.notna()].tkey.nunique(),
                           event_town_years=int(s.treated.sum()), control_town_years=int((~s.treated).sum())))

R = pd.DataFrame(rows, columns=["side", "product", "outcome", "event_time", "coef", "se", "p", "n_obs_k", "n_towns_k"])
R.to_csv(f"{OUT}/estimates.csv", index=False, float_format="%.5f")
C = pd.DataFrame(counts); C.to_csv(f"{OUT}/counts.csv", index=False)
P = pd.concat(panels)
P[["side", "tkey", "town_state", "product", "year", "et", "entry_year", "treated", "lr_chi", "lr_state", "lp",
   "n_issues"]].to_csv(f"{OUT}/town_year_panel.csv.gz", index=False, float_format="%.5f")
ev = P[P.treated].groupby(["side", "product", "tkey"]).agg(state=("town_state", "first"), entry_year=("entry_year", "first"),
                                                           n_pre=("et", lambda s: (s < 0).sum()),
                                                           n_post=("et", lambda s: (s >= 0).sum())).reset_index()
ev = ev.merge(E[["tkey", "entry_source", "t947_year", "gdj_year", "t947_name"]], on="tkey", how="left")
ev.to_csv(f"{OUT}/event_towns.csv", index=False)
print(C.to_string()); print(R[R.event_time == "post_pooled"].to_string())
print(R[(R.side == "buy") & (R.event_time != "post_pooled")].pivot_table(index="event_time", columns=["product", "outcome"],
      values="coef").round(3).to_string())

fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharex=True)
LAB = {"lr_chi": "log(local/Chicago), town+year FE", "lr_chi_sy": "log(local/Chicago), town+state-year FE"}
for i, prod in enumerate(["wheat", "corn"]):
    for j, y in enumerate(["lr_chi", "lr_chi_sy"]):
        ax = axes[i, j]
        r = R[(R["product"] == prod) & (R.outcome == y) & (R.side == "buy") & (R.event_time != "post_pooled")].copy()
        r["k"] = r.event_time.astype(int)
        ax.axhline(0, color="#999", lw=0.8); ax.axvline(-0.5, color="#bbb", lw=0.8, ls="--")
        ax.errorbar(r.k, r.coef, yerr=1.96 * r.se.fillna(0), fmt="o", color="#2a6f97", capsize=3, ms=4)
        n = C[(C["product"] == prod) & (C.side == "buy")].event_towns.iloc[0]
        ax.set_title(f"{prod}: {LAB[y]} ({n} towns)", fontsize=9)
        ax.set_xticks(list(K))
        if i == 1:
            ax.set_xlabel("years since co-op organized")
fig.suptitle("Co-op entry and local buying prices: FIRST LOOK (town + year FE, 95% CI, clustered by town)", fontsize=11)
fig.tight_layout()
fig.savefig(f"{OUT}/event_study_buy.png", dpi=130)
