#!/usr/bin/env python3
"""First regressions of local commodity prices on the arrival of the town's own railroad.

Inputs
  --prices   flattened market_local rows (scripts/markets/commodities.py flatten --results <queue-state
             results/market_local> --out ...): one row per printed price with product, unit, dollars, flags
  --towns    paper towns matched to GNIS (claude/dun-near-papers data/dun_near/paper_towns.csv)
  data/national/town_rail_arrival.csv.gz          Atack-based arrival bracket per GNIS place (main)
  output/rail_arrival/pilot_wiki_years.csv        hand-read Wikipedia years (narrowed_year)
  data/rail_price_regs/chicago_benchmarks.csv     NBER Macrohistory Chicago / New York monthly prices

Outputs (output/rail_price_regs/): panel.csv.gz (issue x product), towns.csv, sample.md tables,
results.csv (every coefficient), figures *.png. See output/rail_price_regs/README.md.
"""
import argparse, math, re, warnings
warnings.filterwarnings("ignore")
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "rail_price_regs"
# product -> standard unit, and factors from other printed units
STD = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
       "butter": "lb", "eggs": "doz", "hay": "ton"}
CONV = {("hogs_live", "lb"): 100, ("cattle", "lb"): 100, ("hay", "cwt"): 20}
LABEL = {"wheat": "wheat", "corn": "corn", "oats": "oats", "potatoes": "potatoes", "hogs_live": "hogs",
         "cattle": "cattle", "butter": "butter", "eggs": "eggs", "hay": "hay"}
# event-time bins (years relative to arrival), reference bin [-5, 0)
BINS = [(-99, -10), (-10, -5), (-5, 0), (0, 5), (5, 10), (10, 20), (20, 99)]
BNAMES = ["<-10", "-10..-6", "-5..-1", "0..4", "5..9", "10..19", "20+"]
REF = "-5..-1"
C1, C2, C3, INK, INK2 = "#257de0", "#f47230", "#00b894", "#191919", "#666666"


# ------------------------------------------------------------------ data

def load_prices(path, keep_guessed=True):
    p = pd.read_csv(path, low_memory=False)
    n0 = len(p)
    p = p[(p.reading == "first") & p["product"].isin(STD)]
    stats = {"rows_all": n0, "rows_9_products": len(p)}
    flags = ["ok", "inferred"] + (["guessed"] if keep_guessed else [])
    stats["dropped_illegible_or_unparsed"] = int((~p.price_flag.isin(["ok", "inferred", "guessed"])).sum())
    stats["guessed_bracket_digits"] = int((p.price_flag == "guessed").sum())
    p = p[p.price_flag.isin(flags) & (p.price_check == "ok")]
    p = p[p.side_std != "selling"]          # buying + unspecified: prices paid to farmers / dealers' quotes
    p["unit_qty"] = pd.to_numeric(p.unit_qty, errors="coerce").fillna(1)
    fac = [1.0 if u == STD[pr] else CONV.get((pr, u), np.nan) for pr, u in zip(p["product"], p["unit"])]
    p["usd_std"] = p.usd / p.unit_qty * np.array(fac)
    p = p[p.usd_std > 0]
    # a few rows survive with the wrong scale (e.g. hogs per lb typed as per cwt): drop >4x from product-decade median
    p["decade"] = p.date.str[:3]
    med = p.groupby(["product", "decade"]).usd_std.transform("median")
    p = p[(p.usd_std / med).between(0.25, 4)]
    stats["rows_used"] = len(p)
    p["guessed"] = p.price_flag == "guessed"
    g = (p.groupby(["issue", "lccn", "date", "product"])
           .agg(lp=("usd_std", lambda s: float(np.median(np.log(s)))), n_rows=("usd_std", "size"),
                guessed=("guessed", "max")).reset_index())
    return g, stats


def load_towns(path, rail):
    t = pd.read_csv(path, dtype={"gnis_id": "Int64"})
    m = t.assign(lccn=t.lccns.str.split()).explode("lccn")[["lccn", "town_key", "name", "state", "gnis_id",
                                                             "match", "lat", "lon"]].reset_index(drop=True)
    # towns without a GNIS id: nearest GNIS place in the rail table within 5 km with the same state
    miss = m.gnis_id.isna()
    for i in m.index[miss]:
        r = rail[rail.state == m.at[i, "state"]]
        d = np.hypot((r.lat - m.at[i, "lat"]) * 111, (r.lon - m.at[i, "lon"]) * 111 * math.cos(math.radians(m.at[i, "lat"])))
        if len(d) and d.min() < 5:
            m.at[i, "gnis_id"] = r.gnis_id.iloc[int(np.argmin(d.values))]
            m.at[i, "match"] = "nearest_gnis_5km"
    return m


def rail_table():
    r = pd.read_csv(ROOT / "data/national/town_rail_arrival.csv.gz", dtype={"gnis_id": "Int64"})
    w = pd.read_csv(ROOT / "output/rail_arrival/pilot_wiki_years.csv", dtype={"gnis_id": "Int64"})
    w = w[w.narrowed_year.notna()][["gnis_id", "narrowed_year", "wiki_year", "confidence"]]
    r = r.merge(w, on="gnis_id", how="left")
    ex = r.exact == True  # noqa: E712  (Atack one-year brackets are exact years too)
    r["exact_year"] = r.narrowed_year.where(r.narrowed_year.notna(), r.earliest_year_upper.where(ex))
    return r


def binlab(rel):
    out = pd.Series(pd.NA, index=rel.index, dtype="object")
    for (a, b), n in zip(BINS, BNAMES):
        out[(rel >= a) & (rel < b)] = n
    return out


def build_panel(args):
    rail = rail_table()
    g, stats = load_prices(args.prices)
    towns = load_towns(args.towns, rail)
    g = g.merge(towns, on="lccn", how="inner")
    g = g.merge(rail[["gnis_id", "earliest_year_lower", "earliest_year_upper", "exact", "source",
                      "second_rr_year_lower", "second_rr_year_upper", "exact_year",
                      "earliest_year_lower_1km", "earliest_year_upper_1km",
                      "earliest_year_lower_3km", "earliest_year_upper_3km"]], on="gnis_id", how="left")
    g["year"] = g.date.str[:4].astype(int)
    g["ym"] = g.date.str[:7]
    g["month"] = g.date.str[5:7].astype(int)
    g["t"] = g.year + (g.month - 0.5) / 12
    L, U = g.earliest_year_lower, g.earliest_year_upper
    g["rail_by_1920"] = L.notna()
    g["mid"] = (L + U) / 2
    # status at the date: 0 before the bracket, 1 after it, NA inside [L, U] (true year often = L: map lag)
    g["status"] = np.where(g.year < L, 0.0, np.where(g.year > U, 1.0, np.nan))
    g.loc[~g.rail_by_1920, "status"] = 0.0
    g["in_bracket"] = (g.year >= L) & (g.year <= U)
    # second railroad (3+ track crossings within 2 km)
    g["mid2"] = (g.second_rr_year_lower + g.second_rr_year_upper) / 2
    bm = pd.read_csv(ROOT / "data/rail_price_regs/chicago_benchmarks.csv")
    bm["lchi"] = np.log(bm.usd)
    g = g.merge(bm[["product", "ym", "lchi"]], on=["product", "ym"], how="left")
    g["gap"] = g.lp - g.lchi
    g["pym"] = g["product"] + "_" + g.ym
    g["py"] = g["product"] + "_" + g.year.astype(str)
    g["pm"] = g["product"] + "_" + g.month.astype(str)
    g["town_prod"] = g.town_key + "_" + g["product"]
    return g, stats


# ------------------------------------------------------------------ sample description

def describe(g, stats):
    tw = (g.groupby(["town_key", "name", "state", "gnis_id", "match"], dropna=False)
            .agg(first_year=("year", "min"), last_year=("year", "max"), issues=("issue", "nunique"),
                 obs=("lp", "size"), L=("earliest_year_lower", "first"), U=("earliest_year_upper", "first"),
                 source=("source", "first"), exact_year=("exact_year", "first"),
                 L2=("second_rr_year_lower", "first"), U2=("second_rr_year_upper", "first"),
                 obs_before=("status", lambda s: int((s == 0).sum())),
                 obs_after=("status", lambda s: int((s == 1).sum())),
                 obs_in_bracket=("in_bracket", "sum")).reset_index())
    tw["rail_by_1920"] = tw.L.notna()
    tw["before_and_after"] = (tw.obs_before > 0) & (tw.obs_after > 0) & tw.rail_by_1920
    # generous: prices on both sides of the bracket midpoint (the switchers of timing (a))
    gen = g[g.rail_by_1920].groupby("town_key").apply(
        lambda d: bool((d.t < d.mid).any() and (d.t >= d.mid).any()), include_groups=False)
    # stable controls: never rail by 1920, or every price 15+ years after the bracket's upper year
    stab = g.groupby("town_key").apply(
        lambda d: bool((~d.rail_by_1920).all() or (d.year > d.earliest_year_upper + 15).all()), include_groups=False)
    tw["stable_control"] = tw.town_key.map(stab).fillna(False).astype(bool)
    tw["before_and_after_generous"] = tw.town_key.map(gen).fillna(False).astype(bool)
    ey = g[g.exact_year.notna()].groupby("town_key").apply(
        lambda d: bool((d.year < d.exact_year).any() and (d.year > d.exact_year).any()), include_groups=False)
    tw["exact_before_after"] = tw.town_key.map(ey).fillna(False).astype(bool)
    sr = g[g.second_rr_year_lower.notna()].groupby("town_key").apply(
        lambda d: bool((d.year < d.second_rr_year_lower).any() and (d.year > d.second_rr_year_upper).any()),
        include_groups=False)
    tw["second_rr_before_after"] = tw.town_key.map(sr).fillna(False).astype(bool)
    tw.sort_values(["state", "L", "name"]).to_csv(OUT / "towns.csv", index=False)

    lines = ["# Sample", "", "Price rows (market_local, first readings):", ""]
    lines += [f"- {k}: {v:,}" for k, v in stats.items()]
    lines += ["", f"Analysis panel: {len(g):,} issue x product observations (median log price of the issue's rows), "
              f"{g.issue.nunique():,} issues, {g.lccn.nunique()} papers, {g.town_key.nunique()} towns, "
              f"{g.year.min()}-{g.year.max()}.", ""]
    pc = g.groupby("product").agg(obs=("lp", "size"), towns=("town_key", "nunique"),
                                  with_benchmark=("lchi", lambda s: int(s.notna().sum()))).reset_index()
    lines += ["| product | obs | towns | obs with Chicago/NY benchmark |", "|---|---|---|---|"]
    lines += [f"| {LABEL[r['product']]} | {r.obs:,} | {r.towns} | {r.with_benchmark:,} |" for _, r in pc.iterrows()]
    st = tw.groupby("state").agg(towns=("town_key", "size"), rail_by_1920=("rail_by_1920", "sum"),
                                 before_after_strict=("before_and_after", "sum"),
                                 before_after_generous=("before_and_after_generous", "sum"),
                                 exact_year_before_after=("exact_before_after", "sum"),
                                 second_rr_before_after=("second_rr_before_after", "sum")).reset_index()
    tot = st.sum(numeric_only=True)
    lines += ["", "Towns with prices before and after first rail arrival (2 km). Strict: a price dated before the "
              "bracket's lower year L and one after its upper year U. Generous: prices on both sides of the bracket midpoint. "
              "Exact: before and after a hand-read Wikipedia year (or Atack exact year).", "",
              "| state | towns | rail by 1920 | before & after (strict) | (generous) | exact-year towns | second railroad before & after |",
              "|---|---|---|---|---|---|---|"]
    for _, r in st.iterrows():
        lines.append(f"| {r.state} | {r.towns} | {r.rail_by_1920} | {r.before_after_strict} | {r.before_after_generous} "
                     f"| {r.exact_year_before_after} | {r.second_rr_before_after} |")
    lines.append(f"| all | {int(tot.towns)} | {int(tot.rail_by_1920)} | {int(tot.before_after_strict)} | "
                 f"{int(tot.before_after_generous)} | {int(tot.exact_year_before_after)} | {int(tot.second_rr_before_after)} |")
    sw = tw[tw.before_and_after].sort_values("L")
    lines += ["", "Strict switchers (prices before L and after U):", "",
              "| town | state | bracket | price years | obs before | obs after |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['name']} | {r.state} | [{int(r.L)}, {int(r.U)}] | {r.first_year}-{r.last_year} | {r.obs_before} | {r.obs_after} |"
              for _, r in sw.iterrows()]
    lines += ["", f"Stable control towns (never rail by 1920, or every price 15+ years after U): "
              f"{int(tw.stable_control.sum())}."]
    pre = g[g.status == 0]
    lines += ["", f"Observations dated before the town's bracket: {len(pre):,} ({pre.town_key.nunique()} towns; "
              f"{int((~pre.rail_by_1920).sum())} of them in towns with no line within 2 km by 1920). "
              f"In-bracket: {int(g.in_bracket.sum()):,}. After: {int((g.status == 1).sum()):,}.", ""]
    (OUT / "sample.md").write_text("\n".join(lines) + "\n")
    return tw


# ------------------------------------------------------------------ regressions

RES = []


def keep(fit, spec, outcome, timing, sample, terms=None):
    t = fit.tidy().reset_index()
    t = t.rename(columns={"Coefficient": "term", "Estimate": "est", "Std. Error": "se", "Pr(>|t|)": "p"})
    if terms is not None:
        t = t[t.term.isin(terms)]
    d = fit._data if hasattr(fit, "_data") else None
    for _, r in t.iterrows():
        RES.append({"spec": spec, "outcome": outcome, "timing": timing, "sample": sample, "term": r.term,
                    "est": r.est, "se": r.se, "p": r.p, "nobs": fit._N,
                    "n_towns": d.town_key.nunique() if d is not None else None})
    return t


def evbins(d, center):
    rel = d.t - center
    d = d.copy()
    d["bin"] = binlab(rel)
    for n in BNAMES:
        if n != REF:
            d["b_" + n] = (d["bin"] == n).astype(float)
    return d


def bterms():
    return ["b_" + n for n in BNAMES if n != REF]


def fml(y, rhs, fe):
    rhs = " + ".join(f"Q('{x}')" if not re.match(r"^\w+$", x) else x for x in rhs)
    return f"{y} ~ {rhs} | {fe}"


def run_event(d, y, fe, spec, timing, sample, center="mid"):
    d = d[d[y].notna()].copy()
    d = evbins(d, d[center]) if isinstance(center, str) else evbins(d, center)
    # never-rail towns: all event dummies zero (pure controls)
    for c in bterms():
        d[c] = d[c].fillna(0)
    rename = {c: c.replace("..", "_to_").replace("-", "m").replace("<", "lt").replace("+", "plus") for c in bterms()}
    d = d.rename(columns=rename)
    terms = list(rename.values())
    terms = [c for c in terms if d[c].sum() > 0]
    fit = pf.feols(fml(y, terms, fe), data=d, vcov={"CRV1": "town_key"})
    fit._data = d
    t = keep(fit, spec, y, timing, sample, terms)
    inv = {v: k for k, v in rename.items()}
    t["bin"] = t.term.map(lambda s: inv[s][2:])
    # observations and switcher towns per bin
    cnt = d.groupby("bin").agg(n=("lp", "size"), towns=("town_key", "nunique"))
    t["n"] = t.bin.map(cnt.n)
    t["towns"] = t.bin.map(cnt.towns)
    return fit, t


def run_did(d, y, fe, spec, timing, sample, post="post"):
    d = d[d[y].notna() & d[post].notna()].copy()
    fit = pf.feols(f"{y} ~ {post} | {fe}", data=d, vcov={"CRV1": "town_key"})
    fit._data = d
    return keep(fit, spec, y, timing, sample, [post])


def regressions(g, tw):
    FE_TOWN = "town_key + pym"
    FE_TP = "town_prod + pym"
    FE_GAP = "town_key + py + pm"
    g = g.copy()
    switch_towns = set(tw.loc[tw.before_and_after_generous, "town_key"])
    out_ev = {}

    # (a) bracket midpoint
    g["post_mid"] = np.where(g.rail_by_1920, (g.t >= g.mid).astype(float), 0.0)
    # (b) drop in-bracket years
    gb = g[~g.in_bracket].copy()
    gb["post_b"] = gb.status
    # (c) exact years
    gc = g[g.exact_year.notna() | ~g.rail_by_1920].copy()
    gc["post_c"] = np.where(gc.rail_by_1920, (gc.year >= gc.exact_year).astype(float), 0.0)

    for y, fe, tag in [("lp", FE_TOWN, "logp_townFE"), ("lp", FE_TP, "logp_townXprodFE"), ("gap", FE_GAP, "gap_townFE")]:
        run_did(g, y, fe, tag, "a_midpoint", "all", "post_mid")
        run_did(gb, y, fe, tag, "b_drop_in_bracket", "all", "post_b")
        run_did(gc, y, fe, tag, "c_exact_year", "exact+never", "post_c")
        _, ta = run_event(g, y, fe, tag, "a_midpoint", "all", "mid")
        _, tb = run_event(gb, y, fe, tag, "b_drop_in_bracket", "all", "mid")
        _, tc = run_event(gc, y, fe, tag, "c_exact_year", "exact+never", "exact_year")
        out_ev[tag] = {"a": ta, "b": tb, "c": tc}

    # clean comparison: switchers vs stable controls only (no towns whose event time drifts through the bins
    # without a pre-period, which identify the bins only through cross-cohort comparisons)
    stable = set(tw.loc[tw.stable_control, "town_key"])
    nm = dict(zip(tw.town_key, tw["name"] + " " + tw.state))
    strict = set(tw.loc[tw.before_and_after, "town_key"])
    for y, fe, tag in [("lp", FE_TOWN, "logp_townFE"), ("gap", FE_GAP, "gap_townFE")]:
        da = g[g.town_key.isin(switch_towns | stable)].copy()
        da.loc[da.town_key.isin(stable), "mid"] = np.nan
        run_did(da, y, fe, tag, "a_midpoint", "switchers+stable", "post_mid")
        _, t1 = run_event(da, y, fe, tag, "a_midpoint", "switchers+stable", "mid")
        db = gb[gb.town_key.isin(strict | stable)].copy()
        db.loc[db.town_key.isin(stable), "mid"] = np.nan
        run_did(db, y, fe, tag, "b_drop_in_bracket", "strict switchers+stable", "post_b")
        _, t2 = run_event(db, y, fe, tag, "b_drop_in_bracket", "strict switchers+stable", "mid")
        out_ev[tag + "_clean"] = {"a": t1, "b": t2}
        # leave one switcher town out (few treated clusters: cluster SEs are optimistic; this shows who drives it)
        for town in sorted(switch_towns):
            run_did(da[da.town_key != town], y, fe, tag + "_drop1", "a_midpoint", "switchers+stable -" + nm[town], "post_mid")
        for town in sorted(strict):
            run_did(db[db.town_key != town], y, fe, tag + "_drop1", "b_drop_in_bracket", "strict+stable -" + nm[town], "post_b")

    # by product (log price, midpoint, switchers + never + always-rail as controls)
    for pr in STD:
        d = g[g["product"] == pr]
        if d.status.eq(0).sum() > 20:
            run_did(d, "lp", "town_key + ym", "logp_by_product", "a_midpoint", pr, "post_mid")
            db = gb[gb["product"] == pr]
            run_did(db, "lp", "town_key + ym", "logp_by_product", "b_drop_in_bracket", pr, "post_b")
    # export goods (wheat, corn, oats, hogs, cattle) vs the rest
    for grp, prods in [("export_grain_livestock", ["wheat", "corn", "oats", "hogs_live", "cattle"]),
                       ("local_perishables", ["butter", "eggs", "potatoes", "hay"])]:
        run_did(g[g["product"].isin(prods)], "lp", FE_TOWN, "logp_group", "a_midpoint", grp, "post_mid")
        run_did(gb[gb["product"].isin(prods)], "lp", FE_TOWN, "logp_group", "b_drop_in_bracket", grp, "post_b")

    # second railroad: towns with a first railroad before the observation (status 1), event = second-rr bracket
    g2 = g[(g.status == 1) & g.second_rr_year_lower.notna()].copy()
    g2b = g2[~((g2.year >= g2.second_rr_year_lower) & (g2.year <= g2.second_rr_year_upper))].copy()
    g2b["post2"] = (g2b.year > g2b.second_rr_year_upper).astype(float)
    g2["post2"] = (g2.t >= g2.mid2).astype(float)
    # controls: rail towns that never get a second line by 1920 (all-zero)
    ctrl = g[(g.status == 1) & g.second_rr_year_lower.isna()].copy()
    ctrl["post2"] = 0.0
    for y, fe, tag in [("lp", FE_TOWN, "second_rr_logp"), ("gap", FE_GAP, "second_rr_gap")]:
        run_did(pd.concat([g2, ctrl]), y, fe, tag, "a_midpoint", "rail towns", "post2")
        run_did(pd.concat([g2b, ctrl]), y, fe, tag, "b_drop_in_bracket", "rail towns", "post2")
        _, t2 = run_event(pd.concat([g2b, ctrl.assign(mid2=np.nan)]), y, fe, tag, "b_drop_in_bracket", "rail towns", "mid2")
        out_ev[tag] = {"b": t2}
    # distance robustness (1 km / 3 km brackets), timing (b)
    for km in ("1km", "3km"):
        d = g.copy()
        L, U = d["earliest_year_lower_" + km], d["earliest_year_upper_" + km]
        d["st"] = np.where(L.isna(), 0.0, np.where(d.year < L, 0.0, np.where(d.year > U, 1.0, np.nan)))
        run_did(d[d.st.notna()], "lp", FE_TOWN, "logp_townFE", "b_drop_in_bracket", "radius_" + km, "st")
    # placebo: Chicago itself should not move with local arrival (sanity check of the time FE structure)
    return out_ev


def dispersion(g):
    """(3) Cross-town dispersion by rail status."""
    g = g.copy()
    s = g.groupby("pym").lp
    n = s.transform("size")
    g["dev"] = (g.lp - (s.transform("sum") - g.lp) / (n - 1)).abs()   # |log p - leave-one-out mean| same product-month
    d = g[(n >= 3) & g.status.notna()].copy()
    d["rail"] = d.status
    t = pf.feols("dev ~ rail | pym", data=d, vcov={"CRV1": "town_key"})
    t._data = d
    keep(t, "abs_dev_from_month_mean", "dev", "b_status", "product-months with 3+ towns")
    t2 = pf.feols("dev ~ rail | pym + town_key", data=d, vcov={"CRV1": "town_key"})
    t2._data = d
    keep(t2, "abs_dev_from_month_mean_townFE", "dev", "b_status", "product-months with 3+ towns")
    d2 = d[d.gap.notna()].copy()
    d2["agap"] = d2.gap.abs()
    for fe, tag in [("py + pm", "abs_gap_chicago"), ("py + pm + town_key", "abs_gap_chicago_townFE")]:
        t3 = pf.feols(f"agap ~ rail | {fe}", data=d2, vcov={"CRV1": "town_key"})
        t3._data = d2
        keep(t3, tag, "abs_gap", "b_status", "obs with benchmark")

    # pairs of towns, same product and month: |log p_i - log p_j| by pair rail status and distance
    rows = []
    for key, dd in g[g.status.notna()].groupby("pym"):
        if len(dd) < 2:
            continue
        a = dd[["town_key", "lp", "status", "lat", "lon", "year"]].drop_duplicates("town_key").to_numpy()
        for i in range(len(a)):
            for j in range(i + 1, len(a)):
                km = math.hypot((a[i][3] - a[j][3]) * 111, (a[i][4] - a[j][4]) * 111 * math.cos(math.radians(a[i][3])))
                rows.append((key, a[i][0], a[j][0], abs(a[i][1] - a[j][1]), a[i][2] + a[j][2], km, a[i][5]))
    pr = pd.DataFrame(rows, columns=["pym", "ta", "tb", "absdiff", "nrail", "km", "year"])
    pr = pr[pr.km > 0]
    pr["lkm"] = np.log(pr.km)
    pr["one"] = (pr.nrail == 1).astype(float)
    pr["both"] = (pr.nrail == 2).astype(float)
    pr["town_key"] = pr.ta
    t4 = pf.feols("absdiff ~ one + both + lkm | pym", data=pr, vcov={"CRV1": "ta+tb"})
    t4._data = pr
    keep(t4, "pairs_abs_logdiff", "absdiff", "b_status", "town pairs, same product-month (two-way cluster)")
    return d, pr


# ------------------------------------------------------------------ figures

def fig_event(ev, tag, title, fname, ylab):
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=150)
    xs = np.arange(len(BNAMES))
    for k, (lab, col, off) in {"a": ("(a) bracket midpoint", C1, -0.15), "b": ("(b) in-bracket years dropped", C2, 0.0),
                               "c": ("(c) exact-year towns", C3, 0.15)}.items():
        t = ev.get(k)
        if t is None or not len(t):
            continue
        t = pd.concat([t, pd.DataFrame([{"bin": REF, "est": 0.0, "se": 0.0}])])
        t["x"] = t.bin.map({n: i for i, n in enumerate(BNAMES)})
        t = t.sort_values("x")
        ax.errorbar(t.x + off, t.est, yerr=1.96 * t.se, fmt="o", ms=5, color=col, ecolor=col, elinewidth=1.5,
                    capsize=0, label=lab)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.axvline(BNAMES.index(REF) + 0.5, color=INK2, lw=0.8, ls=":")
    ax.set_xticks(xs, BNAMES)
    ax.set_xlabel("years relative to rail arrival (reference: -5..-1)", color=INK)
    ax.set_ylabel(ylab, color=INK)
    ax.set_title(title, fontsize=10, color=INK, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / fname)
    plt.close(fig)


def fig_timeline(tw, g):
    d = tw[tw.rail_by_1920 & (tw.U >= tw.first_year - 3)].sort_values(["L", "first_year"]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(7.5, max(3, 0.17 * len(d) + 1)), dpi=150)
    for i, r in d.iterrows():
        yrs = g.loc[g.town_key == r.town_key, "year"].unique()
        ax.scatter(yrs, [i] * len(yrs), s=6, color=C1, lw=0)
        ax.plot([r.L, r.U], [i, i], color=C2, lw=4, solid_capstyle="butt", alpha=0.8)
        if pd.notna(r.exact_year):
            ax.scatter([r.exact_year], [i], marker="|", s=60, color=INK)
    ax.set_yticks(range(len(d)), [f"{n}, {s}" for n, s in zip(d["name"], d.state)], fontsize=6)
    ax.set_xlabel("year", color=INK)
    ax.set_title("Towns whose first-rail bracket ends after their first local price\n"
                 "blue dots: years with prices; orange: rail bracket [L, U] (2 km); black tick: exact year", fontsize=8, color=INK, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#e6e6e6", lw=0.6)
    fig.tight_layout()
    fig.savefig(OUT / "fig_sample_timeline.png")
    plt.close(fig)


def fig_dispersion(d):
    # cross-town SD of log price within product x year, rail vs not-yet-rail towns (years with 3+ towns in each)
    d = d.copy()
    s = (d.groupby(["product", "year", "rail"]).agg(sd=("lp", "std"), towns=("town_key", "nunique"))
           .reset_index())
    s = s[s.towns >= 3]
    w = s.pivot_table(index=["product", "year"], columns="rail", values="sd").dropna().reset_index()
    if not len(w):
        return
    fig, ax = plt.subplots(figsize=(5.5, 5), dpi=150)
    for pr, c in zip(w["product"].unique(), plt.cm.tab10.colors):
        x = w[w["product"] == pr]
        ax.scatter(x[0.0], x[1.0], s=14, color=c, label=LABEL[pr])
    m = max(w[0.0].max(), w[1.0].max()) * 1.05
    ax.plot([0, m], [0, m], color=INK2, lw=0.8)
    ax.set_xlabel("SD of log price across towns without rail yet", color=INK)
    ax.set_ylabel("SD of log price across towns with rail", color=INK)
    ax.set_title("Cross-town dispersion, product x year cells with 3+ towns in both groups\n(in-bracket years dropped)",
                 fontsize=8, color=INK, loc="left")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "fig_dispersion_sd.png")
    plt.close(fig)
    w.to_csv(OUT / "dispersion_sd_by_product_year.csv", index=False)


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prices", required=True)
    ap.add_argument("--towns", required=True)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    g, stats = build_panel(a)
    cols = ["issue", "lccn", "date", "product", "lp", "n_rows", "guessed", "town_key", "name", "state", "gnis_id",
            "earliest_year_lower", "earliest_year_upper", "exact_year", "second_rr_year_lower", "second_rr_year_upper",
            "status", "in_bracket", "lchi", "gap"]
    g[cols].to_csv(OUT / "panel.csv.gz", index=False)
    tw = describe(g, stats)
    ev = regressions(g, tw)
    d, pr = dispersion(g)
    res = pd.DataFrame(RES)
    res.to_csv(OUT / "results.csv", index=False)
    for tag, t in ev.items():
        for k, v in t.items():
            v.assign(tag=tag, timing=k).to_csv(OUT / f"event_{tag}_{k}.csv", index=False)
    fig_event(ev["logp_townFE"], "logp", "Log local price on years since own-town rail arrival\n"
              "(town FE + product x month FE; 95% CI clustered by town)", "fig_event_logp.png", "log price (vs -5..-1)")
    fig_event(ev["logp_townXprodFE"], "logp", "Log local price, town x product FE + product x month FE",
              "fig_event_logp_townXprod.png", "log price (vs -5..-1)")
    fig_event(ev["gap_townFE"], "gap", "Log(local / Chicago or NY) price gap\n(town FE + product x year FE + product x "
              "calendar-month FE)", "fig_event_gap.png", "log gap (vs -5..-1)")
    fig_event(ev["logp_townFE_clean"], "logp", "Log local price, switcher towns vs stable controls only\n"
              "(town FE + product x month FE; 95% CI clustered by town)", "fig_event_logp_clean.png", "log price (vs -5..-1)")
    fig_event(ev["gap_townFE_clean"], "gap", "Log(local / Chicago or NY) gap, switcher towns vs stable controls only",
              "fig_event_gap_clean.png", "log gap (vs -5..-1)")
    fig_event({"b": ev["second_rr_logp"]["b"]}, "logp", "Second railroad (3+ track crossings within 2 km), rail towns\n"
              "(town FE + product x month FE; in-bracket years dropped)", "fig_event_second_rr.png", "log price (vs -5..-1)")
    fig_timeline(tw, g)
    fig_dispersion(d)
    pd.set_option("display.width", 200)
    print(open(OUT / "sample.md").read())
    print(res[["spec", "outcome", "timing", "sample", "term", "est", "se", "p", "nobs", "n_towns"]].to_string())


if __name__ == "__main__":
    main()
