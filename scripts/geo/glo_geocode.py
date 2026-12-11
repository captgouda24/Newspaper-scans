#!/usr/bin/env python3
"""Geocode BLM GLO land patents (old bulk-data CSV layout) to section / aliquot centroids.

Not yet run: BLM removed public bulk downloads from glorecords.blm.gov (2022-2026); the BulkData
pages now require a GLO account login (HTTP 401 -> Salesforce login, checked 2026-12-11). Once the
owner has the per-state files (<ST>_Patent.csv, <ST>_Patentee.csv, <ST>_Land_Description.csv, the
layout of the former https://glorecords.blm.gov/BulkData/Patent/<ST>_Patent.zip), run:

  python3 scripts/geo/glo_geocode.py PLSS_DIR GLO_DIR OUT.csv.gz [--states KS,NE,IA,OH,MI]

PLSS_DIR holds the geo/plss/ parquet files from the HF dataset (scripts/geo/plss_fetch.py).
Output: one row per land description (accession_nr, doc_class_code, descrip_nr, state, signature_date,
authority_code, total_acres, patentees (";"-joined "last, first middle"), meridian_code, township,
range, section, aliquot_parts, lat, lon, geo_quality (aliquot / aliquot_partial / section / township /
none), geo_parts).
"""
import argparse, csv, gzip, os, re, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plss_locate import Locator

LOT = re.compile(r"\b(?:L|LOT|LOTS?)\s*(\d+)\b", re.I)


def num(x):
    m = re.match(r"\s*(\d+)", x or "")
    return int(m.group(1)) if m else None


def split_aliquot(a):
    """GLO aliquot_parts -> (aliquot string without lots, [lot numbers])."""
    a = (a or "").strip()
    lots = LOT.findall(a)
    if not lots and re.fullmatch(r"\d+", a):
        lots = [a]
    rest = LOT.sub("", a) if lots else a
    rest = "" if re.fullmatch(r"\d+", rest.strip()) else rest
    return re.sub(r"[\s,;]+", "", rest), lots


def _lines(path):
    with open(path, "rb") as f:
        for b in f:
            try:
                t = b.decode("utf-8")
            except UnicodeDecodeError:
                t = b.decode("cp1252", errors="replace")  # GLO files are not consistently UTF-8
            yield t.replace("\0", " ")


def read(path):
    yield from csv.DictReader(_lines(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plss"); ap.add_argument("glo"); ap.add_argument("out")
    ap.add_argument("--states", default="KS,NE,IA,OH,MI")
    a = ap.parse_args()
    L = Locator(a.plss)
    stats = defaultdict(lambda: defaultdict(int))
    with gzip.open(a.out, "wt", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["accession_nr", "doc_class_code", "descrip_nr", "state", "signature_date", "authority_code",
                    "total_acres", "patentees", "meridian_code", "township", "range", "section", "aliquot_parts",
                    "lat", "lon", "geo_quality", "geo_parts"])
        for st in a.states.split(","):
            pat = {(r["accession_nr"], r["doc_class_code"]): r for r in read(f"{a.glo}/{st}_Patent.csv")}
            names = defaultdict(list)
            for r in read(f"{a.glo}/{st}_Patentee.csv"):
                names[(r["accession_nr"], r["doc_class_code"])].append(
                    f'{r["patentee_last_name"]}, {r["patentee_first_name"]} {r.get("patentee_middle_name") or ""}'.strip())
            for r in read(f"{a.glo}/{st}_Land_Description.csv"):
                k = (r["accession_nr"], r["doc_class_code"]); p = pat.get(k, {})
                twp, rng, sec = num(r["township_nr"]), num(r["range_nr"]), num(r["section_nr"])
                ali, lots = split_aliquot(r["aliquot_parts"])
                mer = num(r["meridian_code"])
                if None in (twp, rng, mer) or not r["township_dir"] or not r["range_dir"]:
                    res = (None, None, "none", 0)
                else:
                    res = L.locate(st, mer, twp, r["township_dir"][0].upper(), rng, r["range_dir"][0].upper(), sec, ali, lots)
                stats[st][res[2]] += 1
                w.writerow([r["accession_nr"], r["doc_class_code"], r["descrip_nr"], st, p.get("signature_date"),
                            p.get("authority_code"), p.get("total_acres"), "; ".join(names.get(k, [])), r["meridian_code"],
                            f'{r["township_nr"]}{r["township_dir"]}', f'{r["range_nr"]}{r["range_dir"]}', r["section_nr"],
                            r["aliquot_parts"], *res])
    for st, d in stats.items():
        n = sum(d.values())
        print(st, n, {k: f"{v} ({100*v/n:.1f}%)" for k, v in sorted(d.items())})


if __name__ == "__main__":
    main()
