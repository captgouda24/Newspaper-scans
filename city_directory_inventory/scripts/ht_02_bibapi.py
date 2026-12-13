#!/usr/bin/env python3
"""HathiTrust stage 2: fetch full catalog records (MARC-XML) for every ht_bib_key in
interim/ht_candidates.tsv via the HathiTrust Bibliographic API, cache them under
raw/hathitrust_bib/<bibkey>.json, and parse the fields we need into interim/ht_bib_parsed.jsonl.

API: https://catalog.hathitrust.org/api/volumes/full/json/recordnumber:A|recordnumber:B|...
(up to 20 ids per request), ~1 request/s, back-off on 429/5xx. Cached records are never re-fetched.
Usage: nice -n 19 python3 ht_02_bibapi.py
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ht_common import RAW, INTERIM, UA  # noqa: E402

CACHE = os.path.join(RAW, "hathitrust_bib")
API = "https://catalog.hathitrust.org/api/volumes/full/json/"
NS = {"m": "http://www.loc.gov/MARC21/slim"}
BATCH = 20


def fetch(url, tries=6):
    delay = 2
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i < tries - 1:
                time.sleep(delay)
                delay *= 2
                continue
            raise


def subfields(df, codes=None):
    out = []
    for sf in df.findall("m:subfield", NS):
        c = sf.get("code")
        if codes is None or c in codes:
            out.append((c, (sf.text or "").strip()))
    return out


def parse_marc(xml):
    root = ET.fromstring(xml.encode("utf-8"))
    rec = root.find(".//m:record", NS)
    d = {"leader": "", "f008": "", "f245": "", "f245_parts": {}, "f246": [], "f260": [], "f264": [],
         "f310": [], "f321": [], "f362": [], "f500": [], "subjects": [], "geo_subjects": [],
         "f110": [], "f710": [], "f100": [], "f300": "", "f580": [], "f780": [], "f785": []}
    if rec is None:
        return d
    ld = rec.find("m:leader", NS)
    d["leader"] = ld.text if ld is not None else ""
    for cf in rec.findall("m:controlfield", NS):
        if cf.get("tag") == "008":
            d["f008"] = cf.text or ""
    for df in rec.findall("m:datafield", NS):
        t = df.get("tag")
        if t == "245":
            parts = {}
            for c, v in subfields(df, "abcnpf"):
                parts.setdefault(c, []).append(v)
            d["f245_parts"] = {k: " ".join(v) for k, v in parts.items()}
            d["f245"] = " ".join(v for c, v in subfields(df, "abnpf"))
        elif t == "246":
            d["f246"].append(" ".join(v for c, v in subfields(df, "abnp")))
        elif t in ("260", "264"):
            e = {c: v for c, v in reversed(subfields(df, "abc"))}  # first occurrence wins
            e["all_a"] = [v for c, v in subfields(df, "a")]
            e["all_b"] = [v for c, v in subfields(df, "b")]
            d["f" + t].append(e)
        elif t in ("310", "321", "362", "500", "580"):
            d["f" + t].append(" ".join(v for c, v in subfields(df, "ab")))
        elif t in ("780", "785"):
            d["f" + t].append(" ".join(v for c, v in subfields(df, "atgw")))
        elif t in ("650", "651", "655", "600", "610", "630"):
            sfs = subfields(df, "abvxyzt")
            heading = " -- ".join(v.rstrip(".") for c, v in sfs if v)
            d["subjects"].append(t + ":" + heading)
            if t == "651" or any(c == "z" for c, v in sfs):
                d["geo_subjects"].append(t + ":" + heading)
        elif t in ("100", "110", "710", "111", "711"):
            key = {"111": "f110", "711": "f710"}.get(t, "f" + t)
            d[key].append(" ".join(v for c, v in subfields(df, "abcd")))
        elif t == "300":
            d["f300"] = " ".join(v for c, v in subfields(df, "abc"))
    return d


def main():
    os.makedirs(CACHE, exist_ok=True)
    cand = os.path.join(INTERIM, "ht_candidates.tsv")
    with open(cand, newline="", encoding="utf-8") as f:
        keys = sorted({r["ht_bib_key"] for r in csv.DictReader(f, delimiter="\t")})
    todo = [k for k in keys if not os.path.exists(os.path.join(CACHE, k + ".json"))]
    print(f"{len(keys)} bib keys, {len(todo)} to fetch", flush=True)
    last = 0.0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        wait = 1.0 - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.time()
        data = fetch(API + "|".join("recordnumber:" + k for k in batch))
        for k in batch:
            v = data.get("recordnumber:" + k) or {"records": {}, "items": []}
            with open(os.path.join(CACHE, k + ".json"), "w", encoding="utf-8") as f:
                json.dump(v, f, ensure_ascii=False)
        if (i // BATCH) % 25 == 0:
            print(f"  fetched {i + len(batch)}/{len(todo)}", flush=True)

    n = 0
    with open(os.path.join(INTERIM, "ht_bib_parsed.jsonl"), "w", encoding="utf-8") as out:
        for k in keys:
            with open(os.path.join(CACHE, k + ".json"), encoding="utf-8") as f:
                v = json.load(f)
            recs = v.get("records") or {}
            r = recs.get(k) or (next(iter(recs.values())) if recs else None)
            if not r:
                out.write(json.dumps({"ht_bib_key": k, "missing": True}) + "\n")
                continue
            d = parse_marc(r.get("marc-xml") or "")
            d["ht_bib_key"] = k
            d["publishDates"] = r.get("publishDates")
            d["titles"] = r.get("titles")
            d["oclcs"] = r.get("oclcs")
            d["n_items_api"] = len(v.get("items") or [])
            out.write(json.dumps(d, ensure_ascii=False) + "\n")
            n += 1
    print(f"parsed {n} records -> interim/ht_bib_parsed.jsonl")


if __name__ == "__main__":
    main()
