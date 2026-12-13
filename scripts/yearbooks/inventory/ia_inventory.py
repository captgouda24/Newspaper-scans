#!/usr/bin/env python3
"""Inventory Internet Archive items that are (likely) US school yearbooks, published <=1960 or undated.

Metadata only: no page images are downloaded.

Phase 1 (harvest): a set of wide-net queries is run against the IA scrape API
(https://archive.org/services/search/v1/scrape, cursor paging, 3,000 rows per page). Every raw
JSON page is cached under CACHE_DIR/<query_name>/page_NNNN.json together with the cursor that
follows it, so an interrupted run resumes where it stopped and a rerun with a full cache makes no
network requests. Requests are spaced >= 1.2 s apart.
Phase 2 (parse): items are deduplicated on identifier; year, state, town, school, level and
doc_type are parsed from the metadata; rows are written to
data/yearbooks/inventory/raw/internet_archive.csv (common inventory schema).

Usage:
  nice -n 19 python3 scripts/yearbooks/inventory/ia_inventory.py            # harvest + parse
  python3 scripts/yearbooks/inventory/ia_inventory.py --parse-only          # parse cached pages
  python3 scripts/yearbooks/inventory/ia_inventory.py --fetch-imagecount    # also fill missing
        page counts from /metadata/<id>/metadata/imagecount when fewer than 3000 are missing
Env: YB_IA_CACHE overrides the cache dir (default /home/user/yb_cache/ia).
"""
import argparse
import collections
import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OUT = os.path.join(ROOT, "data", "yearbooks", "inventory", "raw", "internet_archive.csv")
CACHE_DIR = os.environ.get("YB_IA_CACHE", "/home/user/yb_cache/ia")
SCRAPE = "https://archive.org/services/search/v1/scrape"
ADV = "https://archive.org/advancedsearch.php"
UA = "yearbook-inventory/0.1 (research metadata harvest; polite, cached)"
FIELDS = ["identifier", "title", "subject", "date", "year", "creator", "publisher", "contributor",
          "collection", "coverage", "description", "imagecount", "language", "mediatype", "sponsor"]
COLS = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source",
        "state_source", "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
MAX_YEAR = 1960
# Server-side filter: texts, and not dated after 1960 (undated items are kept).
BASE = "mediatype:texts AND NOT year:[1961 TO 2100]"

_last = [0.0]


def get(url, params, tries=6):
    q = url + "?" + urllib.parse.urlencode(params, doseq=True)
    for k in range(tries):
        wait = 1.2 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(q, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"  request failed ({e}); retry {k + 1}", file=sys.stderr, flush=True)
            time.sleep(5 * (k + 1))
    raise RuntimeError("giving up on " + q[:200])


# ----------------------------------------------------------------------------- queries
LIB_FILTER = ('(subject:(yearbook* OR "school annuals" OR "high school" OR "high schools" OR "senior class") '
              'OR title:(yearbook OR "year book" OR annual OR "high school" OR "senior class" OR "class book"))')

STATIC_QUERIES = [
    ("coll_yearbooks", "collection:yearbooks"),
    ("subj_yearbook", 'subject:(yearbook OR yearbooks OR "school yearbooks" OR "college yearbooks" '
                      'OR "high school yearbooks" OR "school annuals" OR "class books")'),
    ("subj_yearbook_wild", "subject:yearbook*"),
    ("title_yearbook", 'title:(yearbook OR "year book" OR "year-book")'),
    ("title_hs_annual", 'title:("high school annual" OR "senior annual" OR "school annual" OR "class annual")'),
    ("title_senior_class", 'title:("senior class" OR "class book" OR "classbook" OR "class of")'),
    ("annual_highschool", 'title:annual AND (title:"high school" OR subject:"high school" OR creator:"high school")'),
    ("creator_highschool", 'creator:("high school" OR "senior class") AND NOT subject:(newspaper* OR "student newspapers")'),
    ("subj_hs_students", 'subject:("high school students" OR "high schools") AND (title:(annual OR yearbook) OR subject:(annual* OR yearbook*))'),
]
# For very large general collections the word "annual" pulls in >100k annual reports; use a stricter filter.
STRICT_FILTER = ('(subject:(yearbook* OR "school annuals" OR "high school" OR "high schools" OR "senior class") '
                 'OR title:(yearbook OR "year book" OR "senior class" OR "high school annual" OR "class book"))')
STRICT_COLLECTIONS = {"americana", "cdl", "library_of_congress", "university_pittsburgh", "medicalheritagelibrary"}
LIB_COLLECTIONS = ["allen_county", "americana", "bostonpubliclibrary", "libraryofvirginia", "libraryofvirginiayearbooks",
                   "ncdhc", "statelibrarynorthcarolina", "digitalnc", "digitalcommonwealth", "lyrasis",
                   "mugar", "cdl", "californialibraries", "school-yearbooks", "yearbooks-miscellaneous",
                   "university_pittsburgh", "library_of_congress", "medicalheritagelibrary"]


def discover_collections():
    """Collections whose identifier/title mentions yearbooks (excluding periodical 'pub_' and favourites)."""
    path = os.path.join(CACHE_DIR, "_collections.json")
    if os.path.exists(path):
        return json.load(open(path))
    q = ("mediatype:collection AND (identifier:*yearbook* OR title:yearbook* OR title:\"year book\" "
         "OR title:annuals OR subject:yearbook*)")
    d = get(ADV, {"q": q, "fl[]": ["identifier", "title"], "rows": 5000, "output": "json"})
    docs = d["response"]["docs"]
    keep = [x for x in docs if not x["identifier"].startswith(("pub_", "fav-"))]
    os.makedirs(CACHE_DIR, exist_ok=True)
    json.dump(keep, open(path, "w"))
    return keep


def all_queries():
    qs = [(n, f"({q}) AND {BASE}") for n, q in STATIC_QUERIES]
    for c in LIB_COLLECTIONS:
        if c in ("yearbooks-miscellaneous", "school-yearbooks", "libraryofvirginiayearbooks"):
            qs.append((f"coll_{c}", f"collection:{c} AND {BASE}"))
        else:
            if c in STRICT_COLLECTIONS:
                qs.append((f"coll_{c}_strict", f"collection:{c} AND {STRICT_FILTER} AND {BASE}"))
            else:
                qs.append((f"coll_{c}", f"collection:{c} AND {LIB_FILTER} AND {BASE}"))
    colls = sorted(x["identifier"] for x in discover_collections())
    for i in range(0, len(colls), 25):
        chunk = colls[i:i + 25]
        qs.append((f"ybcolls_{i // 25:03d}", "collection:(" + " OR ".join(f'"{c}"' for c in chunk) + f") AND {BASE}"))
    return qs


def harvest(name, q):
    d = os.path.join(CACHE_DIR, name)
    os.makedirs(d, exist_ok=True)
    done = os.path.join(d, "DONE")
    if os.path.exists(done):
        return
    pages = sorted(f for f in os.listdir(d) if f.startswith("page_"))
    cursor, n = None, len(pages)
    if pages:
        last = json.load(open(os.path.join(d, pages[-1])))
        cursor = last.get("cursor")
        if not cursor:
            open(done, "w").close()
            return
    while True:
        params = {"q": q, "fields": ",".join(FIELDS), "count": 3000}
        if cursor:
            params["cursor"] = cursor
        res = get(SCRAPE, params)
        if "items" not in res:
            raise RuntimeError(f"{name}: unexpected response {str(res)[:300]}")
        for it in res["items"]:  # keep cache small: truncate descriptions
            if "description" in it:
                desc = it["description"]
                desc = " ".join(desc) if isinstance(desc, list) else str(desc)
                it["description"] = desc[:300]
        json.dump(res, open(os.path.join(d, f"page_{n:04d}.json"), "w"))
        print(f"  {name} page {n}: {len(res['items'])} items (total {res.get('total')})", flush=True)
        n += 1
        cursor = res.get("cursor")
        if not cursor:
            break
    open(done, "w").close()


# ----------------------------------------------------------------------------- parsing helpers
STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
OLD_ABBR = {
    "Ala": "AL", "Ariz": "AZ", "Ark": "AR", "Cal": "CA", "Calif": "CA", "Colo": "CO", "Conn": "CT",
    "Del": "DE", "D.C": "DC", "Fla": "FL", "Ga": "GA", "Ill": "IL", "Ind": "IN", "Ia": "IA", "Kan": "KS",
    "Kans": "KS", "Ky": "KY", "La": "LA", "Me": "ME", "Md": "MD", "Mass": "MA", "Mich": "MI", "Minn": "MN",
    "Miss": "MS", "Mo": "MO", "Mont": "MT", "Neb": "NE", "Nebr": "NE", "Nev": "NV", "N.H": "NH", "N.J": "NJ",
    "N.M": "NM", "N. Mex": "NM", "N.Y": "NY", "N.C": "NC", "N.D": "ND", "N. Dak": "ND", "Okla": "OK",
    "Ore": "OR", "Oreg": "OR", "Pa": "PA", "Penn": "PA", "Penna": "PA", "R.I": "RI", "S.C": "SC", "S.D": "SD",
    "S. Dak": "SD", "Tenn": "TN", "Tex": "TX", "Vt": "VT", "Va": "VA", "Wash": "WA", "W.Va": "WV",
    "W. Va": "WV", "Wis": "WI", "Wisc": "WI", "Wyo": "WY",
}
NAME2ABBR = {v.lower(): k for k, v in STATES.items()}
NAME_ALT = "|".join(sorted((re.escape(v) for v in STATES.values()), key=len, reverse=True))
OLD_ALT = "|".join(sorted((re.escape(k).replace(r"\ ", r"\s?") for k in OLD_ABBR), key=len, reverse=True))
POSTAL_ALT = "|".join(STATES)

# 1. LC-style subject "School yearbooks -- Indiana -- Nappanee" / "Washington (State)"
RE_LC = re.compile(r"--\s*(" + NAME_ALT + r")(?:\s*\(State\))?\s*(?:--\s*([A-Z][\w .'-]+?))?\s*(?:--|$|\.)")
RE_WASH_STATE = re.compile(r"\bWashington\s*\(State\)")
# 2. "(Nappanee, Ind.)" / "(Ind.)" / "(Nappanee Ind)"
RE_PAREN = re.compile(r"\(([A-Z][\w .'-]*?)?,?\s*(" + OLD_ALT + r")\.?\)")
# 3. ", Indiana" / ", Ind." / ", IN"  (place context: preceded by a capitalised town)
RE_COMMA_NAME = re.compile(r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){0,3}),\s*(" + NAME_ALT + r")\b")
RE_COMMA_OLD = re.compile(r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){0,3}),\s*(" + OLD_ALT + r")\.(?=\W|$)")
RE_COMMA_POSTAL = re.compile(r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){0,3}),\s*(" + POSTAL_ALT + r")(?=$|[\s.,;:)\]/-])")
# 4. bare state name (Washington excluded: too often a person/school name)
BARE_ALT = "|".join(sorted((re.escape(v) for v in STATES.values() if v not in ("Washington",)), key=len, reverse=True))
RE_BARE = re.compile(r"\b(" + BARE_ALT + r")\b")
RE_BARE_I = re.compile(RE_BARE.pattern, re.I)
RE_TRAIL_POSTAL = re.compile(r"\s(" + POSTAL_ALT + r")\.?\s*$")

CONTRIB_STATE = [  # contributor / sponsor / collection library -> state (last resort)
    (r"allen county public library|allen_county", "IN"), (r"boston public library|bostonpubliclibrary", "MA"),
    (r"library of virginia|libraryofvirginia", "VA"), (r"north carolina|ncdhc|digitalnc", "NC"),
    (r"nappanee", "IN"), (r"jervis public library", "NY"), (r"lyrasis", ""),
    (r"fogler library", "ME"), (r"indiana state library", "IN"), (r"internet archive", ""),
]
CANADA = re.compile(r"\b(Ontario|Quebec|Québec|Nova Scotia|New Brunswick|Manitoba|Saskatchewan|Alberta|British Columbia|"
                    r"Canada|Prince Edward Island|Newfoundland)\b")
FOREIGN = re.compile(r"\b(England|Scotland|Ireland|Australia|New Zealand|India|Philippines|China|Japan|Germany|"
                     r"Turkey|Greece|South Africa|Jamaica|Puerto Rico|Hawaii Territory|Cuba|Mexico)\b")


def as_list(v):
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def state_from_text(s, town_out, lower_ok=False):
    """Return a postal code from one string, or None. Sets town_out[0] if a town is seen."""
    if not s:
        return None
    if RE_WASH_STATE.search(s):
        return "WA"
    m = RE_LC.search(s)
    if m:
        if m.group(2):
            town_out[0] = town_out[0] or m.group(2).strip()
        return NAME2ABBR[m.group(1).lower()]
    m = RE_PAREN.search(s)
    if m:
        ab = OLD_ABBR.get(re.sub(r"\s+", " ", m.group(2)).replace(". ", ". ").strip(".")) or \
            OLD_ABBR.get(m.group(2).replace(" ", "").strip("."))
        if ab:
            if m.group(1):
                town_out[0] = town_out[0] or m.group(1).strip(" ,")
            return ab
    for rx, kind in ((RE_COMMA_NAME, "name"), (RE_COMMA_OLD, "old"), (RE_COMMA_POSTAL, "postal")):
        for m in rx.finditer(s):
            town, st = m.group(1), m.group(2)
            if kind == "name":
                ab = NAME2ABBR[st.lower()]
            elif kind == "old":
                ab = OLD_ABBR.get(st) or OLD_ABBR.get(st.replace(" ", ""))
            else:
                ab = st
            if not ab:
                continue
            if re.search(r"(High School|School|College|University|Academy|Inc|Co)$", town):
                town = None
            town_out[0] = town_out[0] or town
            return ab
    m = (RE_BARE_I if lower_ok else RE_BARE).search(s)
    if m:
        return NAME2ABBR[m.group(1).lower()]
    return None


def parse_state(it):
    town = [None]
    # coverage, then subject, title, description, publisher, creator, contributor
    for src in ("coverage", "subject", "title", "description", "publisher", "creator", "contributor"):
        vals = as_list(it.get(src))
        for v in vals:
            v = v.strip()
            if src in ("subject", "coverage"):  # bare tag "NJ" / "Indiana" / "Mass."
                vv = v.strip(" .,;")
                if vv in STATES:
                    return vv, src, town[0]
                if vv.lower() in NAME2ABBR:
                    return NAME2ABBR[vv.lower()], src, town[0]
                if vv in OLD_ABBR:
                    return OLD_ABBR[vv], src, town[0]
            st = state_from_text(v, town, lower_ok=(src == "subject"))
            if not st and src in ("title", "creator"):
                mt = RE_TRAIL_POSTAL.search(v)
                if mt:
                    st = mt.group(1)
            if st:
                return st, src, town[0]
    blob = " ".join(as_list(it.get("contributor")) + as_list(it.get("sponsor")) + as_list(it.get("collection"))).lower()
    for rx, st in CONTRIB_STATE:
        if st and re.search(rx, blob):
            return st, "contributor_library", town[0]
    return "", "none", town[0]


RE_RANGE = re.compile(r"\b(1[89]\d\d)\s*[-–/]\s*(\d{2}|\d{4})\b")
RE_YEAR = re.compile(r"\b(1[89]\d\d|20[0-3]\d)\b")


def year_from_text(s):
    if not s:
        return None
    m = RE_RANGE.search(s)
    if m:
        a, b = m.group(1), m.group(2)
        later = int(a[:2] + b) if len(b) == 2 else int(b)
        if 0 < later - int(a) <= 2:
            return later
    ys = [int(y) for y in RE_YEAR.findall(s) if 1850 <= int(y) <= 2030]
    return max(ys) if ys else None


def parse_year(it):
    title = " ".join(as_list(it.get("title")))
    # A season range in the title ("1923-24") is the graduation year even when `year` says 1923.
    m = RE_RANGE.search(title)
    y = it.get("year")
    try:
        y = int(str(y)[:4]) if y not in (None, "") else None
    except ValueError:
        y = None
    if y and 1800 <= y <= 2030:
        if m:
            ty = year_from_text(title)
            if ty and ty == y + 1:
                return ty, "title"
        return y, "year_field"
    d = " ".join(as_list(it.get("date")))
    md = re.match(r"\s*(1[89]\d\d|20\d\d)", d)
    if md:
        return int(md.group(1)), "date_field"
    ty = year_from_text(title)
    if ty:
        return ty, "title"
    dy = year_from_text(" ".join(as_list(it.get("description"))))
    if dy:
        return dy, "description"
    return None, "none"


SCHOOL_WORDS = (r"(?:Junior[- ]Senior High School|Senior High School|Junior High School|Jr\.? High School|High School|"
                r"Jr\.? High|Grammar School|Elementary School|Grade School|Public Schools?|Free Academy|Academy|"
                r"Seminary|Normal School|Normal College|Teachers College|College|University|Institute|Polytechnic|School)")
RE_SCHOOL = re.compile(r"((?:[A-Z][\w.'&-]*\.?\s+|(?:of|and|for|the|de|St\.)\s+){0,6}" + SCHOOL_WORDS + r")(?:\s+(?:of|for)\s+[A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3})?")


def parse_school(it):
    for src in ("creator", "title", "publisher", "subject"):
        for v in as_list(it.get(src)):
            v = re.sub(r"\s*--.*$", "", v) if src == "subject" else v
            v = re.sub(r"\([^)]*\)", "", v)
            m = RE_SCHOOL.search(v)
            if m:
                s = m.group(0).strip(" ,.-")
                s = re.sub(r"^(The|THE)\s+", "", s)
                s = re.sub(r"^(?:\d{4}\s+)", "", s)
                if len(s.split()) >= 2 and not re.match(r"^(Public|High|Senior|Junior)\s+School$", s):
                    return s
    return ""


RE_JH = re.compile(r"\b(junior high|jr\.? high|intermediate school|middle school)\b", re.I)
RE_HS_ABBR = re.compile(r"\b[A-Z]{1,4}HS\b|\b[A-Z][\w.'-]+\s+High\b(?!\s+(?:Point|Bridge|Street|Rock))|(?<!Military )(?<!Naval )\bAcademy\b")
RE_ELEM = re.compile(r"\b(elementary|grammar school|grade school|primary school|grammar grades)\b", re.I)
RE_HS = re.compile(r"\b(high school|senior high|h\.\s?s\.|hs|high schools|free academy|secondary school|"
                    r"high school yearbooks|class of 19\d\d|senior class)\b", re.I)
RE_COLLEGE = re.compile(r"\b(college|university|seminary|normal school|normal college|institute|polytechnic|"
                        r"teachers college|school of (?:medicine|nursing|law|pharmacy|dentistry|mines)|"
                        r"nursing school|training school for nurses|textile school|conservatory|military academy|naval academy|"
                        r"theological|law school|medical school)\b", re.I)


def parse_level(it, school):
    primary = " ".join(as_list(it.get("title")) + as_list(it.get("creator")) + as_list(it.get("publisher")) + [school])
    subj = " ".join(as_list(it.get("subject")))
    coll = " ".join(as_list(it.get("collection")))
    for text in (primary, primary + " " + subj, coll):
        if RE_JH.search(text):
            return "junior_high"
        if RE_HS.search(text) or RE_HS_ABBR.search(text):
            return "high_school"
        if RE_ELEM.search(text):
            return "elementary"
        if RE_COLLEGE.search(text) or re.search(r"college yearbooks|universit", text, re.I):
            return "college"
    return "unknown"


RE_REFYB = re.compile(r"\b(statistic|yearbook of (?!the class)|year ?book of agriculture|almanac|agricultur|"
                      r"\bfao\b|conference|church|synod|diocese|association|society|federation|congress|"
                      r"yearbook of the (?!senior|class)|commission|department of|bureau|industr|trade|"
                      r"chamber of commerce|club year ?book|woman'?s club|garden club|lodge|masonic|"
                      r"daughters of|sons of|grange)\b", re.I)
DOC_RULES = [
    ("commencement_program", r"\b(commencement|graduation exercises|baccalaureate|class day exercises|exercises of the graduating)\b"),
    ("catalog", r"\b(catalog(ue)?|bulletin|register of|announcement of courses|annual announcement|course of study|courses of study|prospectus|handbook)\b"),
    ("newspaper", r"\b(newspaper|student newspapers|weekly|news\b|gazette|courier|herald|tribune|journal\b|bi-weekly|semi-monthly)"),
    ("annual_report", r"\b(annual report|biennial report|town report|town and school report|school report|report of the|reports of the|superintendent of schools|school committee|board of education|treasurer)\b"),
    ("proceedings", r"\b(minutes of|annual meeting|annual session|proceedings|transactions|teachers'? association|convention)\b"),
    ("directory", r"\b(directory|city directory|telephone)\b"),
    ("literary_magazine", r"\b(devoted to|literary magazine|monthly|quarterly|magazine|vol\.\s*\d+,?\s*no\.)\b"),
    ("military_unit_book", r"\b(naval training|training center|army air|air field|squadron|regiment|battalion|division|cruise book|uss\b|camp\s+[A-Z])"),
]


def parse_doc_type(it, level):
    title = " ".join(as_list(it.get("title")))
    subj = " ".join(as_list(it.get("subject")))
    coll = as_list(it.get("collection"))
    text = title + " | " + subj
    title_sig = bool(re.search(r"year ?book|annual|school annuals", text, re.I))
    # "class book"/"senior class" also name 19th-c. textbooks ("The American first class book"):
    # count them only with a class year in the title.
    if not title_sig and re.search(r"class ?book|senior class|class of", title, re.I) and \
            re.search(r"\b(?:18[6-9]\d|19[0-6]\d)\b", title) and not re.search(r"\b(for|of) (the )?use|lectures?|sermon|poem", title, re.I):
        title_sig = True
    coll_sig = "yearbooks" in coll or any("yearbook" in c.lower() for c in coll)
    for dt, rx in DOC_RULES:
        if re.search(rx, title, re.I) or (dt in ("newspaper", "catalog") and re.search(rx, subj, re.I)
                                          and not re.search(r"yearbook", subj, re.I)):
            # an explicit yearbook title wins over weak doc-type words in subjects
            if dt in ("newspaper", "literary_magazine") and re.search(r"year ?book|annual", title, re.I):
                continue
            return dt
    school_ctx = level != "unknown" or re.search(r"school|class of|senior|students|graduat", text, re.I)
    if any(c.startswith("pub_") for c in coll) and not school_ctx:
        return "reference_yearbook"
    if re.search(r"year ?book|annual", title, re.I) and RE_REFYB.search(title) and not school_ctx:
        return "reference_yearbook"
    if (title_sig and (school_ctx or coll_sig)) or (coll_sig and school_ctx):
        return "yearbook"
    if title_sig or coll_sig:
        return "yearbook_uncertain"
    return "other"


# --- identifier year (fix for serially catalogued yearbooks) -------------------------------------------------
# Libraries (Allen County PL above all) catalogue a run of yearbooks as one serial, so IA's `date`/`year` is the
# serial's FIRST year (cruiser1947shel: date 1927, "first published in 1927 ... Description based on: 1979").
# The identifier, auto-built by IA from title stem + volume year + creator (cruiser1947shel), carries the volume.
RE_ID_RANGE = re.compile(r"(?<!\d)(18[5-9]\d|19\d\d|20[0-2]\d)[-_](\d{2})(?!\d)")
RE_ID_YEAR = re.compile(r"(?<!\d)(18[5-9]\d|19\d\d|20[0-2]\d)(?!\d)")
RE_ID_STAMP = re.compile(r"\d{8}_(\d{4})(?!\d)")  # "_20210729_1332": upload time stamp, not a year
RE_AUTO_ID = re.compile(r"^[a-z][a-z0-9]*?(18[5-9]\d|19\d\d|20[0-2]\d)[a-z]{2,4}(_\d+)?$")
RE_SERIAL_NOTE = re.compile(r"first published|description based on|\bbegan\b|began with|\bvol\. ?1\b|\bv\. ?1\b|"
                            r"some vols|volumes?\s*:|issues lack|ceased|none published", re.I)


def id_year(iid):
    s = RE_ID_STAMP.sub("", iid)
    m = RE_ID_RANGE.search(s)
    if m:
        a, b = int(m.group(1)), int(m.group(1)[:2] + m.group(2))
        if 0 < b - a <= 2:
            return b
    ys = RE_ID_YEAR.findall(s)
    return int(ys[0]) if ys else None


def title_stem(t):
    t = re.sub(r"\b(18|19|20)\d\d\b", " ", (t or "").lower())
    return " ".join(re.sub(r"[^a-z]+", " ", t).split())


def clean(s, n=None):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s[:n] if n else s


def build_rows(queries):
    items, hits = {}, collections.defaultdict(list)
    for name, _ in queries:
        d = os.path.join(CACHE_DIR, name)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.startswith("page_"):
                continue
            for it in json.load(open(os.path.join(d, f)))["items"]:
                iid = it["identifier"]
                items.setdefault(iid, it)
                if name not in hits[iid]:
                    hits[iid].append(name)
    print(f"{len(items)} unique identifiers before year filter")
    # serial groups: same title stem + contributor + catalogue year, whose identifiers carry >= 2 different years
    parsed, groups = {}, collections.defaultdict(set)
    for iid, it in items.items():
        y, src = parse_year(it)
        parsed[iid] = (y, src, id_year(iid))
        key = (title_stem(" ".join(as_list(it.get("title")))), " ".join(as_list(it.get("contributor"))), y)
        if parsed[iid][2]:
            groups[key].add(parsed[iid][2])
    serial_keys = {k for k, v in groups.items() if len(v) >= 2 and k[2]}
    rows = []
    for iid, it in items.items():
        if it.get("mediatype") not in (None, "texts"):
            continue
        year, ysrc, iy = parsed[iid]
        catalog_year = None
        if iy and iy != year:
            key = (title_stem(" ".join(as_list(it.get("title")))), " ".join(as_list(it.get("contributor"))), year)
            desc = " ".join(as_list(it.get("description")))
            ty = year_from_text(" ".join(as_list(it.get("title"))))
            if ty == iy:  # title and identifier agree against the catalogue date (e.g. typo 1848 for 1948)
                catalog_year, year, ysrc = year, iy, "title"
            elif year is None or ysrc in ("description", "none"):
                catalog_year, year, ysrc = year, iy, "identifier"
            elif iy > year and (key in serial_keys or RE_SERIAL_NOTE.search(desc) or RE_AUTO_ID.match(iid)):
                catalog_year, year, ysrc = year, iy, "identifier"
        if year and year > MAX_YEAR:
            continue
        state, ssrc, town = parse_state(it)
        if not town:
            cov = as_list(it.get("coverage"))
            if cov and "," in cov[0] and state:
                town = cov[0].split(",")[0].strip()
        school = parse_school(it)
        level = parse_level(it, school)
        doc_type = parse_doc_type(it, level)
        notes = []
        allt = " ".join(as_list(it.get("title")) + as_list(it.get("subject")) + as_list(it.get("coverage"))
                        + as_list(it.get("creator")) + as_list(it.get("publisher")))
        if not state:
            m = CANADA.search(allt) or FOREIGN.search(allt)
            if m:
                notes.append(f"non_us?:{m.group(1)}")
        lang = " ".join(as_list(it.get("language")))
        if lang and not re.search(r"eng|english", lang, re.I):
            notes.append(f"lang:{clean(lang, 20)}")
        if catalog_year:
            notes.append(f"catalog_year={catalog_year}")
        if ssrc == "contributor_library":
            notes.append("state_from_holding_library")
        imgc = it.get("imagecount")
        rows.append({
            "source": "internet_archive", "id": iid, "url": f"https://archive.org/details/{iid}",
            "title": clean(" ".join(as_list(it.get("title"))), 300), "school": clean(school, 120),
            "town": clean(town, 60), "county": "", "state": state, "year": year or "", "year_source": ysrc,
            "state_source": ssrc, "level": level, "doc_type": doc_type,
            "page_count": imgc if imgc not in (None, "") else "",
            "contributor": clean("; ".join(as_list(it.get("contributor"))), 150),
            "collection": clean(";".join(c for c in as_list(it.get("collection")) if not c.startswith("fav-")), 200),
            "query_hits": ";".join(hits[iid]), "notes": ";".join(notes),
        })
    rows.sort(key=lambda r: r["id"])
    return rows


def fill_imagecount(rows):
    miss = [r for r in rows if r["page_count"] == "" and r["doc_type"] in ("yearbook", "yearbook_uncertain")]
    print(f"{len(miss)} yearbook rows lack imagecount")
    if len(miss) >= 3000:
        print("  too many; leaving blank")
        return
    cpath = os.path.join(CACHE_DIR, "_imagecount.json")
    cache = json.load(open(cpath)) if os.path.exists(cpath) else {}
    for i, r in enumerate(miss):
        if r["id"] not in cache:
            try:
                cache[r["id"]] = get(f"https://archive.org/metadata/{r['id']}/metadata/imagecount", {}).get("result")
            except RuntimeError:
                cache[r["id"]] = None
            if i % 100 == 0:
                json.dump(cache, open(cpath, "w"))
        if cache[r["id"]]:
            r["page_count"] = cache[r["id"]]
    json.dump(cache, open(cpath, "w"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parse-only", action="store_true")
    ap.add_argument("--fetch-imagecount", action="store_true")
    a = ap.parse_args()
    os.makedirs(CACHE_DIR, exist_ok=True)
    qs = all_queries()
    json.dump(qs, open(os.path.join(CACHE_DIR, "_queries.json"), "w"), indent=1)
    if not a.parse_only:
        for name, q in qs:
            print(f"query {name}: {q[:160]}", flush=True)
            harvest(name, q)
    rows = build_rows(qs)
    if a.fetch_imagecount:
        fill_imagecount(rows)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows -> {OUT}")


if __name__ == "__main__":
    main()
