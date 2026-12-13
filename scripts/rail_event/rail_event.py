#!/usr/bin/env python3
"""Before/after the town's first railroad: descriptive event study on the canonical market_local build.

  python3 scripts/rail_event/rail_event.py <prep_dir (scripts/rail_event/prep.py)> <out_dir>

Timing. Each town's first-rail date is a bracket [L, U] (Atack map years; L, the previous map year, counted as
possible because maps lag by a year or so; L = U for Atack exact years and the hand-read Wikipedia years). Years
inside [L, U] are dropped. Event time e = year - L before (e <= -1) and year - U after (e >= 1), so e = -1 is the last
year surely without the railroad and e = +1 the first year surely with it. Event window +-10 years, 2-year bins,
reference bin e in {-2, -1}.

Samples. Switchers: towns with observations on both sides of the bracket inside the window (per outcome). Controls:
towns whose rail status never changes while observed (no line within 2 km by 1920, or every observation more than 10
years after U). Towns observed on one side only near their arrival are left out (they identify nothing within town).
Switchers' observations outside the window are dropped.

Outcomes (each pooled over products with product-specific fixed effects; also by product for the gap):
  gap      log local price - log Chicago/NY benchmark; with product x year-month FE this is the same regression as the
           log local price relative to control towns in the same month (used for butter/eggs before 1890, where no
           benchmark exists: outcome `lp`)
  absgap   |gap|
  vol      |month-to-month change| in the town's monthly median log price (consecutive calendar months only)
  amp      seasonal amplitude: max - min of the town's monthly log price within a calendar year (4+ months observed)
  ampgap   same for the gap series
  passthrough  dlp on dlchi x post (switchers only, monthly changes, town x product FE)
  newspaper side, per read issue: has_local (a local market report with rows), n_products (of nine), has_buy (any
           home-market quote on the farm buy side), buy_share (buy-side share of home quotes, issues with a home quote)
FE: town x product + product x year-month (prices), town x product + product x year (amp), paper + year-month
(newspaper side). SE clustered by town; wild cluster bootstrap p (Rademacher, 999) for the pooled post coefficients.
Samples: all, ne (Nebraska), ne_ca, ne_portal, not_ne.
"""
import sys, os, warnings, json, numpy as np, pandas as pd, pyfixest as pf, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
warnings.filterwarnings("ignore")

P, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
W = 10
PRODS = ["wheat", "corn", "oats", "hogs_live", "butter", "eggs"]
BINS = [(-10, -9), (-8, -7), (-6, -5), (-4, -3), (-2, -1), (1, 2), (3, 4), (5, 6), (7, 8), (9, 10)]
REF = (-2, -1)
BLUE, ORANGE, GREY, INK, GRID = "#257de0", "#f47230", "#888888", "#333333", "#e6e6e6"

obs = pd.read_parquet(f"{P}/obs.parquet")
iss = pd.read_parquet(f"{P}/issues.parquet")
tw = pd.read_parquet(f"{P}/towns.parquet").set_index("town_key")
TIMING = os.environ.get("TIMING", "bracket")
if TIMING == "mid":  # robustness: arrival = bracket midpoint (rounded down); a year then counts as before or after
    tw["L"] = tw["U"] = np.floor((tw.L + tw.U) / 2)
    tw["L2"] = tw["U2"] = np.floor((tw.L2 + tw.U2) / 2)
obs = obs[obs["product"].isin(PRODS)]
for d in (obs, iss):
    d["L"] = d.town_key.map(tw.L)
    d["U"] = d.town_key.map(tw.U)


def etime(d, L="L", U="U"):
    y = d.year
    e = pd.Series(np.nan, index=d.index)
    e[y < d[L]] = (y - d[L])[y < d[L]]
    e[y > d[U]] = (y - d[U])[y > d[U]]
    e[(y >= d[L]) & (y <= d[U])] = 0
    return e


def binlab(e):
    for a, b in BINS:
        if a <= e <= b:
            return f"{a}..{b}"
    return None


def classify(d, unit="town_key", w=W):
    """switcher / control / other per town, given event time e (NaN = never rail)."""
    t = d.groupby(unit).agg(pre=("e", lambda v: ((v < 0) & (v >= -w)).sum()),
                            post=("e", lambda v: ((v > 0) & (v <= w)).sum()),
                            never=("e", lambda v: v.isna().all()), emin=("e", "min"))
    t["role"] = "other"
    t.loc[(t.pre > 0) & (t.post > 0), "role"] = "switcher"
    t.loc[t.never | (t.emin > W), "role"] = "control"
    return t


def prepare(d, w=W):
    d = d.copy()
    d["e"] = etime(d)
    t = classify(d, w=w)
    d["role"] = d.town_key.map(t.role)
    d = d[d.role.isin(["switcher", "control"])]
    d = d[(d.role == "control") | ((d.e != 0) & (d.e.abs() <= w))].copy()
    # control observations only matter in the time cells (product x month / product x year / year) where a switcher is
    # observed; dropping the rest keeps the panel small (they would only shift the control towns. fixed effects slightly)
    cell = ["product", "ym"] if "ym" in d and "product" in d else (["product", "year"] if "product" in d else ["year"])
    ck = d[cell].astype(str).agg("|".join, axis=1)
    d = d[ck.isin(set(ck[d.role == "switcher"]))].copy()
    d["post"] = ((d.role == "switcher") & (d.e > 0)).astype(int)
    d["bin"] = np.where(d.role == "switcher", d.e.map(lambda v: binlab(v) if pd.notna(v) else None), None)
    for a, b in BINS:
        if (a, b) != REF:
            d[f"b_{a}_{b}".replace("-", "m")] = (d.bin == f"{a}..{b}").astype(int)
    return d


RES, EVS = [], []


def bterms(d):
    cols = [c for c in d.columns if c.startswith("b_") and d.loc[d.role == "switcher", c].sum() > 0]
    return cols


def wild_p(d, y, fe, cl="town_key", reps=999, seed=1, chunk=100):
    """Wild cluster bootstrap p-value (restricted, H0: post = 0; Rademacher weights by cluster) for the single regressor
    `post` with the fixed effects in `fe`, via Frisch-Waugh: y and post demeaned by the FE, bootstrap outcomes
    demean(u_r * w_g) with u_r the restricted residual (= demeaned y). t uses CRV1 without small-sample factors
    (they cancel in the comparison). pyfixest's own wildboottest builds the dense FE design and runs out of memory."""
    from pyfixest.core.demean import demean
    fl = np.column_stack([pd.factorize(d[c])[0] for c in [x.strip() for x in fe.split("+")]]).astype(np.uint64)
    wts = np.ones(len(d))
    Z, _ = demean(np.column_stack([d[y].to_numpy(float), d["post"].to_numpy(float)]), fl, wts)
    yd, xd = Z[:, 0], Z[:, 1]
    g = pd.factorize(d[cl])[0]
    G = g.max() + 1
    sxx = xd @ xd

    def tstat(Y):  # Y: N x B
        b = (xd @ Y) / sxx
        e = Y - np.outer(xd, b)
        sc = np.zeros((G, Y.shape[1]))
        np.add.at(sc, g, xd[:, None] * e)
        return b / (np.sqrt((sc ** 2).sum(0)) / sxx)

    t0 = tstat(yd[:, None])[0]
    rng = np.random.default_rng(seed)
    ts = []
    for k in range(0, reps, chunk):
        B = min(chunk, reps - k)
        w = rng.choice([-1.0, 1.0], size=(G, B))
        Ys, _ = demean(yd[:, None] * w[g], fl, wts)
        ts.append(tstat(Ys))
    ts = np.concatenate(ts)
    return float(np.mean(np.abs(ts) >= abs(t0)))


def fit(fml, d, cl="town_key"):
    return pf.feols(fml, d, vcov={"CRV1": cl})


def did(d, y, fe, outcome, sample, extra="", boot=True, w=W, unit="town_key"):
    d = d.dropna(subset=[y])
    sw = d[d.role == "switcher"]
    if sw.town_key.nunique() < 2 or sw.post.nunique() < 2:
        return None
    try:
        f = fit(f"{y} ~ post | {fe}", d)
    except Exception as ex:
        print("FAIL", outcome, sample, ex)
        return None
    r = dict(outcome=outcome, sample=sample, spec=extra, window=w, est=f.coef()["post"], se=f.se()["post"],
             p=f.pvalue()["post"], N=f._N, towns=d.town_key.nunique(), switchers=sw.town_key.nunique(),
             switcher_obs_pre=int((sw.post == 0).sum()), switcher_obs_post=int((sw.post == 1).sum()),
             mean_pre=float(sw.loc[sw.post == 0, y].mean()))
    if unit != "town_key":
        r["units"] = d[unit].nunique()
    if boot:
        try:
            r["p_wild"] = wild_p(d, y, fe)
        except Exception as ex:
            print("wild bootstrap failed", outcome, sample, ex)
            r["p_wild"] = np.nan
    RES.append(r)
    return r


def event(d, y, fe, outcome, sample):
    d = d.dropna(subset=[y])
    terms = bterms(d)
    sw = d[d.role == "switcher"]
    if sw.town_key.nunique() < 2 or not terms:
        return
    try:
        f = fit(f"{y} ~ {' + '.join(terms)} | {fe}", d)
    except Exception as ex:
        print("FAIL ev", outcome, sample, ex)
        return
    cf, se = f.coef(), f.se()
    for a, b in BINS:
        lab = f"{a}..{b}"
        c = f"b_{a}_{b}".replace("-", "m")
        cell = sw[sw.bin == lab]
        EVS.append(dict(outcome=outcome, sample=sample, bin=lab, mid=(a + b) / 2,
                        est=0.0 if (a, b) == REF else cf.get(c, np.nan), se=0.0 if (a, b) == REF else se.get(c, np.nan),
                        n=len(cell), towns=cell.town_key.nunique()))


# ------------------------------------------------------------------ town-month series (vol, amp, pass-through)
def monthly(o):
    m = (o.groupby(["town_key", "state", "product", "ym"]).agg(lp=("lp", "median"), lchi=("lchi", "first"),
                                                              src=("source", lambda v: ",".join(sorted(set(v)))))
         .reset_index())
    m["year"] = m.ym.str[:4].astype(int)
    m["mi"] = m.year * 12 + m.ym.str[5:7].astype(int)
    m["gap"] = m.lp - m.lchi
    m = m.sort_values(["town_key", "product", "mi"])
    k = m.groupby(["town_key", "product"])
    cons = (m.mi - k.mi.shift()) == 1
    m["dlp"] = np.where(cons, m.lp - k.lp.shift(), np.nan)
    m["dlchi"] = np.where(cons, m.lchi - k.lchi.shift(), np.nan)
    m["vol"] = m.dlp.abs()
    return m


def annual(m):
    a = (m.groupby(["town_key", "state", "product", "year"])
         .agg(nm=("lp", "size"), amp=("lp", lambda v: v.max() - v.min()),
              ampgap=("gap", lambda v: v.max() - v.min() if v.notna().sum() >= 4 else np.nan)).reset_index())
    return a[a.nm >= 4]


def subsets(d, col_src="source"):
    return {"all": d.index == d.index, "ne": d.state == "NE",
            "ne_ca": (d.state == "NE") & (d[col_src] == "ca"),
            "ne_portal": (d.state == "NE") & (d[col_src] == "portal"), "not_ne": d.state != "NE"}


obs["tp"] = obs.town_key + "|" + obs["product"]
obs["absgap"] = obs.gap.abs()
obs["pym"] = obs["product"] + "|" + obs.ym
m = monthly(obs)
m["source"] = np.where(m.src.str.contains("portal"), "portal", "ca")
m["tp"] = m.town_key + "|" + m["product"]
m["pym"] = m["product"] + "|" + m.ym
for d in (m,):
    d["L"] = d.town_key.map(tw.L)
    d["U"] = d.town_key.map(tw.U)
a = annual(m)
a["tp"] = a.town_key + "|" + a["product"]
a["py"] = a["product"] + "|" + a.year.astype(str)
a["source"] = a.town_key.map(m.groupby("town_key").source.agg(lambda v: "portal" if (v == "portal").all() else "ca"))
a["L"] = a.town_key.map(tw.L)
a["U"] = a.town_key.map(tw.U)
iss["state"] = iss.town_key.map(tw.state)
iss = iss.dropna(subset=["town_key"])

FE_P = "tp + pym"
for sname in ["all", "ne", "ne_ca", "ne_portal", "not_ne"]:
    print("sample", sname, flush=True)
    for w in (5, 10):
        o = prepare(obs[subsets(obs)[sname]], w)
        did(o, "lp", FE_P, "lp_rel", sname, "pooled 6 products", w=w)
        did(o, "gap", FE_P, "gap", sname, "pooled (benchmark months)", w=w)
        did(o, "absgap", FE_P, "absgap", sname, "pooled", w=w)
        if sname in ("all", "ne"):
            for pr in PRODS:
                did(o[o["product"] == pr], "lp", "town_key + ym", "lp_rel", sname, pr, boot=False, w=w)
                did(o[o["product"] == pr], "absgap", "town_key + ym", "absgap", sname, pr, boot=False, w=w)
        # switchers only, no control towns: raw within-town change of the gap (product x calendar month FE)
        sw = o[o.role == "switcher"].copy()
        sw["pcm"] = sw["product"] + "|" + sw.ym.str[5:7]
        did(sw, "gap", "tp + pcm", "gap_raw_switchers", sname, "switchers only", w=w)
        mm = prepare(m[subsets(m)[sname]], w)
        did(mm, "vol", FE_P, "vol", sname, "pooled", w=w)
        aa = prepare(a[subsets(a)[sname]], w)
        did(aa, "amp", "tp + py", "amp", sname, "pooled", w=w)
        did(aa, "ampgap", "tp + py", "ampgap", sname, "pooled", w=w)
        ii = prepare(iss[subsets(iss)[sname]], w)
        for y in ("has_local", "n_products", "has_buy", "buy_share"):
            did(ii, y, "lccn + year", y, sname, "read issues; paper + year FE", w=w, unit="lccn")
        # pass-through: switchers, monthly changes
        s2 = mm[(mm.role == "switcher")].dropna(subset=["dlp", "dlchi"])
        if s2.town_key.nunique() >= 2:
            s2 = s2.assign(dchi_post=s2.dlchi * s2.post)
            try:
                f = fit("dlp ~ dlchi + dchi_post + post | tp", s2)
                RES.append(dict(outcome="passthrough", sample=sname, spec="dlp on dlchi; coef = dlchi x post", window=w,
                                est=f.coef()["dchi_post"], se=f.se()["dchi_post"], p=f.pvalue()["dchi_post"],
                                N=f._N, towns=s2.town_key.nunique(), switchers=s2.town_key.nunique(),
                                mean_pre=f.coef()["dlchi"], switcher_obs_pre=int((s2.post == 0).sum()),
                                switcher_obs_post=int((s2.post == 1).sum())))
            except Exception as ex:
                print("FAIL pt", sname, ex)
            # within-year co-movement in levels: lp on lchi within town x product x year
            s3 = mm[mm.role == "switcher"].dropna(subset=["lchi"])
            s3 = s3.assign(tpy=s3.tp + "|" + s3.year.astype(str), lchi_post=s3.lchi * s3.post)
            try:
                f = fit("lp ~ lchi + lchi_post | tpy", s3)
                RES.append(dict(outcome="comove_levels", sample=sname, spec="lp on lchi within town-product-year; "
                                "coef = lchi x post", window=w, est=f.coef()["lchi_post"], se=f.se()["lchi_post"],
                                p=f.pvalue()["lchi_post"], N=f._N, towns=s3.town_key.nunique(),
                                switchers=s3.town_key.nunique(), mean_pre=f.coef()["lchi"]))
            except Exception as ex:
                print("FAIL cm", sname, ex)
        if w == 10:
            event(o, "lp", FE_P, "lp_rel", sname)
            event(o, "absgap", FE_P, "absgap", sname)
            event(sw, "gap", "tp + pcm", "gap_raw_switchers", sname)
            event(mm, "vol", FE_P, "vol", sname)
            event(aa, "amp", "tp + py", "amp", sname)
            event(ii, "has_local", "lccn + year", "has_local", sname)
            event(ii, "n_products", "lccn + year", "n_products", sname)
            event(ii, "has_buy", "lccn + year", "has_buy", sname)
            event(ii, "buy_share", "lccn + year", "buy_share", sname)

res = pd.DataFrame(RES)
ev = pd.DataFrame(EVS)
res.to_csv(f"{OUT}/results.csv", index=False, float_format="%.5g")
ev.to_csv(f"{OUT}/event_coefs.csv", index=False, float_format="%.5g")

# ------------------------------------------------------------------ second railroad (rail towns, timing like the first)
R2 = []
o2 = obs.copy()
o2["L"], o2["U"] = o2.town_key.map(tw.L2), o2.town_key.map(tw.U2)
o2 = o2[o2.year > o2.town_key.map(tw.U)]  # only years after the first line is surely there
for sname in ["all", "ne"]:
    for w in (5, 10):
        o = prepare(o2[subsets(o2)[sname]], w)
        r = did(o, "lp", FE_P, "lp_rel_second_rr", sname, "rail towns; event = second line", w=w)
        r = did(o, "absgap", FE_P, "absgap_second_rr", sname, "rail towns; event = second line", w=w)
        if w == 10:
            event(o, "lp", FE_P, "lp_rel_second_rr", sname)
res = pd.DataFrame(RES)
ev = pd.DataFrame(EVS)
res.to_csv(f"{OUT}/results.csv", index=False, float_format="%.5g")
ev.to_csv(f"{OUT}/event_coefs.csv", index=False, float_format="%.5g")


# ------------------------------------------------------------------ figures
def style(ax, vline=True):
    ax.axhline(0, color=GREY, lw=0.8)
    if vline:
        ax.axvline(0, color=GREY, lw=0.8, ls=":")
    ax.grid(axis="y", color=GRID, lw=0.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8)


def evplot(outcome, ylabel, fname, title, samples=(("all", BLUE, "all states"), ("ne", ORANGE, "Nebraska")), scale=100):
    fig, ax = plt.subplots(figsize=(7, 4))
    ann = []
    for k, (s, col, lab) in enumerate(samples):
        r = ev[(ev.outcome == outcome) & (ev["sample"] == s)].sort_values("mid")
        if r.empty:
            continue
        if r.towns.max() < 3:  # one or two switching towns: clustered SEs meaningless, not drawn
            ann.append(f"{lab}: not shown (only {int(r.towns.max())} switching towns)")
            continue
        x = r.mid + (k - (len(samples) - 1) / 2) * 0.3
        ax.errorbar(x, r.est * scale, yerr=1.96 * r.se * scale, fmt="o", color=col, ms=5, lw=1.4, capsize=0,
                    label=lab)
        ax.plot(x, r.est * scale, color=col, lw=0.8, alpha=0.6)
        ann.append(f"{lab}: towns per bin " + " ".join(str(int(t)) for t in r.towns))
    style(ax)
    ax.set_xticks([(a + b) / 2 for a, b in BINS])
    ax.set_xticklabels([f"{a}..{b}" for a, b in BINS], fontsize=7)
    ax.set_xlabel("years before the earliest possible / after the latest possible rail-arrival year "
                  "(bracket years dropped; ref. -2..-1)", fontsize=8, color=INK)
    ax.set_ylabel(ylabel, fontsize=8, color=INK)
    import textwrap
    ax.set_title("\n".join(textwrap.fill(t, 100) for t in title.split("\n")), fontsize=8.5, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="best")
    fig.text(0.01, 0.01, "\n".join(ann) + "\n95% CI, SE clustered by town", fontsize=6.5, color=GREY)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(f"{OUT}/{fname}", dpi=150)
    plt.close(fig)


evplot("lp_rel", "local price vs same-month prices elsewhere (log points x100)", "fig_event_price_gap.png",
       "Local farm prices around the town's first railroad (wheat, corn, oats, hogs, butter, eggs)\n"
       "town x product and product x month FE: same as the gap to Chicago where a benchmark exists")
evplot("absgap", "|log local - log Chicago/NY| (x100)", "fig_event_absgap.png",
       "Absolute price gap to Chicago/NY around the first railroad")
evplot("gap_raw_switchers", "log local - log Chicago/NY (x100), within town", "fig_event_gap_raw.png",
       "Raw gap to Chicago/NY in switching towns only (no control towns; product x calendar-month FE)")
evplot("vol", "|monthly change in log price| (x100)", "fig_event_volatility.png",
       "Month-to-month price volatility around the first railroad")
evplot("amp", "max - min of monthly log price within the year (x100)", "fig_event_seasonal_amp.png",
       "Seasonal price amplitude around the first railroad")
evplot("has_local", "share of read issues with a local market report (pp)", "fig_event_market_column.png",
       "Newspaper side: does the paper print a local market report? (paper + year FE)")
evplot("n_products", "products quoted per read issue (of nine)", "fig_event_n_products.png",
       "Newspaper side: how many farm products the paper quotes (paper + year FE)", scale=1)
evplot("has_buy", "share of read issues with farm buying prices (pp)", "fig_event_buy_side.png",
       "Newspaper side: does the paper print prices paid to farmers (buy side)? (paper + year FE)")
evplot("buy_share", "buy-side share of home-market quotes (pp)", "fig_event_buy_share.png",
       "Newspaper side: share of the local quotes that are farm buying prices, not store prices (paper + year FE)")
# Nebraska county archives vs Chronicling America: the price event study has 0 (CA) and 2 (archives) switching towns,
# so only the newspaper-side outcome is drawn by source
evplot("has_buy", "pp", "fig_event_buy_side_ne_sources.png",
       "Nebraska: farm buying prices printed, county archives vs Chronicling America (paper + year FE)",
       samples=(("ne_ca", BLUE, "Nebraska, Chronicling America"), ("ne_portal", ORANGE, "Nebraska, county archives")))
evplot("lp_rel_second_rr", "log points x100", "fig_event_second_rr.png",
       "Second railroad (towns already on a line): local price vs elsewhere")

# DiD coefficient chart by product
fig, ax = plt.subplots(figsize=(7, 3.6))
for k, (s, col, lab) in enumerate((("all", BLUE, "all states"),)):  # Nebraska: 2 switching towns, not shown
    r = res[(res.outcome == "lp_rel") & (res["sample"] == s) & (res.window == 10) & res.spec.isin(PRODS)]
    r = r.set_index("spec").reindex(PRODS)
    x = np.arange(len(PRODS)) + 0.0
    ax.errorbar(x, r.est * 100, yerr=1.96 * r.se * 100, fmt="o", color=col, ms=5, lw=1.4, label=lab)
    for xi, (_, rr) in zip(x, r.iterrows()):
        if pd.notna(rr.switchers):
            ax.text(xi, -0.5 + ax.get_ylim()[0] if False else (rr.est - 1.96 * rr.se) * 100 - 3, f"{int(rr.switchers)}",
                    ha="center", fontsize=6.5, color=GREY)
style(ax, vline=False)
ax.set_xticks(range(len(PRODS)))
ax.set_xticklabels(["wheat", "corn", "oats", "hogs", "butter", "eggs"], fontsize=8)
ax.set_ylabel("after - before rail (log points x100)", fontsize=8)
ax.set_title("Change in local price relative to same-month prices elsewhere, +-10 years around first rail\n"
             "all states (Nebraska has 2 switching towns: see results.csv); number under each point = switching towns", fontsize=9, loc="left")
fig.tight_layout()
fig.savefig(f"{OUT}/fig_did_by_product.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------ extras: Nebraska/Kansas gap to Chicago by year
ex = obs[obs.state.isin(["NE", "KS"]) & obs["product"].isin(["wheat", "corn", "hogs_live"]) & obs.gap.notna()]
# crop year (August-July): a harvest failure shows in prices from the harvest on
ex = ex.assign(cy=np.where(ex.ym.str[5:7].astype(int) >= 8, ex.year, ex.year - 1))
ex = ex[(ex.cy >= 1870) & (ex.cy <= 1900)]
yr = ex.groupby(["state", "product", "cy"]).agg(gap=("gap", "mean"), towns=("town_key", "nunique"), n=("gap", "size")).reset_index()
yr.to_csv(f"{OUT}/ne_ks_gap_by_year.csv", index=False, float_format="%.4g")
# relative to other years, within town x product x calendar month
ex = ex.assign(cm=ex.ym.str[5:7], tp=ex.town_key + "|" + ex["product"])
ex["hopper"] = ex.cy.between(1874, 1876).astype(int)   # grasshopper crop years 1874/75-1876/77
ex["drought"] = ex.cy.isin([1890, 1894]).astype(int)    # drought crop years 1890/91, 1894/95
XR = []
for st in ("NE", "KS"):
    for pr in ("wheat", "corn", "hogs_live"):
        d = ex[(ex.state == st) & (ex["product"] == pr)]
        for v, yrs in (("hopper", (1870, 1882)), ("drought", (1885, 1900))):
            dd = d[d.cy.between(*yrs)]
            if dd[v].sum() < 5 or dd.town_key.nunique() < 2:
                continue
            try:
                f = fit(f"gap ~ {v} | tp + cm", dd)
                XR.append(dict(state=st, product=pr, event=v, years=f"{yrs[0]}-{yrs[1]}", est=f.coef()[v], se=f.se()[v],
                               N=f._N, towns=dd.town_key.nunique(), towns_in_event=dd[dd[v] == 1].town_key.nunique()))
            except Exception as e2:
                print("FAIL extra", st, pr, v, e2)
pd.DataFrame(XR).to_csv(f"{OUT}/grasshopper_drought.csv", index=False, float_format="%.4g")
fig, axs = plt.subplots(1, 3, figsize=(10, 3.4), sharey=True)
for ax, pr in zip(axs, ["wheat", "corn", "hogs_live"]):
    for st, col in (("NE", ORANGE), ("KS", BLUE)):
        r = yr[(yr.state == st) & (yr["product"] == pr) & (yr.towns >= 2)]
        ax.plot(r.cy, r.gap * 100, color=col, marker="o", ms=3, lw=1.4, label=st)
    ax.axvspan(1873.5, 1876.5, color=GRID, zorder=0)
    ax.axvline(1890, color=GREY, lw=0.6, ls=":")
    ax.axvline(1894, color=GREY, lw=0.6, ls=":")
    style(ax, vline=False)
    ax.set_xlim(1869, 1901)
    ax.set_title(pr.replace("_live", ""), fontsize=9, loc="left")
for ax in axs:
    ax.set_xlabel("crop year starting August", fontsize=7.5)
axs[0].set_ylabel("mean log(local / Chicago) x100", fontsize=8)
axs[0].legend(frameon=False, fontsize=8)
fig.suptitle("Local price relative to Chicago by crop year (Aug-Jul), Nebraska and Kansas, crop years with 2+ towns. "
             "Shaded: grasshopper crop years 1874-76; dotted: drought crop years 1890, 1894.\nTown mix changes from year "
             "to year; grasshopper_drought.csv compares the same towns (town x product x calendar-month FE)", fontsize=8.5, x=0.01, ha="left")
fig.tight_layout()
fig.savefig(f"{OUT}/fig_ne_ks_gap_by_year.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------ leave one switching town out (pooled price, +-10)
o = prepare(obs, 10)
LOO = []
for t_ in sorted(o.loc[o.role == "switcher", "town_key"].unique()):
    f = fit("lp ~ post | tp + pym", o[o.town_key != t_])
    LOO.append(dict(dropped=t_, est=f.coef()["post"], se=f.se()["post"],
                    n_obs_dropped=int((o.town_key == t_).sum())))
pd.DataFrame(LOO).to_csv(f"{OUT}/leave_one_out_price.csv", index=False, float_format="%.4g")
print("leave-one-out range", min(r["est"] for r in LOO), max(r["est"] for r in LOO))

# ------------------------------------------------------------------ rail age (cross-section of towns; no town FE)
AGE = [(1, 4), (5, 9), (10, 19), (20, 29), (30, 99)]
AR = []
for sname in ("all", "ne"):
    d = obs[subsets(obs)[sname] & obs.U.notna()].copy()
    d["age"] = d.year - d.U
    d = d[d.age >= 1]
    d["ab"] = pd.cut(d.age, [0, 4, 9, 19, 29, 99], labels=[f"{a}-{b}" for a, b in AGE]).astype(str)
    f = fit("lp ~ i(ab, ref='30-99') | pym", d)
    for k, v in f.coef().items():
        lab = k.split("::")[1].rstrip("]")
        AR.append(dict(sample=sname, rail_age=lab, est=v, se=f.se()[k], towns=d.loc[d.ab == lab, "town_key"].nunique(),
                       n=int((d.ab == lab).sum())))
    AR.append(dict(sample=sname, rail_age="30-99", est=0.0, se=0.0, towns=d.loc[d.ab == "30-99", "town_key"].nunique(),
                   n=int((d.ab == "30-99").sum())))
pd.DataFrame(AR).to_csv(f"{OUT}/rail_age_cross_section.csv", index=False, float_format="%.4g")
print("done", len(res), "results", len(ev), "event coefs")
