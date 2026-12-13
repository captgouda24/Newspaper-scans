#!/usr/bin/env python3
"""Inventory of the Newark Public Library digitized yearbooks (metadata only, no images).

Access route: npl.org/yearbooks/ links to the Internet Archive collection `newarkyearbooks`
("Newark and Essex County Yearbooks", uploaded by NPL; parent collection `newarkpubliclibrary`).
So the whole NPL set *is* hosted on IA. We list it with the IA scrape API (one paged query, returns
identifier, title, creator, subject, date, year, imagecount, ...) and fall back to the per-item
metadata API (archive.org/metadata/<id>) for items whose search record lacks imagecount.

Raw responses are cached under $YB_CACHE/newark_pl/ (default /home/user/yb_cache/newark_pl/), so a
rerun re-parses from cache without hitting the network; delete the cache to refresh.
Rate limit: >= 1 s between requests.

Output: data/yearbooks/inventory/raw/newark_pl.csv (common inventory schema).
"""
import csv
import gzip
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "data/yearbooks/inventory/raw/newark_pl.csv"
CACHE = Path(os.environ.get("YB_CACHE", "/home/user/yb_cache")) / "newark_pl"
COLLECTION = "newarkyearbooks"
FIELDS = ["identifier", "title", "creator", "subject", "date", "year", "imagecount", "description",
          "coverage", "publisher", "contributor", "collection", "mediatype", "volume"]
SCHEMA = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source",
          "state_source", "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
UA = "yearbook-inventory/0.1 (academic research; metadata only)"
_last = [0.0]
S = requests.Session()
S.headers["User-Agent"] = UA


def get_json(url, params, cache_file):
    if cache_file.exists():
        return json.loads(cache_file.read_text())
    wait = 1.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(5):
        try:
            r = S.get(url, params=params, timeout=120)
            _last[0] = time.time()
            if r.status_code == 200:
                data = r.json()
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = cache_file.with_suffix(".tmp")
                tmp.write_text(json.dumps(data))
                tmp.replace(cache_file)
                return data
            print(f"HTTP {r.status_code} for {url}", file=sys.stderr)
        except requests.RequestException as e:
            print(f"error {e} for {url}", file=sys.stderr)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed: {url}")


def listing():
    items, cursor, page = [], None, 0
    while True:
        params = {"q": f"collection:{COLLECTION}", "fields": ",".join(FIELDS), "count": 1000}
        if cursor:
            params["cursor"] = cursor
        data = get_json("https://archive.org/services/search/v1/scrape", params,
                        CACHE / f"scrape_{page:03d}.json")
        items += data.get("items", [])
        cursor = data.get("cursor")
        page += 1
        if not cursor:
            break
    return items


def page_index_count(ident, files):
    """Most NPL items are PDF uploads without `imagecount`; IA's OCR derivative
    <name>_hocr_pageindex.json.gz (a few hundred bytes) holds one entry per page."""
    f = next((f["name"] for f in files if f["name"].endswith("_hocr_pageindex.json.gz")), None)
    if not f:
        return None
    cache_file = CACHE / "pageindex" / f"{ident}.json"
    if cache_file.exists():
        return len(json.loads(cache_file.read_text()))
    wait = 1.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    try:
        r = S.get(f"https://archive.org/download/{ident}/{f}", timeout=120)
    except requests.RequestException as e:
        print(f"error {e} pageindex {ident}", file=sys.stderr)
        return None
    _last[0] = time.time()
    if r.status_code != 200:
        print(f"HTTP {r.status_code} pageindex {ident}", file=sys.stderr)
        return None
    raw = r.content
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    data = json.loads(raw)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(data))
    return len(data)


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


# Essex County municipalities (and a few neighbours) used to read the town from subjects/creator.
ESSEX = ["Newark", "East Orange", "West Orange", "South Orange", "Orange", "Bloomfield", "Belleville",
         "Nutley", "Montclair", "Glen Ridge", "Irvington", "Maplewood", "Millburn", "Livingston",
         "Verona", "Cedar Grove", "Caldwell", "West Caldwell", "North Caldwell", "Essex Fells",
         "Roseland", "Fairfield", "West Essex", "Short Hills"]
NON_ESSEX = {"New Brunswick": "Middlesex", "Hillside": "Union", "Elizabeth": "Union", "Kearny": "Hudson", "Harrison": "Hudson",
             "Jersey City": "Hudson", "Union": "Union"}


def parse_town(subjects, creator, title):
    hay = subjects + [creator or "", title or ""]
    for s in subjects:  # a subject that is exactly a town name is the most reliable
        s2 = s.strip()
        for t in sorted(ESSEX + list(NON_ESSEX), key=len, reverse=True):
            if s2.lower() == t.lower():
                return t, "subject"
    for h in hay:
        for t in sorted(ESSEX + list(NON_ESSEX), key=len, reverse=True):
            if re.search(r"\b" + re.escape(t) + r"\b", h, re.I):
                return t, "creator/title"
    return "", ""


# Schools whose names mislead the regex classifier (checked by hand).
LEVEL_OVERRIDES = {
    "newark state normal school": ("college", "teacher-training normal school"),
    "newark school of physical education": ("college", "post-secondary physical-education school"),
    "fawcett school of industrial arts": ("college", "post-secondary art school"),
    "newark technical school": ("college", "Newark Technical School = post-secondary precursor of Newark College of "
                                "Engineering/NJIT (ids NewarkCollegeEngineering*); check"),
    "newark public school of fine and industrial arts": ("college", "post-secondary art school (later Fawcett)"),
    "beth israel hospital": ("college", "Beth Israel Hospital school of nursing annual"),
    "our lady of good counsel": ("high_school", "Our Lady of Good Counsel (HS) assumed"),
    "rutgers new brunswick": ("college", ""),
    "newark school of fashion and design": ("unknown", "vocational school; level unclear"),
    "prospect hill country day school": ("high_school", "private girls' school; senior-class yearbook assumed"),
    "miss whitman school": ("unknown", "private school; level unclear"),
    "newark board of education": ("unknown", "publisher is the Board of Education, not a school"),
    "essex county college": ("college", ""),
    "rutgers newark": ("college", ""),
    "rutgers law school": ("college", ""),
}


def classify(school, title, subjects):
    key = (school or "").strip().lower()
    if key in LEVEL_OVERRIDES:
        return LEVEL_OVERRIDES[key][0]
    s = " ".join([school or "", title or ""] + subjects).lower()
    if re.search(r"junior high|jr\.? high|middle school|intermediate", s):
        return "junior_high"
    if re.search(r"\bcollege\b|university|rutgers|hospital|normal school|nursing|seminary(?! high)", s) and "high" not in s:
        return "college"
    if re.search(r"high school|\bhigh\b|\bh\.?s\.?\b|academy|prep|preparatory|vocational|technical|\btech\b|"
                 r"arts high|science high", s):
        return "high_school"
    if re.search(r"elementary|grammar|\bschool\b|\bp\.?s\.? ?\d", s):
        return "elementary"
    return "unknown"


def grad_year(item):
    """Graduation year. IA `year`/`date` hold the yearbook date; titles like 'Barringer Jan 1945' or
    'East Side High School Yearbook 1939-06' give the class (Newark graduated Jan and June classes)."""
    title = item.get("title") or ""
    m = re.search(r"\b(1[89]\d\d|20\d\d)\s*[-/]\s*(1[89]\d\d|20\d\d|\d\d)\b(?!-)", title)
    if m and not re.search(r"\b(1[89]\d\d|20\d\d)-(0[1-9]|1[0-2])\b", title):
        a, b = m.group(1), m.group(2)
        b = int(a[:2] + b) if len(b) == 2 else int(b)
        if int(a) < b <= int(a) + 1:
            return b, "title_range_end"
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", title)
    if m:
        return int(m.group(1)), "title"
    y = item.get("year")
    if y:
        try:
            return int(str(y)[:4]), "ia_year"
        except ValueError:
            pass
    d = item.get("date")
    if d and re.match(r"\d{4}", str(d)):
        return int(str(d)[:4]), "ia_date"
    return "", ""


def main():
    items = listing()
    print(f"{len(items)} items in collection:{COLLECTION}", file=sys.stderr)
    rows = []
    for it in sorted(items, key=lambda x: x["identifier"]):
        ident = it["identifier"]
        pages = it.get("imagecount")
        notes = []
        if pages in (None, "", 0):
            md = get_json(f"https://archive.org/metadata/{ident}", None, CACHE / "metadata" / f"{ident}.json")
            meta = md.get("metadata", {})
            pages = meta.get("imagecount")
            if not pages:
                pages = page_index_count(ident, md.get("files", []))
                if pages:
                    notes.append("page_count from hocr_pageindex (PDF upload)")
            if not pages:
                imgs = [f for f in md.get("files", []) if re.search(r"\.(jpe?g|jp2|tiff?|png)$", f["name"], re.I)
                        and f.get("source") == "original"]
                if imgs:
                    pages = len(imgs)
                    notes.append("page_count=original image files")
                else:
                    pdf = [f for f in md.get("files", []) if f["name"].lower().endswith(".pdf")]
                    notes.append("page_count unknown (no imagecount)" + ("; PDF only" if pdf else ""))
        subjects = [s for s in as_list(it.get("subject"))]
        creator = "; ".join(as_list(it.get("creator")))
        title = it.get("title") or ""
        generic = {"schools", "yearbooks", "synagogues"} | {t.lower() for t in ESSEX + list(NON_ESSEX)}
        named = [x for x in subjects if x.strip().lower() not in generic]
        school = creator
        if not school or school.lower() == "newark board of education":
            m = re.match(r"(.+?)\s+(?:yearbook|class of)\b", title, re.I)
            school = (m.group(1).strip() if m and re.search(r"school|high|academy|college", m.group(1), re.I)
                      else (named[0] if named else school))
        if not subjects and not creator:
            m = re.match(r"(.+?)\s+yearbook\b", title, re.I)
            school = m.group(1).strip() if m else ""
        town, tsrc = parse_town(subjects, creator, title)
        county = "Essex" if town in ESSEX else NON_ESSEX.get(town, "")
        year, ysrc = grad_year(it)
        level = classify(school, title, subjects)
        ov = LEVEL_OVERRIDES.get(school.strip().lower())
        if ov and ov[1]:
            notes.append(ov[1])
        elif level == "unknown":
            notes.append("level unclear from name")
        doc_type = "yearbook"
        if re.match(r"acropolis\b", title, re.I):
            doc_type = "school_magazine"
            notes.append("monthly school magazine issue, not a yearbook")
        if re.search(r"\b1[89]\d\d\s*(;|-)\s*1[89]\d\d\b", title) and not re.search(r"-(0[1-9]|1[0-2])\b", title):
            yrs = re.findall(r"\b1[89]\d\d\b", title)
            if len(yrs) >= 2 and int(yrs[-1]) - int(yrs[0]) > 1:
                doc_type = "yearbook_compilation"
                notes.append(f"multi-year volume {yrs[0]}-{yrs[-1]}; year = first year")
        if re.search(r"\b(jan|june|feb)\b|-0[16]\b", title, re.I):
            notes.append("mid-year class edition" if re.search(r"\bjan|-01\b|feb", title, re.I) else "")
        if tsrc:
            notes.append(f"town from {tsrc}")
        notes.append("hosted on Internet Archive (collection newarkyearbooks)")
        rows.append({
            "source": "newark_pl", "id": ident, "url": f"https://archive.org/details/{ident}", "title": title,
            "school": school, "town": town, "county": county, "state": "NJ", "year": year,
            "year_source": ysrc, "state_source": "collection (Newark & Essex County, NJ)", "level": level,
            "doc_type": doc_type, "page_count": pages or "",
            "contributor": "; ".join(as_list(it.get("contributor"))) or "Newark Public Library",
            "collection": "; ".join(as_list(it.get("collection"))), "query_hits": f"collection:{COLLECTION}",
            "notes": "; ".join(n for n in notes if n),
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SCHEMA)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
