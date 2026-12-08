#!/usr/bin/env python3
"""Grain grades in local newspaper quotes, and an event study of state elevator/warehouse laws.

Idea (owner): where a cap on elevator charges binds, an elevator with local market power may recoup by grading or
docking farmers' grain harder (waterbed). Test: around state elevator/warehouse laws, does the local wheat margin vs
Chicago net of freight change, and does the share of local quotes at low grades (No. 3, No. 4/rejected) or the local
No.2 - No.3 spread change?

Inputs
  --prices  flattened market_local rows: scripts/markets/commodities.py flatten --results <queue-state
            results/market_local> --out <file>  (grade = no1..no4 read from commodity+grade text; 'rejected' -> no4)
  --towns   claude/dun-near-papers data/dun_near/paper_towns.csv (lccn -> town, state)
  output/market_access/panel_ma.csv.gz            DH freight to Chicago (lntau_chicago, town x decade)
  data/rail_price_regs/chicago_benchmarks.csv     NBER Chicago monthly wheat/corn/oats
  data/rail_laws/laws.csv, panel_frac.csv         law dates

Outputs: output/caps_downgrading/{results.csv, grade_counts_*.csv, town_month_grades.csv.gz, fig_event_*.png}
"""
import argparse, math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "caps_downgrading"
GRAINS = {"wheat": 60, "corn": 56, "oats": 32}  # lb per bushel
GNUM = {"no1": 1, "no2": 2, "no3": 3, "no4": 4}
PBAR = 38.7
# Treatment events that touch states with town price data (see README: IL, MN, ND have no town quotes)
EVENTS = {"NE": (1891, "NE-1891-WARE: public warehouses and grain inspection under the Board of Transportation (cap not verified)"),
          "KS": (1897, "KS-1897-GRAIN: state grain inspector (grading moved from board of trade to the state)")}
KS_ALT = (1905, "KS-1905-224: warehouse-receipt law for elevators")
WEST_CONTROLS = ["IA", "MO"]
ALL_CONTROLS = ["IA", "MO", "MI", "OH"]
RES = []
RNG = np.random.default_rng(12345)


def sq(v):
    return math.sqrt(v) if v > 0 else float('nan')


def keep(**k):
    RES.append(k)


# ------------------------------------------------------------------ data

def load(prices, towns):
    p = pd.read_csv(prices, low_memory=False)
    p = p[(p.reading == "first") & p["product"].isin(GRAINS)]
    t = pd.read_csv(towns)
    m = t.assign(lccn=t.lccns.str.split()).explode("lccn")[["lccn", "town_key", "state"]]
    p["lccn"] = p.lccn.astype(str)
    p = p.merge(m, on="lccn", how="inner")
    p["year"] = p.date.str[:4].astype(int)
    p["decade"] = p.year // 10 * 10
    p["ym"] = p.date.str[:7]
    p["gnum"] = p.grade.map(GNUM)
    # prices: same filters as scripts/rail/rail_price_regs.py (buying/unspecified side, ok price, per bushel)
    ok = p.price_flag.isin(["ok", "inferred", "guessed"]) & (p.price_check == "ok") & (p.side_std != "selling")
    p["unit_qty"] = pd.to_numeric(p.unit_qty, errors="coerce").fillna(1)
    p["c"] = np.where(ok & (p.unit == "bu"), 100 * p.usd / p.unit_qty, np.nan)
    med = p.groupby(["product", "decade"]).c.transform("median")
    p.loc[~(p.c / med).between(0.4, 2.5), "c"] = np.nan
    return p


def counts(p):
    p = p.copy()
    p["graded"] = p.gnum.notna()
    tab = (p.groupby(["product", "state", "decade"])
             .agg(quotes=("row", "size"), graded=("graded", "sum"), towns=("town_key", "nunique"),
                  towns_graded=("town_key", lambda s: s[p.loc[s.index, "graded"]].nunique()))
             .reset_index())
    tab.to_csv(OUT / "grade_counts_state_decade.csv", index=False)
    g = p[p.graded]
    gd = (g.groupby(["product", "gnum"]).size().unstack(fill_value=0))
    gd.to_csv(OUT / "grade_counts_by_grade.csv")
    # town-dates (issues) quoting 2+ distinct numeric grades of the same grain
    multi = g.groupby(["product", "state", "issue"]).gnum.nunique().reset_index()
    multi["two_plus"] = multi.gnum >= 2
    mt = multi.groupby(["product", "state"]).agg(issues_graded=("issue", "size"), issues_2plus=("two_plus", "sum")).reset_index()
    mt.to_csv(OUT / "grade_multi_issue.csv", index=False)
    for pr in GRAINS:
        keep(part="1_counts", product=pr, term="quotes", coef=int((p["product"] == pr).sum()))
        keep(part="1_counts", product=pr, term="graded_quotes", coef=int(((p["product"] == pr) & p.graded).sum()))
        keep(part="1_counts", product=pr, term="issues_2plus_grades", coef=int(mt[mt["product"] == pr].issues_2plus.sum()))
    return tab, gd, mt


def town_month(p):
    """Town x month series: price of no.2 (and all), share of graded quotes at no.3+, no2-no3 spread (same issue)."""
    pd_ = pd.read_csv(ROOT / "output/market_access/panel_ma.csv.gz", usecols=["town_key", "date", "lntau_chicago"])
    pd_["decade"] = pd_.date.str[:4].astype(int) // 10 * 10
    tau = pd_.groupby(["town_key", "decade"]).lntau_chicago.mean().reset_index()
    ch = pd.read_csv(ROOT / "data/rail_price_regs/chicago_benchmarks.csv")
    ch["P"] = 100 * ch.usd
    rows = []
    for pr, lb in GRAINS.items():
        q = p[p["product"] == pr]
        # issue-level: median price over all quotes; over no.2 quotes; spread no2-no3 in same issue
        iss = q.groupby(["issue", "town_key", "state", "ym", "year", "decade"]).agg(
            w_all=("c", "median"), n_graded=("gnum", "count"),
            low_share=("gnum", lambda s: (s.dropna() >= 3).mean() if s.notna().any() else np.nan)).reset_index()
        g2 = q[q.gnum == 2].groupby("issue").c.median().rename("w2")
        g3 = q[q.gnum == 3].groupby("issue").c.median().rename("w3")
        iss = iss.join(g2, on="issue").join(g3, on="issue")
        iss["spread23"] = iss.w2 - iss.w3
        tm = iss.groupby(["town_key", "state", "ym", "year", "decade"]).agg(
            w_all=("w_all", "mean"), w2=("w2", "mean"), spread23=("spread23", "mean"),
            low_share=("low_share", "mean"), n_graded=("n_graded", "sum")).reset_index()
        tm = tm.merge(tau, on=["town_key", "decade"], how="left")
        tm["freight"] = PBAR * (np.exp(tm.lntau_chicago) - 1) * 100 * lb / 2000
        tm = tm.merge(ch[ch["product"] == pr][["ym", "P"]], on="ym", how="left")
        # excess margin = Chicago - local - freight (cents/bu); for wheat prefer the no.2 quote where present
        tm["w_use"] = tm.w2.where(tm.w2.notna(), tm.w_all) if pr == "wheat" else tm.w_all
        tm["excess"] = tm.P - tm.w_use - tm.freight
        tm["excess_no2"] = tm.P - tm.w2 - tm.freight
        tm["product"] = pr
        rows.append(tm)
    tm = pd.concat(rows, ignore_index=True)
    tm.loc[(tm.w_use / tm.P).lt(0.2) | (tm.w_use / tm.P).gt(2), ["excess", "excess_no2"]] = np.nan
    tm.to_csv(OUT / "town_month_grades.csv.gz", index=False, float_format="%.4g")
    return tm


# ------------------------------------------------------------------ estimation

def demean(M, fes, it=200, tol=1e-9):
    M = M.astype(float).copy()
    codes = [pd.factorize(f)[0] for f in fes]
    for _ in range(it):
        mx = 0
        for c in codes:
            cnt = np.bincount(c)
            for j in range(M.shape[1]):
                mu = np.bincount(c, M[:, j]) / cnt
                M[:, j] -= mu[c]
                mx = max(mx, np.abs(mu).max())
        if mx < tol:
            break
    return M


def crv1(X, u, cl):
    XtXi = np.linalg.pinv(X.T @ X)
    G = np.unique(cl)
    meat = np.zeros((X.shape[1], X.shape[1]))
    for g in G:
        s = X[cl == g].T @ u[cl == g]
        meat += np.outer(s, s)
    n, k = X.shape
    adj = len(G) / (len(G) - 1) * (n - 1) / (n - k)
    return adj * XtXi @ meat @ XtXi


def wcr(y, X, cl, k, B=999):
    """Wild cluster restricted bootstrap p-value for beta_k = 0 (Webb 6-point weights)."""
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    u = y - X @ b
    t0 = b[k] / sq(crv1(X, u, cl)[k, k])
    Xr = np.delete(X, k, axis=1)
    br = np.linalg.lstsq(Xr, y, rcond=None)[0]
    ur = y - Xr @ br
    G, gi = np.unique(cl, return_inverse=True)
    webb = np.array([-math.sqrt(1.5), -1, -math.sqrt(.5), math.sqrt(.5), 1, math.sqrt(1.5)])
    ts = np.empty(B)
    XtXi = np.linalg.pinv(X.T @ X)
    for r in range(B):
        w = RNG.choice(webb, len(G))[gi]
        ys = Xr @ br + ur * w
        bs = XtXi @ (X.T @ ys)
        us = ys - X @ bs
        ts[r] = bs[k] / math.sqrt(max(crv1(X, us, cl)[k, k], 1e-300))
    return float(np.mean(np.abs(ts) >= abs(t0)))


def event_study(tm, product, outcome, state, year, controls, label, B=999):
    d = tm[(tm["product"] == product) & tm.state.isin([state] + controls) & tm[outcome].notna()].copy()
    d["rel"] = np.where(d.state == state, d.year - year, np.nan)
    d = d[(d.state != state) | d.rel.between(-8, 15)]
    # window for controls: same calendar span
    d = d[d.year.between(year - 8, year + 15)]
    tr = d[d.state == state]
    ct = d[d.state != state]
    if (len(tr) < 20 or tr.rel.lt(0).sum() < 5 or tr.rel.ge(0).sum() < 5 or len(ct) < 30
            or ct.town_key.nunique() < 3 or ct.year.lt(year).sum() < 10 or ct.year.ge(year).sum() < 10):
        keep(part="2_event", product=product, outcome=outcome, state=state, sample=label, term="skipped",
             n_obs=len(d), n_treated_obs=len(tr))
        return None
    # event-time dummies -5..+10 (endpoints binned: <=-5, >=10), reference -1
    rel = d.rel.clip(-5, 10)
    names = [k for k in range(-5, 11) if k != -1]
    D = np.column_stack([((rel == k) & (d.state == state)).astype(float).to_numpy() for k in names])
    # drop all-zero dummies (no treated obs in that year)
    use = D.sum(0) > 0
    names = [n for n, u in zip(names, use) if u]
    D = D[:, use]
    M = demean(np.column_stack([d[outcome].to_numpy(), D]), [d.town_key.to_numpy(), d.ym.to_numpy()])
    y, X = M[:, 0], M[:, 1:]
    # drop event dummies with no variation left after the fixed effects (collinear)
    ok = X.std(0) > 1e-8
    X, names = X[:, ok], [n for n, o in zip(names, ok) if o]
    D = D[:, ok]
    if X.shape[1] == 0 or np.linalg.matrix_rank(X) < X.shape[1] or np.linalg.cond(X) > 1e4:
        keep(part="2_event", product=product, outcome=outcome, state=state, sample=label, term="skipped_rank",
             n_obs=len(d), n_treated_obs=len(tr))
        return None
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    u = y - X @ b
    cl = d.state.to_numpy()
    V = crv1(X, u, cl)
    # town-clustered SE for comparison
    Vt = crv1(X, u, d.town_key.to_numpy())
    ntr = tr.town_key.nunique()
    out = []
    for j, n in enumerate(names):
        nobs_k = int(D[:, j].sum())
        p = wcr(y, X, cl, j, B) if B else np.nan
        keep(part="2_event", product=product, outcome=outcome, state=state, event_year=year, sample=label,
             term=f"rel_{n}", coef=b[j], se=sq(V[j, j]), se_town=sq(Vt[j, j]), p_wcr=p,
             n_obs=len(d), n_treated_obs_term=nobs_k, n_treated_towns=ntr, n_clusters=len(np.unique(cl)))
        out.append((n, b[j], sq(Vt[j, j]), p, nobs_k))
    # pooled post (0..10) vs pre (-5..-2)
    post = (d.state == state) & (d.rel >= 0)
    pre_far = (d.state == state) & (d.rel <= -2)
    X2 = np.column_stack([post.astype(float), pre_far.astype(float)])
    M2 = demean(np.column_stack([d[outcome].to_numpy(), X2]), [d.town_key.to_numpy(), d.ym.to_numpy()])
    if np.linalg.cond(M2[:, 1:]) > 1e4:
        return out
    b2 = np.linalg.lstsq(M2[:, 1:], M2[:, 0], rcond=None)[0]
    u2 = M2[:, 0] - M2[:, 1:] @ b2
    V2 = crv1(M2[:, 1:], u2, cl); V2t = crv1(M2[:, 1:], u2, d.town_key.to_numpy())
    keep(part="2_event_pooled", product=product, outcome=outcome, state=state, event_year=year, sample=label,
         term="post_vs_-1", coef=b2[0], se=sq(V2[0, 0]), se_town=sq(V2t[0, 0]),
         p_wcr=wcr(M2[:, 0], M2[:, 1:], cl, 0, B), n_obs=len(d), n_treated_obs_term=int(post.sum()),
         n_treated_towns=ntr, n_clusters=len(np.unique(cl)), mean_outcome_pre=tr[tr.rel < 0][outcome].mean())
    return out


def fig_events(store):
    for outcome, title in [("excess", "Chicago − local − freight (¢/bu)"), ("low_share", "share of graded quotes at No.3+")]:
        keys = [k for k in store if k[1] == outcome and store[k]]
        if not keys:
            continue
        fig, axes = plt.subplots(1, len(keys), figsize=(4.2 * len(keys), 3.4), squeeze=False)
        for ax, k in zip(axes[0], keys):
            pr, _, st, lab = k
            r = store[k]
            xs = [x[0] for x in r] + [-1]
            ys = [x[1] for x in r] + [0]
            es = [1.96 * x[2] for x in r] + [0]
            o = np.argsort(xs)
            ax.errorbar(np.array(xs)[o], np.array(ys)[o], yerr=np.array(es)[o], fmt="o-", color="#257de0", ms=3, lw=1, capsize=2)
            ax.axhline(0, color="#666666", lw=.8); ax.axvline(-0.5, color="#f47230", lw=.8, ls="--")
            ax.set_title(f"{pr}, {st} ({lab})", fontsize=9); ax.set_xlabel("years from law")
        axes[0][0].set_ylabel(title, fontsize=9)
        fig.tight_layout(); fig.savefig(OUT / f"fig_event_{outcome}.png", dpi=140); plt.close(fig)


def yearly(p, tm):
    """Year x state: wheat graded quotes, share at No.3+, mean No.2-No.3 spread, mean excess margin."""
    w = p[(p["product"] == "wheat")]
    g = w[w.gnum.notna()]
    y = g.groupby(["state", "year"]).agg(graded=("gnum", "size"), low_share=("gnum", lambda s: (s >= 3).mean()),
                                         towns=("town_key", "nunique")).reset_index()
    t = tm[tm["product"] == "wheat"].groupby(["state", "year"]).agg(spread23=("spread23", "mean"),
                                                                   excess=("excess", "mean"),
                                                                   town_months=("excess", "count")).reset_index()
    y = y.merge(t, on=["state", "year"], how="outer").sort_values(["state", "year"])
    y.to_csv(OUT / "wheat_yearly_by_state.csv", index=False, float_format="%.4g")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    cols = {"KS": "#257de0", "NE": "#f47230", "IA": "#00b894", "OH": "#191919", "MI": "#999999", "MO": "#b05cc8"}
    for st, c in cols.items():
        d = y[(y.state == st) & (y.graded >= 5)]
        axes[0].plot(d.year, d.low_share, "o-", ms=2.5, lw=.9, color=c, label=st)
        d = y[(y.state == st) & (y.town_months >= 5)]
        axes[1].plot(d.year, d.excess, "o-", ms=2.5, lw=.9, color=c, label=st)
    for ax in axes:
        for yr, lab in [(1891, "NE 1891"), (1897, "KS 1897"), (1905, "KS 1905"), (1916, "US Grain Stds")]:
            ax.axvline(yr, color="#bbbbbb", lw=.8, ls="--")
            ax.text(yr, ax.get_ylim()[1], lab, fontsize=6, rotation=90, va="top", ha="right")
    axes[0].set_title("wheat: share of graded local quotes at No.3 or lower (years with 5+ graded)", fontsize=8)
    axes[1].set_title("wheat: Chicago − local − freight, ¢/bu (years with 5+ town-months)", fontsize=8)
    axes[0].legend(fontsize=7, ncol=3)
    fig.tight_layout(); fig.savefig(OUT / "fig_wheat_yearly.png", dpi=140); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices", required=True)
    ap.add_argument("--towns", required=True)
    ap.add_argument("--boot", type=int, default=999)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    p = load(a.prices, a.towns)
    counts(p)
    tm = town_month(p)
    yearly(p, tm)
    store = {}
    specs = [("wheat", "excess"), ("wheat", "excess_no2"), ("wheat", "low_share"), ("wheat", "spread23"),
             ("corn", "excess"), ("oats", "excess")]
    for st, (yr, _) in EVENTS.items():
        for ctrl, lab in [(WEST_CONTROLS, "controls IA+MO"), (ALL_CONTROLS, "controls IA+MO+MI+OH")]:
            for pr, oc in specs:
                store[(pr, oc, st, lab)] = event_study(tm, pr, oc, st, yr, ctrl, lab, a.boot)
    for ctrl, lab in [(WEST_CONTROLS, "controls IA+MO")]:
        for pr, oc in [("wheat", "excess"), ("wheat", "low_share"), ("corn", "excess")]:
            event_study(tm, pr, oc, "KS", KS_ALT[0], ctrl, lab + " (KS 1905)", a.boot)
    fig_events({k: v for k, v in store.items() if k[3] == "controls IA+MO"})
    pd.DataFrame(RES).to_csv(OUT / "results.csv", index=False, float_format="%.5g")


if __name__ == "__main__":
    main()
