"""When did a railroad first reach each US town (GNIS populated place)? Brackets from the Atack GIS (1826-1911)
plus the Donaldson-Hornbeck 1920 additions (1911-1920).

Each rail segment gets a dating interval (lower, upper]: the line was open by `upper` and not before `lower`+1.
  atack_exact      ExactDate > 0 (Hallberg year built, mostly before 1861): (Y-1, Y]
  atack_inopby     InOpBy not a benchmark map year (Atack: mostly dated river bridges): (Y-1, Y]
  atack_benchmark  InOpBy is a benchmark map year B: (previous benchmark, B]
  dh1920           Donaldson-Hornbeck 1920 pieces > 1.5 km from any Atack 1911 line: (1911, 1920]
For a town the arrival year T = min over segments within D of the segment's year, so T is in
(min lower, min upper]. exact = bracket one year wide. Output lower = upper when exact (as documented).

Usage: python scripts/rail/town_rail_arrival.py <atack zip> <gazetteer.csv.gz> <dh1920.gpkg> <out.csv.gz>
"""
import sys, zipfile, tempfile, numpy as np, pandas as pd, geopandas as gpd, shapely

BENCH = [1826, 1830, 1835, 1840, 1845, 1850, 1852, 1854, 1856, 1858, 1861, 1863, 1868, 1872, 1877, 1881, 1889,
         1893, 1898, 1903, 1911, 1920]
PRIMARY = 2000                    # metres; alternatives below
DS = {"": PRIMARY, "_1km": 1000, "_3km": 3000}
RAY_CLUSTER = 400                 # crossings of the D-circle closer than this are one track (double track, sidings)


def segments(zp, dhp):
    tmp = tempfile.mkdtemp(); zipfile.ZipFile(zp).extractall(tmp)
    A = gpd.read_file(f"{tmp}/RR1826-1911Modified103123.shp").to_crs(5070)
    A = A[A.geometry.notna() & ~A.geometry.is_empty].copy()
    io, ex = A.InOpBy.astype(int), A.ExactDate.astype(int)
    prev = {b: a for a, b in zip(BENCH[:-1], BENCH[1:])}
    is_ex = (ex > 0) & (ex <= io)                      # 3 segments have ExactDate > InOpBy: keep the map bracket
    is_b = ~is_ex & io.isin(BENCH)
    A["upper"] = np.where(is_ex, ex, io)
    A["lower"] = np.where(is_b, io.map(prev).fillna(io - 1), A["upper"] - 1).astype(int)
    A["source"] = np.where(is_ex, "atack_exact", np.where(is_b, "atack_benchmark", "atack_inopby"))
    A["line_name"] = A.RRname.fillna("").str.strip()
    D = gpd.read_file(dhp).to_crs(5070)
    D = gpd.GeoDataFrame(dict(upper=1920, lower=1911, source="dh1920", line_name="",
                              geometry=D.geometry.values), crs=5070)
    S = pd.concat([A[["upper", "lower", "source", "line_name", "geometry"]], D], ignore_index=True)
    S = S.explode(index_parts=False).reset_index(drop=True)
    S["bin"] = np.searchsorted(BENCH, S.upper.values)          # benchmark interval the segment falls in
    S["bin"] = np.array(BENCH + [9999])[S["bin"]]
    return gpd.GeoDataFrame(S, crs=5070)


def arrival(T, S, d, suf):
    J = gpd.sjoin(T[["geometry"]], S, predicate="dwithin", distance=d).reset_index(names="ti")
    J["dist"] = shapely.distance(T.geometry.values[J.ti.values], S.geometry.values[J.index_right.values])
    J = J.sort_values(["ti", "upper", "dist"])
    first = J.groupby("ti").first()
    lo = J.groupby("ti").lower.min()
    out = pd.DataFrame(index=T.index)
    out["earliest_year_upper" + suf] = first.upper
    exact = (first.upper - lo) == 1
    out["earliest_year_lower" + suf] = pd.Series(np.where(exact, first.upper, lo), index=first.index)
    out["exact" + suf] = exact.reindex(out.index)
    out["source" + suf] = first.source
    out["line_dist_m" + suf] = first.dist.round(0)
    out["line_name" + suf] = first.line_name
    fb = first.bin.reindex(J.ti).values
    later = J[J.bin.values > fb].groupby("ti").bin.nunique()
    out["n_later_intervals" + suf] = later.reindex(out.index).fillna(0).where(out.index.isin(first.index))
    return out, J


def rays(T, S, J, d):
    """Tracks crossing the circle of radius d around the town, by benchmark interval. A through line gives 2, a
    terminus 1; the interval in which crossings first reach 3 is when a second line (or a branch) arrived."""
    circ = shapely.boundary(shapely.buffer(T.geometry.values[J.ti.values], d, quad_segs=32))
    pts = shapely.intersection(circ, S.geometry.values[J.index_right.values])
    rec = []
    for ti, b, p in zip(J.ti.values, J.bin.values, pts):
        if p is None or p.is_empty: continue
        for g in getattr(p, "geoms", [p]):
            if g.geom_type == "Point": rec.append((ti, b, g.x, g.y))
    R = pd.DataFrame(rec, columns=["ti", "bin", "x", "y"]).sort_values(["ti", "bin"])
    res = {}
    for ti, g in R.groupby("ti", sort=False):
        cl = []                                      # (x, y, earliest bin)
        for b, x, y in zip(g.bin.values, g.x.values, g.y.values):
            for c in cl:
                if (c[0] - x) ** 2 + (c[1] - y) ** 2 < RAY_CLUSTER ** 2: break
            else:
                cl.append((x, y, b))
        bins = sorted(c[2] for c in cl)
        res[ti] = (bins, len(bins))
    return res


def main(zp, gz, dhp, outp):
    S = segments(zp, dhp)
    print("segments", len(S), S.source.value_counts().to_dict(), flush=True)
    G = pd.read_csv(gz, dtype={"county_fips5": str})
    T = gpd.GeoDataFrame(G, geometry=gpd.points_from_xy(G.lon, G.lat), crs=4326).to_crs(5070)
    out = G[["gnis_id", "name", "state", "county", "lat", "lon"]].copy()
    prevb = {b: a for a, b in zip(BENCH[:-1], BENCH[1:])}
    for suf, d in DS.items():
        o, J = arrival(T, S, d, suf)
        out = out.join(o)
        print(suf or "primary", "towns with rail", o["earliest_year_upper" + suf].notna().sum(), flush=True)
        if d == PRIMARY:
            R = rays(T, S, J, d)
            fb = J.groupby("ti").bin.min()
            r1920, rfirst, su, sl = {}, {}, {}, {}
            for ti, (bins, n) in R.items():
                r1920[ti] = n; rfirst[ti] = sum(b == fb.get(ti) for b in bins)
                if n >= 3: su[ti] = bins[2]; sl[ti] = prevb.get(bins[2], bins[2] - 1)
            out["rays_first"] = pd.Series(rfirst); out["rays_1920"] = pd.Series(r1920)
            out["second_rr_year_upper"] = pd.Series(su); out["second_rr_year_lower"] = pd.Series(sl)
    # nearest line of any date, up to 25 km
    N = gpd.sjoin_nearest(T[["geometry"]], S[["upper", "geometry"]], max_distance=25000, distance_col="d")
    N = N[~N.index.duplicated()]
    out["nearest_line_dist_m"] = N.d.round(0); out["nearest_line_year_upper"] = N.upper
    out.to_csv(outp, index=False, compression="gzip")
    print("wrote", outp, len(out))


if __name__ == "__main__":
    main(*sys.argv[1:5])
