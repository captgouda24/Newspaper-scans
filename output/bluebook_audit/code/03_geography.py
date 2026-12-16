"""Is the Blue Book transcription a usable road network? Geocoding, road vs straight-line distance, connectivity,
stability across editions, surface field.

Usage (repo root): python3 output/bluebook_audit/code/03_geography.py data/maps/bluebook_audit
Inputs: routes.csv.gz / places.csv.gz from 01_assemble.py; data/national/gazetteer_gnis_us.csv.gz (+ variants);
city_directory_inventory/interim/census_places.csv.
Uses FIRST readings only (replicates are for agreement). Routes printed twice because two shards overlap are
de-duplicated (same volume, route number, origin, destination, total).

Geocoding: every place name is normalised and matched to GNIS populated places (official or variant names). The
candidate states of a route are the states printed in its header (else in the task's headers). A Viterbi pass along
the route picks, for each place, the candidate that best fits (a) the states (0 in the route's states, 1 in the
task's, 3 elsewhere) and (b) the printed road miles to the previous matched place (straight line must not exceed
road x 1.05 + 1 mi, and road should not exceed 3.5 x straight line + 3). Because (b) favours plausible candidates,
road/straight-line ratios are reported separately for edges whose two ends have ONE GNIS candidate in the whole US
(no choice was made, so no selection bias)."""
import csv, gzip, json, math, os, re, sys, collections
import numpy as np, pandas as pd

D = sys.argv[1]
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import norm, ALIASES

ST = {"n. y.": "NY", "n.y.": "NY", "l. i.": "NY", "pa.": "PA", "penna.": "PA", "mass.": "MA", "ill.": "IL", "ind.": "IN",
      "o.": "OH", "ohio": "OH", "mich.": "MI", "mich": "MI", "me.": "ME", "wis.": "WI", "vt.": "VT", "conn.": "CT", "ct.": "CT",
      "n. h.": "NH", "n.h.": "NH", "n. j.": "NJ", "n.j.": "NJ", "cal.": "CA", "calif.": "CA", "va.": "VA", "ky.": "KY",
      "fla.": "FL", "md.": "MD", "ore.": "OR", "wash.": "WA", "ga.": "GA", "mont.": "MT", "ia.": "IA", "iowa": "IA",
      "r. i.": "RI", "n. c.": "NC", "colo.": "CO", "w. va.": "WV", "mo.": "MO", "ala.": "AL", "tenn.": "TN", "wyo.": "WY",
      "neb.": "NE", "nebr.": "NE", "s. d.": "SD", "s.d.": "SD", "kan.": "KS", "kans.": "KS", "miss.": "MS", "tex.": "TX",
      "texas": "TX", "minn.": "MN", "n. m.": "NM", "utah": "UT", "d. c.": "DC", "s. c.": "SC", "ida.": "ID",
      "idaho": "ID", "ariz.": "AZ", "n. d.": "ND", "nev.": "NV", "la.": "LA", "del.": "DE", "okla.": "OK", "ark.": "AR",
      "va.-tenn.": "VA,TN", "tenn.-va.": "TN,VA"}
CANADA = {"ont.", "n. s.", "p. q.", "n. b.", "b. c.", "c. b.", "alberta", "alta.", "man.", "sask.", "que.", "can.",
          "c. b. i.", "p. e. i.", "n.s.", "n.b."}


def header_states(s):
    if not isinstance(s, str):
        return set(), False
    m = re.search(r",\s*([^,]+)$", s)
    if not m:
        return set(), False
    t = m.group(1).strip().lower()
    if t in CANADA:
        return set(), True
    return set(ST.get(t, "").split(",")) - {""}, False


# ------------------------------------------------------------------ non-place / cleaning
NONPLACE = [("station", r"\bsta\b\.?|\bstation\b|\bdepot\b|\bsiding\b"),
            ("corner/fork/junction", r"\bcor\b\.?|\bcorners?\b|\bforks?\b|\bjct\b\.?|\bjunction\b|\bcross ?roads?\b|\b4-cor"),
            ("bridge/ferry/crossing", r"\bbridge\b|\bferry\b|\bcrossing\b|\bford\b|\bwharf\b|\blanding\b|\bdock\b"),
            ("pavement/road feature", r"\bpavement\b|\bend of\b|\btoll ?gate\b|\bgate\b|\bsummit\b|\bpass\b|\bhill\b|\bgrade\b"),
            ("farm/ranch/house/hotel", r"\bfarm\b|\branch\b|\bhouse\b|\bhotel\b|\binn\b|\bstore\b|\btavern\b|\broad-?house\b"),
            ("church/school/cemetery", r"\bchurch\b|\bschool\b|\bcemetery\b|\bmonument\b"),
            ("water/park/camp", r"\blake\b|\briver\b|\bcreek\b|\bpark\b|\bcamp\b|\bbeach\b|\bfalls\b|\bspring\b|\bmine\b|\bmills?\b"),
            ("street/square", r"\bst\b\.?$|\bstreet\b|\bave\b|\bavenue\b|\bsq\b\.?|\bsquare\b|\bboulevard\b|\bblvd\b")]


def clean(name):
    s = re.sub(r"\(.*?\)", " ", str(name))
    s = re.sub(r"\bP\.\s?O\.?", " ", s)
    s = re.sub(r",.*$", "", s)                          # ", Ia." and anything after a comma
    s = re.sub(r"\b(Village of|City of|Town of|Borough of|thru|through|via|near|at)\b", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def nonplace_kind(name):
    t = str(name).lower()
    for k, rx in NONPLACE:
        if re.search(rx, t):
            return k
    return ""


# ------------------------------------------------------------------ gazetteer
g = pd.read_csv("data/national/gazetteer_gnis_us.csv.gz")
v = pd.read_csv("data/national/gazetteer_gnis_variants.csv.gz")
g["key"] = g.name.map(norm)
gid = g.set_index("gnis_id")
vv = v.merge(g[["gnis_id", "state", "lat", "lon"]], on="gnis_id")
vv["key"] = vv.variant.map(norm)
cand = collections.defaultdict(dict)       # key -> {gnis_id: (state, lat, lon, how)}
for r in g.itertuples():
    cand[r.key][r.gnis_id] = (r.state, r.lat, r.lon, "gnis")
for r in vv.itertuples():
    cand[r.key].setdefault(r.gnis_id, (r.state, r.lat, r.lon, "variant"))
# plural/singular fallback ("York Spring" ~ "York Springs")
def lookup(k):
    k = ALIASES.get(k, k)
    c = cand.get(k)
    if not c and k.endswith("s"):
        c = cand.get(k[:-1])
    if not c:
        c = cand.get(k + "s")
    return c or {}

cp = pd.read_csv("city_directory_inventory/interim/census_places.csv")
cp["key"] = cp.place.map(lambda s: norm(str(s)))
census_keys = set(zip(cp.state, cp.key))
census_states = set(cp.state)

# ------------------------------------------------------------------ inputs (first readings, de-duplicated)
R = pd.read_csv(f"{D}/routes.csv.gz")
P = pd.read_csv(f"{D}/places.csv.gz")
R = R[R.replicate == 0].copy()
P = P[P.replicate == 0].copy()
R["okey"] = R.origin.map(lambda s: norm(clean(s)) if isinstance(s, str) else "")
R["dkey"] = R.destination.map(lambda s: norm(clean(s)) if isinstance(s, str) else "")
R["dupkey"] = list(zip(R.archive_id, R.route.astype(str), R.okey, R.dkey, R.total_mi.fillna(-1)))
R = R.sort_values(["dupkey", "n_places"], ascending=[True, False])
dup_mask = R.duplicated("dupkey", keep="first")
dups = R[dup_mask]
R = R[~dup_mask]
P = P[P.route_uid.isin(set(R.route_uid))]
stats = {"routes_first_readings": int(len(R) + len(dups)), "routes_duplicate_across_shards": int(len(dups)),
         "routes_used": int(len(R)), "places_used": int(len(P))}
# same route number twice in one volume with different header (two routes "12", or a misread)
stats["route_numbers_repeated_in_volume_diff_header"] = int(
    R[R.route.notna() & (R.route.astype(str) != "")].groupby(["archive_id", R.route.astype(str)]).size().gt(1).sum())

# states per route and per task
R["hs"], R["canada"] = zip(*[(header_states(o)[0] | header_states(d)[0], header_states(o)[1] or header_states(d)[1])
                              for o, d in zip(R.origin, R.destination)])
task_states = R.groupby("task_id").hs.agg(lambda x: set().union(*x)).to_dict()
route_info = R.set_index("route_uid")[["hs", "canada", "task_id", "year", "archive_id", "volume", "route",
                                        "total_mi", "surface", "origin", "destination", "region"]].to_dict("index")

# ------------------------------------------------------------------ geocode by route (Viterbi)
def hav(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def trans_cost(C, Rd):
    """C: straight-line miles (matrix), Rd: printed road miles (scalar or nan)."""
    if Rd is None or not np.isfinite(Rd):
        return np.where(C > 60, (C - 60) / 5, 0.0)
    over = np.maximum(0, C - (Rd * 1.05 + 1.0)) / 2.0
    under = np.maximum(0, Rd - (3.5 * C + 3.0)) / 5.0
    return np.minimum(over + under, 50)


out_rows = []
P = P.sort_values(["route_uid", "seq"])
P["clean"] = P.name.map(clean)
P["key"] = P.clean.map(norm)
P["nonplace"] = P.name.map(nonplace_kind)
for ruid, grp in P.groupby("route_uid", sort=False):
    info = route_info[ruid]
    S1, S2 = info["hs"], task_states.get(info["task_id"], set())
    rows = grp.to_dict("records")
    steps = []                                   # (row index, candidates arrays)
    for i, p in enumerate(rows):
        c = lookup(p["key"]) if p["key"] else {}
        p["n_cand_us"] = len(c)
        p["n_cand_s"] = sum(1 for x in c.values() if x[0] in (S1 or S2))
        if not c:
            continue
        ids = list(c)[:200]
        st = [c[k][0] for k in ids]
        em = np.array([0.0 if s in S1 else (1.0 if s in S2 else 3.0) for s in st])
        if not S1 and not S2:
            em[:] = 0.0
        steps.append((i, np.array(ids), np.array([c[k][1] for k in ids]), np.array([c[k][2] for k in ids]), em,
                      [c[k][3] for k in ids], st))
    if steps:
        cost = steps[0][4].copy(); back = []
        for t in range(1, len(steps)):
            i0, i1 = steps[t - 1][0], steps[t][0]
            m0, m1 = rows[i0]["mi"], rows[i1]["mi"]
            Rd = (m1 - m0) if (pd.notna(m0) and pd.notna(m1) and m1 >= m0) else float("nan")
            C = hav(steps[t - 1][2][:, None], steps[t - 1][3][:, None], steps[t][2][None, :], steps[t][3][None, :])
            tot = cost[:, None] + trans_cost(C, Rd)
            bi = tot.argmin(0)
            cost = tot[bi, np.arange(tot.shape[1])] + steps[t][4]
            back.append(bi)
        k = int(cost.argmin())
        choice = [0] * len(steps)
        choice[-1] = k
        for t in range(len(steps) - 1, 0, -1):
            k = int(back[t - 1][k]); choice[t - 1] = k
        for (i, ids, la, lo, em, how, st), k in zip(steps, choice):
            rows[i].update(gnis_id=int(ids[k]), lat=float(la[k]), lon=float(lo[k]), gstate=st[k], how=how[k],
                           state_fit=float(em[k]))
        # reject a geocode that is impossible against BOTH its geocoded neighbours (straight line > 1.25 x printed
        # road miles + 2): a same-name place elsewhere (often the true place is not in GNIS: Canada, a corner, a
        # hotel). Repeat until nothing changes. Ends of a route need only their one neighbour to be impossible.
        def impossible(a, b):
            if pd.isna(a["mi"]) or pd.isna(b["mi"]):
                return False
            rd = abs(b["mi"] - a["mi"])
            return float(hav(a["lat"], a["lon"], b["lat"], b["lon"])) > 1.25 * rd + 2.0
        while True:
            idx = [i for i, p in enumerate(rows) if p.get("gnis_id") is not None]
            drop = []
            for j, i in enumerate(idx):
                nb = [rows[idx[j - 1]]] if j > 0 else []
                nb += [rows[idx[j + 1]]] if j + 1 < len(idx) else []
                if nb and all(impossible(rows[i], q) for q in nb) and (len(nb) == 2 or len(idx) <= 2 or True):
                    drop.append(i)
            if not drop or len(idx) <= 1:
                break
            # drop the worst one first (largest straight-line excess), then re-check
            def excess(i):
                j = idx.index(i)
                nb = [rows[idx[j - 1]]] if j > 0 else []
                nb += [rows[idx[j + 1]]] if j + 1 < len(idx) else []
                return min(float(hav(rows[i]["lat"], rows[i]["lon"], q["lat"], q["lon"])) - 1.25 * abs((q["mi"] or 0) - (rows[i]["mi"] or 0))
                           for q in nb)
            w = max(drop, key=excess)
            rows[w].update(gnis_id=None, lat=None, lon=None, gstate=None, how="rejected", state_fit=None)
    for p in rows:
        out_rows.append(dict(route_uid=ruid, task_id=p["task_id"], seq=p["seq"], name=p["name"], clean=p["clean"],
                             key=p["key"], mi=p["mi"], note=p["note"], year=p["year"], archive_id=p["archive_id"],
                             nonplace=p["nonplace"], canada=int(info["canada"]),
                             n_cand_us=p.get("n_cand_us", 0), n_cand_s=p.get("n_cand_s", 0),
                             gnis_id=p.get("gnis_id"), lat=p.get("lat"), lon=p.get("lon"), gstate=p.get("gstate"),
                             how=p.get("how"), state_fit=p.get("state_fit"),
                             in_census_list=int((p.get("gstate"), p["key"]) in census_keys) if p.get("gstate") in census_states else ""))
G = pd.DataFrame(out_rows)
G.to_csv(f"{D}/places_geocoded.csv.gz", index=False)

# ------------------------------------------------------------------ name statistics
names = G[G.canada == 0]
stats["place_instances_us"] = int(len(names))
stats["place_instances_canada_routes"] = int((G.canada == 1).sum())
stats["distinct_names_raw"] = int(G.name.nunique())
stats["distinct_names_normalised"] = int(G.key.nunique())
stats["distinct_gnis_places_matched"] = int(G.gnis_id.nunique())
dn = names.groupby("key").agg(n=("name", "size"), cand=("n_cand_us", "max"), matched=("gnis_id", lambda x: x.notna().any()),
                              nonplace=("nonplace", "first"))
stats["distinct_keys_us"] = int(len(dn))
stats["distinct_keys_matched"] = int(dn.matched.sum())
stats["distinct_keys_unique_in_us"] = int((dn.cand == 1).sum())
stats["distinct_keys_ambiguous_in_us"] = int((dn.cand > 1).sum())
stats["distinct_keys_unmatched"] = int((~dn.matched).sum())
stats["distinct_keys_unmatched_nonplace_pattern"] = int(((~dn.matched) & (dn.nonplace != "")).sum())
stats["instances_matched_share"] = round(float(names.gnis_id.notna().mean()), 4)
stats["instances_geocode_rejected"] = int((G.how == "rejected").sum())
stats["instances_geocode_rejected_us_routes"] = int((names.how == "rejected").sum())
stats["instances_unmatched_by_kind"] = names[names.gnis_id.isna()].nonplace.replace("", "(no pattern: likely place)").value_counts().to_dict()
stats["instances_matched_but_nonplace_pattern"] = names[names.gnis_id.notna() & (names.nonplace != "")].nonplace.value_counts().to_dict()
stats["instances_state_fit"] = names.state_fit.value_counts(dropna=False).rename(lambda x: str(x)).to_dict()
foc = names[names.gstate.isin(census_states)]
stats["census_list_states"] = sorted(census_states)
stats["census_list_match_share_of_gnis_matched_in_those_states"] = round(float((foc.in_census_list == 1).mean()), 4) if len(foc) else None
um = names[names.gnis_id.isna()].groupby("clean").size().sort_values(ascending=False)
um.head(300).to_csv(f"{D}/unmatched_top_names.csv", header=["n"])
mbyvol = names.groupby(["year", "archive_id"]).gnis_id.apply(lambda x: round(x.notna().mean(), 3)).reset_index(name="match_share")
mbyvol.to_csv(f"{D}/match_by_volume.csv", index=False)

# ------------------------------------------------------------------ edges: road vs straight line
E = []
for ruid, grp in G[G.gnis_id.notna()].groupby("route_uid", sort=False):
    pts = grp.sort_values("seq").to_dict("records")
    for a, b in zip(pts, pts[1:]):
        if a["gnis_id"] == b["gnis_id"]:
            continue
        rd = (b["mi"] - a["mi"]) if pd.notna(a["mi"]) and pd.notna(b["mi"]) else np.nan
        cr = float(hav(a["lat"], a["lon"], b["lat"], b["lon"]))
        E.append(dict(route_uid=ruid, year=a["year"], archive_id=a["archive_id"], a_name=a["clean"], b_name=b["clean"],
                      a=int(a["gnis_id"]), b=int(b["gnis_id"]), a_state=a["gstate"], b_state=b["gstate"],
                      road_mi=rd, crow_mi=round(cr, 2), ratio=(rd / cr if cr > 0.3 and pd.notna(rd) else np.nan),
                      unique=int(a["n_cand_us"] == 1 and b["n_cand_us"] == 1),
                      gap=int(b["seq"] - a["seq"] - 1), a_note=a["note"], b_note=b["note"]))
E = pd.DataFrame(E)
E.to_csv(f"{D}/edges.csv.gz", index=False)


def ratio_stats(e):
    e = e[e.ratio.notna() & (e.crow_mi >= 3)]
    if not len(e):
        return {}
    q = e.ratio.quantile([.05, .25, .5, .75, .95]).round(3).to_dict()
    return dict(n=int(len(e)), median=q[.5], p05=q[.05], p25=q[.25], p75=q[.75], p95=q[.95],
                share_lt_0_8=round(float((e.ratio < 0.8).mean()), 4), share_lt_0_95=round(float((e.ratio < 0.95).mean()), 4),
                share_lt_1=round(float((e.ratio < 1).mean()), 4),
                share_gt_2=round(float((e.ratio > 2).mean()), 4), share_gt_3=round(float((e.ratio > 3).mean()), 4))


stats["ratio_all_edges"] = ratio_stats(E)
stats["ratio_unique_edges"] = ratio_stats(E[E.unique == 1])
stats["ratio_unique_edges_by_era"] = {lab: ratio_stats(E[(E.unique == 1) & E.year.between(lo, hi)])
                                      for lab, lo, hi in [("1910", 1900, 1910), ("1911-15", 1911, 1915), ("1916-20", 1916, 1920), ("1921-23", 1921, 1923)]}
stats["ratio_unique_edges_by_state_top"] = {s: ratio_stats(E[(E.unique == 1) & (E.a_state == s) & (E.b_state == s)])
                                            for s in E.a_state.value_counts().head(20).index}
bad = E[(E.crow_mi >= 3) & ((E.ratio < 0.95) | (E.ratio > 3))].copy()
bad["kind"] = np.where(bad.ratio < 0.95, "lt_0.95", "gt_3")
bad.sort_values("ratio").to_csv(f"{D}/edges_implausible.csv.gz", index=False)
stats["implausible_edges"] = dict(lt_0_95=int((bad.kind == "lt_0.95").sum()), gt_3=int((bad.kind == "gt_3").sum()),
                                  lt_0_95_unique=int(((bad.kind == "lt_0.95") & (bad.unique == 1)).sum()),
                                  gt_3_unique=int(((bad.kind == "gt_3") & (bad.unique == 1)).sum()),
                                  with_note=int((bad.a_note.notna() | bad.b_note.notna()).sum()))

# ------------------------------------------------------------------ network connectivity
class UF:
    def __init__(self):
        self.p = {}
    def f(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def u(self, a, b):
        self.p[self.f(a)] = self.f(b)


def comps(e, nodes_state=None):
    uf = UF()
    for a, b in zip(e.a, e.b):
        uf.u(a, b)
    roots = collections.Counter(uf.f(x) for x in list(uf.p))
    sizes = sorted(roots.values(), reverse=True)
    n = sum(sizes)
    return dict(nodes=n, edges=int(len(e)), components=len(sizes), giant=sizes[0] if sizes else 0,
                giant_share=round(sizes[0] / n, 3) if n else 0, second=sizes[1] if len(sizes) > 1 else 0,
                singleton_pairs=sum(1 for s in sizes if s <= 2))


good = E[(E.ratio.isna() & E.road_mi.isna()) | E.ratio.between(0.95, 3)]
net = {"all_years": comps(good)}
for y in sorted(good.year.unique()):
    net[f"year={int(y)}"] = comps(good[good.year == y])
for s in sorted(set(good.a_state) | set(good.b_state)):
    es = good[(good.a_state == s) & (good.b_state == s)]
    if len(es) >= 20:
        net[f"state={s}"] = comps(es)
stats["network"] = net
# state x year cells: nodes, edges, giant share
sy = []
for (y, s), es in good[good.a_state == good.b_state].groupby(["year", "a_state"]):
    c = comps(es); sy.append(dict(year=int(y), state=s, **c))
pd.DataFrame(sy).to_csv(f"{D}/network_state_year.csv", index=False)

# ------------------------------------------------------------------ stability across editions
E["pair"] = [tuple(sorted((a, b))) for a, b in zip(E.a, E.b)]
ey = E[E.road_mi.notna() & E.ratio.between(0.95, 3)].groupby(["pair", "year"]).road_mi.median().reset_index()
multi = ey.groupby("pair").year.nunique()
ey = ey[ey.pair.isin(multi[multi >= 2].index)].sort_values(["pair", "year"])
ch = []
for pair, gq in ey.groupby("pair"):
    vals = gq.road_mi.values; yrs = gq.year.values
    for i in range(1, len(vals)):
        ch.append(dict(pair=pair, y0=yrs[i - 1], y1=yrs[i], m0=vals[i - 1], m1=vals[i], d=vals[i] - vals[i - 1],
                       persists=(abs(vals[i + 1] - vals[i]) <= 0.3) if i + 1 < len(vals) else None,
                       reverts=(abs(vals[i + 1] - vals[i - 1]) <= 0.3) if i + 1 < len(vals) else None))
ch = pd.DataFrame(ch)
ch["absd"] = ch.d.abs(); ch["rel"] = ch.absd / ch[["m0", "m1"]].max(axis=1)
big = ch[(ch.absd > 0.5) & (ch.rel > 0.05)]
stats["stability_edges"] = dict(pairs_multi_year=int(ey.pair.nunique()), comparisons=int(len(ch)),
                                identical_within_0_1=round(float((ch.absd <= 0.1).mean()), 4),
                                within_0_5=round(float((ch.absd <= 0.5).mean()), 4),
                                changed_gt_5pct_and_0_5mi=int(len(big)),
                                changed_share=round(len(big) / max(1, len(ch)), 4),
                                changed_with_next_obs=int(big.persists.notna().sum()),
                                changed_persists=int((big.persists == True).sum()),
                                changed_reverts=int((big.reverts == True).sum()),
                                median_abs_change_when_changed=round(float(big.absd.median()), 2) if len(big) else None,
                                shorter_share_when_changed=round(float((big.d < 0).mean()), 3) if len(big) else None)
ch.assign(pair=ch.pair.astype(str)).to_csv(f"{D}/edge_changes_across_years.csv.gz", index=False)
# route totals: same origin and destination GNIS across years
ends = G[G.gnis_id.notna()].sort_values("seq").groupby("route_uid").agg(o=("gnis_id", "first"), d=("gnis_id", "last"),
                                                                         o_seq=("seq", "first"))
RT = R.set_index("route_uid").join(ends, how="inner")
RT = RT[(RT.o_seq == 0) & RT.total_mi.notna() & (RT.o != RT.d)]
RT["od"] = list(zip(RT.o.astype(int), RT.d.astype(int)))
ty = RT.groupby(["od", "year"]).total_mi.median().reset_index()
m2 = ty.groupby("od").year.nunique()
ty = ty[ty.od.isin(m2[m2 >= 2].index)].sort_values(["od", "year"])
tc = []
for od, gq in ty.groupby("od"):
    v_ = gq.total_mi.values
    for i in range(1, len(v_)):
        tc.append(abs(v_[i] - v_[i - 1]) / max(v_[i], v_[i - 1]))
tc = np.array(tc)
stats["stability_route_totals"] = dict(od_pairs_multi_year=int(ty.od.nunique()), comparisons=int(len(tc)),
                                       within_1pct=round(float((tc <= 0.01).mean()), 4) if len(tc) else None,
                                       within_5pct=round(float((tc <= 0.05).mean()), 4) if len(tc) else None,
                                       over_10pct=round(float((tc > 0.10).mean()), 4) if len(tc) else None)

# ------------------------------------------------------------------ surface field
def sclass(t):
    t = str(t).lower()
    if not t.strip() or t == "nan":
        return "empty"
    hits = [k for k, rx in [("concrete", r"concrete"), ("brick", r"brick"), ("asphalt/bitumen", r"asphalt|bitumin|tarvia"),
                            ("macadam/stone", r"macadam|stone|pike|telford"), ("gravel", r"gravel|chert|shale"),
                            ("dirt/clay/sand", r"dirt|clay|sand|earth|natural road|loam|gumbo"),
                            ("improved/state road", r"improved|state road|state highway|good road")] if re.search(rx, t)]
    return "+".join(hits) if hits else "unclassified"


R["sclass"] = R.surface.map(sclass)
R["s_any"] = R.sclass.map(lambda s: s not in ("empty", "unclassified"))
stats["surface"] = dict(routes=int(len(R)), empty=round(float((R.sclass == "empty").mean()), 4),
                        unclassified=round(float((R.sclass == "unclassified").mean()), 4),
                        classified=round(float(R.s_any.mean()), 4),
                        mixed_classes=round(float(R.sclass.str.contains(r"\+").mean()), 4),
                        by_year={int(y): round(float(x.s_any.mean()), 3) for y, x in R.groupby("year")},
                        median_words=float(R.surface.fillna("").str.split().str.len().median()))
surf_vocab = collections.Counter()
for s in R.sclass:
    for k in s.split("+"):
        surf_vocab[k] += 1
stats["surface"]["class_mentions"] = dict(surf_vocab.most_common())
# replicate agreement on surface text
RA = pd.read_csv(f"{D}/routes.csv.gz")
reps = RA[RA.replicate == 1]
base = RA[RA.replicate == 0]
mm = reps.merge(base, left_on=["base_id", "route", "origin"], right_on=["base_id", "route", "origin"], suffixes=("_r", "_b"))
if len(mm):
    import difflib
    sim = [difflib.SequenceMatcher(None, str(a), str(b)).ratio() for a, b in zip(mm.surface_r, mm.surface_b)]
    stats["surface"]["replicate_pairs"] = int(len(mm))
    stats["surface"]["replicate_text_similarity_median"] = round(float(np.median(sim)), 3)
    stats["surface"]["replicate_text_identical"] = round(float(np.mean([s >= 0.999 for s in sim])), 3)
    stats["surface"]["replicate_class_agree"] = round(float(np.mean([sclass(a) == sclass(b) for a, b in zip(mm.surface_r, mm.surface_b)])), 3)
R[["route_uid", "year", "archive_id", "route", "origin", "destination", "total_mi", "sclass", "surface"]].to_csv(
    f"{D}/route_surface_class.csv.gz", index=False)

# ------------------------------------------------------------------ coverage by state x year (geocoded nodes)
cov = G[G.gnis_id.notna()].groupby(["gstate", "year"]).gnis_id.nunique().unstack(fill_value=0)
cov.to_csv(f"{D}/coverage_state_year_places.csv")
json.dump(stats, open(f"{D}/geography_summary.json", "w"), indent=1, default=str)
print(json.dumps({k: v_ for k, v_ in stats.items() if k not in ("network", "ratio_unique_edges_by_state_top")}, indent=1, default=str)[:6000])
