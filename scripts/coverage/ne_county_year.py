#!/usr/bin/env python3
"""Nebraska coverage by historical county x year, 1854-1922 (levels L0..L4).

L4 local price report found; L3 an issue read; L2 digitized (CA, Advantage, UNL,
NebraskAccess list, Ord, Wayne); L1 History Nebraska microfilm; L0 any paper known.
Levels are made nested (Lk = Lk raw or any higher level).

Usage (from the repo root of a main checkout):
  python3 scripts/coverage/ne_county_year.py --inputs DIR
DIR holds files exported from other branches / HF (see notes/nebraska_county_year.md):
  coverage.parquet, papers.parquet          HF market_local/dataset/latest/
  index_all_ca.tsv.gz                       queue-state tasks/sources/index_all_ca_1850_1922.tsv.gz
  done_ml.txt                               queue-state done/ML_* ids (one per line)
  delta_results.tsv                         (optional) local-row counts of done ids not in coverage
  titles_holdings.csv, reels.csv.gz         claude/ne-microfilm data/nebraska/
Writes output/coverage/nebraska_county_year.csv and prints summaries.
"""
import argparse, re, json, sys
import numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import Point

Y0, Y1 = 1854, 1922
SETTLE_POP = 200  # settlement threshold (interpolated census population, 1890 bounds)


def norm(s):
    if not isinstance(s, str):
        return ""
    s = s.upper().replace("(EXT)", "").replace("(ORIG)", "")
    s = re.sub(r"[^A-Z]", "", s)
    s = s.replace("SAINT", "ST")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--out", default="output/coverage/nebraska_county_year.csv")
    ap.add_argument("--diag", default=None, help="write dropped / unlocated records here")
    a = ap.parse_args()
    I = a.inputs.rstrip("/") + "/"

    # ---------------- county versions ----------------
    cy = pd.read_parquet("data/weather/county_year.parquet", columns=["vid", "id", "version", "state_terr", "year"])
    cy = cy[cy.state_terr.isin(["Nebraska", "Nebraska Territory"]) & cy.year.between(Y0, Y1)]
    gv = gpd.read_parquet("data/weather/geo/ahcb_versions.parquet")
    gv = gv[gv.vid.isin(cy.vid.unique())].copy()
    names = gv.drop_duplicates("id", keep="last").set_index("id")["name"]
    fips = gv.drop_duplicates("id", keep="last").set_index("id")["fips"]
    nonreal = {i for i in names.index if i == "net" or i.startswith("nes_nca") or "reserve" in i or "mckissick" in i}
    gv["real"] = ~gv.id.isin(nonreal)

    # ---------------- points -> county id per year ----------------
    def assign(pts):
        """pts: DataFrame with lat, lon, year -> adds cid (real county id alive that year), dist_km."""
        u = pts[["lat", "lon"]].drop_duplicates().reset_index(drop=True)
        g = gpd.GeoSeries([Point(xy) for xy in zip(u.lon, u.lat)], crs=4326).to_crs(gv.crs)
        real = gv[gv.real]
        D = np.vstack([real.geometry.distance(p).values for p in g]) / 1000.0  # km, 0 inside
        vids = real.vid.values
        alive = cy[cy.vid.isin(vids)].groupby("year").vid.apply(set).to_dict()
        col = {v: k for k, v in enumerate(vids)}
        vid2id = dict(zip(real.vid, real.id))
        u["k"] = range(len(u))
        p = pts.merge(u, on=["lat", "lon"], how="left")
        best = {}
        out_id, out_d = [], []
        for k, y in zip(p.k.values, p.year.values):
            key = (k, y)
            if key not in best:
                cols = [col[v] for v in sorted(alive.get(y, ()))]
                if not cols:
                    best[key] = (None, np.nan)
                else:
                    j = int(np.argmin(D[k, cols]))
                    best[key] = (vid2id[vids[cols[j]]], float(D[k, cols[j]]))
            out_id.append(best[key][0]); out_d.append(best[key][1])
        p["cid"] = out_id; p["dist_km"] = out_d
        return p.drop(columns="k")

    # ---------------- gazetteer for towns ----------------
    gz = pd.read_csv("data/national/gazetteer_gnis_us.csv.gz")
    gz = gz[gz.state == "NE"].copy()
    gz["tn"] = gz.name.map(norm); gz["cn"] = gz.county.map(norm)
    by_tc = gz.groupby(["tn", "cn"])[["lat", "lon"]].first()
    tcount = gz.groupby("tn").size()
    by_t = gz[gz.tn.isin(tcount[tcount == 1].index)].set_index("tn")[["lat", "lon"]]
    # county fallback: representative point of the 1922 version of the modern county
    g22 = gv[gv.vid.isin(cy[cy.year == 1922].vid)]
    rp = g22.geometry.representative_point().to_crs(4326)
    cfall = pd.DataFrame({"cn": g22.name.map(norm).values, "lat": rp.y.values, "lon": rp.x.values}).set_index("cn")
    cfall.loc["SCOTTSBLUFF"] = cfall.loc["SCOTTSBLUFF"] if "SCOTTSBLUFF" in cfall.index else np.nan
    learned = {}

    def locate(df):
        """fill lat/lon from town+county; returns df with geo_src."""
        df = df.copy()
        if "lat" not in df:
            df["lat"] = np.nan; df["lon"] = np.nan
        df["geo_src"] = np.where(df.lat.notna(), "file", "")
        for i in df.index[df.lat.isna()]:
            t, c = norm(df.at[i, "town"]), norm(df.at[i, "county"])
            if (t, c) in learned:
                df.loc[i, ["lat", "lon"]] = learned[(t, c)]; df.at[i, "geo_src"] = "other_file"
            elif (t, c) in by_tc.index:
                df.loc[i, ["lat", "lon"]] = by_tc.loc[(t, c)].values; df.at[i, "geo_src"] = "gnis"
            elif t in by_t.index and c == "":
                df.loc[i, ["lat", "lon"]] = by_t.loc[t].values; df.at[i, "geo_src"] = "gnis_town"
            elif c in cfall.index:
                df.loc[i, ["lat", "lon"]] = cfall.loc[c].values; df.at[i, "geo_src"] = "county_centroid"
            elif t in by_t.index:
                df.loc[i, ["lat", "lon"]] = by_t.loc[t].values; df.at[i, "geo_src"] = "gnis_town"
            else:
                df.at[i, "geo_src"] = "none"
        return df

    recs = []  # columns: level, src, paper, town, county, lat, lon, year

    def add(df, level, src):
        d = df.loc[:, ~df.columns.duplicated()][["paper", "town", "county", "lat", "lon", "year"]].copy().reset_index(drop=True)
        if df.columns.duplicated().any():
            print("dup cols in", src, list(df.columns[df.columns.duplicated()]))
        d["level"] = level; d["src"] = src
        recs.append(d)

    # ---------------- L4 / L3 : market_local dataset + queue delta ----------------
    pap = pd.read_parquet(I + "papers.parquet")
    pap = pap[pap.state == "Nebraska"]
    for _, r in pap.iterrows():
        learned[(norm(r.town), norm(r.county))] = (r.lat, r.lon)
    cov = pd.read_parquet(I + "coverage.parquet",
                          columns=["issue_id", "lccn", "source", "state", "year", "read", "has_local_report", "n_quotes"])
    cov = cov[cov.state == "Nebraska"].merge(pap[["lccn", "town", "county", "lat", "lon"]], on="lccn", how="left",
                                             suffixes=("_cov", ""))
    cov["paper"] = cov.lccn
    # queue-state delta: done after the dataset build
    done = pd.read_csv(I + "done_ml.txt", header=None, names=["tid"]).tid
    base = done.str.replace(r"_R\d*$", "", regex=True)
    known_read = set(cov.loc[cov.read, "issue_id"])
    cov_ids = set(cov.issue_id)
    delta = sorted(set(base[base.isin(cov_ids) & ~base.isin(known_read)]))
    print(f"queue-state done ids for NE issues not read in the dataset build: {len(delta)}")
    cov.loc[cov.issue_id.isin(delta), "read"] = True
    try:
        dr = pd.read_csv(I + "delta_results.tsv", sep="\t")
        pos = set(dr.loc[dr.n_local_rows > 0, "issue_id"].str.replace(r"_R\d*$", "", regex=True))
        cov.loc[cov.issue_id.isin(pos), "has_local_report"] = True
        print(f"  of which with local rows: {len(pos)}")
    except FileNotFoundError:
        pass
    add(cov[cov.has_local_report], "L4", "ml_" + "dataset")
    add(cov[cov.read], "L3", "ml_dataset")
    add(cov, "L2", "ml_dataset_issues")

    # Ord Quiz quotes (Valley County)
    oq = pd.read_csv("data/portal/ord_quiz/quotes.csv")
    oq = oq[~oq.note.fillna("").str.upper().str.contains("PLACE UNCERTAIN|REPRINT|OUT OF PERIOD")]
    ordll = pap.loc[pap.source == "ord_quiz", ["lat", "lon"]].iloc[0].values
    o = pd.DataFrame({"year": pd.to_datetime(oq.issue_date_final, errors="coerce").dt.year}).dropna()
    o = o.assign(paper="ordquiz", town="Ord", county="Valley", lat=ordll[0], lon=ordll[1])
    add(o, "L4", "ord_quotes"); add(o, "L3", "ord_quotes")
    oi = pd.read_csv("data/portal/ord_quiz/issues.tsv", sep="\t")
    o2 = pd.DataFrame({"year": oi.year}).assign(paper="ordquiz", town="Ord", county="Valley", lat=ordll[0], lon=ordll[1])
    add(o2, "L2", "ord_issues")

    # Wayne (City of Wayne archive)
    wq = pd.read_csv("data/portal/wayne/quotes.csv")
    bad = wq.note.fillna("").str.upper().str.contains("PLACE UNCERTAIN|REPRINT|OUT OF PERIOD")
    print(f"Wayne quotes: {len(wq)} rows, {bad.sum()} dropped (place uncertain / reprint / out of period)")
    wq = wq[~bad]
    wl = locate(pd.DataFrame({"town": ["Wayne"], "county": ["Wayne"]})).iloc[0]
    def wdf(dates, paper):
        return pd.DataFrame({"year": pd.to_datetime(dates, errors="coerce").dt.year, "paper": paper}).dropna().assign(
            town="Wayne", county="Wayne", lat=wl.lat, lon=wl.lon)
    add(wdf(wq.issue_date_final, wq.file.str.split("/").str[0]), "L4", "wayne_quotes")
    wc = pd.read_csv("data/portal/wayne/market_crops.csv")
    add(wdf(wc.issue_date, wc.file.str.split("/").str[0]), "L3", "wayne_crops")
    add(wdf(wq.issue_date_final, wq.file.str.split("/").str[0]), "L3", "wayne_quotes")
    wi = pd.read_csv("data/portal/wayne/issues.csv")
    add(wdf(wi.issue_date, wi.file.str.split("/").str[0]), "L2", "wayne_issues")

    # ---------------- L2 ----------------
    cat = pd.read_csv("data/raw/ca_titles.csv")
    cat = cat[cat.state == "Nebraska"].rename(columns={"city": "town"})
    fx = pd.read_csv("data/ref/ca_title_coord_fixes.csv")
    ll = pap.set_index("lccn")[["lat", "lon", "town", "county"]]
    idx = pd.read_csv(I + "index_all_ca.tsv.gz", sep="\t", usecols=["date", "lccn"], dtype=str)
    idx = idx[idx.lccn.isin(cat.lccn)]
    idx["year"] = idx.date.str[:4].astype(int)
    idx = idx.drop_duplicates(["lccn", "year"])
    cat2 = cat.set_index("lccn")[["town", "county", "lat", "lon"]].copy()
    if "lccn" in fx.columns:
        for _, r in fx.iterrows():
            if r.lccn in cat2.index and "lat" in fx.columns:
                cat2.loc[r.lccn, ["lat", "lon"]] = [r.lat, r.lon]
    cat2.update(ll[["lat", "lon"]])
    ca = idx.merge(cat2, left_on="lccn", right_index=True, how="left").rename(columns={"lccn": "paper"})
    add(ca, "L2", "ca_index")
    # ca_titles first/last issue as a fallback for titles not in the index
    rows = []
    for l, r in cat.set_index("lccn").iterrows():
        if l in set(idx.lccn):
            continue
        y0, y1 = int(str(r.first_issue)[:4]), int(str(r.last_issue)[:4])
        for y in range(max(y0, Y0), min(y1, Y1) + 1):
            rows.append(dict(paper=l, town=r.town, county=r.county, lat=cat2.at[l, "lat"], lon=cat2.at[l, "lon"], year=y))
    if rows:
        add(pd.DataFrame(rows), "L2", "ca_titles_range")

    adv = pd.read_csv("data/portal/adv/titles_all.tsv", sep="\t")
    adv = adv[adv.st == "NE"]
    ty = pd.read_csv("data/portal/adv/title_years.tsv.gz", sep="\t", dtype={"pub_id": str})
    adv = adv.assign(pub_id=adv.pub_id.astype(str))
    ty = ty.merge(adv[["host", "pub_id", "town", "county", "lat", "lon"]], on=["host", "pub_id"])
    ty["paper"] = "adv" + ty.pub_id.astype(str)
    ty = locate(ty)
    add(ty[ty.year.between(Y0, Y1)], "L2", "adv_title_years")

    unl = pd.read_csv("data/nebraska/unl/inventory.tsv.gz", sep="\t", dtype=str)
    unl["year"] = unl.date.str[:4].astype(int)
    unl = unl.drop_duplicates(["lccn", "year"]).rename(columns={"lccn": "paper"})
    unl = locate(unl[["paper", "town", "county", "year"]])
    add(unl, "L2", "unl_inventory")

    nd = pd.read_csv("output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv")
    rows = []
    for i, r in nd.iterrows():
        for y in range(max(int(r.y0), Y0), min(int(r.y1), Y1) + 1):
            rows.append(dict(paper=f"na{i}", town=r.town, county=r.county, lat=r.lat, lon=r.lon, year=y,
                             run=bool(r.run)))
    nd2 = locate(pd.DataFrame(rows))
    add(nd2[nd2.run], "L2", "nebraskaccess_run")
    add(nd2[~nd2.run], "L2", "nebraskaccess_stray")  # stray issues: y0..y1 may overstate

    # ---------------- L1 : NSHS microfilm ----------------
    th = pd.read_csv(I + "titles_holdings.csv")
    # y0 == 1854 is a placeholder for an unknown start (156 titles, 7,504 title-years): impute a start from the
    # number of years with film or digitized issues, counted back from the end year (a lower bound on the run)
    ph = th.y0 == Y0
    th["y0_raw"] = th.y0
    th.loc[ph, "y0"] = (th.loc[ph, "y1"] - th.loc[ph, "film_years_any"].fillna(0).clip(lower=1) + 1).clip(lower=Y0)
    print(f"directory titles with placeholder start 1854: {int(ph.sum())}; title-years "
          f"{int((th.loc[ph, 'y1'] - Y0 + 1).sum())} -> {int((th.loc[ph, 'y1'] - th.loc[ph, 'y0'] + 1).sum())} after imputation")
    reels = pd.read_csv(I + "reels.csv.gz", dtype=str)
    rows = []
    for _, r in reels.iterrows():
        try:
            y0 = int(r.y0); y1 = int(r.y1) if r.y1 not in ("0", None) and int(r.y1) > 0 else y0
        except (TypeError, ValueError):
            continue
        if y1 < y0 or y0 > Y1 or y1 < Y0:
            continue
        for y in range(max(y0, Y0), min(y1, Y1) + 1):
            rows.append(dict(paper="nshs_" + str(r.call), town=r.town, county=r.county, year=y))
    rl = locate(pd.DataFrame(rows).drop_duplicates())
    add(rl, "L1", "nshs_reels")
    # titles with an NSHS film holding but no reel dates: directory years (approximate)
    nod = th[(th.format == "microfilm_history_nebraska") & (th.nshs_film_years.fillna(0) == 0)]
    rows = [dict(paper="dir_" + str(i), town=r.town, county=r.county, year=y)
            for i, r in nod.iterrows() for y in range(max(int(r.y0), Y0), min(int(r.y1), Y1) + 1)]
    nd_l1 = locate(pd.DataFrame(rows))
    add(nd_l1, "L1", "nshs_holding_nodates")
    # other libraries' film
    of = th[th.format == "microfilm_other_only"]
    rows = [dict(paper="dir_" + str(i), town=r.town, county=r.county, year=y)
            for i, r in of.iterrows() for y in range(max(int(r.y0), Y0), min(int(r.y1), Y1) + 1)]
    if rows:
        add(locate(pd.DataFrame(rows)), "L1other", "other_film")

    # ---------------- L0 : directory universe ----------------
    rows = [dict(paper="dir_" + str(i), town=r.town, county=r.county, year=y, fmt=r.format)
            for i, r in th.iterrows() for y in range(max(int(r.y0), Y0), min(int(r.y1), Y1) + 1)]
    dirl = locate(pd.DataFrame(rows))
    add(dirl, "L0", "directory")

    R = pd.concat(recs, ignore_index=True)
    R = R[R.year.between(Y0, Y1)]
    R["year"] = R.year.astype(int)
    miss = R.lat.isna()
    if miss.any():
        R.loc[miss] = locate(R[miss]).drop(columns="geo_src")
    print("records without a location (dropped):", int(R.lat.isna().sum()),
          R[R.lat.isna()].groupby("src").size().to_dict())
    if a.diag:
        R[R.lat.isna()].to_csv(a.diag + "_unlocated.csv", index=False)
    R = R[R.lat.notna()]
    R = assign(R)
    nfar = R.dist_km > 25
    print(f"record-years more than 25 km outside every county alive that year (unorganized area; dropped): "
          f"{int(nfar.sum())}", R[nfar].groupby("src").size().to_dict())
    if a.diag:
        R[nfar].to_csv(a.diag + "_outside.csv", index=False)
    R = R[~nfar]
    far = R.dist_km > 0
    print(f"record-years outside every real county alive that year (attached to nearest): {int(far.sum())} "
          f"({far.mean():.1%}); >25 km: {int((R.dist_km > 25).sum())}")
    # modern-county vs historical-county disagreement
    R["cn_mod"] = R.county.map(norm)
    R["cn_hist"] = R.cid.map(names).map(norm)
    dis = (R.cn_mod != "") & (R.cn_mod != R.cn_hist)
    print(f"record-years whose modern county differs from the historical county: {int(dis.sum())} ({dis.mean():.1%})")

    # ---------------- denominator ----------------
    pop = pd.read_csv("data/market_access/county_pop_1890bounds.csv.gz")
    pop = pop[pop.STATENAM == "Nebraska"].copy()
    pop["cn"] = pop.NHGISNAM.map(norm)
    pop = pop.set_index("cn")
    ids = [i for i in names.index if i not in nonreal]
    # 1890 county for each id: same name if present, else the 1890 version containing the id's first version point
    v90 = gv[gv.vid.isin(cy[cy.year == 1890].vid) & gv.real]
    last_v = gv[gv.real].sort_values(["id", "version"]).drop_duplicates("id", keep="last")
    county90 = {}
    for _, r in last_v.iterrows():
        n = norm(names[r.id])
        if n in pop.index and "(" not in names[r.id]:
            county90[r.id] = n
        else:
            pt = r.geometry.representative_point()
            d = v90.geometry.distance(pt)
            county90[r.id] = norm(v90.loc[d.idxmin(), "name"])
    yrs = np.array([1854, 1870, 1880, 1890, 1900, 1910, 1920])
    settle = {}
    for i in ids:
        c = county90[i]
        p = pop.loc[c]
        vals = np.array([0, p.pop1870, p.pop1880, p.pop1890, p.pop1900, p.pop1910, p.pop1920], dtype=float)
        if p.pop1900 == 0 and p.pop1890 > 0:
            vals[4] = (vals[3] + vals[5]) / 2
        interp = np.interp(np.arange(Y0, Y1 + 1), yrs, vals)
        hit = np.where(interp >= SETTLE_POP)[0]
        settle[i] = int(Y0 + hit[0]) if len(hit) else 9999
    D = cy[cy.id.isin(ids)].groupby(["id", "year"]).size().reset_index()[["id", "year"]]
    D["name"] = D.id.map(names).str.replace(" (ext)", "", regex=False).str.title()
    D["county1890_for_pop"] = D.id.map(county90)
    D["settle_year"] = D.id.map(settle)
    D["created_year"] = D.groupby("id").year.transform("min")

    lv = R.groupby(["cid", "year", "level"]).paper.nunique().unstack(fill_value=0)
    for c in ["L4", "L3", "L2", "L1", "L1other", "L0"]:
        if c not in lv:
            lv[c] = 0
    lv = lv.rename(columns={c: "n_" + c for c in lv.columns}).reset_index().rename(columns={"cid": "id"})
    s2 = R[R.level.isin(["L2", "L1"])].groupby(["cid", "year"]).src.apply(lambda x: ";".join(sorted(set(x))))
    s2 = s2.rename("sources_L2_L1").reset_index().rename(columns={"cid": "id"})
    lv = lv.merge(s2, on=["id", "year"], how="left")
    D = D.merge(lv, on=["id", "year"], how="left").fillna({c: 0 for c in lv.columns if c.startswith("n_")})
    # a dated paper (film reel, digitized or read issue) inside the county also marks it settled;
    # directory-only years are not used, their start dates are loose
    dated = R[R.level.isin(["L4", "L3", "L2", "L1"]) & (R.src != "nshs_holding_nodates") & (R.dist_km == 0)]
    dk = set(zip(dated.cid, dated.year))
    anypaper = pd.Series([k in dk for k in zip(D.id, D.year)], index=D.index)
    D["settled_pop"] = D.year >= D.settle_year
    D["in_denominator"] = D.settled_pop | anypaper
    print(f"county-years alive (AHCB, real counties): {len(D)}; settled by population rule: {int(D.settled_pop.sum())}; "
          f"added because a dated paper exists in the county: {int((anypaper & ~D.settled_pop).sum())}; denominator: {int(D.in_denominator.sum())}")

    # nested levels
    D["L4"] = D.n_L4 > 0
    D["L3"] = D.L4 | (D.n_L3 > 0)
    D["L2"] = D.L3 | (D.n_L2 > 0)
    D["L1"] = D.L2 | (D.n_L1 > 0)
    D["L1_any_film"] = D.L1 | (D.n_L1other > 0)
    D["L0"] = D.L1_any_film | (D.n_L0 > 0)
    # raw (non-nested) flags for gap analysis
    D["film_raw"] = D.n_L1 > 0
    D["dig_raw"] = D.n_L2 > 0
    for c in [c for c in D.columns if c.startswith("n_")]:
        D[c] = D[c].astype(int)
    D["decade"] = D.year // 10 * 10
    D = D.sort_values(["id", "year"])
    import os
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    D.to_csv(a.out, index=False)
    R.groupby(["src", "level"]).agg(record_years=("year", "size"), papers=("paper", "nunique")).to_csv(
        os.path.join(os.path.dirname(a.out), "nebraska_county_year_sources.csv"))
    print("wrote", a.out)
    summarize(D[D.in_denominator].copy(), os.path.dirname(a.out))


LV = ["L4", "L3", "L2", "L1", "L0"]


def summarize(D, outdir):
    import os
    pd.set_option("display.width", 200)
    D["dec"] = D.decade.astype(str) + "s"
    g = D.groupby("dec")
    t = pd.DataFrame({"county_years": g.size()})
    for l in LV:
        t[l + "_pct"] = (g[l].mean() * 100).round(1)
    tot = pd.DataFrame({"county_years": [len(D)], **{l + "_pct": [round(D[l].mean() * 100, 1)] for l in LV}},
                       index=["total"])
    t = pd.concat([t, tot])
    for l in LV:
        t[l + "_n"] = list(g[l].sum()) + [int(D[l].sum())]
    gaps = pd.DataFrame({
        "digitized_unread": list(g.apply(lambda x: (x.L2 & ~x.L3).sum())) + [int((D.L2 & ~D.L3).sum())],
        "film_not_digitized": list(g.apply(lambda x: (x.L1 & ~x.L2).sum())) + [int((D.L1 & ~D.L2).sum())],
        "read_no_price": list(g.apply(lambda x: (x.L3 & ~x.L4).sum())) + [int((D.L3 & ~D.L4).sum())],
        "known_paper_no_film": list(g.apply(lambda x: (x.L0 & ~x.L1).sum())) + [int((D.L0 & ~D.L1).sum())],
        "no_paper": list(g.apply(lambda x: (~x.L0).sum())) + [int((~D.L0).sum())],
    }, index=t.index)
    t = t.join(gaps)
    t.index.name = "decade"
    t.to_csv(os.path.join(outdir, "nebraska_county_year_by_decade.csv"))
    print(t.to_string())
    # 5-year periods
    D["period"] = ((D.year - 1855) // 5) * 5 + 1855
    D.loc[D.year < 1855, "period"] = 1850
    P = D.groupby(["id", "name", "period"])[LV].any().reset_index()
    P["period_label"] = P.period.astype(str) + "-" + (P.period + 4).clip(upper=1922).astype(str)
    P.to_csv(os.path.join(outdir, "nebraska_county_5yr.csv"), index=False)
    P["dec"] = (P.period // 10 * 10).astype(str) + "s"
    q = P.groupby("dec").agg(county_periods=("L4", "size"), **{l + "_pct": (l, lambda s: round(s.mean() * 100, 1)) for l in LV})
    q.loc["total"] = [len(P)] + [round(P[l].mean() * 100, 1) for l in LV]
    print("\n5-year periods (grouped by the decade the period starts in)")
    print(q.to_string())
    q["county_periods"] = q.county_periods.astype(int)
    q.to_csv(os.path.join(outdir, "nebraska_county_5yr_by_decade.csv"))
    zc = D.groupby(["id", "name"]).agg(years=("year", "size"), y0=("year", "min"), L4_years=("L4", "sum"),
                                       L3_years=("L3", "sum"), L2_years=("L2", "sum"), L1_years=("L1", "sum"),
                                       L0_years=("L0", "sum")).reset_index()
    zc.to_csv(os.path.join(outdir, "nebraska_county_summary.csv"), index=False)
    z = zc[zc.L4_years == 0]
    print(f"\ncounties with zero L4 years: {len(z)} of {len(zc)}")
    print(z.sort_values("y0").to_string(index=False))


if __name__ == "__main__":
    main()
