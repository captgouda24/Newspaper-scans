#!/usr/bin/env python3
"""Nebraska gap-fill for the Advantage sample: a few title-months for each county-year that has no local price yet.

The monthly sample (adv_scrape.py sample) covers only the 2026-12-09 Nebraska titles (>= 100 pages, >= 50 pages a year)
and titles whose browse facets were read. 599 Nebraska titles of the all-states inventory (titles_all.tsv, meta =
"home") have no facets and so no sample rows, among them most titles of the libraries whose NebraskAccess link points to
the bot-checked Community History Archive (*.historyarchives.online) while their older *.advantage-preservation.com site
is still live. This script adds, for uncovered county-years only, the cheapest units that can give one local report:

  target   a county-year in the coverage denominator without a local price report (L4), from
           output/coverage/nebraska_county_year.csv (scripts/coverage/ne_county_year.py, branch claude/ne-county-year);
           historical counties: the title's coordinates in the AHCB county alive on 1 June of the year.
  titles   Nebraska newspaper titles of titles_all.tsv on a live host (hosts.csv class "live"), not an excluded market
           city (data/market_cities.csv), whose home-page years cover the year, and whose title-year has no unit in the
           sample yet (a sampled title-year was already tried month by month).
  units    per target, the MAX_TITLES titles with the most pages a year; per title-year October (layer 1) and January,
           April, July (layer 2); a thin title (< THIN_PAGES pages a year, or a one-year title: a few stray issues in
           an unknown month) gets all twelve months (the other eight as layer 3). A month without an issue costs one
           browse request, and fetch-block marks the rest of an empty title-year empty after one more (year_count).
  priority gapfill = 1 a county with no L4 year at all, 2 a county-year with nothing read (not L3), 3 read without a
           local price (L3, not L4). adv_scrape.weekly_plan fetches these units first (tier G), before the town-decade
           screen's tiers, in (gapfill, layer, year) order.

Unit ids are the sample's own (Padv_<host>_<pub_id>_<YYYYMM>), so the done lists and the shards stay as they are; the
rows join sample.tsv.gz as Nebraska group-0 rows, which adv_scrape.py sample keeps when it rebuilds the sample.

  python3 scripts/portal/adv_gapfill.py plan --county-year CSV [--targets OUT.csv] [--merge] [--fix-titles]
                                             [--done done.json]

Re-runs (2026-12-14, after adv_inventory.py browse read the Nebraska hosts' facets and full title lists): a title-year
counts as tried only if it has a regular (not gap-fill) unit, fetched (--done: the HF done lists) or, without --done,
in the sample; the titles of the earlier plan (--targets as it stands) rank first for their targets, so their picks
stay; merge marks a planned unit that is already a regular sample row (gapfill set) instead of adding it again.

Places: 692 of the 731 Nebraska titles of titles_all.tsv are placed by their host's name only (place_src "host"),
wrong for libraries that hold other towns' papers (casscountyne holds stray issues from Valentine to Nebraska City).
Where the NebraskAccess list names the title on that library's site (either platform), its town and coordinates are
used; a host-placed title on a host whose NebraskAccess titles lie in several counties is left out. --fix-titles
writes these places into titles_all.tsv too, so the reading stage places the issues right.

Writes data/portal/adv/gapfill_targets.csv (one row per target county-year and chosen title) and, with --merge, adds
the units to data/portal/adv/sample.tsv.gz. Fetches nothing.
"""
import argparse, collections, csv, gzip, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "portal" / "adv"
Y0, Y1 = 1855, 1922
MAX_TITLES = 2          # titles per target county-year
THIN_PAGES = 50         # pages a year below which a title gets all twelve months
NEAR_KM = 25.0          # a point this close to a county alive that year is placed in it (as ne_county_year.py)
MONTHS = {10: "1", 1: "2", 4: "2", 7: "2"}          # month -> layer (the sample's layers)
THIN_MONTHS = {m: MONTHS.get(m, "3") for m in range(1, 13)}

sys.path.insert(0, str(Path(__file__).resolve().parent))


def sample_cols():
    import adv_scrape as S
    return S.SAMPLE_COLS


def unit_id(host, pub_id, year, month):
    return f"Padv_{host.split('.')[0]}_{pub_id}_{year}{month:02d}"


def norm_city(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def excluded_cities(state="Nebraska"):
    p = ROOT / "data" / "market_cities.csv"
    if not p.exists():
        return set()
    with open(p) as f:
        return {norm_city(r["city"]) for r in csv.DictReader(f) if r["state"] == state and r.get("exclude") == "1"}


def tnorm(t):
    t = re.sub(r"\(the\)", "", str(t).lower()).strip()
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the ", "", t))


def twin(host):
    """The older-platform name of a NebraskAccess host (*.historyarchives.online -> *.advantage-preservation.com)."""
    return host.replace(".historyarchives.online", ".advantage-preservation.com")


def nebraskaccess_places(rows):
    """({(older-platform host, normalized title): place}, {host: number of counties}) from the NebraskAccess list
    (output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv). A title listed in two towns is left out."""
    places, counties = {}, collections.defaultdict(set)
    for r in rows:
        h = twin(r.get("host") or "")
        if not h.endswith(".advantage-preservation.com"):
            continue
        counties[h].add(r.get("county") or "")
        try:
            lat, lon = float(r["lat"]), float(r["lon"])
        except (TypeError, ValueError, KeyError):
            continue
        k = (h, tnorm(r["title"]))
        p = dict(town=r.get("town", ""), county=r.get("county", ""), lat=lat, lon=lon)
        if k in places and places[k]["town"] != p["town"]:
            places[k] = None
        elif k not in places:
            places[k] = p
    return {k: v for k, v in places.items() if v}, {h: len(c) for h, c in counties.items()}


def place_titles(titles, places, n_counties):
    """Titles with their place from the NebraskAccess list where it names the title (place_src "nebraskaccess");
    a title placed only by its host's name (place_src "host") on a host whose NebraskAccess titles lie in more than
    one county is dropped: its county is unknown. Returns (titles, counts)."""
    out, c = [], collections.Counter()
    for t in titles:
        p = places.get((t["host"], tnorm(t["title"])))
        if p and t.get("place_src") != "gnis":     # the paper's own page files name its town: kept
            t = dict(t, **{k: str(v) for k, v in p.items()}, place_src="nebraskaccess"); c["nebraskaccess"] += 1
        elif t.get("place_src") == "host" and n_counties.get(t["host"], 1) > 1:
            c["dropped: host spans counties"] += 1; continue
        else:
            c[t.get("place_src") or "?"] += 1
        out.append(t)
    return out, c


def eligible_titles(titles, hosts, cities):
    """Nebraska newspaper titles on a live host, with coordinates and a year range in the period."""
    live = {h["host"] for h in hosts if h.get("class") == "live"}
    out = []
    for t in titles:
        news = t.get("newspaper") == "1" or t.get("place_src") == "nebraskaccess"    # the list holds newspapers only
        if t.get("st") != "NE" or t["host"] not in live or "," in t["pub_id"] or not news:
            continue
        town = norm_city(t.get("town"))
        if t.get("page_names") == "scan" or any(town.startswith(c) for c in cities):     # Omaha City = Omaha
            continue
        try:
            y0, y1, pages = int(t["y0"]), int(t["y1"]), int(t["pages"] or 0)
            lat, lon = float(t["lat"]), float(t["lon"])
        except (TypeError, ValueError):
            continue
        if y1 < Y0 or y0 > Y1 or pages <= 0 or math.isnan(lat):
            continue
        out.append(dict(t, y0=y0, y1=y1, pages=pages, lat=lat, lon=lon, ppy=pages / (y1 - y0 + 1)))
    return out


def county_of(titles):
    """{(host, pub_id, year): AHCB county id} for every title-year in the period (point in the county alive that year,
    else the nearest within NEAR_KM)."""
    import numpy as np, pandas as pd, geopandas as gpd
    from shapely.geometry import Point
    cy = pd.read_parquet(ROOT / "data/weather/county_year.parquet", columns=["vid", "id", "state_terr", "year"])
    cy = cy[cy.state_terr.isin(["Nebraska", "Nebraska Territory"]) & cy.year.between(Y0, Y1)]
    gv = gpd.read_parquet(ROOT / "data/weather/geo/ahcb_versions.parquet")
    gv = gv[gv.vid.isin(cy.vid.unique())]
    gv = gv[~gv.id.map(lambda i: i == "net" or i.startswith("nes_nca") or "reserve" in i or "mckissick" in i)]
    alive = cy[cy.vid.isin(gv.vid)].groupby("year").vid.apply(set).to_dict()
    vids = list(gv.vid)
    col = {v: k for k, v in enumerate(vids)}
    vid2id = dict(zip(gv.vid, gv.id))
    pts = sorted({(t["lat"], t["lon"]) for t in titles})
    g = gpd.GeoSeries([Point(lon, lat) for lat, lon in pts], crs=4326).to_crs(gv.crs)
    dist = {p: gv.geometry.distance(q).values / 1000.0 for p, q in zip(pts, g)}
    out = {}
    for t in titles:
        d = dist[(t["lat"], t["lon"])]
        for y in range(max(t["y0"], Y0), min(t["y1"], Y1) + 1):
            cols = [col[v] for v in alive.get(y, ())]
            if not cols:
                continue
            j = cols[int(np.argmin(d[cols]))]
            if d[j] <= NEAR_KM:
                out[(t["host"], t["pub_id"], y)] = vid2id[vids[j]]
    return out


def targets_from(rows):
    """{(county id, year): priority} of the county-years to fill, from the coverage table's rows (dicts)."""
    T = lambda v: str(v).strip().lower() in ("true", "1")
    rows = [r for r in rows if T(r["in_denominator"])]
    has_l4 = {r["id"] for r in rows if T(r["L4"])}
    out = {}
    for r in rows:
        if T(r["L4"]):
            continue
        out[(r["id"], int(r["year"]))] = 1 if r["id"] not in has_l4 else 3 if T(r["L3"]) else 2
    return out


def plan(titles, county, targets, sampled, max_titles=MAX_TITLES, prior=None):
    """(units, picks): sample rows to add and one record per (target, chosen title). prior: {(county, year): {(host,
    pub_id)}} of an earlier plan (gapfill_targets.csv); those titles rank first, so a re-run keeps its picks and only
    adds picks where it finds new titles (no unit of an earlier plan is dropped or doubled)."""
    prior = prior or {}
    cand = collections.defaultdict(list)
    for t in titles:
        for y in range(max(t["y0"], Y0), min(t["y1"], Y1) + 1):
            c = county.get((t["host"], t["pub_id"], y))
            if c is None or (c, y) not in targets or (t["host"], t["pub_id"], y) in sampled:
                continue
            cand[(c, y)].append(t)
    units, picks = [], []
    for (c, y), ts in sorted(cand.items(), key=lambda kv: (targets[kv[0]], kv[0][1], kv[0][0])):
        pr = prior.get((c, y), set())
        ts = sorted(ts, key=lambda t: ((t["host"], t["pub_id"]) not in pr, -t["ppy"], t["host"], t["pub_id"]))
        ts = ts[:max_titles]
        for t in ts:
            thin = t["ppy"] < THIN_PAGES or t["y0"] == t["y1"]
            months = THIN_MONTHS if thin else MONTHS
            picks.append(dict(county=c, year=y, priority=targets[(c, y)], host=t["host"], pub_id=t["pub_id"],
                              title=t["title"], town=t.get("town", ""), place_src=t.get("place_src", ""),
                              title_y0=t["y0"], title_y1=t["y1"],
                              title_pages=t["pages"], pages_per_year=round(t["ppy"], 1), months=len(months),
                              thin=int(thin)))
            for m, layer in sorted(months.items(), key=lambda kv: (kv[1], kv[0])):
                units.append(dict(unit=unit_id(t["host"], t["pub_id"], y, m), host=t["host"], pub_id=t["pub_id"],
                                  title=t["title"], town=t.get("town", ""), year=y, month=m, layer=layer, gap=1,
                                  title_pages=t["pages"], state="Nebraska", st="NE", county=t.get("county", ""),
                                  group=0, in_ca=int(bool(t.get("ca_lccn"))), gapfill=targets[(c, y)]))
    seen = set()
    units = [u for u in units if not (u["unit"] in seen or seen.add(u["unit"]))]
    return units, picks


def merge(sample_path, units):
    """Add the units to the sample (gap-fill rows first, in plan order); a unit id already in the sample (a regular
    row of a title whose facets were read since) keeps its row and gets the gapfill priority, unless it has one.
    Returns the number of rows added or marked."""
    cols = sample_cols()
    with gzip.open(sample_path, "rt", encoding="utf-8") as f:
        old = list(csv.DictReader(f, delimiter="\t"))
    pr = {u["unit"]: u["gapfill"] for u in units if str(u.get("gapfill") or "").strip()}
    marked = 0
    for r in old:
        if r["unit"] in pr and not str(r.get("gapfill") or "").strip():
            r["gapfill"] = pr[r["unit"]]; marked += 1
    have = {r["unit"] for r in old}
    new = [u for u in units if u["unit"] not in have]
    with gzip.open(sample_path, "wt", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        w.writeheader(); w.writerows(new); w.writerows(old)
    return len(new) + marked


OWN_PLACE = ("gnis", "nebraskaccess")      # place_src values fix_rows keeps: the paper's own page files / the list


def fix_rows(rows, places):
    """In place: Nebraska titles_all rows not placed by their own page files (place_src host, title, title_county,
    county or none) take the NebraskAccess place where the list names the title on that library's site
    (place_src "nebraskaccess"), so the reading stage places their issues in the paper's town (reading_stage.py reads
    town, county, lat, lon from titles_all.tsv); the newspaper flag is recomputed with adv_places.is_newspaper (its
    filter took North Platte, Plattsmouth and "... Index" papers for plat books and indexes until 2026-12-14), and a
    title the NebraskAccess list names is a newspaper. Used by fix_titles and by adv_inventory.py build / update.
    Returns the number of rows changed."""
    import adv_places as AP
    n = 0
    for t in rows:
        old = {k: str(v) for k, v in t.items()}
        p = places.get((t["host"], tnorm(t["title"]))) if t.get("st") == "NE" else None
        if p and t.get("place_src") not in OWN_PLACE and (t.get("town"), t.get("county")) != (p["town"], p["county"]):
            t.update(town=p["town"], county=p["county"], lat=f"{p['lat']:.7f}", lon=f"{p['lon']:.7f}",
                     place_src="nebraskaccess")
        t["newspaper"] = "1" if p or AP.is_newspaper(t["title"]) else "0"
        n += {k: str(v) for k, v in t.items()} != old
    return n


def fix_titles(path, places):
    """fix_rows on titles_all.tsv (rewritten in place). Returns the number of rows changed."""
    with open(path, encoding="utf-8") as f:
        rd = csv.DictReader(f, delimiter="\t")
        cols, rows = rd.fieldnames, list(rd)
    n = fix_rows(rows, places)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return n


def tried(rows, done=None):
    """{(host, pub_id, year)} of the title-years already tried month by month: with the done lists (done: {unit: what},
    HF portal/adv/done), those with a fetched regular (not gap-fill) unit; without them, every regular sample row (the
    2026-12-14 rule: then the sample's Nebraska rows were all but done). Gap-fill rows never count, so a re-run plans
    the same picks again (merge keeps them once)."""
    return {(r["host"], r["pub_id"], int(r["year"])) for r in rows
            if not str(r.get("gapfill") or "").strip() and (done is None or r["unit"] in done)}


def read_done(p):
    """{unit: what} from a JSON file of adv_scrape.hf_done()'s dict, or a TSV of done-list lines (unit \t what)."""
    txt = Path(p).read_text()
    if txt.lstrip().startswith("{"):
        import json
        return json.loads(txt)
    return dict((l.split("\t") + [""])[:2] for l in txt.splitlines() if l.strip())


def read_tsv(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan"])
    ap.add_argument("--county-year", required=True, help="output/coverage/nebraska_county_year.csv")
    ap.add_argument("--titles", default=str(D / "titles_all.tsv"))
    ap.add_argument("--hosts", default=str(D / "hosts.csv"))
    ap.add_argument("--sample", default=str(D / "sample.tsv.gz"))
    ap.add_argument("--targets", default=str(D / "gapfill_targets.csv"))
    ap.add_argument("--nebraskaccess", default=str(ROOT / "output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv"),
                    help="places of titles the NebraskAccess list names (most titles_all places are the host's)")
    ap.add_argument("--max-titles", type=int, default=MAX_TITLES)
    ap.add_argument("--done", help="done lists (JSON {unit: what} of adv_scrape.hf_done(), or unit<TAB>what lines): "
                                   "title-years tried = those with a fetched regular unit (default: every regular row)")
    ap.add_argument("--merge", action="store_true", help="add the units to --sample")
    ap.add_argument("--fix-titles", action="store_true",
                    help="write the NebraskAccess places of Nebraska titles not placed by their own page files "
                         "into --titles (adv_inventory.py build / update do the same)")
    a = ap.parse_args()
    with open(a.hosts) as f:
        hosts = list(csv.DictReader(f))
    titles = [t for t in read_tsv(a.titles) if t.get("st") == "NE"]
    if Path(a.nebraskaccess).exists():
        with open(a.nebraskaccess) as f:
            places, ncount = nebraskaccess_places(csv.DictReader(f))
        titles, pc = place_titles(titles, places, ncount)
        print(f"places: {dict(pc)}")
        if a.fix_titles:
            print(f"titles_all: {fix_titles(a.titles, places)} rows changed (places, newspaper flag)")
    titles = eligible_titles(titles, hosts, excluded_cities())
    with open(a.county_year) as f:
        targets = targets_from(csv.DictReader(f))
    sampled = tried(read_tsv(a.sample), read_done(a.done) if a.done else None)
    prior = {}
    if Path(a.targets).exists():
        with open(a.targets) as f:
            for r in csv.DictReader(f):
                prior.setdefault((r["county"], int(r["year"])), set()).add((r["host"], r["pub_id"]))
    county = county_of(titles)
    units, picks = plan(titles, county, targets, sampled, a.max_titles, prior)
    cy = {(p["county"], p["year"]) for p in picks}
    pr = collections.Counter(targets[k] for k in cy)
    print(f"eligible titles {len(titles)}; target county-years {len(targets)} "
          f"(priority 1/2/3: {[sum(1 for v in targets.values() if v == k) for k in (1, 2, 3)]}); "
          f"reachable with a gap-fill unit {len(cy)} (by priority {dict(sorted(pr.items()))}); "
          f"titles {len({(p['host'], p['pub_id']) for p in picks})}; units {len(units)} "
          f"(layer 1: {sum(u['layer'] == '1' for u in units)})")
    with open(a.targets, "w", newline="") as f:
        w = csv.DictWriter(f, list(picks[0]) if picks else ["county"], lineterminator="\n")
        w.writeheader(); w.writerows(picks)
    print("wrote", a.targets)
    if a.merge:
        print(f"added {merge(a.sample, units)} units to {a.sample}")


if __name__ == "__main__":
    main()
