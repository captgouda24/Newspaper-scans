#!/usr/bin/env python3
"""Stage IA-1: search the Internet Archive for city / county directories and state gazetteers.

Every response is cached under city_directory_inventory/raw/ia/<label>.json.gz (never re-fetched if
cached; delete a file to refresh it). A registry of all queries is written to raw/ia/_queries.json and
used by ia_02_build.py to write interim/sources_checked_ia.csv.

API note (2026-12-10): the scrape API (services/search/v1/scrape) returned one fixed, stale result set
for every query from this host (any q gave the same 41,449 hits of an earlier query), so this script
uses advancedsearch.php. Its deep-paging limit is 10,000 results when `page` is given, but any number
of rows may be requested in one call if `page` is omitted; we do that (rows = numFound + margin) and
split very large queries into year slices.

Usage:  nice -n 19 python3 ia_01_search.py [--phase queries|collections|all]
"""
import argparse
import collections
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ia_places import STATE_NAMES, STATE_ABBREVS, city_state_pairs  # noqa: E402

BASE = os.path.dirname(HERE)
RAW = os.path.join(BASE, "raw", "ia")
REGISTRY = os.path.join(RAW, "_queries.json")
UA = ("city-directory-inventory/0.1 (academic research; contact via "
      "github.com/captgouda24/newspaper-scans)")
API = "https://archive.org/advancedsearch.php"
FIELDS = ["identifier", "title", "date", "year", "publisher", "contributor", "collection", "subject",
          "volume", "sponsor", "mediatype", "language", "source", "description", "coverage",
          "imagecount", "call_number", "external-identifier", "scanningcenter", "ocr", "creator",
          "access-restricted-item", "possible-copyright-status", "isbn", "oclc-id", "lccn",
          "identifier-access", "boxid", "publicdate"]
DESC_MAX = 600
MAX_ONE_CALL = 15000  # split bigger queries by year slices
SLEEP = 1.1

DIR_TERMS = "(directory OR directories OR gazetteer OR gazeteer OR gazetteers)"
TEXTS = "mediatype:texts"

_last = [0.0]


def log(*a):
    print(*a, flush=True)


def fetch_json(params, tries=6):
    url = API + "?" + urllib.parse.urlencode(params, doseq=True)
    for i in range(tries):
        wait = SLEEP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.load(r)
            if "error" in d and "response" not in d:
                raise RuntimeError(d["error"])
            return d
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                log(f"  HTTP {e.code}, backing off")
                time.sleep(10 * (i + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            log(f"  error {e!r}, retry")
            time.sleep(10 * (i + 1))
    raise RuntimeError("giving up on " + url)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:90]


def trim(doc):
    d = doc.get("description")
    if isinstance(d, list):
        d = " | ".join(str(x) for x in d)
    if isinstance(d, str) and len(d) > DESC_MAX:
        doc["description"] = d[:DESC_MAX] + "..."
    elif d is not None:
        doc["description"] = d
    return doc


def count(q):
    d = fetch_json({"q": q, "fl[]": "identifier", "rows": 0, "output": "json"})
    return d["response"]["numFound"]


def run_query(label, q, kind, registry, collection=""):
    """Fetch all docs for q (cached). Returns list of docs."""
    path = os.path.join(RAW, slugify(label) + ".json.gz")
    if os.path.exists(path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            cached = json.load(f)
        registry[label] = {k: cached[k] for k in ("query", "kind", "collection", "date", "num_found",
                                                  "n_docs", "complete", "file")}
        return cached["docs"]
    n = count(q)
    slices = [(q, n)]
    if n > MAX_ONE_CALL:
        # split by year, plus the no-year remainder
        slices = []
        edges = [(None, 1859), (1860, 1879), (1880, 1889), (1890, 1899), (1900, 1909),
                 (1910, 1919), (1920, 1929), (1930, 1949), (1950, None)]
        for a, b in edges:
            rng = f"year:[{a if a else '*'} TO {b if b else '*'}]"
            slices.append((f"({q}) AND {rng}", None))
        slices.append((f"({q}) AND NOT year:[* TO *]", None))
    docs = {}
    for sq, sn in slices:
        if sn is None:
            sn = count(sq)
        if sn == 0:
            continue
        if sn > 60000:
            raise RuntimeError(f"slice too large ({sn}): {sq}")
        d = fetch_json({"q": sq, "fl[]": FIELDS, "rows": sn + 200, "output": "json"})
        for doc in d["response"]["docs"]:
            docs[doc["identifier"]] = trim(doc)
    docs = list(docs.values())
    rec = {"query": q, "kind": kind, "collection": collection,
           "date": time.strftime("%Y-%m-%d"), "num_found": n, "n_docs": len(docs),
           "complete": "Y" if len(docs) >= n else "N", "file": os.path.basename(path)}
    os.makedirs(RAW, exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(dict(rec, docs=docs), f)
    os.replace(tmp, path)
    registry[label] = rec
    log(f"{label}: {n} found, {len(docs)} docs")
    return docs


def save_registry(registry):
    with open(REGISTRY, "w") as f:
        json.dump(registry, f, indent=1, sort_keys=True)


def phase_queries(registry):
    yr = "year:[1875 TO 1935]"
    noyr = "NOT year:[* TO *]"
    # (a) title keywords
    run_query("a_title_dir_1875_1935", f"{TEXTS} AND title:{DIR_TERMS} AND {yr}", "title", registry)
    run_query("a_title_dir_noyear", f"{TEXTS} AND title:{DIR_TERMS} AND {noyr}", "title", registry)
    run_query("a_title_blue_book_register_1875_1935",
              f'{TEXTS} AND title:("blue book" OR "business guide" OR "city guide" OR "street guide" '
              f'OR "householders" OR "business register" OR "residents") AND {yr}', "title", registry)
    # (b) subject headings
    run_query("b_subject_directories_1875_1935",
              f"{TEXTS} AND subject:(directories OR directory OR gazetteers) AND {yr}", "subject", registry)
    run_query("b_subject_directories_noyear",
              f"{TEXTS} AND subject:(directories OR directory OR gazetteers) AND {noyr}", "subject", registry)
    run_query("b_subject_city_directories",
              f'{TEXTS} AND subject:("city directories" OR "city directory" OR "county directories")',
              "subject", registry)
    save_registry(registry)
    # (c) state names / abbreviations with directory keywords in title or subject
    for st, name in STATE_NAMES.items():
        terms = [f'"{name}"'] + [f'"{a}"' for a in STATE_ABBREVS[st] if a not in (name,) and len(a) > 2]
        place = "(" + " OR ".join(terms) + ")"
        run_query(f"c_state_{st}",
                  f"{TEXTS} AND (title:{place} OR subject:{place} OR coverage:{place} OR publisher:{place}) "
                  f"AND (title:{DIR_TERMS} OR subject:(directories OR gazetteers))",
                  "state", registry)
        save_registry(registry)
    # (d) major cities + directory
    for st, city in city_state_pairs():
        c = city.replace("St. ", "St ")
        variants = {f'"{c}"'}
        if city.startswith("St. "):
            variants.add(f'"Saint {city[4:]}"')
        cq = "(" + " OR ".join(sorted(variants)) + ")"
        run_query(f"d_city_{st}_{city}",
                  f"{TEXTS} AND (title:{cq} OR subject:{cq}) AND (title:(directory OR directories OR "
                  f'"blue book" OR gazetteer OR register OR guide) OR subject:(directories))',
                  "city", registry)
    save_registry(registry)


# Collections we crawl whole when small enough; larger ones are crawled with directory terms.
SEED_COLLECTIONS = [
    # found by listing IA collections (mediatype:collection) whose name/title mentions directories or an
    # in-scope library / historical society (2026-12-10)
    "allen_county", "indianapolispubliclibrarycitydirectories", "indianapolispubliclibrary",
    "saginaw-city-directories", "akron-summit-directories", "desmoinesandpolkcountycitydirectories",
    "LakeCoDirectories", "dunncountydirectories", "phonebooks_and_directories",
    "clevelandpubliclibrary", "clevelandpubliclibrarymicrofilm", "toledolucascountypubliclibrary",
    "kckplks", "tulplok", "kalamazoopubliclibrary", "flintpubliclibrary", "flintmemoriallibrary",
    "dixonpubliclibrary", "cantonpubliclibrary", "mansfieldpubliclibrary", "gosheninpubliclibrary",
    "chicagoheightspubliclibrary", "sschlibrary", "highlandparkpubliclibrary", "poplar-bluff-library",
    "boonecountypubliclibrary", "boonvillepubliclibrary", "nafcpubliclibrary", "northfieldpubliclibrary",
    "delawarecountydistrictlibrary", "illinois_state_lib", "statelibraryofohio", "indianastatelibrary",
    "indiana-state-archives", "minnesotahistoricalsociety", "ypsilantihistoricalsociety",
    "niulibrarydigitalinitiatives", "lickingcountylibrary", "eckhartpubliclibrary", "indiana-room",
    "michigan_books", "carli_lib", "university_of_illinois_urbana-champaign", "northwesternuniversity",
    "newberry", "Ames-History-Archives"]
WHOLE_CRAWL_MAX = 6000
MIN_KEPT = 3
GENERIC = {"americana", "texts", "fav-", "inlibrary", "printdisabled", "internetarchivebooks",
           "americanlibraries", "library_of_congress", "opensource", "community", "folkscanomy",
           "additional_collections", "toronto", "university_of_toronto", "cdl", "microfilm",
           "genealogy", "stream_only", "booksbylanguage", "booksbylanguage_english",
           "china", "europeanlibraries", "canadiana", "biodiversity", "medicalheritagelibrary",
           "nationalinstitutesofhealthlibrary", "pub_", "sim_", "periodicals", "serials"}


def is_generic(c):
    return c in GENERIC or c.startswith("fav-") or c.startswith("pub_") or c.startswith("sim_")


def phase_collections(registry):
    """Tally the `collection` field over the hits that ia_02_build.classify() keeps (in-scope
    directories), then crawl every collection holding >= MIN_KEPT of them: whole if it is small,
    otherwise restricted to directory terms."""
    import ia_02_build as build
    tally = collections.Counter()
    kept_any = collections.Counter()
    seen = set()
    for label, rec in list(registry.items()):
        if rec["kind"] in ("collection", "collection-dir"):
            continue
        with gzip.open(os.path.join(RAW, rec["file"]), "rt", encoding="utf-8") as f:
            for doc in json.load(f)["docs"]:
                if doc["identifier"] in seen:
                    continue
                seen.add(doc["identifier"])
                cs = doc.get("collection") or []
                cs = [cs] if isinstance(cs, str) else cs
                row, _ = build.classify(doc, [])
                for c in cs:
                    tally[c] += 1
                    if row:
                        kept_any[c] += 1
    with open(os.path.join(RAW, "_collection_tally.json"), "w") as f:
        json.dump({"kept_in_scope": kept_any.most_common(), "all_hits": tally.most_common(300)}, f, indent=0)
    log("top collections (in-scope kept items):", kept_any.most_common(60))
    cands = [c for c, n in kept_any.most_common() if n >= MIN_KEPT and not is_generic(c)]
    for c in SEED_COLLECTIONS:
        if c not in cands:
            cands.append(c)
    for c in cands:
        n = count(f"collection:{c}")
        if n == 0:
            continue
        if n <= WHOLE_CRAWL_MAX:
            run_query(f"e_coll_{c}", f"collection:{c}", "collection", registry, collection=c)
        else:
            run_query(f"e_colldir_{c}",
                      f"collection:{c} AND (title:{DIR_TERMS} OR subject:(directories OR gazetteers) "
                      f'OR title:("blue book" OR "business guide"))',
                      "collection-dir", registry, collection=c)
        save_registry(registry)


def phase_ocrcheck():
    """For kept items whose search record has no `ocr` field, list the item's files once (cached in
    raw/ia/files/<id>.json.gz, names only) to see whether an OCR text derivative (_djvu.txt) exists.
    Run after ia_02_build.py; then re-run ia_02_build.py."""
    import csv
    path = os.path.join(BASE, "interim", "ia_volumes.csv")
    with open(path, newline="", encoding="utf-8") as f:
        ids = [r["repository_id"] for r in csv.DictReader(f) if r["ocr_text_available"] != "Y"]
    out = os.path.join(RAW, "files")
    os.makedirs(out, exist_ok=True)
    todo = [i for i in ids if not os.path.exists(os.path.join(out, i + ".json.gz"))]
    log(f"ocrcheck: {len(ids)} items without ocr field, {len(todo)} to fetch")
    for n, ident in enumerate(todo):
        url = "https://archive.org/metadata/" + urllib.parse.quote(ident) + "/files"
        for i in range(5):
            wait = SLEEP - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=120) as r:
                    d = json.load(r)
                break
            except Exception as e:  # noqa: BLE001
                log(f"  {ident}: {e!r}")
                time.sleep(10 * (i + 1))
        else:
            continue
        names = sorted({f.get("name", "") for f in d.get("result", [])})
        with gzip.open(os.path.join(out, ident + ".json.gz"), "wt", encoding="utf-8") as f:
            json.dump({"identifier": ident, "date": time.strftime("%Y-%m-%d"), "files": names}, f)
        if n % 100 == 0:
            log(f"  {n}/{len(todo)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all", choices=["queries", "collections", "all", "ocrcheck"])
    a = ap.parse_args()
    os.makedirs(RAW, exist_ok=True)
    registry = {}
    if os.path.exists(REGISTRY):
        with open(REGISTRY) as f:
            registry = json.load(f)
    if a.phase == "ocrcheck":
        phase_ocrcheck()
        return
    if a.phase in ("queries", "all"):
        phase_queries(registry)
    if a.phase in ("collections", "all"):
        phase_collections(registry)
    save_registry(registry)
    log("done;", len(registry), "queries")


if __name__ == "__main__":
    main()
