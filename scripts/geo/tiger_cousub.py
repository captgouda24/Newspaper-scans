#!/usr/bin/env python3
"""Census TIGER/Line 2020 county subdivisions (minor civil divisions: civil townships, cities,
villages) for the five focus states, as parquet with WKB polygons (EPSG:4326, from NAD83) and
centroids. Public domain (US Census Bureau). Modern boundaries only: a reference for matching
19th-century township names, NOT historical boundaries.

Source: https://www2.census.gov/geo/tiger/TIGER2020/COUSUB/tl_2020_<FIPS>_cousub.zip
Usage: python3 scripts/geo/tiger_cousub.py OUTDIR
"""
import io, os, sys, struct, zipfile, time
import requests
import pyarrow as pa, pyarrow.parquet as pq
from shapely.geometry import Polygon, MultiPolygon
from shapely import wkb

FIPS = {"KS": "20", "NE": "31", "IA": "19", "OH": "39", "MI": "26"}
URL = "https://www2.census.gov/geo/tiger/TIGER2020/COUSUB/tl_2020_{}_cousub.zip"
UA = "Newspaper-scans research project (academic; https://github.com/captgouda24/Newspaper-scans)"


def read_dbf(b):
    n, hlen, rlen = struct.unpack("<IHH", b[4:12])
    fields, p = [], 32
    while b[p] != 0x0D:
        name = b[p:p + 11].split(b"\0")[0].decode(); ln = b[p + 16]
        fields.append((name, ln)); p += 32
    rows = []
    for i in range(n):
        r = b[hlen + i * rlen: hlen + (i + 1) * rlen]; o = 1; d = {}
        for name, ln in fields:
            d[name] = r[o:o + ln].decode("latin-1").strip(); o += ln
        rows.append(d)
    return rows


def read_shp_polygons(b):
    """Minimal .shp reader for polygon shapes (type 5)."""
    p, out = 100, []
    while p < len(b):
        clen = struct.unpack(">i", b[p + 4:p + 8])[0] * 2; rec = b[p + 8:p + 8 + clen]; p += 8 + clen
        st = struct.unpack("<i", rec[:4])[0]
        if st == 0:
            out.append(None); continue
        nparts, npts = struct.unpack("<ii", rec[36:44])
        parts = list(struct.unpack(f"<{nparts}i", rec[44:44 + 4 * nparts])) + [npts]
        q = 44 + 4 * nparts
        pts = [struct.unpack("<dd", rec[q + 16 * i:q + 16 * i + 16]) for i in range(npts)]
        rings = [pts[parts[i]:parts[i + 1]] for i in range(nparts)]
        shells, holes = [], []
        for r in rings:
            (holes if Polygon(r).exterior.is_ccw else shells).append(r)  # shapefile outer = clockwise
        polys = [Polygon(s, [h for h in holes if Polygon(s).contains(Polygon(h).representative_point())]) for s in shells]
        g = polys[0] if len(polys) == 1 else MultiPolygon(polys)
        if not g.is_valid:
            g = g.buffer(0)
        out.append(g)
    return out


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    for st, f in FIPS.items():
        r = requests.get(URL.format(f), headers={"User-Agent": UA}, timeout=300); r.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(r.content))
        base = f"tl_2020_{f}_cousub"
        rows = read_dbf(z.read(base + ".dbf")); geoms = read_shp_polygons(z.read(base + ".shp"))
        assert len(rows) == len(geoms)
        cols = {k: [r_[k] for r_ in rows] for k in rows[0]}
        lat, lon = [], []
        for g in geoms:
            c = g.representative_point() if g is not None else None
            lat.append(round(c.y, 6) if c else None); lon.append(round(c.x, 6) if c else None)
        cols["state"] = [st] * len(rows); cols["lat"] = lat; cols["lon"] = lon
        cols["geometry_wkb"] = [wkb.dumps(g) if g is not None else None for g in geoms]
        t = pa.table(cols).replace_schema_metadata({b"source": URL.format(f).encode(), b"crs": b"EPSG:4269 (NAD83; ~= WGS84 at this scale)"})
        pq.write_table(t, f"{outdir}/tiger2020_cousub_{st}.parquet", compression="zstd")
        print(st, len(rows), file=sys.stderr); time.sleep(2)


if __name__ == "__main__":
    main(sys.argv[1])
