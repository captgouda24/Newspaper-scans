"""Add a state's papers that the LoC US Newspaper Directory lists but Chronicling America lacks, and CA papers'
lineage years missing from CA, to data.json (run after build.py and rail.py). Usage: nonca.py --state NE
Title-years come from the print-run-gap analysis (claude/print-run-gaps, output/print_run_gaps/), which counts print
records only; for states whose directory records are mostly catalogued from microfilm (Nebraska), the film records
named in states.py (dir_formats) are added with the same date rule, unless they duplicate a print or CA record
(same normalised title and town)."""
import json, re, collections, sys, os, difflib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse, ntown, ROOT, GAPS as G, UNIVERSE as U
import pandas as pd, numpy as np
cfg = parse(__doc__); S = cfg["S"]; AB = cfg["st"]
Y0, Y1 = 1870, 1922
D = json.load(open(S + "/site/data.json"))
geo = json.load(open(S + "/data/geo.json"))
def P(lon, lat):
    return round((lon - geo["x0"]) * geo["k"], 1), round((geo["y1"] - lat) * geo["s"], 1)
ty = pd.read_csv(G + "universe_title_years.csv.gz", dtype=str)
ty = ty[ty.state == AB]; ty["year"] = ty.year.astype(int)
u = pd.read_csv(U, dtype=str).fillna("").drop_duplicates("lccn").set_index("lccn")
def ntitle(s):   # as output/print_run_gaps/gap.py
    s = re.sub(r"\(.*?\)", " ", str(s).lower()); s = re.sub(r"\b1[0-9]{3}-[0-9?]{4}\b", " ", s)
    s = re.sub(r"[^a-z ]", " ", s)
    return " ".join(x for x in s.split() if x not in ("the", "and", "weekly", "daily", "semi", "tri", "county", "of", "a"))
n_film = n_film_dup = 0
extra = [f for f in cfg["dir_formats"] if f]
if extra:
    ca_all = pd.read_csv(ROOT + "/data/raw/ca_titles.csv", dtype=str)
    ca_all = ca_all[ca_all.state == cfg["name"]]
    seen = {(ntitle(r.title), ntown(str(r.city).split(";")[0])) for r in ca_all.itertuples()}
    us = u[u.state == AB]
    seen |= {(ntitle(r.title), ntown(r.city.split(";")[0])) for r in us[us.format_variant == ""].itertuples()}
    rows = []
    fr = us[us.format_variant.isin(extra) & us.freq_class.isin(["daily", "semi/tri-weekly", "weekly"]) & ~us.index.isin(ty.lccn)]
    for l, r in fr.iterrows():
        a, b = pd.to_numeric(r.start_year_used, errors="coerce"), pd.to_numeric(r.end_year_used, errors="coerce")
        if pd.isna(a) or a > Y1 or (b if not pd.isna(b) else a) < Y0:
            continue
        key = (ntitle(r.title), ntown(r.city.split(";")[0]))
        if key in seen:
            n_film_dup += 1
            continue
        seen.add(key); n_film += 1
        for y in range(int(max(a, Y0)), int(min(b if not pd.isna(b) else a, Y1)) + 1):
            rows.append(dict(state=AB, lccn=l, lineage=l, year=y, in_ca="False", fips=r.county_fips))
    ty = pd.concat([ty, pd.DataFrame(rows, columns=ty.columns)], ignore_index=True)
    print("film records added", n_film, "dropped as duplicates of a print or CA record", n_film_dup)
nc = ty[ty.in_ca == "False"]
ca_pub = ty[ty.in_ca == "True"].groupby("lccn").year.apply(set).to_dict()
# GNIS places in the state, with rail arrival
g = pd.read_csv(S + "/rr/tra.csv.gz", low_memory=False)
g = g[g.state == AB].copy(); g["t"] = g.name.map(ntown); g["co"] = g.county.fillna("").str.lower()
gn = collections.defaultdict(list)
for r in g.itertuples():
    gn[r.t].append(r)
# county centroids (page coords) from the county paths
cent = {}
for c in geo["counties"]:
    xs = [float(v) for v in re.findall(r"(-?[\d.]+),", c["d"])]; ys = [float(v) for v in re.findall(r",(-?[\d.]+)", c["d"])]
    cent[str(c["id"])] = (round(np.mean(xs), 1), round(np.mean(ys), 1), c["n"])
# existing towns by name
tk = {ntown(t["n"]): i for i, t in enumerate(D["towns"])}
newt = {}
N0 = len(D["towns"]); GN = set()
def town_for(city, county, fips):
    """-> (town index, quality)"""
    c1 = (city or "").split(";")[0].strip()
    k = ntown(c1)
    if k and k in tk:
        return tk[k], ("ca_town" if tk[k] < N0 else "gnis_same_town" if tk[k] in GN else "county_same_town")
    cands = gn.get(k, [])
    co = (county or "").split(";")[0].lower().replace(" county", "").strip()
    if len(cands) > 1 and co:
        cc = [r for r in cands if r.co.replace(" county", "") == co]
        cands = cc or cands
    if cands:
        r = cands[0]; key = ("g", r.gnis_id)
        if key not in newt:
            x, y = P(r.lon, r.lat)
            t = {"n": r.name, "co": r.county or "", "x": x, "y": y, "p": [], "q": 0, "nc": []}
            if str(r.source).startswith("atack") and r.earliest_year_upper <= 1911:
                t["rr"] = [int(r.earliest_year_lower), int(r.earliest_year_upper)]
            D["towns"].append(t); newt[key] = len(D["towns"]) - 1; tk.setdefault(k, newt[key]); GN.add(newt[key])
        return newt[key], "gnis" + ("_multi" if len(cands) > 1 else "")
    f = (fips or "").split(";")[0]
    if f in cent:
        key = ("c", f, k or "?")
        if key not in newt:
            x, y, n = cent[f]
            D["towns"].append({"n": c1 or f"{n} County", "co": n, "x": x, "y": y, "p": [], "q": 0, "nc": [], "approx": 1})
            newt[key] = len(D["towns"]) - 1
        return newt[key], "county"
    return None, "none"
DIG = []
if AB == "NE":   # NebraskAccess list of digitized Nebraska newspapers (claude/analysis-panel)
    dg = pd.read_csv(os.environ.get("NS_NE_DIGITIZED", os.path.dirname(U) + "/ne_digitized.csv"), dtype=str)
    SHORT = {"Community History Archive": "Community History Archive (Advantage)", "Advantage Archives": "Advantage Archives",
             "UNL Nebraska Newspapers": "UNL Nebraska Newspapers", "Local website": "a local website",
             "Google News Archive": "Google News Archive"}
    for r in dg.itertuples():
        p = next((v for k, v in SHORT.items() if str(r.platform).startswith(k)), None)
        if p and str(r.y0).isdigit():
            DIG.append((ntown(r.town), ntitle(r.title), int(r.y0), int(r.y1 if str(r.y1).isdigit() else r.y0), p))
def source(r, title, town, yrs):
    """Where a reader may find the title: Kansas, KSHS film (Newspapers.com); Nebraska, a NebraskAccess platform."""
    if cfg["nc_source"]:
        return cfg["nc_source"][0] if cfg["nc_film_code"] in str(r.holding_institutions) else cfg["nc_source"][1]
    tk_, tt = ntown(town), ntitle(title)
    best = [d[4] for d in DIG if d[0] == tk_ and d[2] <= yrs[-1] and d[3] >= yrs[0]
            and (d[1] == tt or difflib.SequenceMatcher(None, d[1], tt).ratio() >= 0.8)]
    if best:
        return "digitized: " + " / ".join(sorted(set(best)))
    return "History Nebraska microfilm" if "NHT" in str(r.holding_institutions) else "no film or digitized copy listed"
def raw(v):
    return (v or "").strip("'")
papers, qual = [], collections.Counter()
n_online = 0
# CA titles' own published years that CA does not hold are print-run gaps of a paper we show, not papers missing from
# CA: they go to that paper's pale-gold "published, not in CA" years (p["m"]) instead of the non-CA list
ca_map = {p["l"]: p for p in D["papers"] if "src" not in p}
ca_ids = set(pd.read_csv(ROOT + "/data/raw/ca_titles.csv", dtype=str, usecols=["lccn"]).lccn)
ca_gap = collections.defaultdict(set); n_ca_gap_off = 0
# titles we hold from a newspaper site outside CA (Advantage, UNL): a directory title in the same town with a similar
# title and overlapping years is that paper, so it is counted as held, not as a "not in CA" ring
portal = collections.defaultdict(list)
for i, p in enumerate(D["papers"]):
    if "src" in p:
        portal[p["town"]].append(i)
held_portal = collections.Counter(); held_pairs = []
for l, grp in nc.groupby("lccn"):
    r = u.loc[l]
    if l in ca_ids:
        if l in ca_map:
            ca_gap[l] |= set(int(y) for y in grp.year if Y0 <= int(y) <= Y1)
        else:
            n_ca_gap_off += 1
        continue
    if re.search(r"\bOnline\b", str(r.title)):      # online-edition records duplicate a print title
        n_online += 1
        continue
    yrs = sorted(set(grp.year))
    ti, qq = town_for(r.city, r.county, r.county_fips)
    if ti is not None and portal.get(ti):
        tt = ntitle(re.sub(r"\s*\([^()]*\)\s*$", "", str(r.title)))
        best = None
        for pi in portal[ti]:
            pp = D["papers"][pi]
            py = [Y0 + k for k, v in enumerate(pp["y"]) if v and v[0]]
            a, b = (int(pp["yr"][:4]), int(pp["yr"][-4:])) if re.match(r"\d{4}-\d{4}$", pp["yr"]) else (min(py, default=0), max(py, default=0))
            sc = difflib.SequenceMatcher(None, ntitle(pp["t"]), tt).ratio()
            if sc >= 0.8 and a <= yrs[-1] + 1 and b >= yrs[0] - 1 and (best is None or sc > best[0]):
                best = (sc, pi)
        if best:
            pp = D["papers"][best[1]]
            pp["pub"] = sorted(set(pp.get("pub", [])) | {y for y in yrs if Y0 <= y <= Y1}); pp.setdefault("dir", []).append(l)
            held_portal[pp["src"]] += 1; held_pairs.append((str(r.title), pp["t"], pp["l"], round(best[0], 2)))
            continue
    qual[qq] += 1
    if ti is None:
        continue
    d1, d2 = raw(r.date1_raw), raw(r.date2_raw)
    unc = (1 if (r.start_uncertain == "1" or re.search(r"[u?]", d1)) else 0) | (2 if (r.end_uncertain == "1" or re.search(r"[u?]", d2)) else 0)
    d2s = "" if d2 in ("9999",) else d2
    title = re.sub(r"\s*\((?:[^()]*" + cfg["title_tag"] + r"[^()]*)\)\s*$", "", str(r.title)).strip()
    src = source(r, title, D["towns"][ti]["n"], yrs)
    # years as runs
    runs, a = [], yrs[0]
    for i in range(1, len(yrs) + 1):
        if i == len(yrs) or yrs[i] != yrs[i - 1] + 1:
            runs += [a, yrs[i - 1]]
            if i < len(yrs): a = yrs[i]
    papers.append([title, l, ti, runs, f"{d1}–{d2s or 'now'}", unc, src])
    D["towns"][ti].setdefault("nc", []).append(len(papers) - 1)
# CA papers: lineage years published but missing from CA (focus papers)
f = pd.read_csv(G + "focus_missing_lineage_years.csv", dtype={"focus_lccn": str})
f = f[(f.state == AB) & f.year.between(Y0, Y1)]
held = {(p["l"], Y0 + i) for p in D["papers"] for i, v in enumerate(p["y"]) if v and v[0]}
miss = collections.defaultdict(set)
for r in f.itertuples():
    if (r.focus_lccn, r.year) not in held:
        miss[r.focus_lccn].add(int(r.year))
for l, ys in ca_gap.items():
    miss[l] |= {y for y in ys if (l, y) not in held}
nm = 0
for p in D["papers"]:
    if "src" in p:
        continue
    m = sorted(miss.get(p["l"], ()))
    if m:
        p["m"] = m; nm += len(m)
    p["pub"] = sorted(y for y in set(ca_pub.get(p["l"], ())) | ca_gap.get(p["l"], set()) if Y0 <= y <= Y1)
D["nc"] = papers
D["ncstats"] = {"titles": len(papers), "online": n_online, "geo": dict(qual), "new_towns": len(newt), "approx_towns": sum(1 for k in newt if k[0] == "c"), "film_added": n_film, "film_dup": n_film_dup, "src": dict(collections.Counter(p[6] for p in papers)),
                "held_portal": dict(held_portal), "ca_gap_titles": len(ca_gap), "ca_gap_years": sum(len(v) for v in ca_gap.values()),
                "ca_gap_off_map": n_ca_gap_off}
json.dump(D, open(S + "/site/data.json", "w"), separators=(",", ":"), allow_nan=False)
nt = len(newt)
print("non-CA", AB, "titles 1870-1922:", nc.lccn.nunique(), "online-edition records dropped:", n_online, "placed:", len(papers), "geocoding:", dict(qual))
print("new towns", nt, "of which county-centroid", sum(1 for k in newt if k[0] == "c"), "; title-years", len(nc),
      "; CA lineage-missing paper-years", nm, "on", len(miss), "papers")
print("CA titles' unheld published years moved to print-run gaps:", len(ca_gap), "titles,", sum(len(v) for v in ca_gap.values()),
      "years (CA titles off the map:", n_ca_gap_off, "); directory titles held via a portal:", dict(held_portal))
for a in held_pairs:
    print("  held via portal:", a)
print("towns with non-CA papers that also have CA papers", sum(1 for t in D["towns"] if t["p"] and t.get("nc")))
