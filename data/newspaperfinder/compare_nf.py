#!/usr/bin/env python3
"""Compare the Newspaper Finder catalog (nf_catalog_us.csv.gz) with the project's own inventories.

Run from a main checkout's root:  python3 data/newspaperfinder/compare_nf.py [--out DIR]
Unit: modern county x year, focus states, 1850-1922. A Newspaper Finder (NF) record counts for every year in
start_year..end_year (its own claim; see the note on overstated ranges). Towns go to counties via our own
inventories' town->county pairs first, then GNIS (data/national/gazetteer_gnis_us.csv.gz); ambiguous GNIS names
take the county where the name occurs most (flagged).
"Ours" (digitized and on a platform we already read): CA issues (data/raw), Advantage title-years
(data/portal/adv, title y0..y1 for titles without browse facets), UNL issues (data/nebraska/unl), and for
Nebraska the L2 flag of output/coverage/nebraska_county_year.csv (CA, Advantage, UNL, NebraskAccess list, Ord,
Wayne).
"""
import argparse, collections, csv, gzip, json, os, re
import pandas as pd

FOCUS = {"Nebraska": "NE", "Kansas": "KS", "Iowa": "IA", "Ohio": "OH", "Michigan": "MI"}
AB = {v: k for k, v in FOCUS.items()}
Y0, Y1 = 1850, 1922
USED = {"Chronicling America", "Advantage Archives", "Nebraska Newspapers"}


def nc(s):
    s = str(s or "").lower().replace(" county", "").replace("saint ", "st ").replace("st. ", "st ")
    return re.sub(r"[^a-z]", "", s)


def nt(s):
    s = str(s or "").lower().replace("saint ", "st ").replace("st. ", "st ").replace("mount ", "mt ").replace("mt. ", "mt ")
    s = re.sub(r"\(.*?\)", "", s)
    return re.sub(r"[^a-z]", "", s)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="/tmp/nf_compare"); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    nf = pd.read_csv("data/newspaperfinder/nf_catalog_us.csv.gz", dtype=str)
    nf = nf[nf.query_state.isin(FOCUS)].copy()
    nf["sy"] = pd.to_numeric(nf.start_year, errors="coerce"); nf["ey"] = pd.to_numeric(nf.end_year, errors="coerce")

    # ---- our inventories: (st, county, year) sets, plus town->county pairs
    town2c = collections.defaultdict(collections.Counter)
    ours = collections.defaultdict(set)  # source -> {(st, county, year)}
    ca = pd.read_csv("data/raw/ca_titles.csv", dtype=str)
    ca = ca[ca.state.isin(FOCUS)]
    for r in ca.itertuples():
        town2c[(FOCUS[r.state], nt(r.city))][nc(r.county)] += 1
    cay = pd.read_csv("data/raw/ca_title_year_issues_1850_1922.csv", dtype={"lccn": str})
    cay = cay.merge(ca[["lccn", "state", "county", "first_issue", "last_issue"]], on="lccn")
    for r in cay.itertuples():
        ours["CA"].add((FOCUS[r.state], nc(r.county), int(r.year)))
    adv = pd.read_csv("data/portal/adv/titles_all.tsv", sep="\t", dtype=str)
    adv = adv[adv.state.isin(FOCUS)]
    for r in adv.itertuples():
        if isinstance(r.town, str) and r.town:
            town2c[(FOCUS[r.state], nt(r.town))][nc(r.county)] += 1
    ty = pd.read_csv("data/portal/adv/title_years.tsv.gz", sep="\t", dtype=str)
    advk = adv.set_index(["host", "pub_id"])
    have_ty = set()
    for r in ty.merge(adv[["host", "pub_id", "state", "county", "newspaper"]], on=["host", "pub_id"]).itertuples():
        have_ty.add((r.host, r.pub_id))
        if r.newspaper != "0" and Y0 <= int(r.year) <= Y1:
            ours["ADV"].add((FOCUS[r.state], nc(r.county), int(r.year)))
    for r in adv.itertuples():
        if (r.host, r.pub_id) in have_ty or r.newspaper == "0": continue
        try: y0, y1 = int(r.y0), int(r.y1)
        except ValueError: continue
        for y in range(max(y0, Y0), min(y1, Y1) + 1):
            ours["ADV"].add((FOCUS[r.state], nc(r.county), y))
    unl = pd.read_csv("data/nebraska/unl/inventory.tsv.gz", sep="\t", dtype=str)
    for r in unl.itertuples():
        ours["UNL"].add(("NE", nc(r.county), int(r.date[:4])))
        town2c[("NE", nt(r.town))][nc(r.county)] += 1
    ne = pd.read_csv("output/coverage/nebraska_county_year.csv")
    nel = {(nc(r.name), int(r.year)): r for r in ne.itertuples()}
    for (c, y), r in nel.items():
        if r.L2: ours["NE_L2"].add(("NE", c, y))
    ours_all = set().union(*ours.values())

    gn = pd.read_csv("data/national/gazetteer_gnis_us.csv.gz", dtype=str)
    gn = gn[gn.state.isin(AB)]
    g2c = collections.defaultdict(collections.Counter)
    for r in gn.itertuples():
        g2c[(r.state, nt(r.name))][nc(r.county)] += 1

    cty, how = [], []
    for r in nf.itertuples():
        st = FOCUS[r.query_state]; k = (st, nt(r.town))
        if r.st != st: cty.append(None); how.append("other_state_town"); continue
        if k in town2c: cty.append(town2c[k].most_common(1)[0][0]); how.append("ours")
        elif k in g2c:
            cty.append(g2c[k].most_common(1)[0][0]); how.append("gnis" if len(g2c[k]) == 1 else "gnis_ambiguous")
        else: cty.append(None); how.append("unmatched")
    nf["county"], nf["county_src"] = cty, how

    # ---- NF county-years per provider
    rows = []
    for r in nf.itertuples():
        if r.county is None or pd.isna(r.sy) or pd.isna(r.ey): continue
        for y in range(int(max(r.sy, Y0)), int(min(r.ey, Y1)) + 1):
            rows.append((FOCUS[r.query_state], r.county, y, r.data_provider, r.subscription, r.title, r.town, r.link))
    cy = pd.DataFrame(rows, columns=["st", "county", "year", "provider", "sub", "title", "town", "link"])
    cy["ours"] = [(s, c, y) in ours_all for s, c, y in zip(cy.st, cy.county, cy.year)]
    free_unused = cy[(cy["sub"] == "free") & ~cy.provider.isin(USED)]
    freecy = set(zip(cy[cy["sub"] == "free"].st, cy[cy["sub"] == "free"].county, cy[cy["sub"] == "free"].year))
    res = {"county_src": nf.county_src.value_counts().to_dict(), "records": nf.query_state.value_counts().to_dict()}

    # per provider x state
    out = []
    for (p, s), g in cy.groupby(["provider", "st"]):
        cys = set(zip(g.county, g.year))
        new = {(c, y) for c, y in cys if (s, c, y) not in ours_all}
        d = dict(provider=p, sub=g["sub"].iloc[0], st=s, used=p in USED, titles=g.title.nunique(), county_years=len(cys), new_vs_ours=len(new))
        if g["sub"].iloc[0] == "paid":
            d["only_paid"] = len({(c, y) for c, y in new if (s, c, y) not in freecy})
        if s == "NE":
            d["new_in_denominator"] = sum(1 for c, y in new if (c, y) in nel and nel[(c, y)].in_denominator)
            d["new_no_L2_L1"] = sum(1 for c, y in new if (c, y) in nel and nel[(c, y)].in_denominator and not nel[(c, y)].L1)
        out.append(d)
    pv = pd.DataFrame(out).sort_values(["sub", "provider", "st"])
    pv.to_csv(f"{a.out}/provider_state.csv", index=False)
    # paid-only county-years per state (no free NF provider, not ours)
    paid = cy[cy["sub"] == "paid"]
    po = {s: len({(c, y) for c, y in zip(g.county, g.year) if (s, c, y) not in ours_all and (s, c, y) not in freecy}) for s, g in paid.groupby("st")}
    res["paid_only_cy"] = po
    # free-unused new county-years by state x provider, with titles
    fu = free_unused[~free_unused.ours]
    fu.groupby(["provider", "st", "title", "town", "county", "link"]).year.agg(["min", "max", "count"]).reset_index() \
      .sort_values(["provider", "st", "count"], ascending=[True, True, False]).to_csv(f"{a.out}/free_unused_new_titles.csv", index=False)
    res["free_unused_new_cy_union"] = {s: len(set(zip(g.county, g.year))) for s, g in fu.groupby("st")}
    # our coverage vs NF: county-years with any NF paper, and with none of ours
    allnf = set(zip(cy.st, cy.county, cy.year))
    res["nf_cy"] = collections.Counter(s for s, _, _ in allnf)
    res["nf_cy_not_ours"] = collections.Counter(s for s, c, y in allnf if (s, c, y) not in ours_all)
    res["ours_cy"] = collections.Counter(s for s, _, _ in ours_all)
    json.dump(res, open(f"{a.out}/summary.json", "w"), indent=1, default=str)
    cy.to_csv(f"{a.out}/nf_county_years.csv.gz", index=False)
    print(json.dumps(res, indent=1, default=str)); print(pv.to_string())


if __name__ == "__main__":
    main()
