#!/usr/bin/env python3
"""Elevator rents: does near-complete LOG pass-through imply competitive grain buying?

Competitive buyer with per-bushel freight t and handling h: w = P - t - h  -> dw/dP = 1 (levels), dlog w/dlog P = P/w > 1.
Constant-elasticity monopsony: w = mu (P - t) -> log pass-through 1, level pass-through mu < 1.
Linear-supply monopsony: level pass-through ~ 0.5.

1. LEVEL pass-through: same matched-interval distributed lag as scripts/passthrough/passthrough.py
   (consecutive town obs s<t, h<=12 months, lags 0..3 of the Chicago change, town FE + h + start/end month-of-year FE),
   with w and P in cents/bu (hogs: cents/cwt), nominal. Also the log version on the identical sample and the
   competitive prediction for the log coefficient, mean(P/w).
2. MARGIN vs FREIGHT: gap = P_Chicago - w (same month) on freight to Chicago in cents/bu.
   Freight: Donaldson-Hornbeck least-cost county->Chicago (Cook) cost, $/ton at 1890 link rates, recovered from the
   panel's lntau_chicago = log(1 + c/38.7) (decade step). cents/bu = c * 100 * lb_per_bu / 2000.
3. Dealer counts: skipped (data/dun_near has no 1905 grain/elevator dealer counts).
Clustered by town.  Run: python3 scripts/elevator_rents/rents.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/passthrough"))
from passthrough import demean, ols, lincomb, K, HMAX  # noqa: E402

OUT = ROOT / "output/elevator_rents"
PRODS = {"wheat": 60, "corn": 56, "oats": 32, "hogs_live": 100}  # lb per bushel (hogs: per cwt)
PBAR = 38.7
RES = []
WEST = ["IA", "KS", "NE"]  # grain-surplus states that ship to Chicago; OH/MI towns ship east


def keep(**k):
    RES.append(k)


def load():
    d = pd.read_csv(ROOT / "output/market_access/panel_ma.csv.gz")
    d = d.merge(pd.read_csv(ROOT / "data/market_access/town_county1890.csv")[["town_key", "state"]], on="town_key", how="left")
    d["ym"] = d.date.str[:7]
    d["w"] = 100 * np.exp(d.lp)  # cents per unit
    m = (d.groupby(["town_key", "state", "product", "ym"])
         .agg(w=("w", "mean"), lp=("lp", "mean"), lntau=("lntau_chicago", "mean")).reset_index())
    m["t"] = pd.PeriodIndex(m.ym, freq="M").astype("int64")
    m["cost_ton"] = PBAR * (np.exp(m.lntau) - 1)  # DH $/ton (1890 link rates)
    c = pd.read_csv(ROOT / "data/rail_price_regs/chicago_benchmarks.csv")
    c["t"] = pd.PeriodIndex(c.ym, freq="M").astype("int64")
    c["P"] = 100 * c.usd
    return m, {p: g.set_index("t").P for p, g in c.groupby("product")}


def changes(g, Ps):
    g = g.sort_values(["town_key", "t"]).copy()
    for v in ["t", "w", "lp", "P"]:
        g[v + "_s"] = g.groupby("town_key")[v].shift()
    g = g[g.t_s.notna()].copy()
    g["s"] = g.t_s.astype(int)
    g["h"] = g.t - g.s
    g = g[g.h <= HMAX].copy()
    g["dw"] = g.w - g.w_s
    g["dl"] = g.lp - g.lp_s
    lPs = np.log(Ps)
    for k in range(K):
        g[f"D{k}"] = g.t.sub(k).map(Ps).to_numpy() - g.s.sub(k).map(Ps).to_numpy()
        g[f"L{k}"] = g.t.sub(k).map(lPs).to_numpy() - g.s.sub(k).map(lPs).to_numpy()
    g = g.dropna(subset=[f"D{k}" for k in range(K)])
    g["mt"], g["ms"] = g.t % 12, g.s % 12
    return g


def cum(d, y, pre):
    fes = ["town_key", "mt", "ms"]
    cols = [f"{pre}{k}" for k in range(K)] + ["h"]
    M = demean(np.column_stack([d[y].to_numpy()] + [d[c].to_numpy() for c in cols]), [d[f].to_numpy() for f in fes])
    b, V, _ = ols(M[:, 0], M[:, 1:], d.town_key.to_numpy())
    return lincomb(b, V, [1] * K + [0]), (b[0], float(np.sqrt(V[0, 0])))


def run():
    m, Pc = load()
    scat = {}
    for p, lb in PRODS.items():
        g = m[m["product"] == p].copy()
        g["P"] = g.t.map(Pc[p])
        g = g.dropna(subset=["P"])
        # ---- 1. level pass-through
        d = changes(g, Pc[p])
        (cl, sl), (i0, si0) = cum(d, "dw", "D")
        (cg, sg), _ = cum(d, "dl", "L")
        ratio = (d.P / d.w)
        keep(product=p, part="1_level_pt", term="cum_0to3_levels", coef=cl, se=sl, n_obs=len(d),
             n_towns=d.town_key.nunique(), note=f"t vs 1: {(cl-1)/sl:.2f}; t vs 0.5: {(cl-0.5)/sl:.2f}")
        keep(product=p, part="1_level_pt", term="impact_levels", coef=i0, se=si0, n_obs=len(d), n_towns=d.town_key.nunique())
        keep(product=p, part="1_level_pt", term="cum_0to3_logs_same_sample", coef=cg, se=sg, n_obs=len(d),
             n_towns=d.town_key.nunique())
        keep(product=p, part="1_level_pt", term="competitive_log_pt_pred_mean_P_over_w", coef=ratio.mean(),
             se=np.nan, n_obs=len(d), n_towns=d.town_key.nunique(), note=f"median {ratio.median():.3f}")
        # ---- 2. margin vs freight (levels, same month)
        g = g.dropna(subset=["cost_ton"]).copy()
        g["freight"] = g.cost_ton * 100 * lb / 2000
        g["gap"] = g.P - g.w
        g["excess"] = g.gap - g.freight
        g["dec"] = (1970 + g.t // 12) // 10 * 10
        # trim gross OCR outliers: town price outside [0.2, 2] x Chicago
        g = g[(g.w / g.P).between(0.2, 2.0)]
        gall = g
        for samp, g in [("all", gall), ("west", gall[gall.state.isin(WEST)])]:
            cl_ = g.town_key.to_numpy()
            X = np.column_stack([np.ones(len(g)), g.freight])
            b, V, _ = ols(g.gap.to_numpy(), X, cl_)
            nt = g.town_key.nunique()
            keep(product=p, part=f"2_gap_on_freight_{samp}", term="intercept_pooled", coef=b[0], se=np.sqrt(V[0, 0]), n_obs=len(g), n_towns=nt)
            keep(product=p, part=f"2_gap_on_freight_{samp}", term="slope_pooled", coef=b[1], se=np.sqrt(V[1, 1]), n_obs=len(g), n_towns=nt)
            # with year-month FE (absorbs Chicago grade/level shocks common to all towns)
            M = demean(np.column_stack([g.gap, g.freight]), [g.ym.to_numpy()])
            bf, Vf, _ = ols(M[:, 0], M[:, 1:], cl_)
            keep(product=p, part=f"2_gap_on_freight_{samp}", term="slope_ymFE", coef=bf[0], se=np.sqrt(Vf[0, 0]), n_obs=len(g), n_towns=nt)
            # town-level means (one obs per town)
            tm_ = g.groupby("town_key")[["gap", "freight"]].mean()
            bt = np.polyfit(tm_.freight, tm_.gap, 1)
            keep(product=p, part=f"2_gap_on_freight_{samp}", term="slope_town_means", coef=bt[0], se=np.nan, n_obs=len(tm_), n_towns=nt,
                 note=f"intercept {bt[1]:.2f}")
            for dec, gg in [("all", g)] + list(g.groupby("dec")):
                q = gg.excess.quantile([.25, .5, .75])
                keep(product=p, part=f"2_excess_margin_{samp}", term=f"excess_{dec}", coef=q[.5], se=np.nan, n_obs=len(gg),
                     n_towns=gg.town_key.nunique(), p25=q[.25], p75=q[.75], med_gap=gg.gap.median(),
                     med_freight=gg.freight.median(), med_P=gg.P.median(),
                     med_excess_share_P=(gg.excess / gg.P).median())
            if samp == "all":
                tm = tm_.join(g.groupby("town_key").state.first())
        scat[p] = (tm, gall)
        print(p, "done", flush=True)
    return scat


def fig(scat):
    fig, axs = plt.subplots(1, 4, figsize=(14, 3.8))
    for ax, (p, (tm, g)) in zip(axs, scat.items()):
        ax.scatter(g.freight, g.gap, s=3, alpha=0.15, color="#999999", lw=0, label="town-months")
        w = tm.state.isin(WEST)
        ax.scatter(tm.freight[w], tm.gap[w], s=16, color="#257de0", label="town means: IA/KS/NE")
        ax.scatter(tm.freight[~w], tm.gap[~w], s=16, color="#f47230", label="town means: OH/MI")
        hi = max(g.freight.quantile(.99), 1) * 1.1
        xs = np.linspace(0, hi, 10)
        ax.plot(xs, xs, color="#191919", lw=1, ls="--", label="45° (gap = freight)")
        ax.set_xlim(0, hi)
        lo, up = g.gap.quantile([.01, .99])
        ax.set_ylim(min(lo, -5), up)
        unit = "cents/cwt" if p == "hogs_live" else "cents/bu"
        ax.axhline(0, color="#ccc", lw=0.7)
        ax.set_title(p, fontsize=10, loc="left")
        ax.set_xlabel(f"DH freight to Chicago ({unit})")
        ax.set_ylabel(f"Chicago - town price ({unit})")
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
    axs[0].legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_gap_vs_freight.png", dpi=150)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    s = run()
    fig(s)
    pd.DataFrame(RES).to_csv(OUT / "results.csv", index=False, float_format="%.4g")
