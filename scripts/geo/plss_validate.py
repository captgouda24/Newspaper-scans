#!/usr/bin/env python3
"""Checks on the CadNSDI PLSS files (scripts/geo/plss_fetch.py) and the locator (plss_locate.py).

1. Initial points: the SW corner of T1N R1E must sit on the meridian's surveyed initial point
   (6th PM: 40°00'N 97°22'08"W on the KS/NE line; Michigan Meridian: 42°25'28"N 84°21'53"W).
2. Known place: Daniel Freeman's homestead (first claim under the 1862 Homestead Act,
   Homestead National Historical Park, Gage Co. NE), sec. 26 T4N R5E 6th PM;
   park coordinates 40.2856 N, 96.8222 W.
3. Section numbering: in a standard township, sec 6 is west of sec 1 and sec 36 is south of sec 1.
4. Every section centroid lies inside its own state (union of TIGER 2020 county subdivisions),
   and the state's county subdivisions identify a county for it.
Usage: python3 scripts/geo/plss_validate.py PLSS_DIR MCD_DIR  (prints a report)
"""
import math, sys, collections
import pyarrow.parquet as pq
from shapely import wkb, STRtree
from shapely.geometry import Point
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from plss_locate import Locator, STATES


def km(a, b):
    return 6371 * math.hypot(math.radians(a[0] - b[0]), math.radians(a[1] - b[1]) * math.cos(math.radians(a[0])))


def sw_corner(d, st, pid):
    t = pq.read_table(f"{d}/plss_townships_{st}.parquet", filters=[("PLSSID", "=", pid)]).to_pylist()
    g = wkb.loads(t[0]["geometry_wkb"]); x0, y0, _, _ = g.bounds
    return (y0, x0)


def main(d, mcd):
    L = Locator(d)
    print("1. initial points")
    for st, pid, ip, name in [("NE", "NE060010N0010E0", (40.0, -97.368889), "6th PM"),
                              ("MI", "MI190010N0010E0", (42.424444, -84.364722), "Michigan Meridian")]:
        c = sw_corner(d, st, pid); print(f"   {name}: T1N R1E SW corner {c[0]:.5f},{c[1]:.5f}  vs initial point -> {km(c, ip):.2f} km")
    print("2. Freeman homestead")
    r = L.locate("NE", "06", 4, "N", 5, "E", 26)
    print(f"   sec 26 T4N R5E 6th PM -> {r}; {km(r[:2], (40.2856, -96.8222)):.2f} km from the park's coordinates")
    print("3. section numbering")
    for st in STATES:
        bad = tot = 0
        by = collections.defaultdict(dict)
        for k, v in L.sec.items():
            if k[0].startswith(st):
                by[k[0]][k[1]] = v
        for pid, s in by.items():
            if all(n in s for n in (1, 6, 36)):
                tot += 1
                if not (s[6][1] < s[1][1] and s[36][0] < s[1][0]):
                    bad += 1
        print(f"   {st}: {tot} townships with secs 1, 6, 36; {bad} not numbered in the standard boustrophedon order")
    print("4. section centroids inside their state / county (TIGER 2020 county subdivisions)")
    for st in STATES:
        m = pq.read_table(f"{mcd}/tiger2020_cousub_{st}.parquet", columns=["COUNTYFP", "geometry_wkb"]).to_pylist()
        geoms = [wkb.loads(x["geometry_wkb"]) for x in m]; tree = STRtree(geoms)
        secs = [v for k, v in L.sec.items() if k[0].startswith(st)]
        pts = [Point(lon, lat) for lat, lon in secs]
        hit = tree.query(pts, predicate="within")
        inside = len(set(hit[0]))
        print(f"   {st}: {len(secs)} sections, {inside} ({100*inside/len(secs):.2f}%) inside the state's county subdivisions")

    print("5. share of each state's land area covered by CadNSDI sections; counties under 50% (not geolocatable by PLSS)")
    print("   (land share = covered area / (county polygon area x ALAND/(ALAND+AWATER)); TIGER polygons include Great Lakes water)")
    from shapely.ops import unary_union
    for st in STATES:
        m = pq.read_table(f"{mcd}/tiger2020_cousub_{st}.parquet", columns=["COUNTYFP", "ALAND", "AWATER", "geometry_wkb"]).to_pylist()
        by = collections.defaultdict(lambda: [[], 0.0, 0.0])
        for r in m:
            e = by[r["COUNTYFP"]]; e[0].append(wkb.loads(r["geometry_wkb"])); e[1] += float(r["ALAND"]); e[2] += float(r["AWATER"])
        secs = unary_union([wkb.loads(r["geometry_wkb"]).buffer(0.0002) for r in
                            pq.read_table(f"{d}/plss_sections_{st}.parquet", columns=["geometry_wkb"]).to_pylist() if r["geometry_wkb"]])
        tot = hit = 0.0; low = []
        for c, (gs, al, aw) in sorted(by.items()):
            g = unary_union(gs); land = g.area * al / (al + aw); h = g.intersection(secs).area
            tot += land; hit += min(h, land)
            if h / land < 0.5:
                low.append((c, h / land))
        print(f"   {st}: {100*hit/tot:.1f}% of land covered; low counties (FIPS:share) " + " ".join(f"{c}:{x:.2f}" for c, x in low))
    print("6. aliquots: share of 2,000 random sections per state resolved below section level, and NENE/SWSW orientation")
    import random
    random.seed(1)
    for st in STATES:
        keys = random.sample([k for k in L.sec if k[0].startswith(st)], 2000)
        c = collections.Counter(); n = ok = 0
        for pid, sec in keys:
            args = (pid[:2], pid[2:4], int(pid[4:7]), pid[8], int(pid[9:12]), pid[13], sec)
            kw = dict(tfrac=pid[7], rfrac=pid[12], dup=pid[14])
            a = L.locate(*args, "NENE", **kw); b = L.locate(*args, "SWSW", **kw); s0 = L.sec[(pid, sec)]
            c[a[2]] += 1
            if a[2] == b[2] == "aliquot":
                n += 1; ok += a[0] > s0[0] > b[0] and a[1] > s0[1] > b[1]
        print(f"   {st}: NENE -> {dict(c)}; NENE north-east and SWSW south-west of the section centroid in {ok}/{n}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
