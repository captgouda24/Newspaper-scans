#!/usr/bin/env python3
"""Build interim/census_places.csv from the OCR'd census tables (census_01_ocr.py), the CESTA historical
city population file, and USGS GNIS (names, counties, variant names).

Every place listed in an incorporated-places table (1900 vol. I Table 8, 1920 vol. I Table 51, 1930 vol. I
Table 5) is included (incorporated_flag=Y), plus places of 1,000+ in 1890 (1890 vol. I Table 8) and places of
1,000+ in any census 1880-1930 in CESTA that are not in those tables (incorporated_flag=N or unknown).

Each population figure is chosen by vote over all readings of all tables that print it (each number
column is OCR'd twice; 1920 appears in the 1930 and 1920 tables, 1900 in the 1920 and 1900 tables, 1890 in the
1900 and 1890 tables), with CESTA (Census Bureau digitised series, places of 2,500+) as a heavier vote.
Figures backed by only one OCR reading, or where readings disagree, are listed in notes as "check:<years>".

Usage: python3 census_02_build.py [--states IL,IN,...]
"""
import argparse
import csv
import difflib
import gzip
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(ROOT)
sys.path.insert(0, HERE)
from cdi_places import key, STATES  # noqa: E402

OCR = os.path.join(ROOT, "raw", "census", "ocr")
CESTA = os.path.join(ROOT, "raw", "census", "cesta", "1790-2010_MASTER.csv")
GNIS = os.path.join(REPO, "data", "national", "gazetteer_gnis_us.csv.gz")
GNIS_VAR = os.path.join(REPO, "data", "national", "gazetteer_gnis_variants.csv.gz")
OUT = os.path.join(ROOT, "interim", "census_places.csv")
YEARS = [1880, 1890, 1900, 1910, 1920, 1930]

STATE_NAMES = {"IL": "ILLINOIS", "IN": "INDIANA", "IA": "IOWA", "KS": "KANSAS", "MI": "MICHIGAN",
               "MN": "MINNESOTA", "MO": "MISSOURI", "NE": "NEBRASKA", "ND": "NORTH DAKOTA",
               "SD": "SOUTH DAKOTA", "OH": "OHIO", "WI": "WISCONSIN", "OK": "OKLAHOMA", "MT": "MONTANA",
               "WY": "WYOMING", "CO": "COLORADO", "IT": "INDIAN TERRITORY"}
ABBR_1890 = {"ill": "IL", "ind": "IN", "iowa": "IA", "kans": "KS", "kan": "KS", "mich": "MI", "minn": "MN",
             "mo": "MO", "nebr": "NE", "neb": "NE", "n dak": "ND", "s dak": "SD", "ohio": "OH", "wis": "WI",
             "okla": "OK", "mont": "MT", "wyo": "WY", "colo": "CO", "ind t": "IT"}

# Hand-curated mergers / renamings relevant to directory titles (old name -> absorbing place).
MERGES = [
    ("IL", "Lake View", "Chicago", 1889), ("IL", "Hyde Park", "Chicago", 1889), ("IL", "Lake", "Chicago", 1889),
    ("IL", "Jefferson", "Chicago", 1889), ("IL", "Cicero", "Chicago", 1889), ("IL", "Englewood", "Chicago", 1889),
    ("IL", "Pullman", "Chicago", 1889), ("IL", "South Chicago", "Chicago", 1889),
    ("IL", "Kensington", "Chicago", 1889), ("IL", "Ravenswood", "Chicago", 1889),
    ("IL", "Rogers Park", "Chicago", 1893), ("IL", "West Ridge", "Chicago", 1893),
    ("IL", "Norwood Park", "Chicago", 1893), ("IL", "Austin", "Chicago", 1899),
    ("IL", "Edgewater", "Chicago", 1889), ("IL", "Washington Heights", "Chicago", 1890),
    ("IL", "West Roseland", "Chicago", 1890), ("IL", "Fernwood", "Chicago", 1890),
    ("IL", "Morgan Park", "Chicago", 1914), ("IL", "Clearing", "Chicago", 1915),
    ("IL", "Illinoistown", "East St. Louis", 1861),
    ("MN", "West Duluth", "Duluth", 1894), ("MN", "Lakeside", "Duluth", 1893), ("MN", "New Duluth", "Duluth", 1894),
    ("MN", "Park Point", "Duluth", 1891), ("MN", "St. Anthony", "Minneapolis", 1872),
    ("MN", "East Minneapolis", "Minneapolis", 1872), ("MN", "St. Anthony Park", "St. Paul", 1887),
    ("MO", "Carondelet", "St. Louis", 1870), ("MO", "Westport", "Kansas City", 1897),
    ("MO", "City of Kansas", "Kansas City", 1889), ("MO", "Kansas", "Kansas City", 1889),
    ("KS", "Wyandotte", "Kansas City", 1886), ("KS", "Armourdale", "Kansas City", 1886),
    ("KS", "Argentine", "Kansas City", 1910), ("KS", "Rosedale", "Kansas City", 1922),
    ("KS", "Kansas City Kansas", "Kansas City", None),
    ("NE", "South Omaha", "Omaha", 1915), ("NE", "Dundee", "Omaha", 1915), ("NE", "Benson", "Omaha", 1917),
    ("NE", "Florence", "Omaha", 1917), ("NE", "East Omaha", "Omaha", None),
    ("NE", "University Place", "Lincoln", 1926), ("NE", "Havelock", "Lincoln", 1930),
    ("NE", "College View", "Lincoln", 1929), ("NE", "Bethany", "Lincoln", 1926),
    ("NE", "Bethany Heights", "Lincoln", 1926),
    ("OH", "Ohio City", "Cleveland", 1854), ("OH", "Brooklyn", "Cleveland", 1894),
    ("OH", "West Cleveland", "Cleveland", 1894), ("OH", "Glenville", "Cleveland", 1905),
    ("OH", "South Brooklyn", "Cleveland", 1905), ("OH", "Collinwood", "Cleveland", 1910),
    ("OH", "Newburg", "Cleveland", 1873), ("OH", "Newburgh", "Cleveland", 1873),
    ("OH", "Corlett", "Cleveland", 1909), ("OH", "Nottingham", "Cleveland", 1912),
    ("OH", "West Park", "Cleveland", 1923), ("OH", "Riverside", "Cincinnati", 1896),
    ("OH", "Avondale", "Cincinnati", 1896), ("OH", "Clifton", "Cincinnati", 1896),
    ("OH", "Linwood", "Cincinnati", 1896), ("OH", "Westwood", "Cincinnati", 1896),
    ("OH", "Hyde Park", "Cincinnati", 1903), ("OH", "Bond Hill", "Cincinnati", 1913),
    ("OH", "Oakley", "Cincinnati", 1913), ("OH", "College Hill", "Cincinnati", 1923),
    ("OH", "Westwood", "Cincinnati", 1896), ("OH", "Madisonville", "Cincinnati", 1911),
    ("WI", "Bay View", "Milwaukee", 1887), ("WI", "North Milwaukee", "Milwaukee", 1929),
    ("WI", "West Superior", "Superior", 1889), ("WI", "South Superior", "Superior", None),
    ("IN", "Irvington", "Indianapolis", 1902), ("IN", "Brightwood", "Indianapolis", 1897),
    ("IN", "Haughville", "Indianapolis", 1897), ("IN", "West Indianapolis", "Indianapolis", 1897),
    ("IN", "Broad Ripple", "Indianapolis", 1922), ("IN", "Indiana Harbor", "East Chicago", None),
    ("IA", "North Des Moines", "Des Moines", 1890), ("IA", "University Place", "Des Moines", 1890),
    ("IA", "Sevastopol", "Des Moines", 1890), ("IA", "Valley Junction", "West Des Moines", 1938),
    ("IA", "East Des Moines", "Des Moines", 1857), ("IA", "Lyons", "Clinton", 1895),
    ("IA", "Leclaire", "Le Claire", None),
    ("MI", "Delray", "Detroit", 1906), ("MI", "Fairview", "Detroit", 1907), ("MI", "Woodmere", "Detroit", 1905),
    ("MI", "Springwells", "Detroit", 1925), ("MI", "St. Clair Heights", "Detroit", 1918),
    ("MI", "Sault de Ste. Marie", "Sault Ste. Marie", None), ("MI", "East Saginaw", "Saginaw", 1889),
    ("MI", "West Bay City", "Bay City", 1905), ("MI", "South Saginaw", "Saginaw", 1889),
    ("SD", "East Sioux Falls", "Sioux Falls", None), ("ND", "Grand Forks", "Grand Forks", None),
    ("OK", "Oklahoma", "Oklahoma City", 1923), ("OK", "Indianola", "Tulsa", None),
]


def rd(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ reference data
def load_gnis(states):
    by_state = defaultdict(list)
    with gzip.open(GNIS, "rt", newline="") as f:
        for r in csv.DictReader(f):
            if r["state"] in states:
                by_state[r["state"]].append(r)
    variants = defaultdict(list)
    if os.path.exists(GNIS_VAR):
        ids = {r["gnis_id"] for L in by_state.values() for r in L}
        with gzip.open(GNIS_VAR, "rt", newline="") as f:
            for r in csv.DictReader(f):
                if r["gnis_id"] in ids:
                    variants[r["gnis_id"]].append(r["variant"])
    return by_state, variants


class Gaz:
    def __init__(self, states):
        self.by_state, self.variants = load_gnis(states)
        self.idx = defaultdict(list)       # (st, key) -> gnis rows
        self.counties = defaultdict(dict)  # st -> key(county) -> county
        for st, L in self.by_state.items():
            for r in L:
                self.idx[(st, key(r["name"]))].append(r)
                if r["county"]:
                    self.counties[st][key(r["county"])] = r["county"]
        self.county_keys = {}
        self.keys = defaultdict(list)
        for (st, k) in self.idx:
            self.keys[st].append(k)

    def county(self, st, raw):
        """Snap an OCR'd county name to the state's county list."""
        k = key(re.sub(r"[^A-Za-z .'-]", "", raw or ""))
        if not k or len(k) < 3:
            return ""
        if k in self.counties[st]:
            return self.counties[st][k]
        c = difflib.get_close_matches(k, list(self.counties[st]), 1, 0.72)
        return self.counties[st][c[0]] if c else ""

    def snap(self, st, name, county=""):
        """Snap an OCR'd place name to a GNIS name; on failure retry without trailing OCR junk tokens."""
        toks = name.split()
        for n in range(len(toks), 0, -1):  # exact match of the name or of a leading part of it
            hits = self.idx.get((st, key(" ".join(toks[:n]))))
            if hits and (n == len(toks) or n >= 1 and len(" ".join(toks[:n])) >= 4):
                h = [r for r in hits if county and r["county"] == county] or hits
                if n == len(toks) or not county or h[0]["county"] == county:
                    return h[0]["name"], h[0], 1.0
        res = self._snap(st, name, county)
        while res[1] is None and len(toks) > 1:
            toks = toks[:-1]
            r2 = self._snap(st, " ".join(toks), county)
            if r2[1] is not None:
                return r2
        if res[1] is None and len(toks) == 1 and len(name.split()) > 1:
            return " ".join(t for t in name.split() if len(t) > 2 or t[0].isupper()), None, 0
        return res

    def _snap(self, st, name, county=""):
        """Snap an OCR'd place name to a GNIS name in the state. Returns (name, gnis_row or None, score)."""
        k = key(name)
        if not k:
            return name, None, 0
        hits = self.idx.get((st, k))
        if hits:
            h = [r for r in hits if county and r["county"] == county] or hits
            return h[0]["name"], h[0], 1.0
        if county:  # OCR'd names: first look among the county's own places, with a looser cutoff
            ck = self.county_keys.get((st, county))
            if ck is None:
                ck = sorted({key(r["name"]) for r in self.by_state[st] if r["county"] == county})
                self.county_keys[(st, county)] = ck
            c = difflib.get_close_matches(k, ck, 1, 0.75)
            if c:
                h = [r for r in self.idx[(st, c[0])] if r["county"] == county]
                if h:
                    return h[0]["name"], h[0], difflib.SequenceMatcher(None, k, c[0]).ratio()
        cands = difflib.get_close_matches(k, self.keys[st], 5, 0.80)
        best = None
        for c in cands:
            for r in self.idx[(st, c)]:
                sc = difflib.SequenceMatcher(None, k, c).ratio() + (0.08 if county and r["county"] == county else 0)
                if best is None or sc > best[2]:
                    best = (r["name"], r, sc)
        if best and best[2] >= 0.85:
            return best
        return name, None, 0


# ------------------------------------------------------------------ OCR row cleaning
TYPE_RE = re.compile(r"\b(c[il1|][tfbl][yvj]|clty|cily|cit|t[o0][wvy][nlmid]|towl|tow|v[il1|]{1,3}[l1]?age|"
                     r"vil|borough)\b\W*[\d¹²³'\"}\]\)!?*]*\W*$", re.I)
HEADER_RE = re.compile(r"CITY OR|COUNTY|CITIES, TOWNS|VILLAGE[S]?\s*$|BOROUGHS|POPULATION|WARD|TOWN\.$", re.I)


def _upper_share(raw):
    head = re.split(r"[—-]", raw)[0]
    letters = [c for c in head if c.isalpha()]
    return sum(c.isupper() for c in letters) / len(letters) if letters else 0


def norm_type(t):
    t = t.lower()
    if t.startswith("c") or t.startswith("g"):
        return "city"
    if t.startswith("t"):
        return "town"
    if t.startswith("v"):
        return "village"
    return "borough"


def clean_name(raw):
    """OCR name cell -> (name, type, paren). Drops dot leaders, footnote marks, OCR junk."""
    s = raw.replace("|", " ").strip()
    s = re.sub(r"^[^A-Za-z]+", "", s)
    paren = ""
    m = re.search(r"\(([^)]*)\)", s)
    if m:
        paren = m.group(1); s = s[: m.start()] + " " + s[m.end():]
    # cut at the dot leader: 2+ leader characters, or a run of junk tokens
    s = re.split(r"\s*(?:[.\-_,·•:~'\"]\s*){2,}|\s+(?:[a-z]{0,2}[ec][ec][a-z]*\s*){2,}$", s)[0]
    s = re.sub(r"[.,;:]+$", "", s).strip()
    typ = ""
    m = re.search(r"^(.*\S)\s+([cg][il1|][tfbl][yvj]|clty|cily|cify|t[o0][wvy][nlmid]|towl|tow|v[il1|]{1,3}[l1]?age|borough)"
                  r"\b.*$", s, re.I)
    if m:
        s, typ = m.group(1), norm_type(m.group(2))
    s = re.sub(r"\b(?!(?:St|Mt|Ft|Pt|Ste|Jct)\b)([A-Za-z]{2,})\.\s+(?=[A-Z])", r"\1 ", s)
    s = re.sub(r"\s*[\d¹²³'\"}\]\)!?*]+$", "", s).strip(" .,'")
    s = re.sub(r"[^A-Za-z .'\-]", "", s)
    s = re.sub(r"\s+", " ", s).strip(" .'-")
    # fix all-caps / odd casing
    if s.isupper() or not s[:1].isupper():
        s = s.title()
    return s, typ, paren


def resolve_city(gaz, st, name, typ, county):
    """Table names drop a trailing 'City' into the type column ('Michigan City.' -> Michigan + city). Put it back
    when GNIS knows 'X City' in the state (preferring the one in the row's county)."""
    if typ != "city" or name.lower().endswith(" city"):
        return name
    with_city = gaz.idx.get((st, key(name + " City")), [])
    plain = gaz.idx.get((st, key(name)), [])
    if with_city and not plain:
        return name + " City"
    if with_city and plain and county:
        if any(r["county"] == county for r in with_city) and not any(r["county"] == county for r in plain):
            return name + " City"
    return name


def parse_nums(raw):
    """OCR number cell -> list of int readings (one per matched line, usually one)."""
    out = []
    for part in (raw or "").split(" | "):
        p = part.strip().replace(" ", "")
        p = re.sub(r"^[^\d]+", "", p)
        p = re.sub(r"[^\d,]+$", "", p)
        if not p:
            continue
        if re.search(r"[^\d,]", p):
            p = re.sub(r"[^\d,]", "", p)
        digits = p.replace(",", "")
        if not digits or len(digits) > 7:
            continue
        # a comma must be followed by exactly 3 digits; "1,2345" etc. -> doubtful but keep digits
        out.append(int(digits))
    return out


def nums(row, col):
    v = parse_nums(row.get(col + "_raw", ""))[:1] + parse_nums(row.get(col + "_alt", ""))[:1]
    return [x for x in v if 0 < x < 5_000_000]


# ------------------------------------------------------------------ main build
class Place:
    _n = 0

    def __init__(self, st, name):
        Place._n += 1
        self.id = Place._n
        self.st, self.name = st, name
        self.counties = Counter()
        self.votes = defaultdict(Counter)   # year -> value -> weight
        self.srcs = defaultdict(set)        # year -> {source tags}
        self.types = Counter()
        self.sources = set()
        self.names = Counter()
        self.gnis = None
        self.ocr_names = set()
        self.incorporated = False
        self.notes = []

    def add(self, year, values, tag, weight=1.0):
        for v in values:
            self.votes[year][v] += weight
            self.srcs[year].add(tag)

    def best(self, year):
        c = self.votes.get(year)
        if not c:
            return None, ""
        ranked = c.most_common()
        v, w = ranked[0]
        tied = [x for x, ww in ranked if ww == w]
        if len(tied) > 1:
            # prefer the reading closest (in log terms) to the neighbouring censuses
            nb = [self.votes[y].most_common(1)[0][0] for y in (year - 10, year + 10) if self.votes.get(y)]
            if nb:
                import math
                ref = sum(math.log(max(n, 1)) for n in nb) / len(nb)
                v = min(tied, key=lambda x: abs(math.log(max(x, 1)) - ref))
        total = sum(c.values())
        conf = "ok" if (w >= 2 and w / total >= 0.6) else "check"
        return v, conf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", default=",".join(STATES))
    a = ap.parse_args()
    states = a.states.split(",")
    gaz = Gaz(states)
    places = {}            # (st, key, county) -> Place
    by_name = defaultdict(list)  # (st, key) -> [Place]

    def get_place(st, name, county, create=True):
        k = key(name)
        if county:
            p = places.get((st, k, county))
            if p:
                return p
            L = by_name[(st, k)]
            # same name, place known without county yet
            for q in L:
                if not q.counties:
                    q.counties[county] += 1
                    places[(st, k, county)] = q
                    return q
            # same name elsewhere in the state: a second place only if GNIS has this name in this county too
            # (otherwise the OCR'd county is misaligned by a row, or the place spans counties)
            if L:
                gn = [r for r in gaz.idx.get((st, k), [])]
                if not any(r["county"] == county for r in gn) or \
                        all(any(r["county"] in q.counties for r in gn if r["county"] == county) for q in L):
                    q = max(L, key=lambda q: sum(q.counties.values()))
                    places[(st, k, county)] = q
                    return q
        else:
            L = by_name[(st, k)]
            if len(L) == 1:
                return L[0]
            if len(L) > 1:
                return None  # ambiguous; caller resolves
        if not create:
            return None
        p = Place(st, name)
        if county:
            places[(st, k, county)] = p
        by_name[(st, k)].append(p)
        return p

    stats = Counter()
    # ---- 1920 Table 51 and 1930 Table 5 (have county)
    by_state_places = defaultdict(list)
    for table, cols in (("t1930", (1930, 1920)), ("t1920", (1920, 1910, 1900))):
        path = os.path.join(OCR, f"{table}_rows.csv")
        if not os.path.exists(path):
            print("missing", path, file=sys.stderr); continue
        for r in rd(path):
            st = r["state_hint"]
            if st not in states:
                continue
            if HEADER_RE.search(r["name_raw"]) and not re.search(r"[a-z]{3}", r["name_raw"][:6]):
                continue
            name, typ, paren = clean_name(r["name_raw"])
            vals = {y: nums(r, f"p{y}") for y in cols}
            if any(y in vals[y] for y in cols):  # column header row (1930 | 1920 ...)
                continue
            if len(re.sub(r"[^A-Za-z]", "", name)) < 3 or not any(vals.values()):
                stats[f"{table}_skipped"] += 1
                continue
            counties = [gaz.county(st, c) for c in (r.get("county_raw") or "").split(" | ")]
            counties = [c for c in counties if c]
            county = counties[0] if counties else ""
            name = resolve_city(gaz, st, name, typ, county)
            sname, grow, sc = gaz.snap(st, name, county)
            if grow is not None and not county:
                county = grow["county"]
            p = None
            if grow is None and table == "t1920" and vals.get(1920):
                # garbled name: find the 1930-table place with the same 1920 figure (same county, or similar name)
                best = None
                for q in by_state_places[st]:
                    if not any(q.votes[1920].get(v) for v in vals[1920]):
                        continue
                    sim = difflib.SequenceMatcher(None, key(name), key(q.name)).ratio()
                    ok = (county and county in q.counties and sim >= 0.3) or sim >= 0.45
                    if ok and (best is None or sim > best[0]):
                        best = (sim, q)
                if best:
                    p = best[1]
                    stats["t1920_linked_by_value"] += 1
            if p is None:
                p = get_place(st, sname, county)
            if p is None:
                continue
            if table == "t1930" and p not in by_state_places[st]:
                by_state_places[st].append(p)
            for c in counties[1:]:
                p.counties[c] += 0.5
            if county:
                p.counties[county] += 1
            p.names[sname] += 1
            if grow is not None and p.gnis is None:
                p.gnis = grow
            if typ:
                p.types[typ] += 1
            p.incorporated = True
            p.sources.add({"t1920": "1920T51", "t1930": "1930T5"}[table])
            p.ocr_names.add(name)
            for y, v in vals.items():
                p.add(y, v, table)
            stats[f"{table}_rows"] += 1

    # ---- 1900 Table 8 (state headings inline; county only in parentheses for duplicates)
    path = os.path.join(OCR, "t1900_rows.csv")
    if os.path.exists(path):
        cur = None
        order = ["ALABAMA", "ALASKA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "COLORADO", "CONNECTICUT", "DELAWARE",
                 "DISTRICT OF COLUMBIA", "FLORIDA", "GEORGIA", "HAWAII", "IDAHO", "ILLINOIS", "INDIANA",
                 "INDIAN TERRITORY", "IOWA", "KANSAS", "KENTUCKY", "LOUISIANA", "MAINE", "MARYLAND",
                 "MASSACHUSETTS", "MICHIGAN", "MINNESOTA", "MISSISSIPPI", "MISSOURI", "MONTANA", "NEBRASKA",
                 "NEVADA", "NEW HAMPSHIRE", "NEW JERSEY", "NEW MEXICO", "NEW YORK", "NORTH CAROLINA",
                 "NORTH DAKOTA", "OHIO", "OKLAHOMA", "OREGON", "PENNSYLVANIA", "RHODE ISLAND", "SOUTH CAROLINA",
                 "SOUTH DAKOTA", "TENNESSEE", "TEXAS", "UTAH", "VERMONT", "VIRGINIA", "WASHINGTON",
                 "WEST VIRGINIA", "WISCONSIN", "WYOMING"]
        code_of = {v: k for k, v in STATE_NAMES.items()}
        rows1900 = rd(path)
        cur_name = None
        def _first(r):  # first letter of a well-read entry (has its type word), else "?"
            n, t, _ = clean_name(r["name_raw"])
            return (key(n) or "?")[0] if t and len(n) >= 3 else "?"
        firsts = [_first(r) for r in rows1900]
        typed = [i for i, f in enumerate(firsts) if f != "?"]
        nxt = {}
        for a_, i in enumerate(typed):
            nxt[i] = [firsts[j] for j in typed[a_ + 1:a_ + 3]]
        prev_first = "a"
        for i, r in enumerate(rows1900):  # rows are in reading order (pdf, page, panel x, y)
            raw = r["name_raw"]
            # a new state's heading is sometimes lost in OCR: detect the alphabetical restart (W... -> A...)
            f0 = firsts[i]
            if cur_name in order and prev_first >= "s" and f0 == "a" and \
                    len(nxt.get(i, [])) == 2 and all(f == "a" for f in nxt[i]):
                j = order.index(cur_name)
                if j + 1 < len(order):
                    cur_name = order[j + 1]
                    cur = code_of.get(cur_name, "OTHER")
            if f0.isalpha():
                prev_first = f0
            u = re.sub(r"[^A-Z ]", " ", raw.upper())
            u = re.sub(r"\s+", " ", u).strip()
            u2 = re.sub(r" ?CONT\w*$", "", u).strip()
            stname = difflib.get_close_matches(u2, list(STATE_NAMES.values()) + [
                "ALABAMA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "CONNECTICUT", "DELAWARE", "DISTRICT OF COLUMBIA",
                "FLORIDA", "GEORGIA", "IDAHO", "KENTUCKY", "LOUISIANA", "MAINE", "MARYLAND", "MASSACHUSETTS",
                "MISSISSIPPI", "NEVADA", "NEW HAMPSHIRE", "NEW JERSEY", "NEW MEXICO", "NEW YORK",
                "NORTH CAROLINA", "OREGON", "PENNSYLVANIA", "RHODE ISLAND", "SOUTH CAROLINA", "TENNESSEE",
                "TEXAS", "UTAH", "VERMONT", "VIRGINIA", "WASHINGTON", "WEST VIRGINIA", "HAWAII", "ALASKA"],
                1, 0.6 if re.search(r"ontin|CONT", raw) else 0.85) \
                if (_upper_share(raw) >= 0.6 or "ontinued" in raw or "CONT" in raw or
                    not (nums(r, "p1900") or nums(r, "p1890"))) and len(u2) >= 3 else []
            if stname:
                cur = code_of.get(stname[0], "OTHER")
                cur_name = stname[0]
                prev_first = "a"
                continue
            st = cur
            if st == "IT":
                st = "OK"  # Indian Territory towns -> Oklahoma
            if st not in states:
                continue
            name, typ, paren = clean_name(raw)
            v1900, v1890 = nums(r, "p1900"), nums(r, "p1890")
            if len(re.sub(r"[^A-Za-z]", "", name)) < 3 or not (v1900 or v1890):
                continue
            county = ""
            m = re.match(r"(.+?) county", paren, re.I)
            if m:
                county = gaz.county(st, m.group(1))
            name = resolve_city(gaz, st, name, typ, county)
            sname, grow, sc = gaz.snap(st, name, county)
            p = get_place(st, sname, county, create=False)
            if p is None:
                cands = by_name[(st, key(sname))]
                if cands:  # several same-name places: pick by 1900 agreement
                    def agree(q):
                        return sum(q.votes[1900].get(v, 0) for v in v1900) + sum(q.votes[1890].get(v, 0) for v in v1890)
                    p = max(cands, key=agree)
                    if agree(p) == 0:
                        p = None
            if p is None:
                if not county and grow is not None:
                    same = gaz.idx.get((st, key(grow["name"])), [])
                    if len(same) == 1:
                        county = grow["county"]
                p = get_place(st, sname, county)
                if p is None:
                    p = Place(st, sname); by_name[(st, key(sname))].append(p)
                if grow is not None and p.gnis is None:
                    p.gnis = grow
                if county:
                    p.counties[county] += 1
            p.names[sname] += 1
            if typ:
                p.types[typ] += 1
            p.incorporated = True
            p.sources.add("1900T8")
            p.add(1900, v1900, "t1900"); p.add(1890, v1890, "t1900")
            stats["t1900_rows"] += 1

    # ---- 1890 Table 8 (places of 1,000+ in 1890, nationwide, "Name, St.")
    path = os.path.join(OCR, "t1890_rows.csv")
    if os.path.exists(path):
        for r in rd(path):
            raw = r["name_raw"].replace("|", " ")
            m = re.match(r"^\W*(.+?),\s*([A-Za-z][A-Za-z. ]{1,12}?)\s*[.\-_,·•:~ ]*$",
                         re.split(r"(?:[.\-_·•~]\s*){3,}", raw)[0].strip() + " ")
            if not m:
                continue
            ab = re.sub(r"[^a-z ]", "", m.group(2).lower()).strip()
            ab = re.sub(r"\s+", " ", ab)
            st = ABBR_1890.get(ab) or ABBR_1890.get(ab.replace(" ", "")) or ""
            if not st:
                c = difflib.get_close_matches(ab, list(ABBR_1890), 1, 0.8)
                st = ABBR_1890[c[0]] if c else ""
            if st == "IT":
                st = "OK"
            if st not in states:
                continue
            name, typ, paren = clean_name(m.group(1))
            v1890, v1880 = nums(r, "p1890"), nums(r, "p1880")
            if len(re.sub(r"[^A-Za-z]", "", name)) < 3 or not (v1890 or v1880):
                continue
            name = resolve_city(gaz, st, name, typ, "")
            sname, grow, sc = gaz.snap(st, name)
            p = get_place(st, sname, "", create=False)
            if p is None:
                cands = by_name[(st, key(sname))]
                if cands:
                    p = max(cands, key=lambda q: sum(q.votes[1890].get(v, 0) for v in v1890))
                else:
                    county = ""
                    if grow is not None and len(gaz.idx.get((st, key(grow["name"])), [])) == 1:
                        county = grow["county"]
                    p = get_place(st, sname, county)
                    if county:
                        p.counties[county] += 1
                    if grow is not None:
                        p.gnis = grow
            p.names[sname] += 1
            p.sources.add("1890T8")
            p.add(1890, v1890, "t1890"); p.add(1880, v1880, "t1890")
            stats["t1890_rows"] += 1

    # ---- CESTA (Census Bureau series of places 2,500+, with additions), heavier vote
    allp = {id(p): p for L in by_name.values() for p in L}
    if os.path.exists(CESTA):
        txt = open(CESTA, newline="", encoding="latin-1").read().replace("\r\n", "\n").replace("\r", "\n")
        for r in csv.DictReader(txt.splitlines()):
            st = r["ST"]
            if st not in states:
                continue
            vals = {}
            for y in YEARS:
                try:
                    v = int(float(r[str(y)] or 0))
                except ValueError:
                    v = 0
                if v > 0:
                    vals[y] = v
            if not vals:
                continue
            name = r["City"].strip()
            cty = gaz.county(st, r.get("County_Name") or r.get("County") or "")
            cands = by_name.get((st, key(name)), [])
            if not cands:
                alt = re.sub(r"^(St|Ste|Ft|Mt)\.? ", lambda m: {"St": "St. ", "Ste": "Ste. ", "Ft": "Fort ",
                                                                  "Mt": "Mount "}[m.group(1)], name)
                cands = by_name.get((st, key(alt)), [])
            p = None
            if len(cands) == 1:
                p = cands[0]
            elif cands:
                p = max(cands, key=lambda q: (q.counties.get(cty, 0),
                                              sum(q.votes[y].get(v, 0) for y, v in vals.items())))
            if p is None:
                if max(vals.values()) < 1000:
                    continue
                sname, grow, sc = gaz.snap(st, name, cty)
                p = get_place(st, sname, cty)
                if cty:
                    p.counties[cty] += 1
                p.gnis = grow
                p.names[sname] += 1
                ptype = r.get("Place Type", "")
                p.notes.append(f"CESTA only ({ptype})")
                stats["cesta_only"] += 1
            p.sources.add("CESTA")
            for y, v in vals.items():
                p.add(y, [v], "cesta", weight=2.5)
            stats["cesta_linked"] += 1

    # ---- assemble
    merges_by_target = defaultdict(list)
    merges_by_old = {}
    for st, old, new, yr in MERGES:
        merges_by_target[(st, key(new))].append((old, yr))
        merges_by_old[(st, key(old))] = (new, yr)
    rows = []
    seen = set()
    for L in by_name.values():
        for p in L:
            if id(p) in seen:
                continue
            seen.add(id(p))
            if p.st not in states:
                continue
            pops, check = {}, []
            for y in YEARS:
                v, conf = p.best(y)
                pops[y] = v
                if v is not None and conf == "check":
                    check.append(str(y))
            if not any(pops.values()):
                continue
            # a place seen in only one OCR row with no corroboration and no GNIS match is likely OCR junk
            nobs = sum(sum(c.values()) for c in p.votes.values())
            nm0 = p.names.most_common(1)[0][0] if p.names else p.name
            plausible = bool(re.fullmatch(r"(?:(?:Mc|Mac|De|La|Le|O')?[A-Z][a-z]+\.?)(?: (?:[A-Z][a-z]+\.?|de|du|la|of))*", nm0)) \
                and sum(p.counties.values()) > 0
            if p.gnis is None and "CESTA" not in p.sources and (nobs < 3 or (len(p.sources) < 2 and not plausible)):
                stats["dropped_weak"] += 1
                continue
            name = p.names.most_common(1)[0][0] if p.names else p.name
            gname = name
            name = re.sub(r"\bSainte\b", "Ste.", re.sub(r"\bSaint\b", "St.", name))  # census spelling
            counties = [c for c, _ in p.counties.most_common() if c]
            if not counties and p.gnis is not None:
                counties = [p.gnis["county"]]
            variants = [gname] if gname != name else []
            for old, yr in merges_by_target.get((p.st, key(name)), []):
                variants.append(old)
            if p.gnis is not None:
                for v in gaz.variants.get(p.gnis["gnis_id"], [])[:6]:
                    if key(v) != key(name) and v not in variants:
                        variants.append(v)
            for nm in p.names:
                if key(nm) != key(name) and nm not in variants and p.names[nm] >= 2:
                    variants.append(nm)
            notes = []
            mo = merges_by_old.get((p.st, key(name)))
            if mo and key(mo[0]) != key(name) and not (mo[1] and any(pops[y] for y in YEARS if y > mo[1] + 5)):
                notes.append(f"merged into/renamed {mo[0]}" + (f" {mo[1]}" if mo[1] else ""))
            if p.types:
                notes.append("type=" + p.types.most_common(1)[0][0])
            notes.append("src=" + ",".join(sorted(p.sources)))
            if check:
                notes.append("check:" + ",".join(check))
            if len(counties) > 1:
                notes.append("multi-county")
            if p.gnis is None and "CESTA" not in p.sources:
                notes.append("name not in GNIS (OCR spelling unverified)")
            notes += p.notes
            maxpop = max(v for v in pops.values() if v)
            cesta_inc = any("Incorporated City" in n for n in p.notes)
            inc = "Y" if p.incorporated else ("unknown" if ("1890T8" in p.sources or cesta_inc) else "N")
            if inc != "Y" and maxpop < 1000:
                continue
            rows.append({"state": p.st, "place": name, "county": "|".join(counties[:3]),
                         **{f"pop_{y}": (pops[y] if pops[y] is not None else "") for y in YEARS},
                         "incorporated_flag": inc, "variants": "|".join(variants), "notes": "; ".join(notes)})
    rows.sort(key=lambda r: (r["state"], key(r["place"]), r["county"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fields = ["state", "place", "county"] + [f"pop_{y}" for y in YEARS] + ["incorporated_flag", "variants", "notes"]
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    print("wrote", OUT, len(rows), file=sys.stderr)
    print(dict(stats), file=sys.stderr)
    c = Counter(r["state"] for r in rows)
    print("by state:", dict(sorted(c.items())), file=sys.stderr)
    for y in YEARS:
        print(y, sum(1 for r in rows if r[f"pop_{y}"] != ""), file=sys.stderr)


if __name__ == "__main__":
    main()
