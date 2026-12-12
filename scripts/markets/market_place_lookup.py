"""Place a market report: its printed market town -> resolved place, distance from the paper, tier.

market_local/v2 (notes/all_markets.md): readers transcribe every market report with its market_place as printed, except
wire reports of the big exchanges (WIRE below; prefetch_zooms.RULES_BASE). resolve() gives each report its place,
coordinates, miles from the paper and tier (home / nearby / regional / terminal / unknown); feeder.py finish stores it
in the reading (annotate()), and commodities.py keys the price panel on it. The finer classes below (classify()) are
from the v1 prototype (output/cost_tests/no_local_call.md), where the lookup decided local vs distant.

The reader transcribes every market report with its market town as printed (no local/distant judgement); this lookup
decides afterwards. Classes:
  own        the paper's own town (or no town printed, or "home", "local", "this city")
  local      another place within LOCAL_MI miles of the paper
  nearby     a place within NEARBY_MI miles
  terminal_near  a terminal market within TERMINAL_NEAR_MI of the paper (e.g. St. Joseph, Mo. for White Cloud, Kan.)
  terminal   a national / terminal market (data/market_cities.csv tier A, plus foreign exchanges such as Liverpool)
  distant    a non-terminal place farther than NEARBY_MI
  unknown    the name is not in the gazetteer, or (no state printed) its nearest namesake is over FAR_MI away
`is_local(cls)` is the proposed policy: own, local, nearby, terminal_near and unknown (flagged for review) are kept.

Data:
  paper towns   data/raw/ca_titles.csv (LoC Chronicling America title list: lccn -> town, state, lat, lon), with
                data/ref/ca_title_coord_fixes.csv applied
  gazetteer     data/national/gazetteer_gnis_us.csv.gz (USGS GNIS populated places, 188k; on main, built by
                scripts/maps/21_national_gazetteer.py for the rail-arrival work); read with `git show origin/main:` when
                this checkout lacks it
  terminals     data/market_cities.csv tier A (the terminal-market list of the scope work) + FOREIGN below
Rules for a printed name (after normalising "St." -> saint, dropping "market(s)", a trailing printed state):
  1. own-town words, or the paper's own town name -> own.
  2. a terminal name (and no printed state that contradicts it): if the paper is within NEARBY_MI of the terminal ->
     terminal_near; elif a NON-terminal place of the same name lies within NAMESAKE_MI of the paper (NEARBY_MI if its
     state is printed: Toledo, Iowa for a Tama County paper) -> that place; else -> terminal (New York for an Iowa
     paper stays New York although a New York, Iowa lies 33 miles away).
  3. otherwise the nearest GNIS place of that name (in the printed state, if any) -> local / nearby / distant by
     distance; no such place -> unknown.

  python3 -I scripts/markets/market_place_lookup.py "St. Joseph" sn82015486          one lookup
  python3 -I scripts/markets/market_place_lookup.py --test13                          the 13 test issues' reports
  python3 -I scripts/markets/market_place_lookup.py --queue N [--seed S] [--out F]    N random report headers from
                                                                                      results/market_local on queue-state
"""
import argparse, csv, gzip, io, json, math, os, random, re, subprocess, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOCAL_MI, NEARBY_MI, FAR_MI = 15, 50, 300
NAMESAKE_MI = 5           # a non-terminal namesake this close beats the terminal (Toledo, Iowa near Tama City), unless
                          # a state is printed (then NEARBY_MI); Baltimore, Ohio 9 mi from Lancaster stays Baltimore, Md.
TERMINAL_NEAR_MI = 30      # a terminal market this close to the paper is its local market (St. Joseph for White Cloud)
GAZ = "data/national/gazetteer_gnis_us.csv.gz"
VARIANTS = "data/national/gazetteer_gnis_variants.csv.gz"   # GNIS variant (old) names of those places
OVERRIDES = "data/ref/market_place_overrides.csv"           # hand-verified places of printed names, per paper or state
VARIANT_MI = 25           # a place this close known under the printed name as a variant (old) name beats a current
                          # namesake farther than VARIANT_MI and twice as far: "New Lexington" for Hillsboro, O. is
                          # Highland, O. (10 mi; GNIS variant), not New Lexington, Preble Co. (62 mi)
HIST = re.compile(r"\s*\(historical\)\s*$", re.I)

STATES = {"AL": "Alabama", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
          "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky",
          "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
          "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
          "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
          "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
          "WI": "Wisconsin", "WY": "Wyoming"}
ABBR = {v.lower(): k for k, v in STATES.items()}
# printed 19th-century state abbreviations (normalised: lower case, letters only)
OLD = {"ala": "AL", "ark": "AR", "cal": "CA", "colo": "CO", "col": "CO", "conn": "CT", "del": "DE", "fla": "FL",
       "ga": "GA", "ill": "IL", "ills": "IL", "ind": "IN", "ia": "IA", "kan": "KS", "kans": "KS", "ky": "KY",
       "la": "LA", "me": "ME", "md": "MD", "mass": "MA", "mich": "MI", "minn": "MN", "miss": "MS", "mo": "MO",
       "mont": "MT", "neb": "NE", "nebr": "NE", "nev": "NV", "nh": "NH", "nj": "NJ", "nm": "NM", "ny": "NY",
       "nc": "NC", "nd": "ND", "dak": "SD", "o": "OH", "okla": "OK", "ore": "OR", "oreg": "OR", "pa": "PA",
       "penn": "PA", "ri": "RI", "sc": "SC", "sd": "SD", "tenn": "TN", "tex": "TX", "vt": "VT", "va": "VA",
       "wash": "WA", "wva": "WV", "wis": "WI", "wisc": "WI", "wyo": "WY"}
OWN_WORDS = {"", "home", "local", "thiscity", "city", "ourcity", "thisplace", "thistown", "town", "here", "street",
             "homemarket", "localmarket", "retail", "wholesale", "this", "thislocality", "locality", "thismarket",
             "thisregion", "vicinity", "townofpublication"}
OWN_PREFIX = ("notprinted", "papersowntown", "townofpublication")   # reader notes for an unnamed home market
# terminal markets outside the gazetteer's coverage (name -> label); always terminal
FOREIGN = {"liverpool": "Liverpool", "london": "London", "glasgow": "Glasgow", "antwerp": "Antwerp",
           "havre": "Havre", "hamburg": "Hamburg", "amsterdam": "Amsterdam", "berlin": "Berlin", "paris": "Paris",
           "montreal": "Montreal", "toronto": "Toronto", "havana": "Havana", "riodejaneiro": "Rio de Janeiro",
           "mincinglane": "London", "marklane": "London", "bremen": "Bremen", "winnipeg": "Winnipeg"}
# market names that stand for a terminal market elsewhere (cattle markets of Boston, stock yards)
ALIAS = {"brighton": ("boston", "MA"), "cambridge": ("boston", "MA"), "watertown": ("boston", "MA"),
         "unionstockyards": ("chicago", "IL"), "unionstockyard": ("chicago", "IL"),
         "eastliberty": ("pittsburgh", "PA"), "southomaha": ("omaha", "NE"), "eastbuffalo": ("buffalo", "NY"),
         "nationalstockyards": ("saint louis", "MO"), "bourbonstockyards": ("louisville", "KY"),
         "ny": ("new york", "NY"), "newyorkcity": ("new york", "NY"), "phila": ("philadelphia", "PA"),
         "cinti": ("cincinnati", "OH"), "cincinatti": ("cincinnati", "OH"), "balto": ("baltimore", "MD"),
         "neworleans": ("new orleans", "LA"), "stlouis": ("saint louis", "MO"), "kc": ("kansas city", "MO"),
         "southsaintjoseph": ("saint joseph", "MO"), "southsaintjoe": ("saint joseph", "MO")}
# old or colloquial spellings of a market city, used unless a place of the printed spelling lies within NEARBY_MI
# or in the paper's own state (Pittsburg, Kan. for an Iola paper): "Pittsburg" (the official spelling 1890-1911) is Pittsburgh, Pa.
SPELL = {"pittsburg": ("pittsburgh", "PA", True), "saintjoe": ("saint joseph", "MO", False)}   # True: an in-state
                          # namesake anywhere keeps the printed spelling (Pittsburg, Kan. for Kansas papers)
IN_STATE_RATIO = 1.5      # no state printed: an in-state namesake at most this many times as far as a distant
                          # out-of-state nearest one wins (Calumet, Mich. for Grayling, not Calumet, Ill.)


def key(s):
    s = (s or "").lower()
    s = re.sub(r"\bste\b\.?", "sainte ", s)                  # Ste. Genevieve = GNIS Sainte Genevieve
    s = re.sub(r"\bst\b\.?|\bst\.", "saint ", s)
    s = re.sub(r"\bcentre\b", "center", s)                    # Brockway Centre / Center
    s = re.sub(r"\bm['\u2019]\s*(?=[a-z])", "mc", s)              # M'Connelsville = McConnelsville
    s = re.sub(r"\bc\.\s*h\b\.?", "court house", s)             # Washington C. H.
    s = re.sub(r"^\s*so\.\s*", "south ", s)                     # So. Omaha
    s = re.sub(r"^\s*up?\.\s*", "upper ", s)                    # U. Sandusky, Up. Sandusky
    s = re.sub(r"\bft\b\.?", "fort ", s)
    s = re.sub(r"\bmt\b\.?", "mount ", s)
    return re.sub(r"[^a-z]", "", s)


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(min(1, h)))


def _read(rel):
    p = os.path.join(ROOT, rel)
    if os.path.exists(p):
        return open(p, "rb").read()
    return subprocess.run(["git", "show", f"origin/main:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout


class Lookup:
    def __init__(self):
        self.gaz = collections.defaultdict(list)          # key(name) -> [(state, lat, lon, name, county)]
        byid = {}
        for r in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(_read(GAZ))), encoding="utf-8")):
            nm = HIST.sub("", r["name"])                   # "Sicily (historical)": a vanished place, matched by name
            g = (r["state"], float(r["lat"]), float(r["lon"]), nm, r["county"])
            self.gaz[key(nm)].append(g)
            byid[r["gnis_id"]] = g
        self.var = collections.defaultdict(list)          # key(variant name) -> [gazetteer entry (current name)]
        try:
            raw = _read(VARIANTS)
        except (OSError, subprocess.CalledProcessError):
            raw = None
        if raw:
            for r in csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)), encoding="utf-8")):
                g = byid.get(r["gnis_id"])
                k = key(HIST.sub("", r["variant"]))
                if g and k and k != key(g[3]) and g not in self.var[k]:
                    self.var[k].append(g)
        self.overrides = {}                                # (lccn or state, key(printed)) -> (state, lat, lon, name, county)
        ov = os.path.join(ROOT, OVERRIDES)
        if os.path.exists(ov):
            for r in csv.DictReader(open(ov, encoding="utf-8")):
                self.overrides[(r["lccn_or_state"].strip(), key(r["printed"]))] = (
                    r["state"], float(r["lat"]), float(r["lon"]), r["place"], r["county"])
        self.papers = {}
        for r in title_rows():
            try:
                self.papers[r["lccn"]] = dict(town=r["city"], state=ABBR.get(r["state"].lower()),
                                              ll=(float(r["lat"]), float(r["lon"])), county=r.get("county") or "")
            except ValueError:
                pass
        fx = os.path.join(ROOT, "data/ref/ca_title_coord_fixes.csv")
        if os.path.exists(fx):
            for r in csv.DictReader(open(fx, encoding="utf-8")):
                if r["lccn"] in self.papers:
                    self.papers[r["lccn"]].update(town=r["town"].lower(), ll=(float(r["lat"]), float(r["lon"])))
        self.terminals = {}                                # key(city) -> [(state, lat, lon)]
        for r in csv.DictReader(open(os.path.join(ROOT, "data/market_cities.csv"), encoding="utf-8")):
            if r["tier"] != "A":
                continue
            st = ABBR.get(r["state"].lower())
            for g in self.gaz.get(key(r["city"]), []):
                if g[0] == st:
                    self.terminals.setdefault(key(r["city"]), []).append((st, g[1], g[2], r["city"]))
                    break

    @staticmethod
    def split_state(name):
        """'Toledo, Iowa' -> ('Toledo', 'IA'); 'St. Joseph, Mo.' -> ('St. Joseph', 'MO'); state None if none printed"""
        s = re.sub(r"(?i)\b(markets?|prices?( current)?|report|produce|grain|live ?stock|cattle|review|"
                   r"wholesale|retail|corrected|weekly|daily|by telegraph)\b", " ", name or "")
        s = re.sub(r"\s+", " ", s).strip(" .,:;-")
        m = re.match(r"^(.*?)[,\s]+\(?([A-Za-z. ]{1,16}?)\)?\.?$", s)
        if m and ("," in s or "(" in s):
            st = key(m.group(2))
            code = OLD.get(st) or ABBR.get(m.group(2).strip(" .").lower()) or (st.upper() if st.upper() in STATES else None)
            if code:
                return m.group(1).strip(" .,"), code
        m = re.match(r"^(.+?)\s+(%s)$" % "|".join(sorted(map(re.escape, ABBR), key=len, reverse=True)), s, re.I)
        if m and not re.match(r"(?i)^(west|east|north|south|new|central|middle|upper|lower)", m.group(1)):  # "Warren Ohio",
                                                                               # not "Western Nebraska"
            return m.group(1).strip(" .,"), ABBR[m.group(2).lower()]
        return s, None

    def classify(self, market_place, lccn, heading=None):
        """one printed market name, or a list of them ("Kansas City; Chicago; St. Louis", as some readers merged
        reports): a list is local if any part is local, else the first part's class"""
        mp = re.sub(r"\([^)]*\)", " ", market_place or "").strip()
        mp = re.sub(r",\s*[A-Z][\w.' ]*?\s+(Co\.?|County)(?=\s*(,|$))", "", mp)   # "London, Madison Co., O."
        parts = [x.strip() for x in re.split(r";|,| and |&", mp) if x.strip()]
        merged = []                                  # "St. Joseph, Mo." : glue a printed state onto its town
        for x in parts:
            if merged and (key(x) in OLD or key(x) in ABBR or key(x).upper() in STATES or key(x) in ("dc", "ill")):
                merged[-1] += ", " + x
            else:
                merged.append(x)
        if len(merged) <= 1:
            r = self._classify1(mp if merged else "", lccn, heading)
            if r["cls"] == "unknown" and market_place and "(" in market_place:   # "East Liberty (Pittsburgh)"
                inner = re.findall(r"\(([^)]*)\)", market_place)[0]
                r2 = self._classify1(inner, lccn, heading)
                if r2["cls"] != "unknown":
                    r = r2
            return dict(r, market=market_place)
        rs = [self._classify1(x, lccn, None) for x in merged]
        loc = [r for r in rs if is_local(r["cls"]) and r["cls"] != "unknown"]
        r = loc[0] if loc else next((r for r in rs if r["cls"] != "unknown"), rs[0])
        return dict(r, market=market_place, parts=[x["cls"] for x in rs])

    def own_town(self, k, p):
        for t in (p["town"] or "").split(";"):
            t = key(t)
            if t and (k == t or (min(len(k), len(t)) >= 6 and (k.startswith(t[:6]) and abs(len(k) - len(t)) <= 3))):
                return True
        return False

    def _classify1(self, market_place, lccn, heading=None):
        p = self.papers.get(lccn)
        name, st = self.split_state(market_place or "")
        k = key(name)
        if not k and heading:                      # no place field: try the heading ("CHICAGO GRAIN")
            k2 = key(self.split_state(heading)[0])
            if k2 in self.terminals or k2 in FOREIGN or k2 in ALIAS:
                name, k = heading, k2
        m = re.match(r"^(.+?)(unionstockyards?|stockyards?)$", k)
        if m and k not in ALIAS:                    # "Wichita Union Stock Yards" -> Wichita
            k = m.group(1)
        out = dict(market=market_place, name=name, state=st, paper=lccn, paper_town=(p or {}).get("town"))
        if p and k.endswith("county") and key(p.get("county")) == k[:-6] and (st is None or st == p["state"]):
            return dict(out, cls="own", miles=0.0)      # "Dickinson County" in the Abilene paper: its county's market
        if k.startswith(OWN_PREFIX):
            return dict(out, cls="own", miles=0.0)
        if k in OWN_WORDS or (p and self.own_town(k, p)) and (st is None or st == p["state"]):
            return dict(out, cls="own", miles=0.0)
        if k in FOREIGN and st is None:
            return dict(out, cls="terminal", match=FOREIGN[k], miles=None)
        if k in ALIAS and k not in self.terminals and not (p and self._near_same_name(k, p, st, radius=NAMESAKE_MI)):
            k, st = key(ALIAS[k][0]), None       # e.g. Brighton (cattle) -> Boston, unless a Brighton is nearby
        if not p:
            return dict(out, cls="unknown", why="paper not in ca_titles")
        if k in SPELL and (st is None or st == SPELL[k][1]) and not self._near_same_name(k, p, st, radius=NEARBY_MI) \
                and not (SPELL[k][2] and st is None and any(g[0] == p["state"] for g in self.gaz.get(k, []))):
            k, st = key(SPELL[k][0]), SPELL[k][1]
        if k in self.terminals and (st is None or any(t[0] == st for t in self.terminals[k])):
            near = self._near_same_name(k, p, st, nonterminal=True, radius=NEARBY_MI if st else NAMESAKE_MI)
            tdist = min(miles(p["ll"], t[1:3]) for t in self.terminals[k])
            if tdist > TERMINAL_NEAR_MI and near:
                return self._by_distance(out, near, p)
            return self._terminal(out, k, p)
        ov = self.overrides.get((lccn, k)) or self.overrides.get((p["state"], k))
        if ov and (st is None or st == ov[0]):
            return dict(self._by_distance(out, ov, p), source="override")
        cands = [g for g in self.gaz.get(k, []) if st is None or g[0] == st]
        if not cands and k.endswith("city") and len(k) > 6:      # "Tama City" is GNIS "Tama"
            cands = [g for g in self.gaz.get(k[:-4], []) if st is None or g[0] == st]
        vc = [g for g in self.var.get(k, []) if st is None or g[0] == st]
        v = min(vc, key=lambda g: miles(p["ll"], g[1:3])) if vc else None
        dv = miles(p["ll"], v[1:3]) if v else None
        if not cands:
            if v and dv <= NEARBY_MI:                    # known only under an old name: a variant close by
                return dict(self._by_distance(out, v, p), source="variant")
            return dict(out, cls="unknown", miles=None)
        g = min(cands, key=lambda g: miles(p["ll"], g[1:3]))
        dg = miles(p["ll"], g[1:3])
        if v and dv <= VARIANT_MI and dg > VARIANT_MI and dg > 2 * dv:
            return dict(self._by_distance(out, v, p), source="variant")
        if st is None and p["state"] and g[0] != p["state"] and dg > NEARBY_MI:
            ins = [c for c in cands if c[0] == p["state"]]
            if ins:
                g2 = min(ins, key=lambda c: miles(p["ll"], c[1:3]))
                if miles(p["ll"], g2[1:3]) <= IN_STATE_RATIO * dg:
                    return dict(self._by_distance(out, g2, p), source="in-state")
        if st is None and miles(p["ll"], g[1:3]) > FAR_MI:
            # a small town of that name far away: most likely a local place GNIS lacks
            return dict(out, cls="unknown", match=f"{g[3]}, {g[0]} (nearest)", miles=round(miles(p["ll"], g[1:3]), 1))
        return self._by_distance(out, g, p)

    def _near_same_name(self, k, p, st, nonterminal=False, radius=NEARBY_MI):
        T = {(t[0], round(t[1], 1), round(t[2], 1)) for t in self.terminals.get(k, [])}
        c = [g for g in self.gaz.get(k, []) if (st is None or g[0] == st)
             and not (nonterminal and (g[0], round(g[1], 1), round(g[2], 1)) in T)
             and miles(p["ll"], g[1:3]) <= radius]
        return min(c, key=lambda g: miles(p["ll"], g[1:3])) if c else None

    def _terminal(self, out, k, p):
        ts = [t for t in self.terminals[k] if t[0] == out.get("state")] or self.terminals[k]   # Kansas City, Mo.
        t = min(ts, key=lambda t: miles(p["ll"], t[1:3])) if p else ts[0]
        d = miles(p["ll"], t[1:3]) if p else None
        cls = "terminal_near" if d is not None and d <= TERMINAL_NEAR_MI else "terminal"
        if d is not None and d <= 3:
            cls = "own"         # the paper is in the terminal city itself
        return dict(out, cls=cls, match=f"{t[3]}, {t[0]}", miles=round(d, 1) if d is not None else None)

    def _by_distance(self, out, g, p):
        d = miles(p["ll"], g[1:3])
        cls = "own" if d <= 3 else "local" if d <= LOCAL_MI else "nearby" if d <= NEARBY_MI else "distant"
        return dict(out, cls=cls, match=f"{g[3]}, {g[0]} ({g[4]} Co.)", miles=round(d, 1), ll=(g[1], g[2]))


def is_local(cls):
    """the old (v1) policy proposal: keep own, local, nearby, a terminal market next door, and unknown names"""
    return cls in ("own", "local", "nearby", "terminal_near", "unknown")


# ---------------------------------------------------------------- all markets (market_local/v2, notes/all_markets.md)
# The reader transcribes every market report except wire reports of these exchanges (prefetch_zooms.RULES_BASE), unless
# the paper is printed within WIRE_NEAR_MI of the city (then the city is that paper's nearby market: Toledo for
# Perrysburg, Cleveland for Painesville). Coordinates: city centre. Foreign markets are always skipped.
WIRE_NEAR_MI = 50
WIRE = {"Chicago": (41.88, -87.63), "New York": (40.71, -74.01), "Boston": (42.36, -71.06),
        "Philadelphia": (39.95, -75.17), "Baltimore": (39.29, -76.61), "Buffalo": (42.89, -78.88),
        "Cleveland": (41.50, -81.69), "Toledo": (41.65, -83.54), "Detroit": (42.33, -83.05),
        "Cincinnati": (39.10, -84.51), "St. Louis": (38.63, -90.20), "Milwaukee": (43.04, -87.91),
        "Minneapolis": (44.98, -93.27), "Duluth": (46.79, -92.10), "Kansas City": (39.10, -94.58),
        "Omaha": (41.26, -95.94), "New Orleans": (29.95, -90.07)}
WIRE_FOREIGN = ("Liverpool", "London")
_PAPERS = {}


PORTAL_TITLES = "data/portal/reading_titles.csv"    # portal papers in the reading queue (scripts/portal/reading_stage.py)


def title_rows():
    """The papers' records: data/raw/ca_titles.csv, then the portal papers (same columns; ids such as "adv32482")."""
    yield from csv.DictReader(open(os.path.join(ROOT, "data/raw/ca_titles.csv"), encoding="utf-8"))
    p = os.path.join(ROOT, PORTAL_TITLES)
    if os.path.exists(p):
        yield from csv.DictReader(open(p, encoding="utf-8"))


def paper_ll(lccn):
    """(town, state, (lat, lon)) of a paper from ca_titles.csv (+ coordinate fixes), without loading the gazetteer;
    None if unknown"""
    if not _PAPERS:
        for r in title_rows():
            try:
                _PAPERS[r["lccn"]] = (r["city"], r["state"], (float(r["lat"]), float(r["lon"])))
            except ValueError:
                pass
        fx = os.path.join(ROOT, "data/ref/ca_title_coord_fixes.csv")
        if os.path.exists(fx):
            for r in csv.DictReader(open(fx, encoding="utf-8")):
                if r["lccn"] in _PAPERS:
                    _PAPERS[r["lccn"]] = (r["town"], _PAPERS[r["lccn"]][1], (float(r["lat"]), float(r["lon"])))
    return _PAPERS.get(lccn)


def near_wire(lccn):
    """[(city, miles)] of the wire-list exchanges within WIRE_NEAR_MI of the paper: the reader transcribes their
    reports in full in this paper"""
    p = paper_ll(lccn)
    if not p:
        return []
    out = [(c, round(miles(p[2], ll))) for c, ll in WIRE.items() if miles(p[2], ll) <= WIRE_NEAR_MI]
    return sorted(out, key=lambda x: x[1])


# market towns that are the wire markets themselves (their stock yards or across the river): skipped like them
WIRE_SUBURBS = {"east st louis", "national stock yards", "south omaha", "south chicago", "union stock yards",
                "brooklyn", "hoboken", "jersey city", "covington", "newport", "kansas city kansas", "west duluth", "superior"}


def _low(s):
    return re.sub(r"\bsaint\b", "st", re.sub(r"\s+", " ", s.lower().replace(".", "")).strip())


def wire_names():
    """the wire list as lower-case names without dots ("st louis", "liverpool", "south omaha"): what the
    pre-location filter (distant_filter.py) may skip, because readers only note these"""
    return {_low(k) for k in WIRE} | {_low(k) for k in WIRE_FOREIGN} | WIRE_SUBURBS


def market_towns():
    """market cities of data/market_cities.csv (tiers A and B) that are NOT on the wire list, lower case: readers
    transcribe their reports wherever printed (St. Joseph, Peoria, Indianapolis, Pittsburgh...)"""
    w = wire_names()
    with open(os.path.join(ROOT, "data/market_cities.csv"), encoding="utf-8") as f:
        return {_low(r["city"]) for r in csv.DictReader(f)} - w


TIERS = ("home", "nearby", "regional", "terminal", "unknown")


def tier(c):
    """the tier of a classify() result, by distance from the paper:
       home      the paper's own town (or no town printed)
       nearby    any place within WIRE_NEAR_MI (a terminal city too: St. Joseph for White Cloud, Toledo for Perrysburg)
       regional  a place farther away that is not a terminal market (Wichita for Dodge City)
       terminal  a terminal market (data/market_cities.csv tier A, or foreign) farther than WIRE_NEAR_MI
       unknown   the name could not be placed (often a small local place missing from the gazetteer)"""
    cls, mi = c.get("cls"), c.get("miles")
    if cls == "own":
        return "home"
    if cls == "unknown":
        return "unknown"
    if mi is not None and mi <= WIRE_NEAR_MI:
        return "nearby"
    return "terminal" if cls in ("terminal", "terminal_near") else "regional"


_LOOKUP = None


def resolve(market_place, lccn, heading=None, L=None):
    """one report's market place -> {"place", "state", "lat", "lon", "miles", "tier", "terminal", "cls"}: what a
    stored reading keeps (feeder.py finish) and the price panel keys series on (commodities.py)"""
    global _LOOKUP
    if L is None:
        if _LOOKUP is None:
            _LOOKUP = Lookup()
        L = _LOOKUP
    c = L.classify(market_place, lccn, heading)
    m = c.get("match") or ""
    name, st, ll = None, None, (None, None)
    mm = re.match(r"^(.*?), ([A-Z]{2})\b", m)
    if c["cls"] == "unknown":                 # keep the printed name: a place the gazetteer lacks ("Adams township")
        name, st = (c.get("name") or "").strip() or None, c.get("state")
    elif c["cls"] == "own":
        p = L.papers.get(lccn) or {}
        name, st, ll = (p.get("town") or "").split(";")[0].strip().title() or None, p.get("state"), p.get("ll") or (None, None)
    elif mm:
        name, st = mm.group(1).strip().title(), mm.group(2)
        cand = [g for g in L.gaz.get(key(mm.group(1)), []) if g[0] == st]
        if c.get("ll"):                       # the place classify() chose (a variant name or an override too)
            ll = c["ll"]
        elif cand:
            p = L.papers.get(lccn)
            g = min(cand, key=lambda g: miles(p["ll"], g[1:3])) if p else cand[0]
            ll = (g[1], g[2])
    elif c.get("match"):
        name = c["match"]                     # a foreign market
    return {"place": name, "state": st, "lat": ll[0], "lon": ll[1],
            "miles": None if c["cls"] == "unknown" else c.get("miles"), "tier": tier(c),
            "terminal": c["cls"] in ("terminal", "terminal_near") or (c["cls"] == "own" and bool(mm) and
                                                                   key(mm.group(1)) in L.terminals),
            "cls": c["cls"]}


def annotate(d, lccn, L=None):
    """add "place" (resolve()) to every report of a market_local reading, in place; returns d. Never raises."""
    for r in d.get("reports") or []:
        try:
            r["place"] = resolve(r.get("market_place"), lccn, r.get("heading"), L)
        except Exception as e:      # the reading is kept without it; the panel re-resolves anyway
            r["place"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    return d


def lccn_of(tid):
    return tid.split("_")[1]


# ---------------------------------------------------------------- tests
def reports_13():
    """reference reports of the 13 test issues + the no-local-call runs' reports (if scored)"""
    out = []
    ref = os.path.join(ROOT, "output/market_local_model_test_reference")
    for f in sorted(os.listdir(ref)):
        d = json.load(open(os.path.join(ref, f)))
        for r in d["reports"]:
            out.append(dict(src="reference", issue=f[:-5], market_place=r.get("market_place"),
                            heading=r.get("heading"), local=not r.get("distant"), rows=len(r["rows"])))
    res = os.path.join(ROOT, "output/cost_tests/no_local_call_results.json")
    if os.path.exists(res):
        sys.path.insert(0, os.path.join(ROOT, "scripts", "markets"))
        import compact_tsv
        R = json.load(open(res))
        for name, a in R["arms"].items():
            for tid, t in (a.get("texts") or {}).items():
                t = "\n".join(l for l in (t or "").replace("```", "").splitlines() if not re.match(r"^C\t", l))
                try:
                    reps = compact_tsv.parse(t, tid)["reports"]
                except ValueError:
                    continue
                for r in reps:
                    out.append(dict(src=name, issue=tid, market_place=r.get("market_place"), heading=r.get("heading"),
                                    local=None, rows=len(r["rows"])))
    return out


def queue_sample(n, seed):
    """n random report headers (issue, market_place, heading, reader's distant flag) from queue-state"""
    ls = subprocess.run(["git", "ls-tree", "-r", "--name-only", "origin/queue-state", "--", "results/market_local"],
                        cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    files = sorted(f for f in ls if f.endswith("/issue.json"))
    rnd = random.Random(seed)
    rnd.shuffle(files)
    out = []
    step = 400
    for i in range(0, len(files), step):
        batch = files[i:i + step]
        inp = "".join(f"origin/queue-state:{f}\n" for f in batch)
        raw = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=inp.encode(), capture_output=True).stdout
        pos = 0
        for f in batch:
            hdr_end = raw.index(b"\n", pos)
            size = int(raw[pos:hdr_end].split()[2])
            body = raw[hdr_end + 1:hdr_end + 1 + size]
            pos = hdr_end + 1 + size + 1
            try:
                d = json.loads(body)
            except ValueError:
                continue
            reps = d.get("reports") or []
            if not reps:
                continue
            r = rnd.choice(reps)        # one report per issue, so papers are spread
            out.append(dict(src="queue", issue=f.split("/")[2], market_place=r.get("market_place"),
                            heading=r.get("heading"), local=not r.get("distant"), rows=len(r.get("rows") or [])))
            if len(out) >= n:
                return out
    return out


def evaluate(L, reps):
    rows, agree, n = [], 0, 0
    conf = collections.Counter()
    for r in reps:
        c = L.classify(r["market_place"], lccn_of(r["issue"]), r.get("heading"))
        loc = is_local(c["cls"])
        rec = dict(r, cls=c["cls"], match=c.get("match"), miles=c.get("miles"), lookup_local=loc,
                   paper_town=c.get("paper_town"))
        rows.append(rec)
        if r["local"] is not None:
            n += 1
            agree += loc == r["local"]
            conf[(r["local"], loc)] += 1
    return rows, agree, n, conf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("market", nargs="?")
    ap.add_argument("lccn", nargs="?")
    ap.add_argument("--test13", action="store_true")
    ap.add_argument("--queue", type=int)
    ap.add_argument("--seed", type=int, default=20261209)
    ap.add_argument("--out")
    a = ap.parse_args()
    L = Lookup()
    if a.market is not None and not (a.test13 or a.queue):
        print(json.dumps(L.classify(a.market, a.lccn), indent=1))
        return
    reps = reports_13() if a.test13 else queue_sample(a.queue, a.seed)
    rows, agree, n, conf = evaluate(L, reps)
    print(f"reports {len(rows)}; with a reader flag {n}; lookup agrees {agree} ({agree / max(n, 1):.1%})")
    print("reader local -> lookup local:", {f"{'L' if k[0] else 'D'}->{'L' if k[1] else 'D'}": v for k, v in conf.items()})
    print("classes:", dict(collections.Counter(r["cls"] for r in rows)))
    for r in rows:
        if r["local"] is not None and r["local"] != r["lookup_local"]:
            print(f"  DISAGREE reader={'L' if r['local'] else 'D'} lookup={r['cls']:13} {r['issue']:28} "
                  f"paper={r['paper_town']} market={r['market_place']!r} heading={(r['heading'] or '')[:40]!r} "
                  f"-> {r['match']} {r['miles']}")
    if a.out:
        json.dump(dict(agree=agree, n=n, confusion={f"{k[0]}->{k[1]}": v for k, v in conf.items()}, rows=rows),
                  open(a.out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
