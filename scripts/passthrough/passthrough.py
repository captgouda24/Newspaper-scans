#!/usr/bin/env python3
"""Pass-through of Chicago (national) commodity prices to town prices, 1870-1922.

Inputs: output/market_access/panel_ma.csv.gz (town x product x date log prices `lp`, gap to benchmark,
lntau_chicago = log freight cost to Chicago, lnma822 = county market access; built by
scripts/market_access/ma_price_regs.py from the market_local readings) and
data/rail_price_regs/chicago_benchmarks.csv (monthly benchmark; butter and eggs are New York, hay has none).

Town prices are averaged to town x product x month. Specs, per commodity:
 1. levels:  lp_it = a_i + b lc_t + month-of-year FE                            (b = long-run pass-through)
 2. changes: lp_it - lp_is = sum_k beta_k (lc_{t-k} - lc_{s-k}) + a_i + h + start/end month FE,
    k = 0..3, over consecutive local observations s < t with h = t - s <= 12 months (matched intervals:
    for h = 1 this is the usual distributed lag in first differences). Impact = beta_0; 3-month = sum beta_k.
 3. heterogeneity: the change spec with every D_k interacted with demeaned lntau_chicago (and lnma822),
    and with D_k split into rises (D_k > 0) and falls.
SEs clustered by town; wild cluster restricted bootstrap (Rademacher) p for impact and cumulative.

Run: nice -n 19 python3 scripts/passthrough/passthrough.py [--reps 999]
"""
import argparse
import os
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("PT_OUT", ROOT / "output/passthrough"))
PANEL = Path(os.environ.get("PT_PANEL", ROOT / "output/market_access/panel_ma.csv.gz"))   # 2026-12-13: settable
PRODS = ["wheat", "corn", "oats", "hogs_live", "cattle", "potatoes", "butter", "eggs"]
K = 4  # lags 0..3
HMAX = 12
RES = []


def demean(X, groups, it=200, tol=1e-10):
    """Alternating projections: partial out several sets of fixed effects."""
    X = X.astype(float).copy()
    codes = [pd.factorize(g)[0] for g in groups]
    for _ in range(it):
        old = X.copy()
        for c in codes:
            n = np.bincount(c)
            for j in range(X.shape[1]):
                X[:, j] -= (np.bincount(c, X[:, j]) / n)[c]
        if np.max(np.abs(X - old)) < tol:
            break
    return X


def ols(y, X, cl):
    XtX = np.linalg.pinv(X.T @ X)
    b = XtX @ X.T @ y
    e = y - X @ b
    G = pd.factorize(cl)[0]
    ng = G.max() + 1
    S = np.zeros((ng, X.shape[1]))
    np.add.at(S, G, X * e[:, None])
    n, k = X.shape
    c = ng / (ng - 1) * (n - 1) / max(n - k, 1)
    V = c * XtX @ (S.T @ S) @ XtX
    return b, V, e


def wild_p(y, X, j, cl, reps, seed=20261208):
    """WCR bootstrap p for H0: coef j = 0 (Rademacher weights at the town level)."""
    if reps <= 0:
        return np.nan
    b, V, _ = ols(y, X, cl)
    t0 = b[j] / np.sqrt(V[j, j])
    Xr = np.delete(X, j, axis=1)
    br = np.linalg.lstsq(Xr, y, rcond=None)[0]
    fit, er = Xr @ br, y - Xr @ br
    G = pd.factorize(cl)[0]
    rng = np.random.default_rng(seed)
    ts = np.empty(reps)
    for r in range(reps):
        w = rng.choice([-1.0, 1.0], G.max() + 1)[G]
        bb, VV, _ = ols(fit + w * er, X, cl)
        ts[r] = bb[j] / np.sqrt(VV[j, j])
    return float(np.mean(np.abs(ts) >= abs(t0)))


def lincomb(b, V, w):
    w = np.asarray(w, float)
    return float(w @ b), float(np.sqrt(w @ V @ w))


def keep(prod, spec, term, est, se, n, towns, years, p_boot=np.nan, note=""):
    RES.append(dict(product=prod, spec=spec, term=term, coef=est, se=se, t=est / se if se else np.nan,
                    p_wild=p_boot, n_obs=n, n_towns=towns, years=years, note=note))


def load():
    d = pd.read_csv(PANEL)
    d["ym"] = d.date.str[:7]
    m = (d.groupby(["town_key", "product", "ym"])
         .agg(lp=("lp", "mean"), lntau=("lntau_chicago", "mean"), lnma=("lnma822", "mean")).reset_index())
    m["t"] = pd.PeriodIndex(m.ym, freq="M").astype("int64")
    c = pd.read_csv(ROOT / "data/rail_price_regs/chicago_benchmarks.csv")
    c["t"] = pd.PeriodIndex(c.ym, freq="M").astype("int64")
    c["lc"] = np.log(c.usd)
    lc = {p: g.set_index("t").lc for p, g in c.groupby("product")}
    return m, lc


def changes(g, lcs):
    g = g.sort_values(["town_key", "t"]).copy()
    g["s"] = g.groupby("town_key").t.shift()
    g["lps"] = g.groupby("town_key").lp.shift()
    g = g[g.s.notna()].copy()
    g["s"] = g.s.astype(int)
    g["h"] = g.t - g.s
    g = g[g.h <= HMAX]
    g["dy"] = g.lp - g.lps
    for k in range(K):
        g[f"D{k}"] = g.t.sub(k).map(lcs).to_numpy() - g.s.sub(k).map(lcs).to_numpy()
    g = g.dropna(subset=[f"D{k}" for k in range(K)])
    g["mt"] = g.t % 12
    g["ms"] = g.s % 12
    return g


def fe_fit(g, y, xcols, fes, extra_ctrl=()):
    cols = list(xcols) + list(extra_ctrl)
    M = demean(np.column_stack([g[y].to_numpy()] + [g[c].to_numpy() for c in cols]), [g[f].to_numpy() for f in fes])
    return M[:, 0], M[:, 1:]


def run(reps):
    m, lc = load()
    irf = {}
    for p in PRODS:
        if p not in lc:
            continue
        lcs = lc[p]
        g = m[m["product"] == p].copy()
        g["lc"] = g.t.map(lcs)
        g = g.dropna(subset=["lc"])
        yrs = f"{1970 + g.t.min() // 12}-{1970 + g.t.max() // 12}"
        cl = g.town_key.to_numpy()
        # 1. levels
        g["moy"] = g.t % 12
        y, X = fe_fit(g, "lp", ["lc"], ["town_key", "moy"])
        b, V, _ = ols(y, X, cl)
        keep(p, "levels", "b_longrun", b[0], np.sqrt(V[0, 0]), len(g), g.town_key.nunique(), yrs,
             wild_p(y, X, 0, cl, reps) if reps else np.nan)
        # 2. changes, distributed lag over matched intervals
        d = changes(g, lcs)
        if len(d) < 100:
            continue
        cl = d.town_key.to_numpy()
        yrs = f"{1970 + d.t.min() // 12}-{1970 + d.t.max() // 12}"
        Ds = [f"D{k}" for k in range(K)]
        fes = ["town_key", "mt", "ms"]
        y, X = fe_fit(d, "dy", Ds, fes, ["h"])
        b, V, _ = ols(y, X, cl)
        nt, n = d.town_key.nunique(), len(d)
        # reparametrize so the cumulative is one coefficient: sum b_k D_k = (sum b) D0 + sum_{k>=1} b_k (D_k - D0)
        for k in range(1, K):
            d[f"R{k}"] = d[f"D{k}"] - d["D0"]
        yc, Xc = fe_fit(d, "dy", ["D0"] + [f"R{k}" for k in range(1, K)], fes, ["h"])
        keep(p, "changes_all", "impact_b0", b[0], np.sqrt(V[0, 0]), n, nt, yrs, wild_p(y, X, 0, cl, reps))
        est, se = lincomb(b, V, [1] * K + [0])
        keep(p, "changes_all", "cum_0to3", est, se, n, nt, yrs, wild_p(yc, Xc, 0, cl, reps))
        irf[p] = [lincomb(b, V, [1] * (j + 1) + [0] * (K - j)) for j in range(K)]
        for k in range(1, K):
            keep(p, "changes_all", f"b{k}", b[k], np.sqrt(V[k, k]), n, nt, yrs)
        # monthly-consecutive pairs only
        d1 = d[d.h == 1]
        if len(d1) > 100:
            y1, X1 = fe_fit(d1, "dy", Ds, fes)
            b1, V1, _ = ols(y1, X1, d1.town_key.to_numpy())
            keep(p, "changes_h1", "impact_b0", b1[0], np.sqrt(V1[0, 0]), len(d1), d1.town_key.nunique(), yrs)
            keep(p, "changes_h1", "cum_0to3", *lincomb(b1, V1, [1] * K), len(d1), d1.town_key.nunique(), yrs)
        # 3a. heterogeneity by freight cost to Chicago / market access
        for z in ["lntau", "lnma"]:
            dz = d.dropna(subset=[z]).copy()
            dz["zc"] = dz[z] - dz[z].mean()
            ix = []
            for k in range(K):
                dz[f"Z{k}"] = dz[f"D{k}"] * dz.zc
                ix.append(f"Z{k}")
            yz, Xz = fe_fit(dz, "dy", Ds + ix, fes, ["h"])
            bz, Vz, _ = ols(yz, Xz, dz.town_key.to_numpy())
            sd = dz.drop_duplicates("town_key")[z].std()
            w0 = np.zeros(len(bz)); w0[K] = sd
            wc = np.zeros(len(bz)); wc[K:2 * K] = sd
            keep(p, f"het_{z}", "impact_x_1sd", *lincomb(bz, Vz, w0), len(dz), dz.town_key.nunique(), yrs,
                 note=f"change in pass-through for +1 SD ({sd:.3f}) of {z} across towns")
            keep(p, f"het_{z}", "cum_x_1sd", *lincomb(bz, Vz, wc), len(dz), dz.town_key.nunique(), yrs)
        # 3b. asymmetry: rises vs falls
        ax = []
        for k in range(K):
            d[f"P{k}"] = d[f"D{k}"].clip(lower=0)
            d[f"N{k}"] = d[f"D{k}"].clip(upper=0)
            ax += [f"P{k}", f"N{k}"]
        ya, Xa = fe_fit(d, "dy", ax, fes, ["h"])
        ba, Va, _ = ols(ya, Xa, cl)
        wp = np.zeros(len(ba)); wp[0:2 * K:2] = 1
        wn = np.zeros(len(ba)); wn[1:2 * K:2] = 1
        keep(p, "asym", "cum_rises", *lincomb(ba, Va, wp), n, nt, yrs)
        keep(p, "asym", "cum_falls", *lincomb(ba, Va, wn), n, nt, yrs)
        keep(p, "asym", "cum_rises_minus_falls", *lincomb(ba, Va, wp - wn), n, nt, yrs)
        w0p = np.zeros(len(ba)); w0p[0] = 1; w0p[1] = -1
        keep(p, "asym", "impact_rises_minus_falls", *lincomb(ba, Va, w0p), n, nt, yrs)
        print(p, "done", flush=True)
    return irf


def fig(irf):
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    cols = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#191919", "#8e6bd8", "#666666"]
    for i, (p, v) in enumerate(irf.items()):
        e = np.array([a for a, _ in v]); s = np.array([b for _, b in v])
        x = np.arange(K) + (i - len(irf) / 2) * 0.04
        ax.errorbar(x, e, yerr=1.96 * s, marker="o", ms=4, lw=1.4, capsize=2, color=cols[i % len(cols)], label=p)
    ax.axhline(0, color="#999", lw=0.8); ax.axhline(1, color="#999", lw=0.8, ls="--")
    ax.set_xticks(range(K)); ax.set_xticklabels([f"{k} mo" for k in range(K)])
    ax.set_ylabel("cumulative pass-through (sum of beta_0..beta_k)")
    ax.set_title("Cumulative response of town price to a 1 log-pt Chicago move (95% CI, town-clustered)", fontsize=9, loc="left")
    ax.legend(fontsize=8, ncol=4, frameon=False)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "fig_irf_by_commodity.png", dpi=150)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--reps", type=int, default=999)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    irf = run(a.reps)
    fig(irf)
    pd.DataFrame(RES).to_csv(OUT / "results.csv", index=False, float_format="%.5g")
