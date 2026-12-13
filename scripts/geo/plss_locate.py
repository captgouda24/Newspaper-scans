#!/usr/bin/env python3
"""Locate PLSS legal land descriptions (as written in GLO land patents) to lat/lon.

Built on the CadNSDI files made by scripts/geo/plss_fetch.py.

  from plss_locate import Locator
  L = Locator(DIR)                        # dir with plss_sections_<ST>.parquet (+ plss_qq_<ST>, plss_townships_<ST>)
  L.locate("NE", "26", 4, "N", 5, "E", 26, "SE")    # -> (lat, lon, quality, n_parts)

Meridian codes are BLM's two-digit principal meridian codes, the same in GLO patent records
and CadNSDI (e.g. 01 First PM (OH/IN), 05 Fifth PM (IA), 06 Sixth PM (KS/NE), 19 Michigan,
36-48 Ohio's special surveys). Quality flags, best first:
  aliquot   every quarter-quarter / lot named in the aliquot was found; centroid of their (acre-weighted) centroids
  aliquot_partial  some named parts found
  section   section centroid (no aliquot given, or parts not found)
  township  township centroid (section not found, e.g. non-standard first divisions)
  none      township not found (e.g. Virginia Military District, private claims, typos)

CLI: python3 scripts/geo/plss_locate.py DIR build-lookups OUTDIR   -> section_centroids_5states.csv.gz, qq_centroids_5states.csv.gz
"""
import csv, gzip, math, os, re, sys
import pyarrow.parquet as pq

STATES = ["KS", "NE", "IA", "OH", "MI"]
Q = ["NE", "NW", "SW", "SE"]
HALF = {"N": ["NE", "NW"], "S": ["SE", "SW"], "E": ["NE", "SE"], "W": ["NW", "SW"]}


def split_fid(f):
    """FRSTDIVID -> (PLSSID, section no) for sections and fractional sections ('...SN26', '...SN260', '...FS260';
    dup flag must be 0), else None. Ohio's lots (LT) and quarter townships (QT) are left to the lookup CSV."""
    if not f or len(f) not in (19, 20) or f[15:17] not in ("SN", "FS") or not f[17:19].isdigit() or (len(f) == 20 and f[19] != "0"):
        return None
    return f[:15], int(f[17:19])


def plssid(st, mer, twp, tdir, rng, rdir, tfrac="0", rfrac="0", dup="0"):
    return f"{st}{int(mer):02d}{int(twp):03d}{tfrac}{tdir}{int(rng):03d}{rfrac}{rdir}{dup}"


def expand_aliquot(a):
    """'E½NE¼' / 'E2NE' / 'NESW' / 'N½' / 'N½SE¼NE¼' -> set of QQ labels like {'NENE','SENE'}
    (label = QQ + quarter, e.g. 'NESW' = NE of SW, as CadNSDI SECDIVLAB). '' -> None (whole section).
    Tokens are read right to left (largest unit last) on a 4x4 grid of quarter-quarters; anything
    finer than a quarter-quarter is kept at quarter-quarter precision. Unparseable -> None."""
    if not a:
        return None
    s = a.upper().replace("¼", "").replace("1/4", "").replace("1/2", "½").replace(" ", "").replace(",", "")
    s = re.sub(r"([NSEW])2", r"\1½", s)
    toks = re.findall(r"(NE|NW|SE|SW|[NSEW]½)", s)
    if not toks or "".join(toks) != s:
        return None
    cells = {(r, c) for r in range(4) for c in range(4)}  # row 0 = north, col 0 = west
    for t in reversed(toks):
        rows = sorted({r for r, _ in cells}); cols = sorted({c for _, c in cells})
        def half(v, first):
            if len(v) < 2:
                return v
            k = len(v) // 2
            return v[:k] if first else v[k:]
        if t.endswith("½"):
            d = t[0]
            if d in "NS":
                keep = set(half(rows, d == "N")); cells = {x for x in cells if x[0] in keep}
            else:
                keep = set(half(cols, d == "W")); cells = {x for x in cells if x[1] in keep}
        else:
            kr = set(half(rows, t[0] == "N")); kc = set(half(cols, t[1] == "W"))
            cells = {x for x in cells if x[0] in kr and x[1] in kc}
    lab = lambda r, c: ("N" if r % 2 == 0 else "S") + ("W" if c % 2 == 0 else "E")
    return {lab(r, c) + ("N" if r < 2 else "S") + ("W" if c < 2 else "E") for r, c in cells}


class Locator:
    def __init__(self, d, states=STATES):
        self.sec, self.twp, self.qq, self.lot, self.twp_from_secs = {}, {}, {}, {}, {}
        for st in states:
            p = f"{d}/plss_sections_{st}.parquet"
            if os.path.exists(p):
                t = pq.read_table(p, columns=["FRSTDIVID", "PLSSID", "FRSTDIVTYP", "FRSTDIVNO", "FRSTDIVDUP", "lat", "lon", "SHAPE.STArea()"]).to_pylist()
                acc = {}
                for r in t:  # FRSTDIVID = PLSSID + 'SN' + 2-digit section + dup flag (TYP/DUP fields are sometimes empty)
                    k = split_fid(r["FRSTDIVID"])
                    if r["lat"] is None or k is None:
                        continue
                    w = r["SHAPE.STArea()"] or 1.0  # several polygons with one ID -> area-weighted centroid
                    acc.setdefault(k, []).append((r["lat"], r["lon"], w))
                for k, v in acc.items():
                    W = sum(x[2] for x in v)
                    self.sec[k] = (round(sum(x[0] * x[2] for x in v) / W, 6), round(sum(x[1] * x[2] for x in v) / W, 6))
                tw = {}
                for (pid, _), (la, lo) in self.sec.items():
                    tw.setdefault(pid, []).append((la, lo))
                for pid, v in tw.items():  # township centroid from its sections (township layer has gaps)
                    self.twp_from_secs[pid] = (round(sum(x[0] for x in v) / len(v), 6), round(sum(x[1] for x in v) / len(v), 6))
            p = f"{d}/plss_townships_{st}.parquet"
            if os.path.exists(p):
                for r in pq.read_table(p, columns=["PLSSID", "lat", "lon"]).to_pylist():
                    self.twp[r["PLSSID"]] = (r["lat"], r["lon"])
            p = f"{d}/plss_qq_{st}.parquet"
            if os.path.exists(p):
                for r in pq.read_table(p, columns=["FRSTDIVID", "SECDIVID", "SECDIVTYP", "GOVLOT", "GISACRE", "lat", "lon", "calc_acres"]).to_pylist():
                    fid, sid = r["FRSTDIVID"], r["SECDIVID"]
                    k = split_fid(fid)
                    if r["lat"] is None or k is None or not sid or not sid.startswith(fid):
                        continue
                    w = r["calc_acres"] or r["GISACRE"] or 1.0
                    suf = sid[len(fid):]  # 'ANESW' aliquot, 'L4' government lot, 'O01' other
                    if suf.startswith("L") or r["SECDIVTYP"] == "L":
                        no = (r["GOVLOT"] or suf[1:]).strip().lstrip("0")
                        if no:
                            self.lot.setdefault((k, no), []).append((r["lat"], r["lon"], w))
                    elif suf.startswith("A") and re.fullmatch(r"(NE|NW|SE|SW){1,2}", suf[1:]):
                        self.qq.setdefault((k, suf[1:]), []).append((r["lat"], r["lon"], w))

    def locate(self, st, mer, twp, tdir, rng, rdir, sec=None, aliquot="", lots=(), tfrac="0", rfrac="0", dup="0"):
        pid = plssid(st, mer, twp, tdir, rng, rdir, tfrac, rfrac, dup)
        if sec is None or (pid, int(sec)) not in self.sec:
            if pid in self.twp:
                return (*self.twp[pid], "township", 0)
            if pid in self.twp_from_secs:
                return (*self.twp_from_secs[pid], "township", 0)
            return (None, None, "none", 0)
        fid = (pid, int(sec))
        pts, want, found = [], 0, 0
        for lot in lots or ():
            want += 1
            v = self.lot.get((fid, str(lot).lstrip("0")))
            if v:
                found += 1; pts += v
        qqs = expand_aliquot(aliquot)
        if qqs:
            want += len(qqs)
            for lab in qqs:
                v = self.qq.get((fid, lab)) or self.qq.get((fid, lab[2:]))  # undivided quarter
                if v:
                    found += 1; pts += v
        if pts and found:
            W = sum(p[2] for p in pts)
            lat = sum(p[0] * p[2] for p in pts) / W; lon = sum(p[1] * p[2] for p in pts) / W
            return (round(lat, 6), round(lon, 6), "aliquot" if found == want else "aliquot_partial", found)
        return (*self.sec[(pid, int(sec))], "section", 0)


def merc_acres(a, lat):
    """CadNSDI SHAPE.STArea() is in Web Mercator square metres; scale by cos^2(lat) to true acres."""
    if not a or lat is None:
        return None
    return round(a * math.cos(math.radians(lat)) ** 2 / 4046.8564, 1)


def build_lookups(d, out):
    os.makedirs(out, exist_ok=True)
    with gzip.open(f"{out}/section_centroids_5states.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state", "mer", "twp", "twp_frac", "twp_dir", "rng", "rng_frac", "rng_dir", "twp_dup", "plssid",
                    "frstdivid", "div_type", "div_no", "div_dup", "lat", "lon", "area_acres"])
        for st in STATES:
            t = pq.read_table(f"{d}/plss_sections_{st}.parquet").drop(["geometry_wkb"]).to_pylist()
            for r in t:
                w.writerow([r["state"], r["mer"], r["twp"], r["twp_frac"], r["twp_dir"], r["rng"], r["rng_frac"], r["rng_dir"],
                            r["twp_dup"], r["PLSSID"], r["FRSTDIVID"], r["FRSTDIVTYP"], r["FRSTDIVNO"], r["FRSTDIVDUP"],
                            r["lat"], r["lon"], merc_acres(r["SHAPE.STArea()"], r["lat"])])
    qqf = [f"{d}/plss_qq_{st}.parquet" for st in STATES if os.path.exists(f"{d}/plss_qq_{st}.parquet")]
    if qqf:
        with gzip.open(f"{out}/qq_centroids_5states.csv.gz", "wt", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frstdivid", "secdivid", "secdivtyp", "secdivno", "secdivlab", "qqsec", "govlot", "gisacre", "calc_acres", "lat", "lon"])
            for p in qqf:
                for r in pq.read_table(p).to_pylist():
                    w.writerow([r["FRSTDIVID"], r["SECDIVID"], r["SECDIVTYP"], r["SECDIVNO"], r["SECDIVLAB"], r["QQSEC"],
                                r["GOVLOT"], r["GISACRE"], r["calc_acres"], r["lat"], r["lon"]])


if __name__ == "__main__":
    if sys.argv[2] == "build-lookups":
        build_lookups(sys.argv[1], sys.argv[3])
