"""Write <work>/site/data.json for one state: towns, CA papers with year-by-year holdings/reads/home-town reports,
usable home-town price series. Run after geo.py and extract.py; then rail.py, then nonca.py. Usage: build.py --state NE"""
import sys, os, json, re, collections, math
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse, ntown, ROOT
cfg = parse(__doc__); S = cfg["S"]; ST = cfg["name"]; st = cfg["st"].lower()
import pandas as pd, numpy as np
sys.path.insert(0, ROOT + "/scripts/markets")
import commodities as C
Y0, Y1 = 1870, 1922
import subprocess, os
def _built(ref):
    return subprocess.run(["git", "-C", S + "/q", "log", "-1", "--format=%cd (queue-state commit %h)", "--date=format-local:%Y-%m-%d %H:%M UTC", ref],
                          capture_output=True, text=True, env={**os.environ, "TZ": "UTC"}).stdout.strip()
BUILT = _built("queue-state") or _built("HEAD")     # <work>/q may be a detached (worktree) checkout of queue-state
NY = Y1 - Y0 + 1
geo = json.load(open(S + "/data/geo.json"))
def proj(lon, lat):
    return round((lon - geo["x0"]) * geo["k"], 1), round((geo["y1"] - lat) * geo["s"], 1)

t = pd.read_csv(ROOT + "/data/raw/ca_titles.csv", dtype=str)
t = t[t.state == ST].copy()
fx = pd.read_csv(ROOT + "/data/ref/ca_title_coord_fixes.csv", dtype=str)
for _, f in fx[fx.state == ST].iterrows():
    t.loc[t.lccn == f.lccn, ["lat", "lon"]] = [f.lat, f.lon]
t["lat"] = t.lat.astype(float); t["lon"] = t.lon.astype(float)
# titles filed under this state that belong elsewhere (e.g. "(Julesburg, Colo.)", "(Rugby, N.D.)"): a place qualifier
# naming another state, unless the coordinate fixes placed the title here; and anything off the page
X0, X1, Y0b, Y1b = cfg["bbox"]
qual = t.title.str.extract(r"\(([^()]*)\)\s*(?:\d{4}-[\d?]{4}|\d{4}-Current)?\s*$")[0].fillna("")
other = (qual != "") & ~qual.str.contains(cfg["title_tag"]) & ~t.lccn.isin(fx.lccn)
off = ~(t.lon.between(X0, X1) & t.lat.between(Y0b, Y1b))
for r in t[other | off].itertuples():
    print("left out (filed under", ST + "):", r.lccn, r.title, file=sys.stderr)
t = t[~(other | off)].copy()
h = pd.read_csv(ROOT + "/data/raw/ca_title_year_issues_1850_1922.csv", dtype={"lccn": str})
h = h[h.lccn.isin(t.lccn) & h.year.between(Y0, Y1)]
t["src"] = "ca"; t["host"] = ""
# papers read from newspaper sites outside CA (Advantage county archives "adv<pub_id>", UNL Nebraska Newspapers
# "unl<lccn>"): data/portal/reading_titles.csv (main; town, county, coordinates of every portal paper in the reading
# queue). "Held" for them = issues downloaded and queued from the site (the portal index in queue-state).
_pt = ROOT + "/data/portal/reading_titles.csv"
ptl = pd.read_csv(_pt, dtype=str) if os.path.exists(_pt) else pd.DataFrame(columns=["lccn", "state"])
ptl = ptl[ptl.state == ST].copy()
if len(ptl):
    _src = json.load(open(S + "/q/tasks/sources/markets_portal.json"))
    ix = pd.read_csv(S + "/q/" + _src["index"], sep="\t", dtype=str, usecols=["date", "lccn"])
    ix["year"] = ix.date.str[:4].astype(int)
    ix = ix[ix.lccn.isin(ptl.lccn) & ix.year.between(Y0, Y1)]
    h = pd.concat([h, ix.groupby(["lccn", "year"]).size().rename("n_issues").reset_index()], ignore_index=True)
    def _yr(a, b):
        a, b = str(a)[:4], str(b)[:4]
        return f"{a}-{b}" if a[:1].isdigit() and b[:1].isdigit() else ""
    ptl = pd.DataFrame({"lccn": ptl.lccn, "title": [f"{ti} ({c.title()}, Neb.) {_yr(a, b)}".strip() for ti, c, a, b in
                                                 zip(ptl.title, ptl.city, ptl.first_issue, ptl.last_issue)],
                       "city": ptl.city.str.title(), "county": ptl.county.str.title(), "lat": ptl.lat.astype(float),
                       "lon": ptl.lon.astype(float), "src": ptl.site, "host": ptl.host.fillna("").str.split(".").str[0]})
    print("portal papers", len(ptl), ptl.src.value_counts().to_dict(), "issues downloaded 1870-1922", len(ix), file=sys.stderr)

done = [l.strip() for l in open(S + "/data/done_ml.txt")]
facts = json.load(open(S + f"/data/{st}_facts.json"))
KS = set(t.lccn) | set(ptl.lccn)
rx = re.compile(r"ML_(\w+?)_(\d{4})(\d{2})(\d{2})e(\d+)(_R)?$")
read = collections.defaultdict(set)   # (lccn, year) -> issues
for d in done:
    m = rx.match(d)
    if not m or m.group(1) not in KS:
        continue
    base = d[:-2] if d.endswith("_R") else d
    read[(m.group(1), int(m.group(2)))].add(base)
local = collections.defaultdict(set)
for tid, f in facts.items():
    m = rx.match(tid)
    if m and f["local"]:
        local[(m.group(1), int(m.group(2)))].add(tid[:-2] if tid.endswith("_R") else tid)

# ---- rows
r = pd.read_csv(S + f"/data/{st}_rows.csv.gz", dtype={"lccn": str}, low_memory=False)
# home-tier issues: an issue whose first reading has at least one row from a report placed in the paper's own town
hrow = r[(r.reading == "first") & (r.place_tier == "home")]
home = collections.defaultdict(set)
for l, iss in hrow[["lccn", "issue"]].drop_duplicates().itertuples(index=False):
    home[(l, int(iss.split("_")[2][:4]))].add(iss)
r = r[(r.reading == "first") & (r.place_tier == "home") & r["product"].notna() & r.usd.notna()].copy()
r["year"] = r.date.str[:4].astype(int)
r = r[r.year.between(Y0, Y1)]
n_home = len(r)
quotes = r.groupby(["lccn", "year"]).size().to_dict()
# panel repairs
p = pd.read_parquet(S + "/data/rows.parquet", columns=["task_id", "report", "row", "price_text", "repair_type", "repair_confidence",
                    "repaired_value", "repaired_unit", "in_band", "in_scope", "ref_ext", "paper_state"])
p = p[p.paper_state == ST]
r = r.merge(p.drop(columns="paper_state"), on=["task_id", "report", "row", "price_text"], how="left", indicator=True)
r["in_panel"] = r._merge == "both"
stc = collections.Counter()
stc["home_priced"] = len(r); stc["in_panel"] = int(r.in_panel.sum())
drop = r.price_flag.isin(["guessed", "illegible", "unparsed", "no_price"]) | r.price_check.isin(["high", "low"])
stc["drop_flag"] = int(drop.sum())
lowrep = r.repair_confidence.isin(["low", "inferred"])
stc["drop_low_repair"] = int((lowrep & ~drop).sum()); drop |= lowrep
hirep = r.repair_confidence.isin(["high", "medium"]) & r.repaired_value.notna()
r.loc[hirep, "usd"] = r.loc[hirep, "repaired_value"]; r.loc[hirep, "unit"] = r.loc[hirep, "repaired_unit"]; r.loc[hirep, "unit_qty"] = 1
stc["repaired_used"] = int((hirep & ~drop).sum())
oob = r.in_panel & (r.in_band == False) & r.repair_confidence.isna() & r.ref_ext.notna()
stc["drop_out_of_band"] = int((oob & ~drop).sum()); drop |= oob
r = r[~drop].copy()
r["unit_qty"] = pd.to_numeric(r.unit_qty, errors="coerce").fillna(1).replace(0, 1)
r["val"] = r.usd / r.unit_qty
r["side"] = np.where(r.price_side == "sell", "store", "")
# unit harmonisation: each product+side to its dominant unit
key_unit = r.groupby(["product", "side"]).unit.agg(lambda s: s.value_counts().index[0]).to_dict()
def conv(row):
    tu = key_unit[(row["product"], row["side"])]
    if row["unit"] == tu: return row["val"], tu
    a, b = C.lb_per_unit(row["unit"], row["product"]), C.lb_per_unit(tu, row["product"])
    if a and b: return row["val"] * b / a, tu
    return row["val"], row["unit"]
cv = r.apply(conv, axis=1, result_type="expand"); r["val"] = cv[0]; r["unit"] = cv[1]
r["key"] = r["product"] + "|" + r.unit + "|" + r.side
# outlier screen for rows the panel never checked (and all): vs the state product-unit-year median
r["ym"] = (r.year - Y0) * 12 + r.date.str[5:7].astype(int) - 1
med = r.groupby(["key", "year"]).val.transform("median")
out = (r.val > med * 2.5) | (r.val < med / 2.5)
stc["drop_outlier"] = int(out.sum()); stc["drop_outlier_not_in_panel"] = int((out & ~r.in_panel).sum())
r = r[~out]
stc["kept"] = len(r)

# ---- towns
t["c1"] = t.city.str.split(";").str[0].str.title()
t["co"] = t.county.fillna("").str.split(";").str[0].str.title()
t["pt"] = list(zip(t.lat.round(3), t.lon.round(3)))
towns = []; paper_town = {}
for pt, g in t.groupby("pt"):
    name = g.c1.value_counts().index[0]
    x, y = proj(pt[1], pt[0])
    towns.append({"n": name, "co": g.co.iloc[0], "x": x, "y": y, "lat": pt[0], "lon": pt[1], "p": []})
towns.sort(key=lambda d: d["n"])
for i, tw in enumerate(towns):
    for l in t[t.pt == (tw["lat"], tw["lon"])].lccn:
        paper_town[l] = i
n_ca_towns = len(towns)
for q_ in ptl.itertuples():
    k = ntown(q_.city)
    hit = [i for i, tw in enumerate(towns) if ntown(tw["n"]) == k and abs(tw["lat"] - q_.lat) < 0.25 and abs(tw["lon"] - q_.lon) < 0.3]
    if hit:
        paper_town[q_.lccn] = hit[0]
        continue
    x, y = proj(q_.lon, q_.lat)
    towns.append({"n": q_.city, "co": q_.county, "x": x, "y": y, "lat": round(q_.lat, 3), "lon": round(q_.lon, 3), "p": []})
    paper_town[q_.lccn] = len(towns) - 1
print("portal papers in CA towns", sum(1 for l in ptl.lccn if paper_town[l] < n_ca_towns), "; new portal towns",
      len(towns) - n_ca_towns, file=sys.stderr)
t = pd.concat([t, ptl], ignore_index=True)
hy = h.groupby(["lccn", "year"]).n_issues.sum().to_dict()
# decade era status: o = local market found, n = issues read and none found, "" = not read
papers = []
OLD_ON, NEW_ON, SCAT, FLIP = [0], [0], [0], [0]
for _, row in t.sort_values("title").iterrows():
    l = row.lccn
    yrs = []
    for y in range(Y0, Y1 + 1):
        rd, hm, lo = len(read.get((l, y), ())), len(home.get((l, y), ())), len(local.get((l, y), ()))
        strong = hm >= 1 and (hm >= 2 or (rd and hm / rd >= 0.10))
        st_ = 2 if strong else (1 if (lo or hm) else 0)
        OLD_ON[0] += bool(lo or quotes.get((l, y))); NEW_ON[0] += strong; SCAT[0] += st_ == 1
        if (lo or quotes.get((l, y))) and not strong: FLIP[0] += 1
        a = [int(hy.get((l, y), 0)), rd, hm, int(quotes.get((l, y), 0)), st_]
        yrs.append(a if any(a) else 0)
    era = {}
    for dec in range(1870, 1930, 10):
        rd = sum(len(read.get((l, y), ())) for y in range(dec, dec + 10))
        ss = [yrs[y - Y0][4] if yrs[y - Y0] else 0 for y in range(dec, min(dec + 10, Y1 + 1))]
        era[dec] = "o" if 2 in ss else "s" if 1 in ss else ("n" if rd else "")
    m = re.match(r"(.*?)\s*\(([^)]*)\)\s*(\d{4}-\d{4})?", row.title)
    pp = {"l": l, "t": m.group(1) if m else row.title, "pl": m.group(2) if m else "", "yr": (m.group(3) or "") if m else "",
          "town": paper_town[l], "y": yrs, "e": "".join(era[d] or "-" for d in range(1870, 1930, 10))}
    if row.src != "ca":     # Advantage ("adv", with the archive's host) or UNL ("unl"); CA papers carry no src
        pp["src"] = row.src
        if row.host and row.src == "adv": pp["h"] = row.host
    papers.append(pp)
for i, pp in enumerate(papers):
    towns[pp["town"]]["p"].append(i)
for tw in towns:
    del tw["lat"], tw["lon"]
st_flip = {"on_before": OLD_ON[0], "on_after": NEW_ON[0], "scattered": SCAT[0], "flipped_off": FLIP[0]}
print("paper-years", st_flip)
towns_used = [tw for tw in towns if tw["p"]]

# ---- series: monthly median per town x key
LABEL = {"hogs_live": "Hogs (live)", "flour_wheat": "Flour", "chickens": "Chickens", "chickens_spring": "Spring chickens"}
r["town"] = r.lccn.map(paper_town)
ser = r.groupby(["town", "key", "ym"]).val.median().reset_index()
kcount = r.groupby("key").size()
keys = [k for k in kcount.sort_values(ascending=False).index if kcount[k] >= 400]
kidx = {k: i for i, k in enumerate(keys)}
def lab(k):
    pr, u, sd = k.split("|")
    s = LABEL.get(pr, pr.replace("_", " ").capitalize())
    return s + (" (store price)" if sd else "")
comm = [{"k": k, "n": lab(k), "u": k.split("|")[1], "q": int(kcount[k])} for k in keys]
def sig(v):
    return float(f"{v:.3g}")
TS = {}
for (tw, k), g in ser[ser.key.isin(kidx)].groupby(["town", "key"]):
    TS.setdefault(str(int(tw)), {})[kidx[k]] = [v for ym, val in zip(g.ym, g.val) for v in (int(ym), sig(val))]
# statewide: median over towns of town monthly medians
KM = {}
for k, g in ser[ser.key.isin(kidx)].groupby("key"):
    m = g.groupby("ym").val.median()
    KM[kidx[k]] = [v for ym, val in m.items() for v in (int(ym), sig(val))]
tq = r.groupby("town").size().to_dict()
for i, tw in enumerate(towns):
    tw["q"] = int(tq.get(i, 0))
D = {"y0": Y0, "y1": Y1, "w": geo["w"], "h": geo["h"], "counties": [[c["n"], c["d"]] for c in geo["counties"]], "state": geo["state"],
     "towns": towns, "papers": papers, "comm": comm, "ts": TS, "km": KM, "stats": {**stc, **st_flip}, "built": BUILT, "stname": ST, "st": cfg["st"]}
json.dump(D, open(S + "/site/data.json", "w"), separators=(",", ":"), allow_nan=False)
print(json.dumps(stc), "home quotes", n_home)
for s_ in ("ca", "adv", "unl"):
    ps = [pp for pp in papers if pp.get("src", "ca") == s_]
    if ps:
        print(s_, "papers", len(ps), "issues held", sum(v[0] for pp in ps for v in pp["y"] if v), "read", sum(v[1] for pp in ps for v in pp["y"] if v),
              "home-town", sum(v[2] for pp in ps for v in pp["y"] if v), "quotes kept", int(r.lccn.isin({pp["l"] for pp in ps}).sum()))
print("papers", len(papers), "with holdings 1870-1922", sum(1 for pp in papers if any(a and a[0] for a in pp["y"])), "towns", len(towns))
print("towns with quotes", sum(1 for tw in towns if tw["q"]), "keys", len(keys))
print([(c["n"], c["u"], c["q"]) for c in comm])
