"""Descriptive regressions: local farm prices and distance along the railroad (notes/analysis/rail_distance.md).

Usage: python scripts/rail/rail_distance_regs.py <panel_dir> <out_dir>
Reads panel_buy.parquet / panel_sell.parquet (scripts/rail/rail_distance_panel.py); writes results.csv and figures.
"""
import sys, os, warnings, numpy as np, pandas as pd, pyfixest as pf
warnings.filterwarnings("ignore")
pdir, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
EXPORT = ["wheat", "corn", "oats", "hogs_live", "cattle"]
LOCAL = ["butter", "eggs", "potatoes"]
PRODS = EXPORT + LOCAL
NORTH_CENTRAL = {"Ohio", "Indiana", "Illinois", "Michigan", "Wisconsin", "Minnesota", "Iowa", "Missouri",
                 "North Dakota", "South Dakota", "Nebraska", "Kansas"}
CHI_LON = -87.63


def prep(side):
    d = pd.read_parquet(f"{pdir}/panel_{side}.parquet")
    d = d[np.isfinite(d.rail_mi_chicago)].copy()
    d["r_chi"] = d.rail_mi_chicago / 100
    d["lr_chi"] = np.log(d.rail_mi_chicago.clip(lower=10))
    d["c_chi"] = d.crow_mi_chicago / 100
    d["lc_chi"] = np.log(d.crow_mi_chicago.clip(lower=10))
    d["r_near"] = d.rail_mi_nearest / 100
    d["r_ny"] = d.rail_mi_new_york / 100
    d["wagon10"] = d.wagon_mi / 10
    d["circuity"] = d.rail_mi_chicago / d.crow_mi_chicago
    d["prod_ym"] = d["product"] + "_" + d.ym
    d["prod_year"] = d["product"] + "_" + d.year.astype(str)
    d["prod_cm"] = d["product"] + "_" + d.ym.str[5:]
    d["prod_state"] = d["product"] + "_" + d.paper_state
    d["west"] = d.paper_lon < CHI_LON
    d["nc"] = d.paper_state.isin(NORTH_CENTRAL)
    d["export"] = d["product"].isin(EXPORT).astype(int)
    return d


R = []


def run(fml, data, label, sample, product="pooled", keep=None, vc="county"):
    data = data.dropna(subset=[fml.split("~")[0].strip()])
    if len(data) < 50 or data.town.nunique() < 5:
        return None
    try:
        f = pf.feols(fml, data, vcov={"CRV1": vc})
    except Exception as e:
        print("FAIL", label, sample, product, e); return None
    co, se = f.coef(), f.se()
    for k in (keep or co.index):
        if k not in co.index: continue
        R.append(dict(spec=label, sample=sample, product=product, term=k, coef=co[k], se=se[k], N=f._N,
                      towns=data.town.nunique(),
                      clusters=data[vc].nunique(), r2=f._r2, r2_within=getattr(f, "_r2_within", np.nan),
                      fml=fml))
    return f


for side in ["buy", "sell"]:
    D = prep(side)
    samples = {"west_nc": D[D.nc & D.west], "east_nc": D[D.nc & ~D.west], "all_us": D}
    if side == "sell":
        samples = {"west_nc": samples["west_nc"], "all_us": D}
    for sname, S in samples.items():
        tag = f"{side}:{sname}"
        # (a) log price on rail distance to Chicago, product x year-month FE
        run("lp ~ r_chi | prod_ym", S, "a_lin", tag)
        run("lp ~ lr_chi | prod_ym", S, "a_log", tag)
        run("lp ~ c_chi | prod_ym", S, "a_crow_lin", tag)
        run("lp ~ lc_chi | prod_ym", S, "a_crow_log", tag)
        run("lp ~ r_chi + c_chi | prod_ym", S, "a_rail_and_crow", tag)
        for pr in PRODS:
            run("lp ~ r_chi | prod_ym", S[S["product"] == pr], "a_lin", tag, pr)
            run("lp ~ lr_chi | prod_ym", S[S["product"] == pr], "a_log", tag, pr)
        for dec in sorted(S.decade.unique()):
            for grp, pl in [("export", EXPORT), ("local", LOCAL)]:
                run("lp ~ r_chi | prod_ym", S[(S.decade == dec) & S["product"].isin(pl)], f"a_lin_dec{dec}", tag, grp)
            for pr in ["wheat", "corn", "hogs_live", "butter", "eggs"]:
                run("lp ~ r_chi | prod_ym", S[(S.decade == dec) & (S["product"] == pr)], f"a_lin_dec{dec}", tag, pr)
        run("lp ~ r_ny | prod_ym", S[np.isfinite(S.r_ny)], "a_ny", tag)
        for pr in PRODS:
            run("lp ~ r_ny | prod_ym", S[np.isfinite(S.r_ny) & (S["product"] == pr)], "a_ny", tag, pr)
        # within town: only network changes move the distance
        run("lp ~ r_chi | prod_ym + town", S, "g_townFE", tag)
        run("lp ~ r_chi:C(export) | prod_ym + town", S, "g_townFE_export_local", tag)
        run("lp ~ r_chi | prod_ym", S[S.year >= 1872], "e_from1872", tag)
        # (b) gap to Chicago/NY on rail distance: product x calendar-month FE only (so the level of the gap is
        # identified from distance), and with product x year FE
        run("gap ~ r_chi | prod_cm", S, "b_gap_cm", tag)
        run("gap ~ r_chi | prod_year + prod_cm", S, "b_gap_year_cm", tag)
        for pr in PRODS:
            run("gap ~ r_chi | prod_cm", S[S["product"] == pr], "b_gap_cm", tag, pr)
        # (c) nearest terminal market, wagon distance
        run("lp ~ r_near | prod_ym", S, "c_near", tag)
        run("lp ~ r_chi + r_near | prod_ym", S, "c_chi_and_near", tag)
        run("lp ~ r_chi + wagon10 | prod_ym", S, "c_chi_wagon", tag)
        run("lp ~ r_near + wagon10 | prod_ym", S, "c_near_wagon", tag)
        for pr in PRODS:
            run("lp ~ r_near + wagon10 | prod_ym", S[S["product"] == pr], "c_near_wagon", tag, pr)
        # (d) export vs local goods
        run("lp ~ r_chi:C(export) | prod_ym", S, "d_export_local", tag)
        run("lp ~ r_near:C(export) | prod_ym", S, "d_export_local_near", tag)
        # (e) robustness
        run("lp ~ r_chi | prod_ym + prod_state", S, "e_stateFE", tag)
        for pr in PRODS:
            run("lp ~ r_chi | prod_ym + prod_state", S[S["product"] == pr], "e_stateFE", tag, pr)
        run("lp ~ r_chi:C(export) | prod_ym + prod_state", S, "e_stateFE_export_local", tag)
        run("lp ~ r_chi | prod_ym", S[S.stale < 0.5], "e_no_stale", tag)
        run("lp ~ r_chi | prod_ym", S[S.labelled > 0.5], "e_labelled_only", tag)
        run("lp ~ r_chi | prod_ym", S, "e_cluster_town", tag, vc="town")
        run("lp ~ r_chi | prod_ym", S[S.year <= 1911], "e_to1911", tag)
        G = S.dropna(subset=["nccpi", "suit_corn", "suit_oats"])
        run("lp ~ r_chi | prod_ym", G, "e_gaez_base", tag)
        run("lp ~ r_chi + nccpi + suit_corn + suit_oats | prod_ym", G, "e_gaez_ctrl", tag)
        for pr in EXPORT[:3]:
            Gp = G[G["product"] == pr]
            run("lp ~ r_chi | prod_ym", Gp, "e_gaez_base", tag, pr)
            run("lp ~ r_chi + nccpi + suit_corn + suit_oats | prod_ym", Gp, "e_gaez_ctrl", tag, pr)
        # dollar gap (local - Chicago, $/unit) on rail miles, for the freight-rate comparison
        S2 = S.dropna(subset=["lchi"]).copy()
        S2["dgap"] = np.exp(S2.lp) - np.exp(S2.lchi)
        for pr in ["wheat", "corn", "oats", "hogs_live", "cattle"]:
            run("dgap ~ r_chi | prod_ym", S2[S2["product"] == pr], "f_dollar_gap", tag, pr)
            for dec in sorted(S2.decade.unique()):
                run("dgap ~ r_chi | prod_ym", S2[(S2["product"] == pr) & (S2.decade == dec)], f"f_dollar_gap_dec{dec}", tag, pr)

res = pd.DataFrame(R)
res.to_csv(f"{out}/results.csv", index=False, float_format="%.5g")
print("results", len(res))
