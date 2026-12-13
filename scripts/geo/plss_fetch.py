#!/usr/bin/env python3
"""Fetch BLM CadNSDI PLSS geometry for the five focus states and build section /
quarter-quarter centroid lookups.

Source (public domain, US federal): BLM National PLSS CadNSDI map service
  https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer
  layer 1 = PLSS Township, 2 = PLSS Section (first division),
  3 = PLSS Intersected (second division: aliquot quarter-quarters and government lots)

Paged by OBJECTID (2,000 per request, one request at a time, ~1 s apart).
Outputs (EPSG:4326) under --out (default scratch/geo/plss):
  plss_townships_<ST>.parquet   one row per township, attributes + WKB polygon + centroid
  plss_sections_<ST>.parquet    one row per first division (section, private claim, ...),
                                township attributes joined, WKB polygon + centroid
  plss_qq_<ST>.parquet          one row per second division (QQ / lot), centroid + acres only
  section_centroids_5states.csv.gz   flat lookup (state, meridian, twp, rng, sec) -> lat/lon

Usage: python3 scripts/geo/plss_fetch.py [--states KS,NE,IA,OH,MI] [--layers twp,sec,qq]
"""
import argparse, json, math, os, sys, time
import requests
import pyarrow as pa, pyarrow.parquet as pq
from shapely.geometry import Polygon, MultiPolygon
from shapely import wkb
from shapely.ops import unary_union

BASE = "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer"
UA = "Newspaper-scans research project (academic, non-commercial; https://github.com/captgouda24/Newspaper-scans)"
S = requests.Session(); S.headers["User-Agent"] = UA
PAUSE = 1.0


def rings_to_geom(rings):
    """Esri rings -> shapely (Multi)Polygon. Outer rings are clockwise in Esri JSON."""
    polys, holes = [], []
    for r in rings:
        p = Polygon(r)
        if not p.is_valid:
            p = p.buffer(0)
        # signed area: Esri outer rings clockwise -> negative shoelace area
        lr = Polygon(r).exterior
        (polys if not lr.is_ccw else holes).append(p)
    if not polys:
        polys, holes = holes, []
    g = unary_union(polys)
    for h in holes:
        g = g.difference(h)
    return g


def query_all(layer, where, fields, geom=True, offset=None):
    out = []
    for feats in query_pages(layer, where, fields, geom, offset):
        out.extend(feats)
    return out


def query_pages(layer, where, fields, geom=True, offset=None):
    last, n = -1, 0
    while True:
        params = {"where": f"({where}) AND OBJECTID > {last}", "outFields": fields,
                  "returnGeometry": str(geom).lower(), "outSR": 4326, "geometryPrecision": 6,
                  "orderByFields": "OBJECTID ASC", "resultRecordCount": 2000, "f": "json"}
        if offset:
            params["maxAllowableOffset"] = offset
        for attempt in range(6):
            try:
                r = S.get(f"{BASE}/{layer}/query", params=params, timeout=180)
                r.raise_for_status(); d = r.json()
                if "error" in d:
                    raise RuntimeError(d["error"])
                break
            except Exception as e:
                print("  retry", attempt, e, file=sys.stderr); time.sleep(10 * (attempt + 1))
        else:
            raise SystemExit(f"giving up on layer {layer} {where} after OBJECTID {last}")
        feats = d.get("features", [])
        if not feats:
            break
        n += len(feats); last = feats[-1]["attributes"]["OBJECTID"]
        if n % 20000 < 2000:
            print(f"  layer {layer} {where}: {n}", file=sys.stderr, flush=True)
        yield feats
        time.sleep(PAUSE)
        if len(feats) < 2000 and not d.get("exceededTransferLimit"):
            break


def to_table(feats, keep_wkb=True):
    cols = {}
    names = list(feats[0]["attributes"].keys()) if feats else []
    for n in names:
        cols[n] = [f["attributes"].get(n) for f in feats]
    lat, lon, wk, ac = [], [], [], []
    for f in feats:
        g = f.get("geometry")
        if not g or not g.get("rings"):
            lat.append(None); lon.append(None); wk.append(None); ac.append(None); continue
        geo = rings_to_geom(g["rings"])
        if geo.is_empty:
            lat.append(None); lon.append(None); wk.append(None); ac.append(None); continue
        # approximate area in acres from degrees (equirectangular at the centroid latitude)
        ac.append(round(geo.area * (111319.49 ** 2) * math.cos(math.radians(geo.centroid.y)) / 4046.8564, 2))
        c = geo.centroid
        if not c.within(geo):
            c = geo.representative_point()
        lat.append(round(c.y, 6)); lon.append(round(c.x, 6))
        wk.append(wkb.dumps(geo) if keep_wkb else None)
    cols["lat"] = lat; cols["lon"] = lon; cols["calc_acres"] = ac
    if keep_wkb:
        cols["geometry_wkb"] = wk
    t = pa.table(cols)
    meta = {b"source": BASE.encode(), b"crs": b"EPSG:4326",
            b"note": b"lat/lon = polygon centroid, or a point inside the polygon when the centroid falls outside it"}
    return t.replace_schema_metadata(meta)


def parse_plssid(p):
    # e.g. KS060010S0160E0 : ST MM TTT F D RRR F D dup
    if not p or len(p) < 15:
        return {}
    return {"state": p[0:2], "mer": p[2:4], "twp": int(p[4:7]), "twp_frac": p[7], "twp_dir": p[8],
            "rng": int(p[9:12]), "rng_frac": p[12], "rng_dir": p[13], "twp_dup": p[14]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", default="KS,NE,IA,OH,MI")
    ap.add_argument("--layers", default="twp,sec,qq")
    ap.add_argument("--out", default="/tmp/claude-0/s/436876487249/scratchpad/geo/plss")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    layers = a.layers.split(",")
    for st in a.states.split(","):
        if "twp" in layers:
            f = query_all(1, f"STATEABBR='{st}'", "*")
            t = to_table(f); pq.write_table(t, f"{a.out}/plss_townships_{st}.parquet", compression="zstd")
            print(st, "townships", t.num_rows, file=sys.stderr)
        if "sec" in layers:
            f = query_all(2, f"PLSSID LIKE '{st}%'", "*")
            t = to_table(f)
            # join township label fields parsed from PLSSID
            parsed = [parse_plssid(x) for x in t.column("PLSSID").to_pylist()]
            for k in ["state", "mer", "twp", "twp_frac", "twp_dir", "rng", "rng_frac", "rng_dir", "twp_dup"]:
                t = t.append_column(k, pa.array([p.get(k) for p in parsed]))
            pq.write_table(t, f"{a.out}/plss_sections_{st}.parquet", compression="zstd")
            print(st, "sections", t.num_rows, file=sys.stderr)
        if "qq" in layers:
            parts = [to_table(f, keep_wkb=False) for f in query_pages(
                3, f"STATEABBR='{st}'",
                "OBJECTID,FRSTDIVID,SECDIVID,SECDIVTYP,SECDIVNO,SECDIVSUF,SECDIVLAB,QQSEC,GOVLOT,GISACRE,RECRDAREANO",
                offset=0.00002)]
            t = pa.concat_tables(parts, promote_options="permissive")
            pq.write_table(t, f"{a.out}/plss_qq_{st}.parquet", compression="zstd")
            print(st, "qq", t.num_rows, file=sys.stderr)


if __name__ == "__main__":
    main()
