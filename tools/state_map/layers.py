"""Source layers for the Nebraska map (run after nonca.py, before page.py): where the papers we now have are, and
what has been read. Adds D["ov"] to <work>/site/data.json, one site per (town, source):
  ca   Chronicling America titles (the market_local titles file named in tasks/sources/markets_local.json)
  adv  Advantage Archives county-archive titles (data/portal/adv/titles.tsv, claude/nebraska-sources)
  unl  UNL Nebraska Newspapers titles not in CA (data/portal/unl_titles.tsv, main)
  na   archives not yet obtained: Community History Archive (historyarchives.online), Ord Township Library,
       City of Wayne (NebraskAccess list, output/analysis_panel/nebraska/, claude/nebraska-sources)
and one entry per town with at least one issue whose reading found a local market report (a non-distant report
with rows: scripts/dataset/build.py), counting issues (first reading or re-read) across all three read sources.
Inputs in <work>: q (queue-state checkout: tasks/sources, done list in data/done_ml.txt, facts from extract.py),
u/ne_digitized.csv, u/adv_titles.tsv (claude/nebraska-sources data/portal/adv/titles.tsv).
Usage: layers.py --state NE"""
import json, os, re, sys, gzip, csv, collections, difflib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse, ntown, ROOT
import pandas as pd
cfg = parse(__doc__); S = cfg["S"]; ST = cfg["name"]; st = cfg["st"].lower()
assert cfg["st"] == "NE", "source layers are built for Nebraska only"
Y0, Y1 = 1870, 1922
D = json.load(open(S + "/site/data.json"))
geo = json.load(open(S + "/data/geo.json"))
def P(lon, lat):
    return round((float(lon) - geo["x0"]) * geo["k"], 1), round((geo["y1"] - float(lat)) * geo["s"], 1)
Q = S + "/q"
src = json.load(open(Q + "/tasks/sources/markets_local.json"))
cat = json.load(open(Q + "/" + src["titles"]))
ca_ids = {l for l, v in cat.items() if v.get("state") == ST}
portal_src = json.load(open(Q + "/tasks/sources/markets_portal.json"))

# ---- issues read (done, unique issue) and issues with a local report (facts from extract.py)
rx = re.compile(r"ML_(\w+?)_(\d{8})e(\d+)")
read = collections.defaultdict(set)
for d in open(S + "/data/done_ml.txt"):
    m = rx.match(d.strip())
    if m:
        read[m.group(1)].add(m.group(0))
facts = json.load(open(S + f"/data/{st}_facts.json"))
rep = collections.defaultdict(set)
for tid, f in facts.items():
    m = rx.match(tid)
    if m and f.get("local"):
        rep[m.group(1)].add(m.group(0))
# issues downloaded and queued from the newspaper sites (portal index), per title
dl = collections.Counter()
with gzip.open(Q + "/" + portal_src["index"], "rt") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        dl[r["lccn"]] += 1

sites = {}       # (town key, src) -> site
def site(town, co, x, y, s):
    k = (ntown(town), s)
    if k not in sites:
        sites[k] = {"n": town, "co": co, "x": x, "y": y, "s": s, "t": []}
    return sites[k]
def yrs(a, b):
    return f"{a}–{b}" if a and b and a != b else str(a or b or "")
cnt = collections.Counter()

# ---- CA: titles in the market_local titles file, placed at their map town
ca_paper = {p["l"]: p for p in D["papers"]}
for l in sorted(ca_ids):
    p = ca_paper.get(l)
    if p is None:
        cnt["ca_off_map"] += 1
        continue
    tw = D["towns"][p["town"]]
    held = sum(v[0] for v in p["y"] if v)
    site(tw["n"], tw["co"], tw["x"], tw["y"], "ca")["t"].append([p["t"], p["yr"], l, held, len(read[l]), len(rep[l])])
    cnt["ca"] += 1

# ---- places: reading_titles (coords of the titles being read), NebraskAccess list (every entry has GNIS coords)
rt = pd.read_csv(ROOT + "/data/portal/reading_titles.csv", dtype=str)
rt = rt[rt.state == ST].set_index("lccn")
dg = pd.read_csv(S + "/u/ne_digitized.csv", dtype=str)
dg = dg[dg.lat.notna()]
def ntitle(s):
    s = re.sub(r"\(.*?\)", " ", str(s).lower()); s = re.sub(r"[^a-z ]", " ", s)
    return " ".join(x for x in s.split() if x not in ("the", "and", "weekly", "daily", "semi", "county", "of", "a"))
dg["tt"] = dg.title.map(ntitle)
gn = pd.read_csv(S + "/rr/tra.csv.gz", low_memory=False, usecols=["name", "state", "county", "lat", "lon"])
gn = gn[gn.state == cfg["st"]].copy(); gn["t"] = gn.name.map(ntown)
gplace = gn.drop_duplicates("t").set_index("t")
def tcase(s):
    return " ".join(w.capitalize() for w in str(s).split())
def place_adv(host, title, a, b):
    """(town, county, lat, lon, how) for an Advantage title not in reading_titles: the NebraskAccess entry on the
    same host with the most similar title (overlapping years first); else the host's own town."""
    c = dg[dg.host == host]
    if len(c):
        sc = c.tt.map(lambda x: difflib.SequenceMatcher(None, x, ntitle(title)).ratio())
        ov = (pd.to_numeric(c.y0, errors="coerce") <= b) & (pd.to_numeric(c.y1, errors="coerce") >= a)
        best = (sc + ov * 0.05).idxmax()
        if sc[best] >= 0.6:
            r = c.loc[best]; return r.town, r.county, r.lat, r.lon, "list"
    # a place named in the title
    for w in sorted(set(re.findall(r"[A-Z][a-z]+(?: [A-Z][a-z]+)?", str(title))), key=len, reverse=True):
        if ntown(w) in gplace.index and len(ntown(w)) > 3:
            g = gplace.loc[ntown(w)]
            if not len(c) or (g.county or "").lower().replace(" county", "") in set(c.county.str.lower()):
                return g["name"], g.county.replace(" County", ""), g.lat, g.lon, "title"
    if len(c):   # the host's most common town
        r = c[c.town == c.town.value_counts().index[0]].iloc[0]
        return r.town, r.county, r.lat, r.lon, "host"
    hk = re.sub(r"(publiclibrary|public|library|ne|pl|newspapers?|archives?)$", "", host.split(".")[0])
    if hk in gplace.index:
        g = gplace.loc[hk]; return g["name"], g.county.replace(" County", ""), g.lat, g.lon, "host"
    return None

# ---- Advantage
adv = pd.read_csv(S + "/u/adv_titles.tsv", sep="\t", dtype=str)
adv["y0"] = pd.to_numeric(adv.y0, errors="coerce"); adv["y1"] = pd.to_numeric(adv.y1, errors="coerce")
cnt["adv_all"] = len(adv)
adv = adv[(adv.y0 <= Y1) & (adv.y1.fillna(adv.y0) >= Y0)]
how = collections.Counter()
for r in adv.itertuples():
    l = "adv" + r.pub_id
    if l in rt.index:
        g = rt.loc[l]; pl = (tcase(g.city), tcase(g.county), g.lat, g.lon, "reading")
    else:
        pl = place_adv(r.host, r.title, r.y0, r.y1)
    if pl is None:
        cnt["adv_unplaced"] += 1
        continue
    how[pl[4]] += 1
    x, y = P(pl[3], pl[2])
    s = site(pl[0], pl[1], x, y, "adv")
    s["t"].append([r.title, yrs(int(r.y0), int(r.y1) if pd.notna(r.y1) else None), l, dl[l], len(read[l]), len(rep[l]),
                   r.host.split(".")[0]])
    cnt["adv"] += 1
cnt.update({"adv_placed_" + k: v for k, v in how.items()})

# ---- UNL titles outside CA
unl = pd.read_csv(ROOT + "/data/portal/unl_titles.tsv", sep="\t", dtype=str)
for r in unl[unl.state == ST].itertuples():
    l = "unl" + r.lccn
    if l in rt.index:
        g = rt.loc[l]; lat, lon = g.lat, g.lon
        a, b = str(g.first_issue)[:4], str(g.last_issue)[:4]
    elif ntown(r.town) in gplace.index:
        g = gplace.loc[ntown(r.town)]; lat, lon = g.lat, g.lon; a = b = ""
    else:
        cnt["unl_unplaced"] += 1
        continue
    x, y = P(lon, lat)
    site(r.town, r.county, x, y, "unl")["t"].append([r.title, yrs(a, b), l, dl[l], len(read[l]), len(rep[l])])
    cnt["unl"] += 1

# ---- archives not yet obtained (NebraskAccess list), 1870-1922, less titles we already have in the same town
have = collections.defaultdict(list)
for (tk, s_), v in sites.items():
    for t in v["t"]:
        have[tk].append(ntitle(t[0]))
na = dg[dg.platform.str.startswith("Community History Archive") | dg.host.str.contains("ordlibrary|cityofwayne", na=False)].copy()
na["a"] = pd.to_numeric(na.y0, errors="coerce"); na["b"] = pd.to_numeric(na.y1, errors="coerce").fillna(na["a"])
na = na[(na.a <= Y1) & (na.b >= Y0)]
for r in na.itertuples():
    tk = ntown(r.town)
    if any(difflib.SequenceMatcher(None, r.tt, h).ratio() >= 0.8 for h in have.get(tk, ())):
        cnt["na_dup_of_obtained"] += 1
        continue
    arch = ("Community History Archive" if r.platform.startswith("Community") else
            "Ord Township Library" if "ordlibrary" in str(r.host) else "City of Wayne")
    x, y = P(r.lon, r.lat)
    s = site(r.town, r.county, x, y, "na")
    s["t"].append([r.title, yrs(int(r.a), int(r.b)), arch, r.pages if str(r.pages).isdigit() else "", 0, 0, r.host.split(".")[0]])
    cnt["na"] += 1
    cnt["na_" + arch] += 1

# ---- towns where local market reports were found
rp = {}
for (tk, s_), v in sites.items():
    if s_ == "na":
        continue
    k = sum(t[5] for t in v["t"])
    if not k:
        continue
    e = rp.setdefault(tk, {"n": v["n"], "x": v["x"], "y": v["y"], "k": 0, "by": {}})
    e["k"] += k; e["by"][s_] = e["by"].get(s_, 0) + k
order = {"ca": 0, "adv": 1, "unl": 2, "na": 3}
out = sorted(sites.values(), key=lambda v: (order[v["s"]], v["n"]))
for v in out:
    v["t"].sort(key=lambda t: (-t[5], -t[4], t[0]))
stats = {s: {"titles": sum(len(v["t"]) for v in out if v["s"] == s), "towns": sum(1 for v in out if v["s"] == s),
             "read": sum(t[4] for v in out if v["s"] == s for t in v["t"]),
             "rep": sum(t[5] for v in out if v["s"] == s for t in v["t"]),
             "titles_read": sum(1 for v in out if v["s"] == s for t in v["t"] if t[4]),
             "titles_rep": sum(1 for v in out if v["s"] == s for t in v["t"] if t[5])} for s in order}
for s in ("adv", "unl"):
    stats[s]["dl"] = sum(t[3] for v in out if v["s"] == s for t in v["t"])
stats["rep_towns"] = len(rp); stats["rep_issues"] = sum(e["k"] for e in rp.values())
stats["notes"] = dict(cnt)
D["ov"] = {"sites": out, "rep": sorted(rp.values(), key=lambda e: -e["k"]), "stats": stats}
json.dump(D, open(S + "/site/data.json", "w"), separators=(",", ":"), allow_nan=False)
print(json.dumps(stats, indent=1))
