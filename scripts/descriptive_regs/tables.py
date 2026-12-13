#!/usr/bin/env python3
"""Comparison tables for notes/descriptive_regs_2026-12-13.md: the headline coefficients of each standard
specification, earlier run (numbers as recorded on the branches) vs this re-run, for all states, Nebraska, and
Nebraska by source (Chronicling America vs the county-archive portals).

Usage: python3 scripts/descriptive_regs/tables.py <old_dir with rail_distance_results.csv, passthrough_results.csv,
       ma_results.csv> <output/descriptive_regs>   -> writes <output/descriptive_regs>/tables.md
"""
import sys, os, numpy as np, pandas as pd

old_dir, O = sys.argv[1:3]
SAMPLES = ["all", "ne", "ne_ca", "ne_portal"]
LAB = {"old": "earlier run", "all": "all states", "ne": "Nebraska", "ne_ca": "NE: Chron. Am.", "ne_portal": "NE: county archives"}
L = []


def rd(path):
    return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()


def cell(r, scale=1.0, nd=2, extra=True):
    if r is None or len(r) == 0:
        return "–"
    r = r.iloc[0]
    s = f"{r.coef * scale:+.{nd}f} ({r.se * scale:.{nd}f})"
    if extra and "N" in r:
        s += f" [{int(r.N):,}; {int(r.towns)}]"
    return s


# ------------------------------------------------------------------ rail distance
RD = {"old": rd(f"{old_dir}/rail_distance_results.csv")}
for s in SAMPLES:
    RD[s] = rd(f"{O}/rail_distance/{s}/results.csv")


def rdpick(df, spec, sample, product="pooled", term=None):
    if df.empty:
        return None
    q = df[(df.spec == spec) & (df["sample"] == sample) & (df["product"] == product)]
    if term:
        q = q[q.term == term]
    return q


def rdsample(src, region):
    # Nebraska is entirely west of Chicago: its "west_nc" sample is the whole state
    return f"buy:{region}"


L.append("## Rail distance (rail_distance_regs.py): % per 100 rail miles, CRV1 by county; [N town-months; towns]\n")
rows = [("(a) log p on rail miles to Chicago, prod×ym FE", "a_lin", "pooled", "r_chi"),
        ("(a) elasticity, log rail miles", "a_log", "pooled", "lr_chi"),
        ("(a) rail miles to New York", "a_ny", "pooled", "r_ny"),
        ("(b) gap to Chicago/NY, prod×cal-month FE", "b_gap_cm", "pooled", "r_chi"),
        ("(b) gap, + prod×year FE", "b_gap_year_cm", "pooled", "r_chi"),
        ("(c) nearest of 10 terminals", "c_near", "pooled", "r_near"),
        ("(e) + product×state FE", "e_stateFE", "pooled", "r_chi"),
        ("(e) stale-reprint town-months dropped", "e_no_stale", "pooled", "r_chi"),
        ("(e) labelled-side only", "e_labelled_only", "pooled", "r_chi"),
        ("(g) + town FE", "g_townFE", "pooled", "r_chi")]
for region in ["west_nc", "all_us"]:
    L.append(f"\n**Sample `{region}`** (for Nebraska, west_nc = all_us = the whole state)\n")
    L.append("| spec | " + " | ".join(LAB[k] for k in RD) + " |")
    L.append("|---" * (len(RD) + 1) + "|")
    for lab, spec, prod, term in rows:
        L.append(f"| {lab} | " + " | ".join(cell(rdpick(RD[k], spec, f"buy:{region}", prod, term), 100)
                                          for k in RD) + " |")
    for term_lab, t in [("(d) export goods", "r_chi:C(export)[1]"), ("(d) local goods", "r_chi:C(export)[0]")]:
        L.append(f"| {term_lab} | " + " | ".join(cell(rdpick(RD[k], "d_export_local", f"buy:{region}", "pooled", t), 100)
                                              for k in RD) + " |")
L.append("\n**By commodity, west of Chicago (west_nc), (a) log p on rail miles to Chicago and (b) gap**\n")
L.append("| product | spec | " + " | ".join(LAB[k] for k in RD) + " |")
L.append("|---" * (len(RD) + 2) + "|")
for pr in ["wheat", "corn", "oats", "hogs_live", "cattle", "butter", "eggs", "potatoes"]:
    for spec, t in [("a_lin", "r_chi"), ("b_gap_cm", "r_chi")]:
        L.append(f"| {pr} | {spec} | " + " | ".join(cell(rdpick(RD[k], spec, "buy:west_nc", pr, t), 100) for k in RD) + " |")
L.append("\n**By decade, west_nc (a_lin)**\n")
L.append("| group | decade | " + " | ".join(LAB[k] for k in RD) + " |")
L.append("|---" * (len(RD) + 2) + "|")
for grp in ["wheat", "corn", "hogs_live", "butter", "eggs", "export", "local"]:
    for dec in [1870, 1880, 1890, 1900, 1910]:
        L.append(f"| {grp} | {dec}s | " + " | ".join(cell(rdpick(RD[k], f"a_lin_dec{dec}", "buy:west_nc", grp, "r_chi"), 100)
                                                  for k in RD) + " |")
L.append("\n**Dollar gap, wheat and hogs, west_nc (f_dollar_gap): ¢ per unit per 100 rail miles**\n")
L.append("| product | period | " + " | ".join(LAB[k] for k in RD) + " |")
L.append("|---" * (len(RD) + 2) + "|")
for pr in ["wheat", "corn", "hogs_live"]:
    for spec, lab in [("f_dollar_gap", "all years")] + [(f"f_dollar_gap_dec{d}", f"{d}s") for d in [1870, 1880, 1890, 1900, 1910]]:
        L.append(f"| {pr} | {lab} | " + " | ".join(cell(rdpick(RD[k], spec, "buy:west_nc", pr, "r_chi"), 100, 1)
                                                for k in RD) + " |")
# R2 and within R2 of the main spec
L.append("\n**Fit of (a) pooled, west_nc: R² / within R²**\n")
L.append("| | " + " | ".join(LAB[k] for k in RD) + " |")
L.append("|---" * (len(RD) + 1) + "|")
L.append("| R² / within | " + " | ".join(
    (lambda q: f"{q.iloc[0].r2:.3f} / {q.iloc[0].r2_within:.3f}" if q is not None and len(q) else "–")(
        rdpick(RD[k], "a_lin", "buy:west_nc", "pooled", "r_chi")) for k in RD) + " |")

# ------------------------------------------------------------------ pass-through
PT = {"old": rd(f"{old_dir}/passthrough_results.csv")}
for s in SAMPLES:
    PT[s] = rd(f"{O}/passthrough/{s}/results.csv")


def ptc(df, prod, spec, term):
    if df.empty:
        return "–"
    q = df[(df["product"] == prod) & (df.spec == spec) & (df.term == term)]
    if q.empty:
        return "–"
    r = q.iloc[0]
    return f"{r.coef:.2f} ({r.se:.2f}) [{int(r.n_obs):,}; {int(r.n_towns)}]"


L.append("\n## Pass-through of Chicago/NY prices (passthrough.py): SE clustered by town; [N; towns]\n")
L.append("| product | quantity | " + " | ".join(LAB[k] for k in PT) + " |")
L.append("|---" * (len(PT) + 2) + "|")
for pr in ["wheat", "corn", "oats", "hogs_live", "cattle", "potatoes", "butter", "eggs"]:
    for spec, term, lab in [("levels", "b_longrun", "levels b"), ("changes_all", "impact_b0", "impact β0"),
                            ("changes_all", "cum_0to3", "3-month cum."),
                            ("asym", "cum_rises_minus_falls", "cum. rises − falls")]:
        L.append(f"| {pr} | {lab} | " + " | ".join(ptc(PT[k], pr, spec, term) for k in PT) + " |")

# ------------------------------------------------------------------ market access and dispersion
MA = {"old": rd(f"{old_dir}/ma_results.csv")}
for s in SAMPLES:
    MA[s] = rd(f"{O}/market_access/{s}/results.csv")


def mac(df, spec, outcome, reg, sample):
    if df.empty:
        return "–"
    q = df[(df.spec == spec) & (df.outcome == outcome) & (df.regressor == reg) & (df["sample"] == sample)]
    if q.empty:
        return "–"
    r = q.iloc[0]
    w = f", p={r.wild_p:.2f}" if "wild_p" in r and pd.notna(r.wild_p) else ""
    return f"{r.est:+.3f} ({r.se:.3f}{w}) [{int(r.nobs):,}; {int(r.n_towns)}]"


L.append("\n## Market access and dispersion (ma_price_regs.py): CRV1 by 1890 county (pairs: two-way by town); wild p = WCR bootstrap; [N; towns]\n")
L.append("| outcome ~ regressor | FE / sample | " + " | ".join(LAB[k] for k in MA) + " |")
L.append("|---" * (len(MA) + 2) + "|")
for lab, spec, oc, reg, smp in [
        ("log p ~ log MA (θ 8.22)", "logp_townFE_pymFE", "lp", "lnma822", "all"),
        ("log p ~ network-only log MA", "logp_townFE_pymFE", "lp", "lnma822_pop1870", "all"),
        ("gap ~ log MA", "gap_townFE_pyFE_pmFE", "gap", "lnma822", "all (with benchmark)"),
        ("log p ~ log MA, + prod×state×year", "logp_townFE_pymFE_psyFE", "lp", "lnma822", "all"),
        ("log p ~ log MA, export goods", "logp_townFE_pymFE", "lp", "lnma822", "export"),
        ("log p ~ log MA, local goods", "logp_townFE_pymFE", "lp", "lnma822", "local"),
        ("gap ~ log freight to Chicago, export, no town FE", "gap_pyFE_pmFE_noTownFE", "gap", "lntau_chicago", "export"),
        ("gap ~ log freight to Chicago, export, town FE", "gap_townFE_pyFE_pmFE", "gap", "lntau_chicago", "export"),
        ("hay: log p ~ log MA", "logp_townFE_ymFE", "lp", "lnma822", "hay"),
        ("|dev from product-month mean| ~ log MA", "absdev_pymFE", "dev", "lnma822", "product-months with 3+ towns"),
        ("same, + town FE", "absdev_pymFE_townFE", "dev", "lnma822", "product-months with 3+ towns"),
        ("|dev| ~ log freight to Chicago", "absdev_pymFE", "dev", "lntau_chicago", "product-months with 3+ towns"),
        ("|gap| ~ log freight to Chicago, town FE", "absgap_townFE", "agap", "lntau_chicago", "obs with benchmark"),
        ("pairs |Δ log p| ~ log bilateral freight", "pairs_pymFE", "absdiff", "lntau_ij", "town pairs, same product-month"),
        ("pairs, + log distance", "pairs_pymFE_lkm", "absdiff", "lntau_ij", "town pairs, same product-month"),
        ("pairs, + pair FE", "pairs_pymFE_pairFE", "absdiff", "lntau_ij", "town pairs, same product-month")]:
    L.append(f"| {lab} | {spec} | " + " | ".join(mac(MA[k], spec, oc, reg, smp) for k in MA) + " |")

# ------------------------------------------------------------------ seasonality (new)
S = rd(f"{O}/seasonality/results.csv")
if not S.empty:
    L.append("\n## Seasonality (new, seasonality.py): % above January, town + year FE, CRV1 by county\n")
    for oc in ["lp", "benchmark"]:
        L.append(f"\n**{ 'local buying price' if oc == 'lp' else 'Chicago/NY benchmark, same years'}** (Apr / Jul / Oct / Dec)\n")
        L.append("| product | " + " | ".join(LAB[s] for s in SAMPLES) + " |")
        L.append("|---" * (len(SAMPLES) + 1) + "|")
        for pr in ["wheat", "corn", "oats", "hogs_live", "cattle", "butter", "eggs", "potatoes"]:
            cs = []
            for s in SAMPLES:
                q = S[(S["sample"] == s) & (S["product"] == pr) & (S.outcome == oc)].set_index("month")
                cs.append(" / ".join(f"{q.coef.get(m, np.nan) * 100:+.0f}" if m in q.index else "–" for m in [4, 7, 10, 12]))
            L.append(f"| {pr} | " + " | ".join(cs) + " |")
open(f"{O}/tables.md", "w").write("# Descriptive regressions, 2026-12-13: comparison tables\n\nGenerated by "
                                   "`scripts/descriptive_regs/tables.py`. Cells: coefficient (SE) [N; towns]. "
                                   "'earlier run' = the numbers in the branches' results.csv.\n\n" + "\n".join(L) + "\n")
print("wrote", f"{O}/tables.md")
