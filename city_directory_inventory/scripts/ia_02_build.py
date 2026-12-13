#!/usr/bin/env python3
"""Stage IA-2: build interim/ia_volumes.csv (SPEC schema) from the cached IA search results.

Inputs : raw/ia/*.json.gz and raw/ia/_queries.json written by ia_01_search.py (no network access).
Outputs: interim/ia_volumes.csv          one row per in-scope IA item
         interim/ia_excluded.csv         dropped items with the reason
         interim/sources_checked_ia.csv  every query / collection crawl

Parsing order for place/state: LC-style subject headings ("Topeka (Kan.) -- Directories",
"Leavenworth, Kan. -- Directories"), title patterns ("Moline, Illinois", "(Marion County, Ind.)",
"Kansas state gazetteer"), known city names (scripts/ia_places.py, ht_common.CITIES and
interim/census_places.csv when present), then the publisher's imprint place.
"""
import collections
import csv
import gzip
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ia_places import STATES, MAJOR_CITIES  # noqa: E402

try:  # share normalisation with the HathiTrust stage so volume_keys line up
    from ht_common import (norm_place, slug, publisher_slug, load_city_index,  # noqa: E402
                           STATE_NAMES as HT_STATE_NAMES, OTHER_STATES)
except Exception:  # pragma: no cover - minimal fallbacks
    raise SystemExit("ia_02_build.py needs scripts/ht_common.py (shared normalisation helpers)")

BASE = os.path.dirname(HERE)
RAW = os.path.join(BASE, "raw", "ia")
INTERIM = os.path.join(BASE, "interim")
YMIN, YMAX = 1880, 1930

COLUMNS = ["state", "place", "county", "place_list", "directory_type", "title", "publisher", "year_start",
           "year_end", "repository", "repository_id", "url", "access", "ocr_text_available",
           "has_classified_business_section", "digitizing_source", "volume_key", "match_method",
           "confidence", "notes"]

# --------------------------------------------------------------------------- state name lookup


def _abbr_key(s):
    return re.sub(r"[^a-z]", "", s.lower())


ABBR = {}  # normalised abbreviation/name -> state code (all US states)
for st, names in list(HT_STATE_NAMES.items()) + list(OTHER_STATES.items()):
    for n in names:
        k = _abbr_key(n)
        if k and k not in ABBR:
            ABBR[k] = st
ABBR.update({"ia": "IA", "o": "OH", "kas": "KS", "ills": "IL", "ill": "IL", "dak": "SD", "dakota": "SD",
             "dakotaterritory": "SD", "it": "OK", "indt": "OK", "indianterritory": "OK", "oklat": "OK",
             "oklaterr": "OK", "oklahomaterritory": "OK", "wisc": "WI", "mich": "MI", "minn": "MN",
             "nebr": "NE", "neb": "NE", "ndak": "ND", "sdak": "SD", "nodak": "ND", "sodak": "SD"})


def state_of(token):
    return ABBR.get(_abbr_key(token or ""))


# Full state names (and unambiguous abbreviations) searched as free text.
def _state_regex(states, full_only=False):
    pats = []
    for st in states:
        for n in (HT_STATE_NAMES.get(st) or OTHER_STATES.get(st) or []):
            if full_only and "." in n:
                continue
            if n in ("O.", "Me.", "La.", "Pa.", "Mo.", "Ia.", "Or.", "Ind.", "Del.", "Ga.", "Va.",
                     "Miss.", "Wash.", "Dakota", "Mass."):
                continue  # too ambiguous as free text (Mo. ok only in parentheses/after comma)
            pats.append(re.escape(n))
    pats.sort(key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z])(" + "|".join(pats) + r")(?![A-Za-z])")


INSCOPE_RE = _state_regex(STATES)
OTHER_RE = _state_regex([s for s in OTHER_STATES if s not in STATES], full_only=False)
FULLNAME = {}
for st in STATES:
    FULLNAME[HT_STATE_NAMES[st][0].lower()] = st

# --------------------------------------------------------------------------- place index
from ht_common import CITIES as HT_CITIES  # noqa: E402

CURATED = {}  # curated larger places: lower name -> set(states); may imply the state on their own
for st, cs in MAJOR_CITIES.items():
    for c in cs:
        CURATED.setdefault(c.lower(), set()).add(st)
for st, cs in HT_CITIES.items():
    if st in STATES:
        for c in cs.split("|"):
            CURATED.setdefault(c.lower(), set()).add(st)
CITY_IDX = load_city_index(min_pop=2500)  # adds census_places.csv (if present): needs a state cue
for k, v in CURATED.items():
    CITY_IDX.setdefault(k, set()).update(v)
MAJOR_KEYS = {}  # the larger cities only (ia_places.MAJOR_CITIES): may imply the state on their own
for st, cs in MAJOR_CITIES.items():
    for c in cs:
        MAJOR_KEYS.setdefault(c.lower(), set()).add(st)
_PREV_OK = {"the", "of", "and", "in", "for", "greater", "polk", "directory", "city", "new", "official"}


def _prev_ok(text, start):
    """False when the city name is the tail of a longer proper name ("Salt Lake City", "North Atlantic")."""
    m = re.search(r"([A-Za-z.'’]+)\s*$", text[:start])
    if not m:
        return True
    w = m.group(1)
    return not w[:1].isupper() or w.lower() in _PREV_OK or w.endswith(("'s", "’s", "s'"))


# In-scope city names shared with notable places elsewhere (US or abroad): never imply a state alone.
HOMONYMS = {"newark", "portsmouth", "quincy", "aberdeen", "burlington", "woodstock", "jacksonville",
            "lexington", "norfolk", "wilmington", "charlotte", "danville", "harrisburg", "trenton", "spencer",
            "lawrence", "lowell", "manchester", "kingston", "london", "windsor", "sault ste. marie",
            "st. thomas", "stratford", "waterloo", "cambridge", "bristol", "greenville", "florence",
            "middletown", "mansfield", "marietta", "cairo", "emporia", "maryville", "fulton", "boonville",
            "hastings", "jamestown", "ardmore", "lafayette", "huntington", "goshen", "pittsburg",
            "marshfield", "ashland", "centralia", "hammond", "anderson", "norman", "glasgow", "belleville",
            "elmira", "oswego", "concordia", "great bend",
            "napoleon", "st. charles", "st. joseph", "augusta", "new castle",
            "washington", "albion", "hudson", "dover",
            "kenton", "bellevue", "covington", "mitchell", "durant", "clinton", "fairfield"}
# Names that are too common as words to match on their own in titles.
CITY_STOP = {"lincoln", "marion", "independence", "washington", "madison", "columbus", "clinton", "york",
             "union", "warren", "franklin", "jackson", "monroe", "lancaster", "delaware", "mexico",
             "nevada", "lebanon", "peru", "paris", "canton", "salem", "princeton", "virginia",
             "superior", "decatur", "newton", "austin", "marshall", "ottawa", "mount vernon", "fremont",
             "alliance", "boone", "lead", "huron", "sidney", "hancock", "manhattan", "aurora", "auburn",
             "portland", "cambridge", "springfield", "kansas city", "richmond", "bloomington",
             "watertown", "ada", "perry", "chester", "benton", "dixon", "elgin", "ames", "plymouth",
             "brazil", "sterling", "rochester", "bedford", "frankfort", "warsaw", "columbia", "medina",
             "kent", "milford", "athens", "oxford", "oregon", "berlin", "hamilton", "dayton", "troy",
             "geneva", "freeport", "norwood", "lakewood", "highland park", "oak park", "rockford",
             "carthage", "elkhart", "winona", "red wing", "albert lea"}
CITY_NAMES_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(re.escape(c.title() if c.islower() else c) for c in sorted(
        {k for k in CITY_IDX if len(k) >= 4 and (not re.match(
            r"(illinois|indiana|iowa|kansas|michigan|minnesota|missouri|nebraska|ohio|wisconsin|oklahoma|"
            r"dakota|north|south) ", k) or k in ("kansas city", "michigan city", "iowa city", "nebraska city",
                                                "oklahoma city", "missouri valley", "wisconsin rapids",
                                                "south bend", "north platte", "south omaha",
                                                "north chicago", "south chicago"))},
        key=len, reverse=True)) + r")(?![A-Za-z]|'s|’s)")
# City names containing a state name: masked before looking for state names.
STATE_IN_CITY_RE = re.compile(r"\b((?:Michigan|Kansas|Iowa|Nebraska|Oklahoma|Arkansas|Dakota|Carson|"
                              r"Virginia|Jefferson) City|Missouri Valley|Wisconsin (?:Rapids|Dells)|"
                              r"Indiana Harbor|Washington Court House|Minnesota Lake)\b")

# --------------------------------------------------------------------------- classification regexes
DIR_RE = re.compile(r"director(y|ies|io)|gazet+eer|blue book|business guide|city guide|householders|"
                    r"business register|street guide|business mirror|adressbuch|"
                    r"\bdirecto\b|\bdir\b", re.I)
EXCLUDE_PATTERNS = [
    ("alumni/school", r"alumn|graduate|class of 1|school officials|teachers|educational directory|"
                      r"school directory|college|university|student|faculty|yearbook|seminary"),
    ("medical", r"physician|medical|dental|dentist|nurses|hospital|veterinar|pharmac|druggist|"
                r"homoeopath|osteopath|surgeon"),
    ("post-office list", r"post[- ]?offices?\b(?!.*director)|postal guide|list of post"),
    ("fraternal/membership", r"masonic|freemason|lodges?\b|odd fellows|knights of|grand army|g\.a\.r\.|"
                             r"members|membership|club\b|clubs\b|league|"
                             r"daughters of|sons of|legion"),
    ("non-local", r"sailing|ocean|navigation|pilot|exposition|world's fair|social service|charities|"
                  r"public schools|school directory|missionar"),
    ("trade/professional", r"bankers?|banks\b|lumber|hardware|grain|millers|elevator|jewel|shippers|"
                           r"railway|railroad|newspaper|advertis|insurance|lawyers|attorneys|legal "
                           r"directory|architects|manufacturers' directory of the united|"
                           r"commercial travelers|traveling men|creamer|dairy|florist|nurserymen|"
                           r"booksellers|printers|music trade|automobile|garage|motor|oil|mining|"
                           r"coal operators|brewers|retail|wholesale grocers|implement|poultry|breeders|"
                           r"live stock|livestock|herd book|stud book|price list|catalog|nursery|seeds?\b"),
    ("government/official", r"official register|official directory|legislative|legislature|"
                            r"state officers|county officers|officials|government|manual|roster|"
                            r"\bcourts?\b|charities|institutions|libraries|library directory|"
                            r"agricultur|extension|weather|census"),
    ("non-directory reference", r"gazetteer of the world|gazetteer of the united states|world gazetteer|"
                                r"geographical|dictionary|atlas of the world|history of|biographical|"
                                r"portrait and biographical|index of|genealogy of|family|cemetery|obituar|"
                                r"marriage|births|deaths|plat book(?!.*director)"),
]
EXCLUDE_RES = [(r, re.compile(p, re.I)) for r, p in EXCLUDE_PATTERNS]
FLAG_PATTERNS = [
    ("telephone", r"^(?!.*\b(city|business|general) directory).*(telephone|phone book|\bphone\b)"),
    ("church", r"church|yearly meeting|friends meeting|mission\b|parish|congregation|diocese|catholic|lutheran|methodist|baptist|presbyterian|"
               r"episcopal|synagogue|evangelical|cathedral"),
    ("plat-patrons", r"patrons|plat|atlas"),
    ("social-register", r"blue book|social directory|society directory|elite|social register|club list"),
    ("street-guide", r"street guide|street directory|street index"),
]
FLAG_RES = [(f, re.compile(p, re.I)) for f, p in FLAG_PATTERNS]
STATE_BLUEBOOK_RE = re.compile(r"^(the )?(official )?(state of )?\w+( state)? blue ?book", re.I)

YEAR_RANGE_RE = re.compile(r"(?<!\d)(1[6-9]\d\d|20[0-3]\d)\s*(?:-|–|to|/|and|&)\s*'?(\d{1,4})(?!\d)")
YEAR_RE = re.compile(r"(?<!\d)(1[6-9]\d\d|20[0-3]\d)(?!\d)")


def as_list(v):
    if v is None:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def j(v, sep=" ; "):
    return sep.join(as_list(v))


def parse_years(text):
    """Return (start, end, how) from a title/volume string, or (None, None, None)."""
    if not text:
        return None, None, None
    t = text
    m = YEAR_RANGE_RE.search(t)
    if m:
        a = int(m.group(1))
        b = m.group(2)
        if len(b) <= 2:
            b = int(str(a)[: 4 - len(b)] + b)
        else:
            b = int(b)
        if a <= b <= a + 12:
            return a, b, "range"
    ys = sorted({int(y) for y in YEAR_RE.findall(t)})
    ys = [y for y in ys if 1780 <= y <= 2039]
    if not ys:
        return None, None, None
    if len(ys) == 1:
        return ys[0], ys[0], "single"
    return ys[0], ys[-1], "multi"


SUBJ_HEAD_RE = re.compile(
    r"([A-Z][A-Za-z.' -]{1,40}?)\s*(?:\(([A-Za-z. ]{1,25})\)|,\s*([A-Z][A-Za-z. ]{1,20}?))\s*-+\s*"
    r"(Directories|Gazetteers|Commerce -+ Directories|Telephone directories)", re.U)
STATE_HEAD_RE = re.compile(r"(?<![A-Za-z(,] )\b([A-Z][a-z]+(?: [A-Z][a-z]+)?)\s*-+\s*(Directories|Gazetteers|"
                           r"Commerce -+ Directories|Industries -+ Directories)")
PAREN_PLACE_RE = re.compile(r"([A-Z][A-Za-z.' ]{2,40}?)\s*\(([A-Z][A-Za-z.' ]*?County)?,?\s*([A-Za-z. ]{2,20})\)")
COMMA_PLACE_RE = re.compile(r"([A-Z][A-Za-z.']+(?: [A-Z][A-Za-z.']+){0,2}),\s*\[?([A-Z][A-Za-z.]{1,14}"
                            r"(?: ?[A-Z][a-z.]{1,10})?)\]?(?=[\s,.:;)\]]|$)")
COUNTY_RE = re.compile(r"\b([A-Z][A-Za-z.']+(?: [A-Z][A-Za-z.']+)?) [Cc]ount(?:y|ies)\b")
COUNTY_STOP = {"The", "And", "Directory", "Of", "Polk's", "City", "Rural", "Farmers", "Atlas", "History",
               "Business", "Gazetteer", "Historical", "Illustrated", "Standard", "Official", "Each", "Every",
               "Said", "Its", "Their", "Twin", "New", "Plat", "Book", "Telephone"}


PUB_PREFIX_RE = re.compile(
    r"^((the|a|official|complete|revised|general|illustrated|historical|annual|city|town|village|"
    r"of|and|in|for|r\.\s*l\.\s*polk\s*&\s*co\.?'?s?|polk'?s?|[A-Z][a-z]+(?:'s|s'|’s)|\d{4}(?:-\d+)?)\s+)+",
    re.I)


def clean_place(p):
    p = PUB_PREFIX_RE.sub("", p.strip())
    p = re.sub(r"^(city|town|village) of\s+", "", p, flags=re.I)
    if not (p.lower() in CITY_IDX and re.search(r"\bcity$", p, re.I)):
        p = re.sub(r"\s+(city|directory|county)$", "", p, flags=re.I)
    return norm_place(p)


# Local collections whose items are (almost) all from one state / place; used as a state cue and,
# for single-city directory collections, as the place when the title names none.
COLLECTION_STATE = {
    "LakeCoDirectories": ("IN", ""), "saginaw-city-directories": ("MI", "Saginaw"),
    "akron-summit-directories": ("OH", "Akron"), "indianapolispubliclibrarycitydirectories": ("IN", "Indianapolis"),
    "indianapolispubliclibrary": ("IN", ""), "desmoinesandpolkcountycitydirectories": ("IA", "Des Moines"),
    "dunncountydirectories": ("WI", ""), "nafcpubliclibrary": ("IN", ""), "ypsilantihistoricalsociety": ("MI", ""),
    "illinois_state_lib": ("IL", ""), "indianastatelibrary": ("IN", ""), "indiana-state-archives": ("IN", ""),
    "momence-Illinois-history-and-genealogy-resources": ("IL", "Momence"), "vigo-library": ("IN", ""),
    "kalamazoopubliclibrary": ("MI", ""), "lickingcountylibrary": ("OH", ""), "eckhartpubliclibrary": ("IN", ""),
    "indiana-room": ("IN", ""), "michigan_books": ("MI", ""), "carli_lib": ("IL", ""),
    "clevelandpubliclibrary": ("OH", ""), "clevelandpubliclibrarymicrofilm": ("OH", ""),
    "toledolucascountypubliclibrary": ("OH", ""), "kckplks": ("MO", ""), "tulplok": ("OK", ""),
    "flintpubliclibrary": ("MI", ""), "flintmemoriallibrary": ("MI", ""), "dixonpubliclibrary": ("IL", ""),
    "gosheninpubliclibrary": ("IN", ""), "chicagoheightspubliclibrary": ("IL", ""), "sschlibrary": ("IL", ""),
    "poplar-bluff-library": ("MO", ""), "delawarecountydistrictlibrary": ("OH", ""),
    "statelibraryofohio": ("OH", ""), "minnesotahistoricalsociety": ("MN", ""),
    "universityofwisconsinstoutarchives": ("WI", ""), "Ames-History-Archives": ("IA", "Ames"), "niulibrarydigitalinitiatives": ("IL", ""),
}


_ALL_STATE_WORDS = {n.lower() for v in list(HT_STATE_NAMES.values()) + list(OTHER_STATES.values()) for n in v}
_NONPLACE = re.compile(r"\b(church|society|company|club|school|college|lodge|association|hall|building|"
                       r"congregation|parish|hospital|bank|union|league|guard|exchange)\b", re.I)


def _plausible_place(p):
    """A parsed place string that is not a state name and not an institution ("England Church Chicago")."""
    if p.lower() in _ALL_STATE_WORDS or _NONPLACE.search(p):
        return False
    return p.lower() in CITY_IDX or len(p.split()) <= 2


def detect(doc):
    """Return dict(states=Counter, places=[(state, place, how)], counties=[(state, county)], other=set)."""
    title = j(doc.get("title"))
    subj = j(doc.get("subject"))
    cov = j(doc.get("coverage"))
    pub = j(doc.get("publisher"))
    desc = j(doc.get("description"))
    title = STATE_IN_CITY_RE.sub(lambda m: "X" * len(m.group(0)), title)
    titlec = j(doc.get("title"))
    if titlec == titlec.lower():
        titlec = titlec.title()
    states = collections.Counter()
    other = set()
    places = []
    counties = []

    def add_state(st, w, how):
        if not st:
            return
        if st in STATES:
            states[st] += w
        else:
            other.add(st)

    # 1. LC subject headings
    for src, txt, w in (("subject", subj, 5), ("coverage", cov, 4), ("title", title, 3)):
        for m in SUBJ_HEAD_RE.finditer(txt):
            place, st = m.group(1).strip(), state_of(m.group(2) or m.group(3))
            if not st:
                continue
            add_state(st, w, src)
            if st in STATES:
                if re.search(r"\b(county|co\.?)$", place, re.I):
                    counties.append((st, norm_place(re.sub(r"\s*(county|co\.?)$", "", place, flags=re.I))))
                else:
                    places.append((st, clean_place(place), src + "-heading"))
        for m in STATE_HEAD_RE.finditer(txt):
            st = FULLNAME.get(m.group(1).lower())
            if st:
                add_state(st, w, src)
            elif _abbr_key(m.group(1)) in ABBR and len(m.group(1)) > 5:
                add_state(ABBR[_abbr_key(m.group(1))], 1, src)
    # 1a. imprint outside the US
    if re.match(r"\s*\[?(London|Edinburgh|Glasgow|Dublin|Toronto|Montreal|Ottawa|Hamilton, Ont|Winnipeg|"
                r"Vancouver|Calcutta|Bombay|Madras|Paris|Berlin|Leipzig)\b", pub):
        other.add("non-US imprint")
    # 1b. single-state local collections
    for c in as_list(doc.get("collection")):
        if c in COLLECTION_STATE:
            add_state(COLLECTION_STATE[c][0], 1, "collection")
    # 2. title / coverage patterns
    for txt, masked, w, src in ((titlec, title, 3, "title"), (cov, cov, 3, "coverage")):
        for m in PAREN_PLACE_RE.finditer(txt):
            st = state_of(m.group(3))
            if st:
                add_state(st, w, src)
                if st in STATES:
                    p = clean_place(m.group(1))
                    if not re.search(r"county|parish|township", m.group(1), re.I) and p.lower() not in FULLNAME:
                        places.append((st, p, src + "-paren"))
                    if m.group(2):
                        counties.append((st, norm_place(re.sub(r"\s*County$", "", m.group(2)))))
        for m in COMMA_PLACE_RE.finditer(txt):
            st = state_of(m.group(2))
            if not st or len(_abbr_key(m.group(2))) < 2:
                continue
            if st not in STATES and "." not in m.group(2) and m.group(2) in (
                    "Washington", "Georgia", "Columbia", "Virginia", "Nevada", "Delaware", "Florence",
                    "Vermont", "Maine", "Indiana", "Wyoming", "Oregon", "Texas", "Alabama", "Montana"):
                continue  # list of towns ("Vincennes, Washington, Petersburg"), not a state
            add_state(st, w, src)
            g1 = re.split(r"(?:'s|’s|s')\s+|\bCo\.?\s+|\b[Dd]irectory\s+(?:of\s+)?", m.group(1))[-1].strip()
            if not g1:
                continue
            p = clean_place(g1)
            if st in STATES and g1.lower().endswith(" county"):
                counties.append((st, norm_place(m.group(1)[:-7])))
            elif st in STATES and p and p.lower() not in FULLNAME and _plausible_place(p) and not re.search(
                    r"director|gazet|count(y|ies)|business|township", g1, re.I):
                places.append((st, p, src + "-comma"))
        for m in INSCOPE_RE.finditer(masked):
            add_state(state_of(m.group(1)), 2, src)
        for m in OTHER_RE.finditer(masked):
            st = state_of(m.group(1))
            if st and st not in STATES and m.group(1) not in ("Washington", "Georgia", "Columbia"):
                other.add(st)
    for m in INSCOPE_RE.finditer(subj):
        add_state(state_of(m.group(1)), 1, "subject")
    for m in OTHER_RE.finditer(subj):
        st = state_of(m.group(1))
        if st and m.group(1) not in ("Washington", "Georgia", "Columbia"):
            other.add(st)
    # counties in title
    for m in COUNTY_RE.finditer(title):
        name = m.group(1).split()[-1] if m.group(1).split()[0] in COUNTY_STOP else m.group(1)
        if name in COUNTY_STOP:
            continue
        counties.append((None, norm_place(name)))
    # 3. known city names in the title
    implied = collections.Counter()
    for m in CITY_NAMES_RE.finditer(titlec):
        name = m.group(1)
        key = name.lower()
        sts = CITY_IDX.get(key, set()) & set(STATES)
        if not sts:
            continue
        after = titlec[m.end():m.end() + 9].lower()
        if after.lstrip().startswith(("county", "co.", "co ", "township", "twp")):
            continue
        if states:
            cands = sts & set(states)
            if len(cands) == 1:
                places.append((next(iter(cands)), norm_place(name), "title-city"))
        elif (key in MAJOR_KEYS and len(MAJOR_KEYS[key]) == 1 and key not in CITY_STOP
              and key not in HOMONYMS and not other and _prev_ok(titlec, m.start())):
            st = next(iter(CURATED[key] & set(STATES)))
            implied[st] += 1
            places.append((st, norm_place(name), "title-city-implies-state"))
    if not states and len(implied) == 1:
        states.update({k: 2 for k in implied})
    # 3a. still no state: an in-scope place name in the title + a contributing library in that state
    if not states and not other:
        lib_states = {state_of(m.group(1)) for m in INSCOPE_RE.finditer(
            j(doc.get("contributor")) + " ; " + j(doc.get("sponsor")))} & set(STATES)
        for m in CITY_NAMES_RE.finditer(titlec):
            sts = CITY_IDX.get(m.group(1).lower(), set()) & lib_states
            if len(sts) == 1:
                st = next(iter(sts))
                states[st] += 1
                if titlec[m.end():m.end() + 9].lower().lstrip().startswith(("county", "co.")):
                    counties.append((st, norm_place(m.group(1))))
                else:
                    places.append((st, norm_place(m.group(1)), "title-city+library-state"))
                break
    # 3b. no place in the title: look for city names of the detected state in subjects / description
    if states and not places:
        for src, txt in (("subject-city", subj), ("description-city", desc[:600])):
            for m in CITY_NAMES_RE.finditer(txt):
                if txt[m.end():m.end() + 8].lower().lstrip().startswith(("county", "co.")):
                    continue
                sts = CITY_IDX.get(m.group(1).lower(), set()) & set(states)
                if len(sts) == 1:
                    places.append((next(iter(sts)), norm_place(m.group(1)), src))
            if places:
                break
    # 4. publisher imprint place ("Indianapolis : R.L. Polk"): refines the place only when the
    #    title/subject/coverage already put the item in that state.
    m = re.match(r"\s*\[?([A-Z][A-Za-z. ]{2,30}?)(?:,\s*\[?([A-Za-z. ]{2,15})\]?)?\s*:", pub)
    if m and states and not places and not counties:
        st = state_of(m.group(2)) if m.group(2) else None
        key = m.group(1).strip().lower()
        if st is None and key in MAJOR_KEYS:
            sts = MAJOR_KEYS[key] & set(states)
            st = next(iter(sts)) if len(sts) == 1 else None
        if st in states:
            places.append((st, norm_place(m.group(1)), "publisher-place"))
    return dict(states=states, other=other, places=places, counties=counties,
                title=title, subj=subj, pub=pub, desc=desc, cov=cov)


# --------------------------------------------------------------------------- per-item helpers
def google_ids(doc):
    ident = doc["identifier"]
    blob = " ".join([j(doc.get("source")), j(doc.get("description")), j(doc.get("external-identifier")),
                     j(doc.get("contributor")), j(doc.get("sponsor")), j(doc.get("collection"))])
    ids = []
    is_goog = bool(re.search(r"goog$", ident)) or bool(re.search(
        r"books\.google|google\.com/books|hathitrust|\bGoogle\b", blob))
    for m in re.finditer(r"books\.google\.[a-z.]+/books\?id=([A-Za-z0-9_-]{12})", blob):
        ids.append("gbid:" + m.group(1))
    for m in re.finditer(r"(?:hdl\.handle\.net/2027/|babel\.hathitrust\.org/cgi/pt\?id=)([a-z0-9]+\.[\w.$:/-]+)",
                         blob):
        ids.append("htid:" + m.group(1).rstrip(".;,"))
    oclc = set(as_list(doc.get("oclc-id")))
    for m in re.finditer(r"urn:oclc:record:(\d+)", blob):
        oclc.add(m.group(1))
    ids += ["oclc:" + o for o in sorted(oclc) if o.strip()]
    for l in as_list(doc.get("lccn")):
        ids.append("lccn:" + l.strip())
    return is_goog, list(dict.fromkeys(ids))


def digitizer(doc, is_goog):
    contrib = j(doc.get("contributor"))
    spons = j(doc.get("sponsor"))
    if is_goog or re.search(r"\bgoogle\b", spons + contrib, re.I):
        return "Google"
    if re.search(r"allen county", contrib, re.I):
        return "ACPL"
    if contrib:
        return contrib[:80]
    if spons:
        return spons[:80]
    sc = j(doc.get("scanningcenter"))
    if sc:
        return "IA scan (" + sc + ")"
    cols = set(as_list(doc.get("collection")))
    if cols & {"opensource", "community", "folkscanomy", "patron-library-collection"}:
        return "IA community upload"
    return "unknown"


def access_of(doc):
    cols = set(as_list(doc.get("collection")))
    restricted = str(doc.get("access-restricted-item", "")).lower() == "true"
    if restricted or cols & {"inlibrary", "printdisabled", "lendinglibrary", "browserlending"}:
        if "printdisabled" in cols and "inlibrary" not in cols and "lendinglibrary" not in cols:
            return "search_only", "IA print-disabled access only"
        return "search_only", "IA controlled lending (borrow only)"
    return "free_full_view", ""


def volume_key(state, place, ys, ye, pub, dtype="", county=""):
    """Same construction as ht_03_build.py, so one edition gets one key across repositories."""
    yr = "unk" if ys is None else (str(ys) if ye in (None, ys) else f"{ys}-{ye}")
    pl = "state" if dtype == "state_gazetteer" else slug(place or (county + " county" if county else ""))
    return f"{state}|{pl}|{yr}|{publisher_slug(pub)}"


def first_publisher(doc):
    pub = j(doc.get("publisher"), sep="; ")
    creator = j(doc.get("creator"), sep="; ")
    if pub:
        p = re.sub(r"^[^:]{2,40}:\s*", "", pub)  # drop imprint place
        return p.strip(" ,;")
    return creator


# --------------------------------------------------------------------------- main
def load_docs():
    with open(os.path.join(RAW, "_queries.json")) as f:
        reg = json.load(f)
    docs, found_by = {}, collections.defaultdict(list)
    for label, rec in sorted(reg.items()):
        with gzip.open(os.path.join(RAW, rec["file"]), "rt", encoding="utf-8") as f:
            for d in json.load(f)["docs"]:
                docs.setdefault(d["identifier"], d)
                found_by[d["identifier"]].append(label)
    return reg, docs, found_by


DIR_COLLECTION_RE = re.compile(r"director", re.I)


def classify(doc, labels):
    """Return (row dict, None) for kept items, (None, reason) for excluded."""
    ident = doc["identifier"]
    title = j(doc.get("title"))
    if doc.get("mediatype") and doc["mediatype"] != "texts":
        return None, "mediatype " + str(doc["mediatype"])
    cols = as_list(doc.get("collection"))
    subj = j(doc.get("subject"))
    in_dir_coll = any(DIR_COLLECTION_RE.search(c) for c in cols)
    is_dir = bool(DIR_RE.search(title)) or bool(re.search(r"directories|gazetteers", subj, re.I)) or in_dir_coll
    if not is_dir:
        return None, "not a directory (title/subject)"
    det = detect(doc)
    states = det["states"]
    notes = []

    # years
    ys, ye, how = parse_years(title)
    ysrc = "title"
    if ys is None:
        ys, ye, how = parse_years(j(doc.get("volume")))
        ysrc = "volume"
    if ys is None and doc.get("year"):
        try:
            ys = ye = int(str(doc["year"])[:4])
            ysrc, how = "ia-year", "single"
        except ValueError:
            pass
    if ys is None and doc.get("date"):
        m = YEAR_RE.search(str(doc["date"]))
        if m:
            ys = ye = int(m.group(1))
            ysrc, how = "ia-date", "single"
    if how == "multi":
        notes.append("several years in title")
    if ys is not None and (ye < YMIN or ys > YMAX):
        return None, f"out of year range ({ys}-{ye})"

    # state
    if not states:
        if det["other"]:
            return None, "other state: " + ",".join(sorted(det["other"]))
        amb = sorted({m.group(1) for m in CITY_NAMES_RE.finditer(det["title"])
                      if CITY_IDX.get(m.group(1).lower(), set()) & set(STATES)})
        return None, "no in-scope state/place found" + (
            f" (in-scope city name without state cue: {', '.join(amb)})" if amb else "")
    st, wt = states.most_common(1)[0]
    if det["other"] and not any(p[0] == st for p in det["places"]) and wt <= 2:
        # an in-scope state is only weakly mentioned and another state is present
        return None, "other state: " + ",".join(sorted(det["other"])) + f" (weak {st})"

    # exclusions / flags
    low = title.lower()
    if re.search(r"little blue book|who'?s who|\bwhos who|price list|dahlia|florist|nurser(y|ies)|\bseeds?\b|"
                 r"mall directory|historical directory|automobile|road guide|national guard|regiment|"
                 r"^catalog|\[catalog\]|egg catalogue|biographical (directory|"
                 r"album|dictionary)|biographies of|portraits and biographies|current biography|book of biography|"
                 r"catalogue of (the )?(alumni|graduates|officers)", title, re.I) and not re.search(
                 r"atlas|plat|freeholders|patrons", title, re.I):
        return None, "false positive: biographical/catalogue/modern, not a directory"
    flags = [f for f, r in FLAG_RES if r.search(title)]
    if re.search(r"city directory|county directory|business directory|general directory|complete directory|"
                 r"directory of the city|gazet+eer", title, re.I):
        flags = [f for f in flags if f == "social-register"]
    if re.search(r"telephone directories", subj, re.I) and "telephone" not in flags:
        flags.append("telephone")
    excl = [r for r, rx in EXCLUDE_RES if rx.search(title)]
    excl += [r for r, rx in EXCLUDE_RES[:2] if rx.search(subj) and r not in excl]  # alumni/medical headings
    if set(flags) & {"church", "telephone", "plat-patrons", "social-register", "street-guide"}:
        excl = [e for e in excl if e in ("alumni/school", "medical")]
    if excl and not (in_dir_coll and not re.search(r"alumn|medical|physician|school", low)):
        return None, "false positive: " + excl[0]
    if (STATE_BLUEBOOK_RE.search(title) or re.search(r"blue ?book of the state", title, re.I) or (
            re.search(r"blue ?book", title, re.I) and INSCOPE_RE.search(title))) and not any(
            p[2].startswith(("title", "subject")) for p in det["places"]):
        return None, "false positive: state blue book (government manual)"

    # places within the chosen state
    places = [p for p in det["places"] if p[0] == st]
    place_names = list(dict.fromkeys(p[1] for p in places if p[1]))
    place_names = [p for p in place_names if p.lower() not in FULLNAME and len(p) > 2]
    if not place_names:
        for c in cols:
            cst, cpl = COLLECTION_STATE.get(c, ("", ""))
            if cst == st and cpl:
                place_names = [cpl]
                places.append((st, cpl, "collection"))
                break
    counties = list(dict.fromkeys(c for s, c in det["counties"] if s in (None, st) and c))
    county = counties[0] if counties else ""

    gaz = re.search(r"gazet+eer", low)
    statewide = (gaz and not re.search(r"county|city directory", low)) or re.search(
        rf"\b{re.escape(HT_STATE_NAMES[st][0].lower())}\s+(state\s+)?(business directory|gazet+eer|"
        r"business guide|business register|manufacturers|industrial directory|commercial directory|trade directory)|\bstate (gazet+eer|business directory)", low)
    if statewide and not flags and not re.search(r"business|state gazet+eer|commercial|shippers", low):
        return None, "false positive: geographic/historical gazetteer, not a business directory"
    if flags:
        dtype = "other"
    elif statewide and (len(place_names) != 1 or gaz):
        dtype = "state_gazetteer"
    elif re.search(r"rural|farmers?'?s?'? directory|farm directory|rural route|r\. ?f\. ?d|prairie farmer", low):
        dtype = "rural"
    elif county and (re.search(r"county (directory|gazet|business)|directory of [a-z .']+ county|"
                               r"[a-z]+ county,? [a-z.]+ directory", low) or not place_names):
        dtype = "county"
    elif re.search(r"business directory|business guide|classified|manufacturers|business register", low) \
            and not re.search(r"city directory", low):
        dtype = "business"
    elif place_names:
        dtype = "city"
    else:
        dtype = "city" if in_dir_coll else ("county" if county else "other")
        if dtype == "other":
            if not re.search(r"city directory|county directory|directory of the city|business directory", low):
                return None, "unclassified directory-like title without place"
            flags.append("unclassified")
    place = "" if dtype == "state_gazetteer" else (place_names[0] if place_names else "")
    if dtype == "county" and not county and place_names:
        county = ""
    if dtype == "county" and len(place_names) <= 1 and county:
        place = place_names[0] if place_names and re.search(re.escape(place_names[0]), title) else ""

    # confidence
    strong_place = any(not p[2].startswith(("title-city-implies-state", "publisher", "title-city+library"))
                       for p in places)
    if ys is None:
        conf = "low"
        notes.append("year unknown")
    elif dtype == "state_gazetteer":
        conf = "high" if ysrc in ("title", "volume") else "medium"
    elif strong_place and ysrc in ("title", "volume"):
        conf = "high"
    elif (strong_place or county) and ysrc.startswith("ia-"):
        conf = "medium"
    elif place or county:
        conf = "medium"
    else:
        conf = "low"
    if any(p[2] == "title-city-implies-state" for p in places) and conf == "high":
        conf = "medium"
    if ysrc.startswith("ia-"):
        notes.append(f"year from IA {ysrc[3:]} field")

    acc, acc_note = access_of(doc)
    if acc_note:
        notes.append(acc_note)
    is_goog, ids = google_ids(doc)
    ocr = "Y" if doc.get("ocr") else "unknown"
    fl = os.path.join(RAW, "files", ident + ".json.gz")
    if ocr == "unknown" and os.path.exists(fl):
        with gzip.open(fl, "rt", encoding="utf-8") as f:
            names = json.load(f)["files"]
        if any(n.endswith(("_djvu.txt", "_hocr.html", "_chocr.html.gz", "_djvu.xml")) for n in names):
            ocr = "Y"
        elif names:
            ocr = "N"
        if acc == "search_only" and ocr == "N":
            ocr = "unknown"  # restricted items hide derivative files
    pub = first_publisher(doc)
    hows = sorted({p[2] for p in places}) or (["county-parse"] if county else ["state-only"])
    mm = "google-copy" if is_goog else "ia-metadata:" + "+".join(hows) + f";year:{ysrc}"
    if is_goog:
        notes.append("Google-scanned copy (link to HathiTrust at merge)")
    notes += [f"FLAG:{f}" for f in flags]
    if dtype == "state_gazetteer" and len(states) > 1:
        notes.append("FLAG:multistate gazetteer (" + ",".join(sorted(states)) + ")")
    if det["other"]:
        notes.append("also mentions " + ",".join(sorted(det["other"])))
    if len(states) > 1:
        notes.append("states mentioned: " + ",".join(s for s, _ in states.most_common()))
    vol = j(doc.get("volume"))
    if vol:
        notes.append("volume: " + vol[:40])
    notes.append("collections: " + ",".join(c for c in cols if not c.startswith("fav-"))[:150])
    notes += ids
    hcbs = "Y" if re.search(r"business directory|classified|business mirror|business guide|gazet+eer", low) \
        else "unknown"
    row = {
        "state": st, "place": place, "county": county,
        "place_list": "|".join(place_names) if len(place_names) > 1 else (place or ""),
        "directory_type": dtype, "title": re.sub(r"\s+", " ", title).strip(), "publisher": pub,
        "year_start": "" if ys is None else ys, "year_end": "" if ye is None else ye,
        "repository": "Internet Archive", "repository_id": ident,
        "url": f"https://archive.org/details/{ident}", "access": acc, "ocr_text_available": ocr,
        "has_classified_business_section": hcbs, "digitizing_source": digitizer(doc, is_goog),
        "volume_key": volume_key(st, place, ys, ye, pub, dtype, county), "match_method": mm, "confidence": conf,
        "notes": "; ".join(notes),
    }
    if ys is None and (not re.search(r"city directory|county directory|gazet+eer|business directory|annual directory|"
                                     r"directory of the|directory of [A-Z]|rural directory|directories|"
                                     r"telephone directory|blue book|^[A-Z][A-Za-z.' ]+ [Dd]irectory\.*$", title)
                       or re.search(r"staff|employee|printable|signs|survey|church", title, re.I)):
        return None, "unknown year and not clearly a period city/county directory"
    if ys is None and conf == "low" and not (place or county or dtype == "state_gazetteer"):
        return None, "unknown year and no place"
    return row, None


def main():
    reg, docs, found_by = load_docs()
    rows, excl = [], []
    for ident, doc in sorted(docs.items()):
        row, reason = classify(doc, found_by[ident])
        if row:
            rows.append(row)
        else:
            excl.append({"repository_id": ident, "title": j(doc.get("title"))[:200], "year": doc.get("year", ""),
                         "reason": reason, "found_by": "|".join(found_by[ident][:5])})
    os.makedirs(INTERIM, exist_ok=True)
    rows.sort(key=lambda r: (r["state"], r["place"], str(r["year_start"]), r["repository_id"]))
    with open(os.path.join(INTERIM, "ia_volumes.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(INTERIM, "ia_excluded.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["repository_id", "title", "year", "reason", "found_by"])
        w.writeheader()
        w.writerows(sorted(excl, key=lambda r: (r["reason"], r["repository_id"])))
    with open(os.path.join(INTERIM, "sources_checked_ia.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source", "collection", "query", "date_checked", "hit_count", "searched_completely", "notes"])
        w.writerow(["Internet Archive", "", "services/search/v1/scrape (any query)", "2026-12-10", "", "N",
                    "scrape API returned one stale fixed result set for every query; advancedsearch.php used instead"])
        for label, rec in sorted(reg.items()):
            w.writerow(["Internet Archive", rec.get("collection", ""), rec["query"], rec["date"], rec["num_found"],
                        rec["complete"], f"{label}; kind={rec['kind']}; docs_cached={rec['n_docs']}; "
                                         f"raw/ia/{rec['file']}"])
    print(f"{len(docs)} unique items -> {len(rows)} kept, {len(excl)} excluded")
    print("by state:", collections.Counter(r["state"] for r in rows).most_common())
    print("by access:", collections.Counter(r["access"] for r in rows).most_common())
    print("by type:", collections.Counter(r["directory_type"] for r in rows).most_common())
    print("google copies:", sum(r["match_method"] == "google-copy" for r in rows))
    print("excl reasons:", collections.Counter(re.split(r"[:(]", e["reason"])[0].strip() for e in excl).most_common())


if __name__ == "__main__":
    main()
