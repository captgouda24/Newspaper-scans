#!/usr/bin/env python3
"""Local farm-gate prices vs town/county population and distance/rail cost to Chicago (exploratory).

Inputs (paths are arguments so the script can run from a scratch folder):
  --rows     output/analysis_panel/rows.parquet (branch claude/analysis-panel)
  --towns    paper_towns.csv (claude/dun-near-papers data/dun_near/paper_towns.csv)
  --cpop     county2010_hist_pops.xlsx (Schroeder 2016, DRUM, CC BY 4.0; 2010 county boundaries, 1790-2010)
  --citypop  cesta 1790-2010_MASTER.csv (Stanford CESTA historical city populations, public domain)
  --dh       dh_cost_to_markets.csv (extracted from Donaldson-Hornbeck NSFtranspCost.dta: cost from every
             1890 county to 23 market counties, network of each decade 1830-1920, 1890 rates and counties)
  --rail     data/national/town_rail_arrival.csv.gz (main)
  --markets  data/market_cities.csv
Outputs in --out: panel.csv.gz, papers.csv, coverage.csv, spreads.csv.gz, results.csv
"""
import argparse, math, re, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import pyfixest as pf
from pyproj import Transformer

warnings.filterwarnings("ignore")

PRODS = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
         "butter": "lb", "eggs": "doz", "hay": "ton"}
EXPORT3, LOCAL3 = ["wheat", "corn", "hogs_live"], ["butter", "eggs", "potatoes"]
# lb per standard unit, to turn DH $/ton into $/unit
LB_PER_UNIT = {"wheat": 60, "corn": 56, "oats": 32, "potatoes": 60, "hogs_live": 100, "cattle": 100,
               "butter": 1, "eggs": 1.5, "hay": 2000}
BAD_REPAIR = {"illegible", "illegible_digit", "missing_print", "ambiguous", "conflict", "unparsed", "decimal_shift"}
CENSUS = [1860, 1870, 1880, 1890, 1900, 1910, 1920, 1930]
CENSUS_T = {y: y + (0.29 if y == 1910 else 0.0 if y == 1920 else 0.42) for y in CENSUS}  # Jun 1; 1910 Apr 15; 1920 Jan 1
CHI_LATLON = (41.8781, -87.6298)
ABBR = dict(AL="Alabama", AK="Alaska", AZ="Arizona", AR="Arkansas", CA="California", CO="Colorado", CT="Connecticut",
            DE="Delaware", DC="District of Columbia", FL="Florida", GA="Georgia", HI="Hawaii", ID="Idaho",
            IL="Illinois", IN="Indiana", IA="Iowa", KS="Kansas", KY="Kentucky", LA="Louisiana", ME="Maine",
            MD="Maryland", MA="Massachusetts", MI="Michigan", MN="Minnesota", MS="Mississippi", MO="Missouri",
            MT="Montana", NE="Nebraska", NV="Nevada", NH="New Hampshire", NJ="New Jersey", NM="New Mexico",
            NY="New York", NC="North Carolina", ND="North Dakota", OH="Ohio", OK="Oklahoma", OR="Oregon",
            PA="Pennsylvania", RI="Rhode Island", SC="South Carolina", SD="South Dakota", TN="Tennessee",
            TX="Texas", UT="Utah", VT="Vermont", VA="Virginia", WA="Washington", WV="West Virginia",
            WI="Wisconsin", WY="Wyoming")
REGION = {"KS": "plains", "NE": "plains", "OH": "east", "IA": "east", "MI": "east"}


def norm(s):
    s = str(s).lower().replace("saint ", "st ").replace("st. ", "st ").replace(" county", "").replace(" city", "")
    return re.sub(r"[^a-z]", "", s)


def gc_miles(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl, dp = np.radians(lon2 - lon1), p2 - p1
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(a))


def interp_log(t, pts):
    """log-linear interpolation of a positive series at fractional year t; pts = [(t_k, v_k)] sorted, v>0 only."""
    pts = [(a, b) for a, b in pts if b is not None and b > 0 and np.isfinite(b)]
    if len(pts) < 2 or t < pts[0][0] - 1 or t > pts[-1][0] + 1:
        return np.nan
    xs, ys = np.array([a for a, _ in pts]), np.log([b for _, b in pts])
    return float(np.interp(t, xs, ys))  # flat beyond ends (only within 1 year)


# ------------------------------------------------------------------ prices

def clean_rows(rows_path):
    cols = ["issue", "lccn", "date", "report", "product", "grade", "usd", "v", "std", "price_flag", "price_check",
            "repair_type", "repair_confidence", "repaired_std", "chi", "place_tier", "price_side", "price_side_conf",
            "analysis_default", "good_class", "price_side_source", "side_labelled"]
    d = pd.read_parquet(rows_path, columns=cols)
    st = {"rows_all": len(d)}
    d = d[(d.place_tier == "home") & d["product"].isin(PRODS)]
    st["home_9_products"] = len(d)
    rep_ok = d.repaired_std.notna() & d.repair_confidence.isin(["high", "medium"]) & (d.repair_type != "decimal_shift")
    bad = d.repair_type.isin(BAD_REPAIR) | (d.repaired_std.notna() & ~rep_ok)
    st["dropped_bad_or_lowconf_repair"] = int(bad.sum())
    d = d[~bad].copy()
    d["p"] = np.where(d.repaired_std.notna(), d.repaired_std, d.v)
    keep_flag = d.price_flag.isin(["ok", "inferred", "guessed"])
    # price_check is from the as-parsed value; an accepted repair overrides it
    keep_chk = (d.price_check == "ok") | d.repaired_std.notna()
    st["dropped_flag_or_check"] = int((~(keep_flag & keep_chk)).sum())
    d = d[keep_flag & keep_chk & (d.p > 0) & (d["std"] == d["product"].map(PRODS))]
    d["decade"] = d.date.str[:3]
    med = d.groupby(["product", "decade"]).p.transform("median")
    st["dropped_4x_median"] = int((~(d.p / med).between(0.25, 4)).sum())
    d = d[(d.p / med).between(0.25, 4)]
    d["lp_row"] = np.log(d.p)
    st["rows_clean"] = len(d)
    return d, st


def sample_rows(d, sample):
    """A: analysis_default==1 (new default, incl. report_goods buy quotes); B: A minus price_side_source=='report_goods'."""
    b = d[d.analysis_default == 1]
    if sample == "B":
        b = b[b.price_side_source != "report_goods"]
    return b


def issue_panel(d, sample, by_label=False):
    """issue x product median of the sample rows; by_label=True keeps side_labelled cells separate."""
    b = sample_rows(d, sample)
    keys = ["issue", "lccn", "date", "product"] + (["side_labelled"] if by_label else [])
    g = (b.groupby(keys)
           .agg(lp=("lp_row", "median"), n_rows=("lp_row", "size"), chi=("chi", "first"),
                share_rg=("price_side_source", lambda s: float((s == "report_goods").mean())),
                share_lab=("side_labelled", "mean")).reset_index())
    return g


def spread_panel(d, sample):
    """same issue, product and grade with both buy and sell quotes (high/medium side confidence).
    Sample B drops report_goods rows (sample A, like the old build, keeps every side-coded row)."""
    s = d[d.price_side.isin(["buy", "sell"]) & d.price_side_conf.isin(["high", "medium"])].copy()
    if sample == "B":
        s = s[s.price_side_source != "report_goods"]
    s["gr"] = s.grade.fillna("")
    c = s.groupby(["issue", "lccn", "date", "product", "gr", "price_side"]).lp_row.median().unstack()
    c = c.dropna(subset=["buy", "sell"]).reset_index()
    c["spread"] = c["sell"] - c["buy"]
    return c


# ------------------------------------------------------------------ geography

def build_papers(towns_path, cpop_path, city_path, dh_path, rail_path, mk_path, lccns):
    t = pd.read_csv(towns_path, dtype=str)
    m = t.assign(lccn=t.lccns.str.split()).explode("lccn")
    m = m[m.lccn.isin(lccns)][["lccn", "town_key", "name", "state", "county", "lat", "lon", "gnis_id", "match"]].copy()
    m["lat"], m["lon"] = m.lat.astype(float), m.lon.astype(float)
    m["state_name"] = m.state.map(ABBR)

    # county population (2010 boundaries)
    cp = pd.read_excel(cpop_path, sheet_name="c2010_hist_pops")
    cp["key"] = cp.STATE + "|" + cp.COUNTY.map(norm)
    m["key"] = m.state_name + "|" + m.county.map(norm)
    m = m.merge(cp[["key", "GEOID10"] + [f"epop{y}" for y in CENSUS]], on="key", how="left")
    m["cty_match"] = np.where(m.GEOID10.notna(), "name", "none")
    # county missing or unmatched: nearest town in paper_towns of the same state with a matched county? -> leave missing

    # town population (CESTA)
    c = pd.read_csv(city_path, lineterminator="\r", dtype=str)
    c.columns = [x.strip() for x in c.columns]
    c["ckey"] = c.ST + "|" + c.City.map(norm)
    c = c.drop_duplicates("ckey", keep=False)  # ambiguous duplicates dropped
    m["ckey"] = m.state + "|" + m.name.map(norm)
    cy = c[["ckey", "Population Source"] + [str(y) for y in CENSUS]].rename(columns={str(y): f"tpop{y}" for y in CENSUS})
    for y in CENSUS:
        cy[f"tpop{y}"] = pd.to_numeric(cy[f"tpop{y}"], errors="coerce")
    m = m.merge(cy, on="ckey", how="left")

    # DH 1890 county: name match on (state, county), else nearest centroid (Albers, as in the DH GIS files)
    dh = pd.read_csv(dh_path)
    ids = dh[dh.market == "chicago"][["gisid_origin", "NHGISNAM", "STATENAM", "X_CENTROID", "Y_CENTROID"]].copy()
    ids["k"] = ids.STATENAM + "|" + ids.NHGISNAM.map(norm)
    ids = ids[~ids.NHGISNAM.str.contains("Unattached", na=False)]
    tr = Transformer.from_crs("EPSG:4326", "ESRI:102003", always_xy=True)  # USA Contiguous Albers
    m["X"], m["Y"] = tr.transform(m.lon.values, m.lat.values)
    k2g = ids.drop_duplicates("k", keep=False).set_index("k")
    gis, how, dist = [], [], []
    for _, r in m.iterrows():
        dd = np.hypot(ids.X_CENTROID - r.X, ids.Y_CENTROID - r.Y) / 1000
        if r.key in k2g.index:
            g = int(k2g.loc[r.key, "gisid_origin"]); h = "name"
            dist.append(float(np.hypot(k2g.loc[r.key, "X_CENTROID"] - r.X, k2g.loc[r.key, "Y_CENTROID"] - r.Y) / 1000))
        else:
            i = int(np.argmin(dd.values)); g = int(ids.gisid_origin.iloc[i]); h = "nearest_centroid"; dist.append(float(dd.iloc[i]))
        gis.append(g); how.append(h)
    m["dh_gis"], m["dh_match"], m["dh_centroid_km"] = gis, how, dist
    cost = dh.pivot_table(index="gisid_origin", columns="market",
                          values=[f"cost{y}" for y in range(1870, 1930, 10)])
    chi = cost.xs("chicago", level=1, axis=1)
    mn = cost.T.groupby(level=0).min().T  # min over markets, by decade
    for y in range(1870, 1930, 10):
        m[f"dhchi{y}"] = m.dh_gis.map(chi[f"cost{y}"])
        m[f"dhmin{y}"] = m.dh_gis.map(mn[f"cost{y}"])

    # great-circle miles to Chicago and to the nearest tier-A market city (lat/lon from CESTA)
    mk = pd.read_csv(mk_path)
    mk = mk[mk.tier == "A"]
    ab = {v: k for k, v in ABBR.items()}
    cc = c.assign(cn=c.City.map(norm))
    pts = []
    for _, r in mk.iterrows():
        hit = cc[(cc.ST == ab.get(r.state)) & (cc.cn == norm(r.city))]
        if len(hit):
            pts.append((float(hit.LAT.iloc[0]), float(hit.LON.iloc[0])))
    pts = np.array(pts)
    m["mi_chi"] = gc_miles(m.lat, m.lon, *CHI_LATLON)
    m["mi_mkt"] = [float(np.min(gc_miles(a, b, pts[:, 0], pts[:, 1]))) for a, b in zip(m.lat, m.lon)]

    # rail arrival (2 km bracket) by GNIS id
    rl = pd.read_csv(rail_path, dtype={"gnis_id": str})[["gnis_id", "earliest_year_lower", "earliest_year_upper"]]
    m = m.merge(rl.drop_duplicates("gnis_id"), on="gnis_id", how="left")
    m["region"] = m.state.map(REGION).fillna("other")
    m["cty"] = m.GEOID10.fillna(-1).astype(int).astype(str)
    return m, len(pts)


def attach(g, papers):
    g = g.merge(papers, on="lccn", how="inner")
    g["year"] = g.date.str[:4].astype(int)
    g["month"] = g.date.str[5:7].astype(int)
    g["t"] = g.year + (g.month - 0.5) / 12
    g["ym"] = g.date.str[:7]
    ct = [CENSUS_T[y] for y in CENSUS]
    E = g[[f"epop{y}" for y in CENSUS]].to_numpy(float)
    T = g[[f"tpop{y}" for y in CENSUS]].to_numpy(float)
    g["lcpop"] = [interp_log(t, list(zip(ct, e))) for t, e in zip(g.t, E)]
    g["ltpop"] = [interp_log(t, [(a, b) for a, b in zip(ct, tt) if 1860 <= round(a) <= 1930]) for t, tt in zip(g.t, T)]
    # town pop only between two positive census values that bracket t (no flat ends)
    # census years +-1: the census value itself
    dist = np.abs(g.t.to_numpy()[:, None] - np.array(ct)[None, :])
    j = dist.argmin(1)
    near = dist[np.arange(len(g)), j] <= 1.0
    ev = E[np.arange(len(g)), j]
    g["lcpop_census"] = np.where(near & (ev > 0), np.log(np.where(ev > 0, ev, 1)), np.nan)
    g["census_year"] = np.where(near, np.array(CENSUS)[j], np.nan)
    # DH costs: log-linear interpolation between decade networks, 1920 network for 1920-22
    dy = list(range(1870, 1930, 10))
    for nm in ("dhchi", "dhmin"):
        C = g[[f"{nm}{y}" for y in dy]].to_numpy(float)
        g[f"l{nm}"] = [float(np.interp(t, dy, np.log(np.maximum(c, 1e-3)))) for t, c in zip(g.t, C)]
    g["lmi_chi"], g["lmi_mkt"] = np.log(g.mi_chi), np.log(np.maximum(g.mi_mkt, 1))
    L, U = g.earliest_year_lower.astype(float), g.earliest_year_upper.astype(float)
    g["rail"] = np.where(L.isna(), 0.0, (g.year >= (L + U) / 2).astype(float))
    g["sy"] = g.state + "_" + g.year.astype(str)
    g["pym"] = g["product"] + "_" + g.ym
    g["py"] = g["product"] + "_" + g.year.astype(str)
    g["pm"] = g["product"] + "_" + g.month.astype(str)
    g["local3"] = g["product"].isin(LOCAL3).astype(float)
    g["psy"] = g["product"] + "_" + g.sy
    return g


# ------------------------------------------------------------------ regressions

RES = []


def run(tag, fml, df, xs, cluster="cty", note=""):
    d = df.copy()
    try:
        f = pf.feols(fml, data=d, vcov={"CRV1": cluster})
    except Exception as e:  # noqa: BLE001
        RES.append(dict(table=tag, spec=fml, term=xs[0], est=np.nan, se=np.nan, n=0, papers=0, counties=0, note=f"fail: {e}"[:120]))
        return None
    s = f._data
    for x in xs:
        if x not in f.coef().index:
            continue
        RES.append(dict(table=tag, spec=fml, term=x, est=float(f.coef()[x]), se=float(f.se()[x]), p=float(f.pvalue()[x]),
                        n=int(f._N), papers=int(s.lccn.nunique()), counties=int(s.cty.nunique()), note=note))
    return f


def main():
    ap = argparse.ArgumentParser()
    for a in ("rows", "towns", "cpop", "citypop", "dh", "rail", "markets", "out"):
        ap.add_argument(f"--{a}", required=True)
    ap.add_argument("--sample", choices=["A", "B"], required=True)
    A = ap.parse_args()
    out = Path(A.out); out.mkdir(parents=True, exist_ok=True)

    d, st = clean_rows(A.rows)
    print("cleaning:", st)
    g = issue_panel(d, A.sample)
    gl = issue_panel(d, A.sample, by_label=True)
    sp = spread_panel(d, A.sample)
    print("sample", A.sample, "issue x product obs", len(g), "report_goods share of rows",
          float((sample_rows(d, A.sample).price_side_source == "report_goods").mean()))
    papers, nmk = build_papers(A.towns, A.cpop, A.citypop, A.dh, A.rail, A.markets,
                               set(g.lccn) | set(sp.lccn))
    print("tier-A market cities located:", nmk)
    papers.to_csv(out / "papers.csv", index=False)
    g = attach(g, papers)
    g = g[g.cty != "-1"]
    g["gap"] = g.lp - np.log(g.chi)
    # buy price relative to Chicago net of DH freight (1890 rates; $/ton -> $/unit); export goods only
    tau = np.exp(g.ldhchi) * g["product"].map(LB_PER_UNIT) / 2000
    net = g.chi - tau
    g["netgap"] = np.where(net > 0, g.lp - np.log(net.where(net > 0)), np.nan)
    g["tau_share"] = tau / g.chi
    sp = attach(sp, papers)
    sp = sp[sp.cty != "-1"]
    g.drop(columns=[c for c in g.columns if re.match(r"(epop|tpop|dhchi|dhmin)\d{4}$", c)]).to_csv(out / "panel.csv.gz", index=False)
    sp.drop(columns=[c for c in sp.columns if re.match(r"(epop|tpop|dhchi|dhmin)\d{4}$", c)]).to_csv(out / "spreads.csv.gz", index=False)

    # coverage by decade
    g["dec"] = (g.year // 10) * 10
    cov = g.groupby("dec").agg(obs=("lp", "size"), papers=("lccn", "nunique"),
                               papers_cpop=("lccn", lambda s: s[g.loc[s.index, "lcpop"].notna()].nunique()),
                               papers_cpop_census1=("lccn", lambda s: s[g.loc[s.index, "lcpop_census"].notna()].nunique()),
                               papers_tpop=("lccn", lambda s: s[g.loc[s.index, "ltpop"].notna()].nunique()),
                               counties=("cty", "nunique"),
                               obs_cpop=("lcpop", lambda s: int(s.notna().sum())),
                               obs_tpop=("ltpop", lambda s: int(s.notna().sum())))
    cov.to_csv(out / "coverage.csv")
    print(cov)

    G = g[g.lcpop.notna()]
    five = G[G.region.isin(["plains", "east"])]
    regs = {"all": G, "5 states": five, "plains KS NE": G[G.region == "plains"], "east OH IA MI": G[G.region == "east"]}

    # 1. cross-section
    for nm, D in regs.items():
        run(f"1 cross {nm}", "lp ~ lcpop | pym + sy", D, ["lcpop"])
        run(f"1 cross {nm}", "lp ~ lcpop + ldhchi | pym + sy", D, ["lcpop", "ldhchi"])
        run(f"1 cross {nm}", "lp ~ lcpop + lmi_chi + lmi_mkt | pym + sy", D, ["lcpop", "lmi_chi", "lmi_mkt"])
        run(f"1 cross {nm}", "lp ~ lcpop + ldhchi + ldhmin + rail | pym + sy", D, ["lcpop", "ldhchi", "ldhmin", "rail"])
        run(f"1 cross {nm}", "gap ~ lcpop + ldhchi | py + pm + sy", D, ["lcpop", "ldhchi"])
        run(f"1 cross {nm}", "lp ~ lcpop + ldhchi | pym + psy", D, ["lcpop", "ldhchi"], note="product x state x year FE")
    for pr in PRODS:
        D = G[G["product"] == pr]
        run("1 cross by product", "lp ~ lcpop | ym + sy", D, ["lcpop"], note=pr)
        run("1 cross by product", "lp ~ lcpop + ldhchi | ym + sy", D, ["lcpop", "ldhchi"], note=pr)
    # town population (CESTA) subsample
    T = G[G.ltpop.notna()]
    run("1 cross town pop", "lp ~ ltpop | pym + sy", T, ["ltpop"])
    run("1 cross town pop", "lp ~ ltpop + lcpop + ldhchi | pym + sy", T, ["ltpop", "lcpop", "ldhchi"])
    run("1 cross town pop", "lp ~ lcpop + ldhchi | pym + sy", T, ["lcpop", "ldhchi"], note="same sample, county pop only")

    # 2. within county / paper
    for nm, D in regs.items():
        run(f"2 within {nm}", "lp ~ lcpop | pym + cty", D, ["lcpop"])
        run(f"2 within {nm}", "lp ~ lcpop | pym + sy + cty", D, ["lcpop"])
        run(f"2 within {nm}", "lp ~ lcpop + ldhchi + rail | pym + sy + cty", D, ["lcpop", "ldhchi", "rail"])
        run(f"2 within {nm}", "lp ~ lcpop | pym + lccn", D, ["lcpop"])
        run(f"2 within {nm}", "lp ~ lcpop | pym + psy + cty", D, ["lcpop"], note="product x state x year FE")
        C1 = D[D.lcpop_census.notna()]
        run(f"2 within {nm}", "lp ~ lcpop_census | pym + cty", C1, ["lcpop_census"], note="census years +-1 only")
        run(f"2 within {nm}", "lp ~ lcpop_census | pym + sy + cty", C1, ["lcpop_census"], note="census years +-1 only")
    for pr in PRODS:
        D = G[G["product"] == pr]
        run("2 within by product", "lp ~ lcpop | ym + cty", D, ["lcpop"], note=pr)
        run("2 within by product", "lp ~ lcpop | ym + sy + cty", D, ["lcpop"], note=pr)
    P = G[G.region == "plains"]
    run("2 within plains checks", "lp ~ lcpop | pym + psy + cty", P[P.year >= 1880], ["lcpop"], note="1880-1922 only")
    run("2 within plains checks", "lp ~ lcpop | pym + psy + cty", P[P["product"].isin(EXPORT3)], ["lcpop"], note="wheat corn hogs")
    run("2 within plains checks", "lp ~ lcpop | pym + psy + cty", P[P["product"].isin(LOCAL3)], ["lcpop"], note="butter eggs potatoes")
    run("2 within plains checks", "gap ~ lcpop | py + pm + psy + cty", P, ["lcpop"], note="gap to Chicago/NY")
    run("2 within town pop", "lp ~ ltpop | pym + cty", T, ["ltpop"])
    run("2 within town pop", "lp ~ ltpop + lcpop | pym + sy + cty", T, ["ltpop", "lcpop"])

    # 3. sell-buy spread
    S = sp[sp.lcpop.notna() & sp.spread.between(-np.log(4), np.log(4))].copy()
    print("spread cells", len(sp), "kept", len(S), "negative share", float((S.spread < 0).mean()))
    run("3 spread", "spread ~ lcpop | py + pm", S, ["lcpop"])
    run("3 spread", "spread ~ lcpop + ldhchi | py + pm + state", S, ["lcpop", "ldhchi"])
    run("3 spread", "spread ~ lcpop + ldhchi | py + sy", S, ["lcpop", "ldhchi"])
    run("3 spread", "spread ~ lcpop | py + cty", S, ["lcpop"], note="within county")
    run("3 spread", "spread ~ lcpop | py + sy + cty", S, ["lcpop"], note="within county")
    S5 = S[S.region.isin(["plains", "east"])]
    run("3 spread 5 states", "spread ~ lcpop + ldhchi | py + sy", S5, ["lcpop", "ldhchi"])
    run("3 spread 5 states", "spread ~ lcpop | py + cty", S5, ["lcpop"], note="within county")
    ST = S[S.ltpop.notna()]
    run("3 spread town pop", "spread ~ ltpop + ldhchi | py + pm + state", ST, ["ltpop", "ldhchi"])
    run("3 spread town pop", "spread ~ ltpop | py + cty", ST, ["ltpop"], note="within county")
    for pr in ["butter", "eggs", "potatoes", "corn", "oats", "wheat", "hay"]:
        D = S[S["product"] == pr]
        run("3 spread by product", "spread ~ lcpop + ldhchi | year + pm + state", D, ["lcpop", "ldhchi"], note=pr)
        run("3 spread by product", "spread ~ lcpop | year + cty", D, ["lcpop"], note=pr + " within county")
    # net of transport (export goods, benchmark + DH cost)
    N = G[G["product"].isin(["wheat", "corn", "oats", "hogs_live", "cattle", "potatoes"]) & G.netgap.notna()]
    run("3 netgap", "netgap ~ lcpop | pym + sy", N, ["lcpop"])
    run("3 netgap", "netgap ~ lcpop | pym + cty", N, ["lcpop"], note="within county")
    run("3 netgap", "netgap ~ lcpop | pym + sy + cty", N, ["lcpop"], note="within county")
    N5 = N[N.region.isin(["plains", "east"])]
    run("3 netgap 5 states", "netgap ~ lcpop | pym + sy", N5, ["lcpop"])
    run("3 netgap 5 states", "netgap ~ lcpop | pym + sy + cty", N5, ["lcpop"], note="within county")

    # 4. export vs local goods
    H = G[G["product"].isin(EXPORT3 + LOCAL3)].copy()
    H["lcpop_x_local"] = H.lcpop * H.local3
    H["ldhchi_x_local"] = H.ldhchi * H.local3
    for nm, D in {"all": H, "5 states": H[H.region.isin(["plains", "east"])], "plains KS NE": H[H.region == "plains"],
                  "east OH IA MI": H[H.region == "east"]}.items():
        run(f"4 export vs local {nm}", "lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + psy", D,
            ["lcpop", "lcpop_x_local"], note="product x state x year FE")
        run(f"4 export vs local {nm}", "lp ~ lcpop + lcpop_x_local | pym + psy + cty", D, ["lcpop", "lcpop_x_local"],
            note="within county, product x state x year FE")
        run(f"4 export vs local {nm}", "lp ~ lcpop + lcpop_x_local + ldhchi + ldhchi_x_local | pym + sy", D,
            ["lcpop", "lcpop_x_local", "ldhchi", "ldhchi_x_local"])
        run(f"4 export vs local {nm}", "lp ~ lcpop + lcpop_x_local | pym + cty", D, ["lcpop", "lcpop_x_local"], note="within county")
        run(f"4 export vs local {nm}", "lp ~ lcpop + lcpop_x_local | pym + sy + cty", D, ["lcpop", "lcpop_x_local"], note="within county")
    HT = H[H.ltpop.notna()].copy()
    HT["ltpop_x_local"] = HT.ltpop * HT.local3
    run("4 export vs local town pop", "lp ~ ltpop + ltpop_x_local + ldhchi | pym + sy", HT, ["ltpop", "ltpop_x_local"])
    run("4 export vs local town pop", "lp ~ ltpop + ltpop_x_local | pym + cty", HT, ["ltpop", "ltpop_x_local"], note="within county")

    # 4b. does the local - export differential differ between labelled and unlabelled-list quotes?
    gl = attach(gl, papers)
    gl = gl[(gl.cty != "-1") & gl.lcpop.notna() & gl["product"].isin(EXPORT3 + LOCAL3)].copy()
    gl["unl"] = (~gl.side_labelled.astype(bool)).astype(float)
    gl["pymu"] = gl.pym + "_" + gl.unl.astype(int).astype(str)
    gl["psyu"] = gl.psy + "_" + gl.unl.astype(int).astype(str)
    gl["lcpop_x_local"] = gl.lcpop * gl.local3
    gl["lcpop_x_unl"] = gl.lcpop * gl.unl
    gl["lcpop_x_local_x_unl"] = gl.lcpop * gl.local3 * gl.unl
    xs = ["lcpop", "lcpop_x_local", "lcpop_x_unl", "lcpop_x_local_x_unl"]
    for nm, D in {"all": gl, "5 states": gl[gl.region.isin(["plains", "east"])]}.items():
        run(f"4b label interaction {nm}", "lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu", D, xs,
            note="cells issue x product x side_labelled; FE product x ym x unl, product x state x year x unl")
        run(f"4b label interaction {nm}", "lp ~ lcpop + lcpop_x_local + lcpop_x_unl + lcpop_x_local_x_unl | pymu + psyu + cty", D, xs,
            note="within county; cells issue x product x side_labelled")
        # local labelled vs export (all export quotes) and local unlabelled-list vs export, separately
        E = D[D.local3 == 0]
        for lab, L in (("local labelled only", D[(D.local3 == 1) & (D.unl == 0)]), ("local unlabelled (report_goods) only", D[(D.local3 == 1) & (D.unl == 1)])):
            Z = pd.concat([E, L])
            run(f"4b local split {nm}", "lp ~ lcpop + lcpop_x_local | pym + psy", Z, ["lcpop", "lcpop_x_local"], note=lab + "; cross-section")
            run(f"4b local split {nm}", "lp ~ lcpop + lcpop_x_local | pym + psy + cty", Z, ["lcpop", "lcpop_x_local"], note=lab + "; within county")
    # labelled vs unlabelled, local goods only: is the population slope different for report_goods quotes?
    Lg = gl[gl.local3 == 1]
    run("4b local goods only", "lp ~ lcpop + lcpop_x_unl | pymu + sy", Lg, ["lcpop", "lcpop_x_unl"], note="cross-section")
    run("4b local goods only", "lp ~ lcpop + lcpop_x_unl | pymu + psyu", Lg, ["lcpop", "lcpop_x_unl"], note="cross-section, prod x state x year x unl")
    run("4b local goods only", "lp ~ lcpop + lcpop_x_unl | pymu + psyu + cty", Lg, ["lcpop", "lcpop_x_unl"], note="within county")
    # how much of the local-goods sample is report_goods
    print("local-goods issue x product obs, mean report_goods share:", float(g[g["product"].isin(LOCAL3)].share_rg.mean()))
    for pr in LOCAL3:
        q = gl[gl["product"] == pr]
        print(pr, "cells", len(q), "unl cells", int(q.unl.sum()), "unl papers", q[q.unl == 1].lccn.nunique(), "lab papers", q[q.unl == 0].lccn.nunique())

    r = pd.DataFrame(RES)
    r.to_csv(out / "results.csv", index=False)
    print(r.to_string())


if __name__ == "__main__":
    main()
