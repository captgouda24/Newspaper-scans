#!/usr/bin/env python3
"""Local commodity prices on county market access (DH 2016 / HR 2024), 1870-1922.

Inputs: output/rail_price_regs/panel.csv.gz (issue x product log prices; scripts/rail/rail_price_regs.py),
data/market_access/{county_ma_1870_1920.csv.gz, town_county1890.csv, pair_cost_sample.csv.gz}
(scripts/market_access/build_county_ma.py). Outputs: output/market_access/ (results.csv, figures, panel_ma.csv.gz).

Run: nice -n 19 python3 scripts/market_access/ma_price_regs.py [--reps 999] [--shp US_county_1890.shp]
"""
import argparse
import math
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("MA_OUT", ROOT / "output/market_access"))
DATA = ROOT / "data/market_access"
PANEL = Path(os.environ.get("MA_PANEL", ROOT / "output/rail_price_regs/panel.csv.gz"))   # 2026-12-13: inputs settable
TOWNS = Path(os.environ.get("MA_TOWNS", DATA / "town_county1890.csv"))
PBAR = 38.7
EXPORT = ["wheat", "corn", "oats", "hogs_live", "cattle"]
LOCAL = ["butter", "eggs", "potatoes", "hay"]
DECS = np.array([1870, 1880, 1890, 1900, 1910, 1920])
MAVARS = ["lnpop_own", "lnma822", "lnma305", "lnma822_pop1870", "lnma305_pop1870", "lnma822raw", "lntau_chicago", "lntau_newyork"]
C1, C2, C3, C4, C5, INK, INK2, GRID = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#191919", "#666666", "#e6e6e6"
RES = []


def interp(df, t, cols):
    """Log-linear interpolation (the columns are already logs) between decade values; held flat after 1920."""
    tt = np.clip(t, 1870, 1920)
    lo = np.minimum(np.floor((tt - 1870) / 10).astype(int), 4)
    w = (tt - DECS[lo]) / 10
    out = {}
    for c in cols:
        a = df[f"{c}_{DECS[0]}"].to_numpy()  # placeholder for shape
        M = np.column_stack([df[f"{c}_{y}"].to_numpy() for y in DECS])
        i = np.arange(len(df))
        out[c] = (1 - w) * M[i, lo] + w * M[i, lo + 1]
        out[c + "_step"] = M[i, np.minimum(((np.floor(t) - 1870) // 10).astype(int).clip(0, 5), 5)]
    return pd.DataFrame(out, index=df.index)


def build():
    g = pd.read_csv(PANEL).drop(columns=["lat", "lon"], errors="ignore")
    g["year"] = g.date.str[:4].astype(int)
    g["month"] = g.date.str[5:7].astype(int)
    g["ym"] = g.date.str[:7]
    g["t"] = g.year + (g.month - 0.5) / 12
    g["pym"] = g["product"] + "_" + g.ym
    g["py"] = g["product"] + "_" + g.year.astype(str)
    g["pm"] = g["product"] + "_" + g.month.astype(str)
    g["group"] = np.where(g["product"].isin(EXPORT), "export", "local")
    tc = pd.read_csv(TOWNS)
    g = g.merge(tc[["town_key", "gisid", "county1890", "lat", "lon"]], on="town_key", how="left")
    g = g[g.gisid.notna()].copy()   # 2026-12-13: towns not placed in an 1890 county are left out
    ma = pd.read_csv(DATA / "county_ma_1870_1920.csv.gz")
    ma["lnpop_own"] = np.log(ma.pop_own.clip(lower=1))
    w = ma.pivot(index="gisid", columns="year", values=MAVARS)
    w.columns = [f"{a}_{b}" for a, b in w.columns]
    g = g.merge(w, left_on="gisid", right_index=True, how="left")
    g = pd.concat([g, interp(g, g.t.to_numpy(), MAVARS)], axis=1)
    g = g.drop(columns=[c for c in g.columns if c[-5:-4] == "_" and c[-4:].isdigit()])
    g["county"] = g.gisid.astype(int).astype(str)
    return g, ma, tc


def keep(fit, spec, outcome, x, sample, d, cluster, extra=None):
    t = fit.tidy()
    r = t.loc[x]
    row = {"spec": spec, "outcome": outcome, "regressor": x, "sample": sample, "est": r["Estimate"],
           "se": r["Std. Error"], "p": r["Pr(>|t|)"], "nobs": fit._N, "n_towns": d.town_key.nunique(),
           "n_counties": d.gisid.nunique(), "cluster": cluster}
    if extra:
        row.update(extra)
    RES.append(row)
    return row


def wild_boot(d, y, x, fe, cluster, reps, seed=20261208):
    """Wild cluster restricted (WCR) bootstrap-t of H0: beta_x = 0 (Cameron, Gelbach & Miller 2008).

    FWL: y and x are first residualized on the fixed effects (the FE are in both the restricted and the
    unrestricted model), so the restricted residual is y~ itself. Webb six-point weights (few clusters).
    """
    d = d.copy()
    d["_y"], d["_x"] = resid(d, y, fe), resid(d, x, fe)
    gsum = d.groupby(cluster).apply(lambda z: pd.Series({"sxy": (z._x * z._y).sum(), "sxx": (z._x ** 2).sum()}))
    G = len(gsum)
    sxy, sxx_g = gsum.sxy.to_numpy(), gsum.sxx.to_numpy()
    Sxx = sxx_g.sum()
    adj = G / (G - 1)

    def tstat(v):  # v: (reps, G) cluster weights
        b = (v * sxy).sum(1) / Sxx
        # cluster scores of the unrestricted fit on the bootstrap sample: sum_i x_i (y*_i - b x_i)
        sc = v * sxy - b[:, None] * sxx_g
        se = np.sqrt(adj * (sc ** 2).sum(1)) / Sxx
        return b / se

    t0 = tstat(np.ones((1, G)))[0]
    rng = np.random.default_rng(seed)
    w6 = np.array([-np.sqrt(1.5), -1, -np.sqrt(0.5), np.sqrt(0.5), 1, np.sqrt(1.5)])
    tb = tstat(rng.choice(w6, size=(reps, G)))
    return {"wild_p": float((np.abs(tb) >= abs(t0)).mean()), "wild_t": float(t0), "wild_G": G, "wild_reps": reps}


def reg(d, y, x, fe, spec, sample, cluster="county", boot=0, ctrl=""):
    d = d[d[y].notna() & d[x].notna()].copy()
    try:   # 2026-12-13: subsamples (e.g. Nebraska alone) leave some specifications empty or without variation
        fit = pf.feols(f"{y} ~ {x}{ctrl} | {fe}", data=d, vcov={"CRV1": cluster})
        fit.tidy()
    except Exception as e:
        print("SKIP", spec, sample, y, x, type(e).__name__)
        return {}
    extra = {}
    if boot and not ctrl:
        extra = wild_boot(d, y, x, fe, cluster, boot)
    r = keep(fit, spec, y, x, sample, d, cluster, extra)
    if cluster == "county":   # also report town clustering
        f2 = pf.feols(f"{y} ~ {x}{ctrl} | {fe}", data=d, vcov={"CRV1": "town_key"})
        r["se_town"] = f2.tidy().loc[x, "Std. Error"]
    return r


def regressions(g, boot):
    global BOOT
    BOOT = boot
    FE_P = "town_key + pym"
    FE_G = "town_key + py + pm"
    # main: log price and gap on lnMA (theta 8.22, interpolated)
    for x in ["lnma822", "lnma822_step", "lnma305", "lnma305_step", "lnma822_pop1870", "lnma305_pop1870", "lnma822raw"]:
        b = boot if x in ("lnma822", "lnma822_pop1870") else 0
        reg(g, "lp", x, FE_P, "logp_townFE_pymFE", "all", boot=b)
        reg(g, "gap", x, FE_P, "gap_townFE_pymFE", "all (with benchmark)", boot=0)
        reg(g, "gap", x, FE_G, "gap_townFE_pyFE_pmFE", "all (with benchmark)", boot=b)
    # product x state x year FE (only within-state comparisons) on top of product x year-month FE
    g["psy"] = g["product"] + "_" + g.state + "_" + g.year.astype(str)
    for x in ["lnma822", "lnma822_pop1870"]:
        reg(g, "lp", x, "town_key + pym + psy", "logp_townFE_pymFE_psyFE", "all", boot=boot if x == "lnma822" else 0)
    # town x product FE
    g["town_prod"] = g.town_key + "_" + g["product"]
    reg(g, "lp", "lnma822", "town_prod + pym", "logp_townXprodFE_pymFE", "all")
    # by group and product
    for grp, prods in [("export", EXPORT), ("local", LOCAL)]:
        d = g[g["product"].isin(prods)]
        for x in ["lnma822", "lnma822_pop1870", "lnma305"]:
            reg(d, "lp", x, FE_P, "logp_townFE_pymFE", grp, boot=boot if x == "lnma822" else 0)
            reg(d, "gap", x, FE_G, "gap_townFE_pyFE_pmFE", grp)
        # freight cost to Chicago: DH arbitrage prediction p_o = p_Chicago - freight  (log tau = log(1 + c/Pbar))
        reg(d, "gap", "lntau_chicago", "py + pm", "gap_pyFE_pmFE_noTownFE", grp)   # cross-section + time (no town FE)
        for x in ["lntau_chicago", "lntau_chicago_step"]:
            reg(d, "lp", x, FE_P, "logp_townFE_pymFE", grp, boot=boot if x == "lntau_chicago" else 0)
            reg(d, "gap", x, FE_G, "gap_townFE_pyFE_pmFE", grp)
    for p in EXPORT + LOCAL:
        d = g[g["product"] == p]
        if d.town_key.nunique() > 10:
            reg(d, "lp", "lnma822", "town_key + ym", "logp_townFE_ymFE", p, boot=BOOT)
            reg(d, "lp", "lnma822_pop1870", "town_key + ym", "logp_townFE_ymFE", p)
            if d.gap.notna().sum() > 200:
                reg(d, "gap", "lntau_chicago", "town_key + year + month", "gap_townFE_yearFE_monthFE", p)
    # hay (bulkiest good, no benchmark): where does the slope come from?
    h = g[g["product"] == "hay"]
    reg(h, "lp", "lnma822_step", "town_key + ym", "logp_townFE_ymFE", "hay")
    reg(h[~h.state.isin(["KS", "NE"])], "lp", "lnma822", "town_key + ym", "logp_townFE_ymFE", "hay, excl. KS NE", boot=BOOT)
    reg(h[h.year < 1890], "lp", "lnma822", "town_key + ym", "logp_townFE_ymFE", "hay, 1870-1889", boot=BOOT)
    reg(h[h.state == "OH"], "lp", "lnma822", "town_key + ym", "logp_townFE_ymFE", "hay, Ohio only", boot=BOOT)
    h = h.assign(sy=h.state + "_" + h.year.astype(str))
    reg(h, "lp", "lnma822", "town_key + ym + sy", "logp_townFE_ymFE_stateyearFE", "hay", boot=BOOT)
    # periods: most variation is 1870-1890
    for lab, m in [("1870-1889", g.year < 1890), ("1890-1922", g.year >= 1890)]:
        reg(g[m], "lp", "lnma822", FE_P, "logp_townFE_pymFE", lab)
        reg(g[m], "lp", "lnma822_pop1870", FE_P, "logp_townFE_pymFE", lab)
    # own-county population control (MA excludes own county; growth of the town's own market)
    reg(g, "lp", "lnma822", FE_P, "logp_townFE_pymFE_ctrl_lnpop_own", "all", ctrl=" + lnpop_own")
    reg(g, "gap", "lnma822", FE_G, "gap_townFE_pyFE_pmFE_ctrl_lnpop_own", "all (with benchmark)", ctrl=" + lnpop_own")


def dispersion(g, pc):
    s = g.groupby("pym").lp
    n = s.transform("size")
    g["dev"] = (g.lp - (s.transform("sum") - g.lp) / (n - 1)).abs()
    d = g[n >= 3]
    for x in ["lnma822", "lnma822_pop1870", "lntau_chicago"]:
        reg(d, "dev", x, "pym", "absdev_pymFE", "product-months with 3+ towns")
        reg(d, "dev", x, "pym + town_key", "absdev_pymFE_townFE", "product-months with 3+ towns")
    d2 = g[g.gap.notna()].assign(agap=lambda z: z.gap.abs())
    reg(d2, "agap", "lntau_chicago", "py + pm + town_key", "absgap_townFE", "obs with benchmark")
    # town pairs: |log p_i - log p_j| on bilateral log(1 + c_ij / Pbar), same product-month (Donaldson-style)
    pcw = pc.pivot_table(index=["gisid_o", "gisid_d"], columns="year", values="cost")
    rows = []
    gp = g[g.gisid.isin(set(pc.gisid_o) & set(pc.gisid_d))]   # 2026-12-13: only counties with bilateral costs
    for key_, dd in gp.groupby("pym"):
        if len(dd) < 2:
            continue
        a = dd.drop_duplicates("town_key")[["town_key", "lp", "gisid", "lat", "lon", "t", "lnma822", "group"]].to_numpy()
        for i in range(len(a)):
            for j in range(i + 1, len(a)):
                km = math.hypot((a[i][3] - a[j][3]) * 111, (a[i][4] - a[j][4]) * 111 * math.cos(math.radians(a[i][3])))
                rows.append((key_, a[i][0], a[j][0], abs(a[i][1] - a[j][1]), int(a[i][2]), int(a[j][2]), km, a[i][5],
                             a[i][6] + a[j][6], a[i][7]))
    pr = pd.DataFrame(rows, columns=["pym", "ta", "tb", "absdiff", "go", "gd", "km", "t", "sum_lnma", "group"])
    pr = pr[(pr.km > 0) & (pr.go != pr.gd)]
    pr = pr[[k in pcw.index for k in zip(pr.go, pr.gd)]]   # 2026-12-13: bilateral costs exist only for the 2026-12-08 counties
    M = pcw.loc[list(zip(pr.go, pr.gd))].to_numpy()
    tt = np.clip(pr.t.to_numpy(), 1870, 1920)
    lo = np.minimum(np.floor((tt - 1870) / 10).astype(int), 4)
    w = (tt - DECS[lo]) / 10
    i = np.arange(len(pr))
    L = np.log1p(M / PBAR)
    pr["lntau_ij"] = (1 - w) * L[i, lo] + w * L[i, lo + 1]
    pr["lkm"] = np.log(pr.km)
    pr["pair"] = pr.ta + "_" + pr.tb
    pr["town_key"], pr["gisid"] = pr.ta, pr.go
    for fe, tag, rhss in [("pym", "pairs_pymFE", ["lntau_ij", "lntau_ij + lkm"]), ("pym + pair", "pairs_pymFE_pairFE", ["lntau_ij"])]:
        for rhs in rhss:
            d = pr.dropna(subset=["lntau_ij"])
            try:   # 2026-12-13: few or no pairs in subsamples
                fit = pf.feols(f"absdiff ~ {rhs} | {fe}", data=d, vcov={"CRV1": "ta+tb"})
            except Exception as e:
                print("SKIP pairs", rhs, fe, type(e).__name__); continue
            keep(fit, tag + ("_lkm" if "lkm" in rhs else ""), "absdiff", "lntau_ij", "town pairs, same product-month",
                 d, "ta+tb")
    return d, pr


# ----------------------------------------------------------------------------- figures

def style(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)


def resid(d, y, fe, tol=1e-10, it=500):
    """Residual of y on the fixed effects in fe (alternating projections)."""
    r = d[y].astype(float).copy()
    fes = [f.strip() for f in fe.split("+")]
    for _ in range(it):
        old = r.copy()
        for f in fes:
            r = r - r.groupby(d[f]).transform("mean")
        if (r - old).abs().max() < tol:
            break
    return r


def fig_ma_series(ma, tc):
    s = ma[ma.gisid.isin(tc.gisid)].copy()
    st = tc.drop_duplicates("gisid").set_index("gisid").state
    s["state"] = s.gisid.map(st)
    cols = {"IA": C1, "KS": C2, "MI": C3, "NE": C4, "OH": C5}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=False)
    for ax, v, ttl in [(axes[0], "lnma822", "log MA (theta 8.22, population of each census)"),
                       (axes[1], "lnma822_pop1870", "log MA (theta 8.22, population fixed at 1870)")]:
        for gid, dd in s.groupby("gisid"):
            dd = dd.sort_values("year")
            ax.plot(dd.year, dd[v] - s[s.year == 1870][v].mean(), color=cols.get(dd.state.iloc[0], "#bbbbbb"), lw=1, alpha=0.6)
        ax.set_title(ttl, fontsize=9, color=INK, loc="left")
        ax.set_xlabel("census decade (network of that decade)", color=INK, fontsize=8)
        ax.grid(axis="y", color=GRID, lw=0.6)
        style(ax)
    axes[0].set_ylabel("log MA, relative to sample mean in 1870", color=INK, fontsize=8)
    for k, c in cols.items():
        axes[1].plot([], [], color=c, lw=2, label=k)
    axes[1].legend(frameon=False, fontsize=8, title="state", title_fontsize=8)
    fig.suptitle("Market access of the 100+ price-town counties, 1870-1920", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_ma_by_county.png", dpi=150)
    plt.close(fig)


def fig_binscatter(g):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, (grp, col) in zip(axes, [("export", C1), ("local", C2)]):
        d = g[(g.group == grp) & g.lnma822.notna()].copy()
        d["ry"] = resid(d, "lp", "town_key + pym")
        d["rx"] = resid(d, "lnma822", "town_key + pym")
        d["bin"] = pd.qcut(d.rx, 20, labels=False, duplicates="drop")
        b = d.groupby("bin")[["rx", "ry"]].mean()
        ax.scatter(b.rx, b.ry, s=28, color=col, edgecolor="white", linewidth=1, zorder=3)
        k = np.polyfit(d.rx, d.ry, 1)
        xs = np.array([b.rx.min(), b.rx.max()])
        ax.plot(xs, k[1] + k[0] * xs, color=INK2, lw=1)
        ax.set_title(f"{grp} goods ({', '.join(EXPORT if grp == 'export' else LOCAL)}): slope {k[0]:.3f}",
                     fontsize=9, color=INK, loc="left")
        ax.set_xlabel("log MA (theta 8.22), residual on town + product x month FE", fontsize=8, color=INK)
        ax.grid(color=GRID, lw=0.6)
        style(ax)
    axes[0].set_ylabel("log price, residual", fontsize=8, color=INK)
    fig.suptitle("Binned scatter (20 quantile bins of the residualized regressor)", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_binscatter_logp_ma.png", dpi=150)
    plt.close(fig)


def fig_products(res):
    r = res[(res.spec == "logp_townFE_ymFE") & res.regressor.isin(["lnma822", "lnma822_pop1870"])]
    prods = [p for p in EXPORT + LOCAL if p in set(r["sample"])]
    fig, ax = plt.subplots(figsize=(8, 4))
    for k, (x, col, lab) in enumerate([("lnma822", C1, "MA, census population"), ("lnma822_pop1870", C2, "MA, 1870 population (network only)")]):
        rr = r[r.regressor == x].set_index("sample").reindex(prods)
        xs = np.arange(len(prods)) + (k - 0.5) * 0.25
        ax.errorbar(xs, rr.est, yerr=1.96 * rr.se, fmt="o", ms=6, color=col, ecolor=col, elinewidth=1.5, capsize=0, label=lab)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.axvline(len(EXPORT) - 0.5, color=GRID, lw=1)
    ax.set_xticks(range(len(prods)), prods)
    ax.set_ylabel("elasticity of local price w.r.t. MA", fontsize=8, color=INK)
    ax.set_title("By product: log price on log MA (theta 8.22), town + year-month FE, 95% CI clustered by county",
                 fontsize=9, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    ax.grid(axis="y", color=GRID, lw=0.6)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "fig_coef_by_product.png", dpi=150)
    plt.close(fig)


def fig_chicago(g):
    """Gap to Chicago vs freight cost to Chicago: raw (cross-section + time) and within town (FE residuals)."""
    d = g[g.group.eq("export") & g.gap.notna() & g.lntau_chicago.notna()].copy()
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    d["bin"] = pd.qcut(d.lntau_chicago, 20, labels=False, duplicates="drop")
    d["ry"] = resid(d, "gap", "py + pm")
    b = d.groupby("bin")[["lntau_chicago", "ry"]].mean()
    ax = axes[0]
    ax.scatter(b.lntau_chicago, b.ry, s=28, color=C1, edgecolor="white", linewidth=1, zorder=3)
    xs = np.array([b.lntau_chicago.min(), b.lntau_chicago.max()])
    ax.plot(xs, b.ry.mean() - (xs - b.lntau_chicago.mean()), color=INK2, lw=1, ls="--")
    ax.set_title("Across towns: gap net of product x year and product x month FE", fontsize=9, color=INK, loc="left")
    ax.set_xlabel("log(1 + freight cost to Chicago / $38.7)", fontsize=8, color=INK)
    ax.set_ylabel("log(local / Chicago price), residual, bin mean", fontsize=8, color=INK)
    ax = axes[1]
    d["ry2"] = resid(d, "gap", "town_key + py + pm")
    d["rx2"] = resid(d, "lntau_chicago", "town_key + py + pm")
    d["bin2"] = pd.qcut(d.rx2, 20, labels=False, duplicates="drop")
    b2 = d.groupby("bin2")[["rx2", "ry2"]].mean()
    ax.scatter(b2.rx2, b2.ry2, s=28, color=C1, edgecolor="white", linewidth=1, zorder=3)
    xs = np.array([b2.rx2.min(), b2.rx2.max()])
    ax.plot(xs, -xs, color=INK2, lw=1, ls="--")
    ax.set_title("Within town: residuals on town + product x year + product x month FE", fontsize=9, color=INK, loc="left")
    ax.set_xlabel("log freight factor to Chicago, residual", fontsize=8, color=INK)
    for ax in axes:
        ax.grid(color=GRID, lw=0.6)
        style(ax)
    fig.suptitle("Export goods (wheat, corn, oats, hogs, cattle): gap to Chicago vs freight to Chicago; dashed = slope -1 "
                 "(arbitrage)", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_gap_vs_chicago_cost.png", dpi=150)
    plt.close(fig)


def fig_map(shp_path, ma, tc):
    import geopandas as gpd
    shp = gpd.read_file(shp_path)
    shp = shp[shp.STATENAM.isin(["Iowa", "Kansas", "Michigan", "Nebraska", "Ohio", "Illinois", "Indiana", "Missouri",
                                 "Wisconsin", "Minnesota"])]
    ids = pd.read_csv(DATA / "county_pop_1890bounds.csv.gz", usecols=["gisid", "NHGISST", "NHGISCTY"])
    shp["NHGISST"], shp["NHGISCTY"] = shp.NHGISST.astype(int), shp.NHGISCTY.astype(int)
    shp = shp.merge(ids, on=["NHGISST", "NHGISCTY"], how="left")
    w = ma.pivot(index="gisid", columns="year", values="lnma822_pop1870")
    shp["d"] = shp.gisid.map(w[1890] - w[1870])
    fig, ax = plt.subplots(figsize=(10, 5.2))
    shp.plot(column="d", ax=ax, cmap="Blues", vmin=0, vmax=np.nanpercentile(shp.d, 98), edgecolor="white", linewidth=0.2,
             legend=True, legend_kwds={"label": "change in log MA 1870-1890 (theta 8.22, 1870 population)", "shrink": 0.6},
             missing_kwds={"color": "#efefef"})
    pts = gpd.GeoDataFrame(tc, geometry=gpd.points_from_xy(tc.lon, tc.lat), crs=4326).to_crs(shp.crs)
    pts.plot(ax=ax, color=C2, markersize=10, edgecolor="white", linewidth=0.5)
    ax.set_axis_off()
    ax.set_title("Network-only market-access growth, 1870-1890, and the price towns (orange)", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_map_dlnma_1870_1890.png", dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=999)
    ap.add_argument("--shp", default=None)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    g, ma, tc = build()
    print("obs", len(g), "with MA", g.lnma822.notna().sum(), "towns", g.town_key.nunique(), "counties", g.gisid.nunique())
    # variation available
    for x in ["lnma822", "lnma822_pop1870", "lntau_chicago"]:
        d = g[g[x].notna()]
        r = resid(d, x, "town_key + pym")
        print(f"{x}: sd {d[x].std():.3f}; within town+product-month sd {r.std():.3f}")
        RES.append({"spec": "variation", "outcome": x, "regressor": x, "sample": "all", "est": d[x].std(), "se": r.std(),
                    "nobs": len(d), "n_towns": d.town_key.nunique(), "n_counties": d.gisid.nunique(),
                    "cluster": "sd raw (est) / sd within town + product x month (se)"})
    regressions(g, a.reps)
    try:
        dd, pr = dispersion(g, pd.read_csv(DATA / "pair_cost_sample.csv.gz"))
    except Exception as e:   # 2026-12-13: e.g. no town pairs with bilateral costs in a subsample
        print("dispersion incomplete:", type(e).__name__, e)
    res = pd.DataFrame(RES)
    res.to_csv(OUT / "results.csv", index=False, float_format="%.5g")
    g[["issue", "town_key", "gisid", "county1890", "product", "date", "lp", "gap"] + [c for c in g.columns if c.startswith("ln")]
      ].to_csv(OUT / "panel_ma.csv.gz", index=False, float_format="%.5g")
    fig_ma_series(ma, tc)
    fig_binscatter(g)
    fig_products(res)
    fig_chicago(g)
    if a.shp:
        fig_map(a.shp, ma, tc)
    with pd.option_context("display.width", 250, "display.max_rows", 500):
        print(res[[c for c in ["spec", "outcome", "regressor", "sample", "est", "se", "se_town", "wild_p", "nobs", "n_towns",
                               "n_counties"] if c in res]].to_string())


if __name__ == "__main__":
    main()
