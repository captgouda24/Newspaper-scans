"""Add Kansas papers that the LoC US Newspaper Directory lists but Chronicling America lacks, and CA papers'
lineage years missing from CA, to data.json (run after build.py and rail.py)."""
import json, re, collections
import pandas as pd, numpy as np
S = "/tmp/claude-0/s/436876487249/scratchpad/ksmap"
G = "/home/user/ns-gaps/output/print_run_gaps/"
U = "/tmp/claude-0/s/436876487249/scratchpad/runs/u/titles_universe.csv"
Y0, Y1 = 1870, 1922
D = json.load(open(S + "/site/data.json"))
geo = json.load(open(S + "/data/geo.json"))
def P(lon, lat):
    return round((lon - geo["x0"]) * geo["k"], 1), round((geo["y1"] - lat) * geo["s"], 1)
def ntown(s):
    if not isinstance(s, str): return ""
    s = s.lower().strip()
    s = re.sub(r"\bsaint\b", "st", s); s = re.sub(r"\bmount\b", "mt", s); s = re.sub(r"\bfort\b", "ft", s)
    return re.sub(r"[^a-z]", "", s)
ty = pd.read_csv(G + "universe_title_years.csv.gz", dtype=str)
ty = ty[ty.state == "KS"]; ty["year"] = ty.year.astype(int)
nc = ty[ty.in_ca == "False"]
ca_pub = ty[ty.in_ca == "True"].groupby("lccn").year.apply(set).to_dict()
u = pd.read_csv(U, dtype=str).fillna("").drop_duplicates("lccn").set_index("lccn")
# GNIS places (Kansas), with rail arrival
g = pd.read_csv(S + "/rr/tra.csv.gz", low_memory=False)
g = g[g.state == "KS"].copy(); g["t"] = g.name.map(ntown); g["co"] = g.county.fillna("").str.lower()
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
def raw(v):
    return (v or "").strip("'")
papers, qual = [], collections.Counter()
n_online = 0
for l, grp in nc.groupby("lccn"):
    r = u.loc[l]
    if re.search(r"\bOnline\b", str(r.title)):      # online-edition records duplicate a print title
        n_online += 1
        continue
    yrs = sorted(set(grp.year))
    ti, qq = town_for(r.city, r.county, r.county_fips)
    qual[qq] += 1
    if ti is None:
        continue
    d1, d2 = raw(r.date1_raw), raw(r.date2_raw)
    unc = (1 if (r.start_uncertain == "1" or re.search(r"[u?]", d1)) else 0) | (2 if (r.end_uncertain == "1" or re.search(r"[u?]", d2)) else 0)
    d2s = "" if d2 in ("9999",) else d2
    src = 1 if "NPT" in str(r.holding_institutions) else 0
    title = re.sub(r"\s*\((?:[^()]*Kan[^()]*)\)\s*$", "", str(r.title)).strip()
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
f = f[(f.state == "KS") & f.year.between(Y0, Y1)]
held = {(p["l"], Y0 + i) for p in D["papers"] for i, v in enumerate(p["y"]) if v and v[0]}
miss = collections.defaultdict(set)
for r in f.itertuples():
    if (r.focus_lccn, r.year) not in held:
        miss[r.focus_lccn].add(int(r.year))
nm = 0
for p in D["papers"]:
    m = sorted(miss.get(p["l"], ()))
    if m:
        p["m"] = m; nm += len(m)
    p["pub"] = sorted(y for y in ca_pub.get(p["l"], ()) if Y0 <= y <= Y1)
D["nc"] = papers
D["ncstats"] = {"titles": len(papers), "online": n_online, "geo": dict(qual), "new_towns": len(newt), "approx_towns": sum(1 for k in newt if k[0] == "c")}
json.dump(D, open(S + "/site/data.json", "w"), separators=(",", ":"), allow_nan=False)
nt = len(newt)
print("non-CA KS titles 1870-1922:", nc.lccn.nunique(), "online-edition records dropped:", n_online, "placed:", len(papers), "geocoding:", dict(qual))
print("new towns", nt, "of which county-centroid", sum(1 for k in newt if k[0] == "c"), "; title-years", len(nc),
      "; CA lineage-missing paper-years", nm, "on", len(miss), "papers")
print("towns with non-CA papers that also have CA papers", sum(1 for t in D["towns"] if t["p"] and t.get("nc")))
