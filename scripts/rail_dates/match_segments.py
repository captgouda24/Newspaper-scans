"""Town first-railroad dates from the rail_town and rail_segment readings (notes/rail_dates.md, section 4).

1. Direct: a town's rail_town rows; its date is the earliest opened/completed date over its roads (track laid /
   built / extended only when no row says opened or completed).
2. Segments: each rail_segment row (state, company, from A to B, miles, date or the record's year) is geocoded:
   A and B by name and state in GNIS (data/national/gazetteer_gnis_us.csv.gz, with its variant names); a town T lies
   on the segment if d(A,T) + d(T,B) <= 1.15 d(A,B) + 3 km (the corridor) AND an Atack line
   (data/raw/maps/atack/RR1826-1911Modified103123.zip) passes within 2 km of T whose first-appearance bracket
   (previous map year, InOpBy] contains the segment's year, or starts within a year after it (map lag).
3. The town date is the earliest of the two (by year; a direct date wins a tie), with its precision (day, month,
   year, range, record_year) and source.

    python3 scripts/rail_dates/match_segments.py [--results DIR|FILE.jsonl.gz ...] [--git-ref origin/queue-state]
           [--towns data/rail_dates/window_towns.csv] [--out data/rail_dates/town_rail_dates.csv]
           [--validate-out data/rail_dates/validation.json]

--results: folders searched for rail.json files (a queue-state checkout's results/, or local test readings);
--git-ref: read results/rail_town/*/rail.json and results/rail_segment/*/rail.json from that ref of this
repository (fetch queue-state first). Validation: against the hand-read Wikipedia years
(output/rail_arrival/pilot_wiki_years.csv wiki_year, validation_handcoded.csv) and the Poor's pilot
(data/rail_dates/pilot_poors.csv).
"""
import argparse
import csv
import gzip
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tasks import POSTAL, STATE_ABBR, norm_key  # noqa: E402

MAP_YEARS = [1826, 1830, 1835, 1840, 1845, 1850, 1852, 1854, 1856, 1858, 1861, 1863, 1868, 1872, 1877, 1881, 1889,
             1893, 1898, 1903, 1911]
LINE_KM = 2.0
CORRIDOR = (1.15, 3.0)
PRIMARY = ("opened", "completed")
PREC_RANK = {"day": 0, "month": 1, "range": 2, "year": 3, "record_year": 4}
OUT_COLS = ["town_key", "town", "state", "gnis_id", "rail_lo", "rail_hi", "rail_date", "rail_year", "precision",
            "event", "source", "road", "segment", "edition", "ia_identifier", "page_leaf", "quote", "n_roads",
            "direct_year", "segment_year", "vs_atack", "use"]


# ---------------------------------------------------------------- dates
def parse_date(s):
    """(year, month or None, day or None, precision) of 'YYYY[-MM[-DD]][/...]' (the range's start); None if bad"""
    m = re.match(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?(/.*)?$", (s or "").strip())
    if not m:
        return None
    y, mo, d, rng = int(m.group(1)), m.group(2), m.group(3), m.group(4)
    prec = "range" if rng else "day" if d else "month" if mo else "year"
    return y, int(mo) if mo else None, int(d) if d else None, prec


def date_key(p):
    """sort key: the year first; within a year the more precise date first (a year-only date may be the same event)"""
    y, mo, d, prec = p
    return (y, PREC_RANK.get(prec, 5), mo or 0, d or 0)


def fmt(p):
    y, mo, d, _ = p
    return f"{y}" + (f"-{mo:02d}" if mo else "") + (f"-{d:02d}" if d else "")


# ---------------------------------------------------------------- results
def results_from_dirs(dirs):
    """readings from directories (every rail.json under them) or .jsonl.gz files (one reading per line)"""
    out = {"rail_town": [], "rail_segment": []}
    for d in dirs:
        if str(d).endswith(".jsonl.gz"):
            with gzip.open(d, "rt", encoding="utf-8") as fh:
                for line in fh:
                    r = json.loads(line)
                    if r.get("type") in out:
                        out[r["type"]].append(r)
            continue
        for f in Path(d).rglob("rail.json"):
            try:
                r = json.load(open(f, encoding="utf-8"))
            except ValueError:
                continue
            if r.get("type") in out:
                out[r["type"]].append(r)
    return out


def results_from_git(ref):
    out = {"rail_town": [], "rail_segment": []}
    for t in out:
        ls = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref, f"results/{t}"], cwd=ROOT,
                            capture_output=True, text=True).stdout.split()
        files = [f for f in ls if f.endswith("/rail.json")]
        if not files:
            continue
        p = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input="".join(f"{ref}:{f}\n" for f in files),
                           capture_output=True)
        b, i = p.stdout, 0
        while i < len(b):
            nl = b.index(b"\n", i)
            hdr = b[i:nl].split()
            if len(hdr) < 3 or hdr[1] != b"blob":
                i = nl + 1
                continue
            n = int(hdr[2])
            try:
                out[t].append(json.loads(b[nl + 1:nl + 1 + n]))
            except ValueError:
                pass
            i = nl + 1 + n + 1
    return out


def direct_dates(town_results):
    """town_key -> best direct record (the earliest opened/completed row; else the earliest other event)"""
    best = {}
    for r in town_results:
        rows = []
        for x in r.get("rows") or []:
            if x.get("reaches_town") is False:     # the road's date for another section (rail_town/v1 rule)
                continue
            p = parse_date(x.get("date"))
            if p:
                rows.append((x.get("event") not in PRIMARY, date_key(p), p, x))
        if not rows:
            continue
        rows.sort(key=lambda z: (z[0], z[1]))
        sec, _, p, x = rows[0]
        roads = {norm_key(z[3].get("road", "")) for z in rows if not z[0]}
        rec = {"p": p, "row": x, "secondary": sec, "n_roads": len(roads) or None, "town_key": r.get("town_key")}
        k = r.get("town_key")
        if k not in best or (sec, date_key(p)) < (best[k]["secondary"], date_key(best[k]["p"])):
            best[k] = rec
    return best


# ---------------------------------------------------------------- geography
def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


_GN = {}


def gnis():
    """(postal, name key) -> [(lat, lon, gnis_id)] with variant names"""
    if not _GN:
        rows = {}
        with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    v = (float(r["lat"]), float(r["lon"]), r["gnis_id"])
                except ValueError:
                    continue
                rows[r["gnis_id"]] = (r["state"], v)
                _GN.setdefault((r["state"], norm_key(r["name"])), []).append(v)
        with gzip.open(ROOT / "data/national/gazetteer_gnis_variants.csv.gz", "rt", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["gnis_id"] in rows:
                    st, v = rows[r["gnis_id"]]
                    _GN.setdefault((st, norm_key(r["variant"])), []).append(v)
    return _GN


def postal_of(state):
    s = (state or "").strip().rstrip(".")
    if s in POSTAL:
        return POSTAL[s]
    for full, abbrs in STATE_ABBR.items():
        if any(norm_key(s) == norm_key(a) for a in abbrs):
            return POSTAL.get(full)
    for full, code in POSTAL.items():
        if norm_key(s) in (norm_key(full), code.lower()):
            return code
    return None


def clean_place(s):
    s = re.sub(r"\(.*?\)", "", s or "")
    s = re.split(r",| on the | near | at a point", s)[0]
    s = re.sub(r"\b(Junction|Junc|Jc|Station|Sta|Crossing|Landing)\b\.?", "", s, flags=re.I)
    return s.strip(" .")


def geocode(name, postal, near=None):
    """(lat, lon, gnis_id) of a place name in a state (the candidate nearest `near` when several), or None"""
    if not postal:
        return None
    c = gnis().get((postal, norm_key(clean_place(name))))
    if not c:
        return None
    if near and len(c) > 1:
        return min(c, key=lambda v: km(v, near))
    return c[0]


# ---------------------------------------------------------------- Atack lines
_LINES = {}


def atack_lines():
    """[(geometry in lat/lon degrees... as shapely), bracket (lo, hi]] from the Atack shapefile; a spatial index"""
    if "tree" not in _LINES:
        import geopandas as gpd
        from shapely.strtree import STRtree
        z = ROOT / "data/raw/maps/atack/RR1826-1911Modified103123.zip"
        g = gpd.read_file(f"zip://{z}!RR1826-1911Modified103123.shp").to_crs(5070)
        lo = []
        for y, ex in zip(g.InOpBy, g.ExactDate):
            y = int(y)
            prev = max([m for m in MAP_YEARS if m < y] or [y - 1])
            lo.append(y - 1 if ex else prev)
        _LINES["geoms"] = list(g.geometry)
        _LINES["br"] = list(zip(lo, [int(y) for y in g.InOpBy]))
        _LINES["tree"] = STRtree(_LINES["geoms"])
        from pyproj import Transformer
        _LINES["tr"] = Transformer.from_crs(4326, 5070, always_xy=True)
    return _LINES


def line_year_ok(lat, lon, year):
    """an Atack line within LINE_KM of the point whose bracket (lo, hi] contains year (or lo <= year + 1: map lag)"""
    from shapely.geometry import Point
    L = atack_lines()
    x, y = L["tr"].transform(lon, lat)
    pt = Point(x, y)
    for i in L["tree"].query(pt.buffer(LINE_KM * 1000)):
        lo, hi = L["br"][i]
        if (lo < year <= hi or lo <= year + 1 <= hi or lo == year) and L["geoms"][i].distance(pt) <= LINE_KM * 1000:
            return True
    return False


def segment_dates(seg_results, towns):
    """town_key -> best segment record (earliest year) over the segments the town lies on"""
    by_state = {}
    for t in towns:
        by_state.setdefault(POSTAL.get(t["state"], t["state"]), []).append(t)
    best, n_geo, n_rows = {}, 0, 0
    for r in seg_results:
        ry = r.get("record_year")
        last_state = None
        for x in r.get("rows") or []:
            n_rows += 1
            st = postal_of(x.get("state")) or last_state
            last_state = st
            p = parse_date(x.get("date")) if x.get("date") else None
            if not p and ry:
                p = (int(ry), None, None, "record_year")
            if not p or not st:
                continue
            b = geocode(x.get("to"), st)
            a = geocode(x.get("from"), st, near=b[:2] if b else None) if x.get("from") else None
            if not a or not b:
                continue
            n_geo += 1
            ab = km(a, b)
            for t in by_state.get(st, []):
                tp = (float(t["lat"]), float(t["lon"]))
                if km(a, tp) + km(tp, b) > CORRIDOR[0] * ab + CORRIDOR[1]:
                    continue
                if not line_year_ok(tp[0], tp[1], p[0]):
                    continue
                rec = {"p": p, "row": x, "result": r}
                k = t["town_key"]
                if k not in best or date_key(p) < date_key(best[k]["p"]):
                    best[k] = rec
    return best, {"segment_rows": n_rows, "geocoded": n_geo}


def vs_atack(year, lo, hi):
    if lo < year <= hi:
        return "inside"
    if year == lo:
        return "at_lower"
    return "before" if year < lo else "after"


def combine(towns, direct, seg):
    out = []
    for t in towns:
        k = t["town_key"]
        d, s = direct.get(k), seg.get(k)
        dy = d["p"][0] if d else None
        sy = s["p"][0] if s else None
        if not d and not s:
            continue
        use_seg = s and (not d or s["p"][0] < d["p"][0] or (d["secondary"] and s["p"][0] <= d["p"][0]))
        if use_seg:
            p, x, r = s["p"], s["row"], s["result"]
            src = "segment:" + ("gazette" if "railway-age" in str(x.get("ia_identifier")) else "poors")
            road, seg_txt, ev = x.get("company"), f"{x.get('from', '')} - {x.get('to', '')}", x.get("event") or "built"
            quote = ""
        else:
            p, x = d["p"], d["row"]
            src = "gazette" if "railway-age" in str(x.get("ia_identifier")) else "poors"
            road, seg_txt, ev, quote = x.get("road"), f"{x.get('from', '')} - {x.get('to', '')}", x.get("event"), x.get("quote")
        lo, hi = int(t["rail_lo"]), int(t["rail_hi"])
        out.append({"town_key": k, "town": t["town"], "state": t["state"], "gnis_id": t["gnis_id"], "rail_lo": lo,
                    "rail_hi": hi, "rail_date": fmt(p), "rail_year": p[0], "precision": p[3], "event": ev,
                    "source": src, "road": road, "segment": seg_txt, "edition": x.get("edition"),
                    "ia_identifier": x.get("ia_identifier"), "page_leaf": x.get("page_leaf"), "quote": quote,
                    "n_roads": (d or {}).get("n_roads"), "direct_year": dy, "segment_year": sy,
                    "vs_atack": vs_atack(p[0], lo, hi),
                    # a date after the Atack bracket is most often a later road (the first one never in the crops:
                    # Alpena, Oskaloosa, Youngstown in the validation), sometimes an Atack error (Woodsfield): kept
                    # here, but rail_window.py and rail_event/prep.py use only use == 1
                    "use": int(vs_atack(p[0], lo, hi) != "after")})
    return out


# ---------------------------------------------------------------- validation
def wiki_years():
    out = {}
    w = ROOT / "output/rail_arrival/pilot_wiki_years.csv"
    for r in csv.DictReader(open(w, encoding="utf-8")):
        if r.get("wiki_year"):
            out[r["gnis_id"]] = int(float(r["wiki_year"]))
    for r in csv.DictReader(open(ROOT / "output/rail_arrival/validation_handcoded.csv", encoding="utf-8")):
        if r.get("wiki_year"):
            out[r["gnis_id"]] = int(float(r["wiki_year"]))
    return out


def pilot_years():
    out = {}
    for r in csv.DictReader(open(ROOT / "data/rail_dates/pilot_poors.csv", encoding="utf-8")):
        if r.get("poors_year"):
            out[r["gnis_id"]] = int(r["poors_year"])
    return out


def compare(rows, ref, name):
    by = {r["gnis_id"]: r for r in rows}
    both = [(by[g]["rail_year"], y, by[g]) for g, y in ref.items() if g in by]
    d = [a - b for a, b, _ in both]
    return {"reference": name, "n_reference": len(ref), "n_dated_here": len(both),
            "same_year": sum(1 for x in d if x == 0), "within_1": sum(1 for x in d if abs(x) <= 1),
            "within_2": sum(1 for x in d if abs(x) <= 2), "earlier_here": sum(1 for x in d if x < 0),
            "later_here": sum(1 for x in d if x > 0),
            "diffs": sorted(([r["town_key"], a, b] for a, b, r in both if a != b), key=lambda z: z[0])}


def validate(rows, towns):
    ws, ps = wiki_years(), pilot_years()
    rep = {"towns": len(towns), "dated": len(rows),
           "by_precision": {k: sum(1 for r in rows if r["precision"] == k) for k in PREC_RANK},
           "by_source": {}, "vs_atack": {}}
    for r in rows:
        rep["by_source"][r["source"]] = rep["by_source"].get(r["source"], 0) + 1
        rep["vs_atack"][r["vs_atack"]] = rep["vs_atack"].get(r["vs_atack"], 0) + 1
    rep["wikipedia"] = compare(rows, ws, "Wikipedia years (output/rail_arrival, 110 towns)")
    rep["pilot"] = compare(rows, ps, "Poor's pilot (data/rail_dates/pilot_poors.csv)")
    used = [r for r in rows if r.get("use", 1) == 1]          # what rail_window.py and rail_event/prep.py take
    rep["used"] = len(used)
    rep["wikipedia_used"] = compare(used, ws, "Wikipedia years, rows with use = 1")
    rep["pilot_used"] = compare(used, ps, "Poor's pilot, rows with use = 1")
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", nargs="*", default=[])
    ap.add_argument("--git-ref")
    ap.add_argument("--towns", nargs="*", default=[str(ROOT / "data/rail_dates/window_towns.csv")])
    ap.add_argument("--out", default=str(ROOT / "data/rail_dates/town_rail_dates.csv"))
    ap.add_argument("--validate-out")
    a = ap.parse_args()
    res = {"rail_town": [], "rail_segment": []}
    if a.git_ref:
        g = results_from_git(a.git_ref)
        for k in res:
            res[k] += g[k]
    if a.results:
        g = results_from_dirs(a.results)
        for k in res:
            res[k] += g[k]
    towns, seen = [], set()
    for f in a.towns:
        for t in csv.DictReader(open(f, encoding="utf-8")):
            if t["town_key"] not in seen:
                seen.add(t["town_key"])
                towns.append(t)
    direct = direct_dates(res["rail_town"])
    seg, segstat = segment_dates(res["rail_segment"], towns) if res["rail_segment"] else ({}, {})
    rows = combine(towns, direct, seg)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, OUT_COLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["town_key"]))
    rep = validate(rows, towns)
    rep.update(readings={k: len(v) for k, v in res.items()}, segments=segstat)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("wikipedia", "pilot")}, indent=1))
    for k in ("wikipedia", "pilot"):
        print(k, json.dumps({x: y for x, y in rep[k].items() if x != "diffs"}))
    if a.validate_out:
        json.dump(rep, open(a.validate_out, "w"), indent=1)
    print(f"{len(rows)} towns dated -> {a.out}")


if __name__ == "__main__":
    main()
