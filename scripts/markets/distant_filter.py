"""Drop pre-located market regions that are distant (big-city) market reports, before a reader sees them (market_local).

A region whose OCR names a big distant market (Chicago, New York, St. Louis, ...; OCR-garbled spellings too) and has
no local cue (the paper's own town, "local", "home", "our market", "corrected", "paid for", "this place", "here") is
a distant market report: the reader would only note it with "rows": [], so it is dropped. A city's market is never
distant for a paper printed in or next to that city (NEAR below).

Replay test and the variant table: scripts/experiments/distant_filter_replay.py, output/cost_tests/distant_filter.md.
Used by feeder.py's pre-locate (on by default; MARKET_DISTANT_FILTER=0 turns it off). Unit tests:
scripts/tests/test_distant_filter.py.

LOCAL OVERRIDE AND SUB-BLOCK CROPS (2026-12-08; notes/local_override.md). Many papers print a MARKETS column with the
telegraphed big-city tables first and the local prices below them ("Kansas City Live Stock ... Chicago Futures ...
Local Grain Market. Furnished by the Pease Grain and Seed Co. Wheat 79c ..."; Beatrice, Neb., 1914-03-16). The local
part is often not a pre-located candidate of its own (short, garbled), and a bulk-OCR region carries only a 160-character
hint, so the whole column was dropped as distant and the local prices never read. Now, when a region is judged
distant (or names a distant city in its heading), the page's ALTO column under the region is split into sub-blocks at
its headings (local_subblocks) and each sub-block is classified on its own: LOCAL if it has a strong local cue
(STRONG_CUE, the paper's town in a heading that names no big city, a "<Place> MARKET" heading), or a weak cue
(WEAK_CUE: "furnished by", "corrected", "prices paid"...) and no big city in its own heading; DISTANT if its heading
names a big city; else it belongs with the sub-block above it. A dropped region whose column has local sub-blocks is
replaced by crops of just those (source "local_override"); a kept region that mixes distant and local sub-blocks is
narrowed to the non-distant ones. Bulk-OCR issues have no ALTO in the work directory: apply() fetches the page's ALTO
from tile.loc.gov (one request per page with a dropped region) when given fetch=True.

    keep, dropped = filter_regions(regions, place="perrysburg", state="Ohio")

Variant knobs (the replay tries every combination; DEFAULT is the recommended one):
- scope "any": the city anywhere in the region's text; "head": only in the first HEAD_LINES lines of the text or
  in a short heading-like line (an OCR hint joins several blocks, so a block's heading can sit mid-text);
- cue: a local cue anywhere in the region keeps it;
- fuzzy: OCR-garbled spellings count (edit distance 1 for names of 5-7 letters, 2 for 8 or more);
- cities "core" (the owner's list) or "extended" (plus the other cities prelocate.py's distant hint knows).
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CORE = ["chicago", "new york", "st louis", "kansas city", "omaha", "milwaukee", "toledo", "cincinnati", "buffalo",
        "minneapolis", "detroit", "liverpool"]
EXTENDED = CORE + ["duluth", "philadelphia", "baltimore", "boston", "elgin", "peoria", "st joseph", "denver",
                   "cleveland", "indianapolis", "louisville", "london", "pittsburg", "st paul", "new orleans",
                   "san francisco"]
ALIASES = {"st louis": ["saint louis", "east st louis"], "st joseph": ["saint joseph"], "st paul": ["saint paul"],
           "new york": ["newyork"], "pittsburg": ["pittsburgh"]}
# Places whose local market IS the big city's market (the paper is in or next to it). Keys are city names; values
# are (place, state) pairs; a paper whose own place equals the city's name is always covered.
NEAR = {
    "chicago": [("evanston", "Illinois"), ("oak park", "Illinois"), ("hyde park", "Illinois"), ("lake view", "Illinois")],
    "st louis": [("east st louis", "Illinois"), ("east saint louis", "Illinois"), ("carondelet", "Missouri")],
    "kansas city": [("kansas city", None), ("wyandotte", "Kansas"), ("armourdale", "Kansas"), ("rosedale", "Kansas"),
                    ("independence", "Missouri"), ("westport", "Missouri")],
    "omaha": [("south omaha", "Nebraska"), ("council bluffs", "Iowa")],
    "milwaukee": [("wauwatosa", "Wisconsin"), ("bay view", "Wisconsin")],
    "toledo": [("perrysburg", "Ohio"), ("maumee", "Ohio"), ("waterville", "Ohio"), ("sylvania", "Ohio"),
               ("rossford", "Ohio"), ("east toledo", "Ohio")],
    "cincinnati": [("covington", "Kentucky"), ("newport", "Kentucky"), ("norwood", "Ohio")],
    "buffalo": [("tonawanda", "New York"), ("lackawanna", "New York")],
    "minneapolis": [("st paul", "Minnesota"), ("saint paul", "Minnesota"), ("st anthony", "Minnesota")],
    "st paul": [("minneapolis", "Minnesota"), ("south st paul", "Minnesota")],
    "detroit": [("windsor", None), ("hamtramck", "Michigan"), ("wyandotte", "Michigan")],
    "new york": [("brooklyn", "New York"), ("jersey city", "New Jersey"), ("hoboken", "New Jersey")],
    "st joseph": [("elwood", "Kansas")],
    "cleveland": [("ohio city", "Ohio")],
    "louisville": [("new albany", "Indiana"), ("jeffersonville", "Indiana")],
    "duluth": [("superior", "Wisconsin")],
}
HEAD_LINES = 3
LOCAL_CUE = re.compile(r"\b(local|home|our\s+market|corrected|paid\s+for|this\s+place|here)\b", re.I)
HEADLIKE = re.compile(r"m\W?[a-z]?\W?r\W?k\W?[a-z]?\W?t|quotations|board\s+of\s+trade|grain|live\s*stock|produce|"
                      r"prices|telegraph|special", re.I)
PRICE_ROW = re.compile(r"\bper\s+(lb|pound|bu|bushel|doz|dozen|cwt|ton|head|bbl|barrel|gal|gallon|hundred)", re.I)
# a city named in a price row is a grade or origin ("New York, per lb": cheese), not a market heading
DEFAULT = dict(scope="head", cue=True, fuzzy=True, cities="core", named=True)


def _norm(s):
    s = (s or "").lower().replace("saint ", "st ")
    s = re.sub(r"[0]", "o", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _lev(a, b, cap):
    """Levenshtein distance of a and b, or cap+1 once it exceeds cap."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def _keys(cities):
    out = {}
    for c in (CORE if cities == "core" else EXTENDED):
        for s in [c] + ALIASES.get(c, []):
            out[s.replace(" ", "")] = c
    return out


def cities_in(text, fuzzy=True, cities="core"):
    """Canonical names of the big cities named in text (exact or, with fuzzy, OCR-garbled)."""
    toks = _norm(text).split()
    keys = _keys(cities)
    found = set()
    for n in (1, 2, 3):
        for i in range(len(toks) - n + 1):
            w = "".join(toks[i:i + n])
            if len(w) < 5 or len(w) > 16:
                continue
            if w in keys:
                found.add(keys[w]); continue
            if not fuzzy:
                continue
            for k, c in keys.items():
                cap = 1 if len(k) < 8 else 2
                if k[0] == w[0] or k[-1] == w[-1]:
                    if _lev(w, k, cap) <= cap:
                        found.add(c); break
    return found


def head_text(text):
    """The heading part of a region's text: its first HEAD_LINES lines plus short heading-like lines. text may be a
    list of OCR blocks (each block's own first lines count)."""
    if isinstance(text, (list, tuple)):
        return "\n".join(head_text(b) for b in text)
    ls = [l for l in (text or "").split("\n") if l.strip()]
    head = ls[:HEAD_LINES]
    for l in ls[HEAD_LINES:]:
        if HEADLIKE.search(l) and len(l.split()) <= 8:
            head.append(l)
    return "\n".join(head)


def _places(place):
    return [p for p in (_norm(x) for x in (place or "").split(";")) if p]


def home_cities(place, state):
    """Big cities whose market is local for a paper printed at place, state."""
    out = set()
    ps = _places(place)
    for c in EXTENDED:
        if any(p == c or p.replace(" ", "") == c.replace(" ", "") for p in ps):
            out.add(c)
        for np, ns in NEAR.get(c, []):
            if any(p == _norm(np) for p in ps) and (ns is None or ns == state):
                out.add(c)
    return out


GENERIC = set("""the our home local live stock stocks grain grains money cattle produce wool general financial commercial
foreign eastern western latest city country telegraph telegraphic telegraphed special weekly daily dry goods hog hogs
cotton provision provisions butter cheese egg eggs fruit flour lumber coal hay seed seeds horse horses sheep poultry
fur furs hide hides leather iron metal oil sugar coffee tea grocery wholesale retail review state county street
market markets new by and of in a an to this that week sunday monday tuesday wednesday thursday friday saturday
january february march april may june july august september october november december jan feb mar apr jun jul aug
sep sept oct nov dec""".split())
NAMED_HEAD = re.compile(r"^\W{0,4}([A-Za-z][A-Za-z.' ]{2,30}?)\s+(?:produce\s+|grain\s+|live\s*stock\s+)?m\W?[a-z]?\W?rk\W?[a-z]?\W?ts?\b",
                        re.I | re.M)


def _town_fuzzy(text, place):
    """The paper's own town in the text, allowing one OCR error for names of 5+ letters ("While Cloud")."""
    toks = _norm(text).split()
    for p in _places(place):
        pk = p.replace(" ", "")
        if len(pk) < 4:
            continue
        n = len(p.split())
        for k in range(len(toks) - n + 1):
            w = "".join(toks[k:k + n])
            if w == pk or (len(pk) >= 5 and _lev(w, pk, 1) <= 1):
                return True
    return False


def named_market_head(text, fuzzy=True, cities="core"):
    """A heading "<Place> MARKET(S)" naming a place that is not a big city: the reader treats it as local."""
    for m in NAMED_HEAD.finditer(text or ""):
        words = _norm(m.group(1)).split()
        if not words or all(w in GENERIC or len(w) < 3 for w in words):
            continue
        if cities_in(m.group(1), fuzzy=fuzzy, cities="extended"):
            continue
        return True
    return False


def local_cue(text, place=None, state=None, fuzzy=True, named=True):
    """True if the text has a local cue: a local word, the paper's own town (fuzzy: one OCR error allowed), a big city
    that is this paper's home market, or (named) a "<Place> MARKETS" heading for a place that is not a big city."""
    if LOCAL_CUE.search(text or ""):
        return True
    if fuzzy:
        if _town_fuzzy(text, place):
            return True
    else:
        t = " " + _norm(text) + " "
        if any(len(p) >= 4 and " " + p + " " in t for p in _places(place)):
            return True
    home = home_cities(place, state)
    if home and cities_in(text, fuzzy=fuzzy, cities="extended") & home:
        return True
    return bool(named and named_market_head(text, fuzzy))


def is_distant(text, place=None, state=None, scope="head", cue=True, fuzzy=True, cities="core", named=True,
               blocks="joined"):
    """(True, cities) if the region's OCR text (a string, or a list of OCR blocks) looks like a distant market report
    only; else (False, cities). blocks="all" (text a list): distant only if every block is, and no block has a cue."""
    if isinstance(text, (list, tuple)):
        if blocks == "all" and text:
            found = set()
            for b in text:
                d, cs = is_distant(b, place, state, scope, cue, fuzzy, cities, named)
                if not d:
                    return False, found | cs
                found |= cs
            return True, found
        where = head_text(text) if scope == "head" else "\n".join(text)
        text = "\n".join(text)
    else:
        where = head_text(text) if scope == "head" else (text or "")
    where = "\n".join(l for l in where.split("\n") if not PRICE_ROW.search(l))
    cs = cities_in(where, fuzzy=fuzzy, cities=cities) - home_cities(place, state)
    if not cs:
        return False, cs
    if cue and local_cue(text, place, state, fuzzy, named):
        return False, cs
    return True, cs


def filter_regions(regions, place=None, state=None, text_of=None, **variant):
    """Split pre-located regions into (kept, dropped). text_of(region) gives the OCR text (default: its ocr_hint)."""
    v = {**DEFAULT, **variant}
    kept, dropped = [], []
    for r in regions:
        t = text_of(r) if text_of else r.get("ocr_hint") or ""
        d, cs = is_distant(t, place, state, **v)
        (dropped if d else kept).append(r if not d else {**r, "distant_cities": sorted(cs)})
    return kept, dropped


def region_blocks(alto_path, box, _cache={}):
    """A region's OCR blocks (each market-like candidate's whole text inside box), grouped as prelocate.page_regions
    groups them; None if the ALTO file is missing or unreadable."""
    if not alto_path or not os.path.exists(alto_path):
        return None
    cs = _cache.get(alto_path, False)
    if cs is False:
        try:
            import locate, screen  # noqa: E401  (scripts/markets)
            cs = [c for c in locate.candidates(locate.lines(alto_path)) if screen.market_like(c)]
        except Exception:
            cs = None
        if len(_cache) > 8:         # regions come page by page: a few pages are enough (feeder threads share this)
            _cache.clear()
        _cache[alto_path] = cs
    if cs is None:
        return None
    b = box
    return [c["text"] for c in cs if c["bbox"][0] >= b[0] - 0.02 and c["bbox"][1] >= b[1] - 0.02
            and c["bbox"][2] <= b[2] + 0.02 and c["bbox"][3] <= b[3] + 0.02] or None


# ---------------------------------------------------------------- local override and sub-block crops
# Cue phrases mined from finished market_local reads (scripts/experiments/local_override_eval.py; notes/local_override.md).
# Reader headings: "local ..." 1428 local / 1 distant, "home market" 144/0, "buying prices" 25/0, "retail" 604/0, but
# "furnished by" 9/28 and "corrected" 96/65 (brokers furnish Chicago futures; "Markets corrected daily. Kansas City"):
# those are WEAK, trusted only in a sub-block whose own heading names no big city. OCR-garbled spellings allowed.
_L = r"[l1I|][o0c][c(e][a@][l1I|]"
STRONG_CUE = re.compile(
    r"\b" + _L + r"\b(?!\W{0,2}(manager|office|agent|correspondent|butchers?|buyers?|option|traders?)\b)|\bhome\s+m\W?[a-z]?rk|\bour\s+m\W?[a-z]?rk|\bbuying\s+pric|\bpaying\s+(pric|for)|\bwe\s+(are\s+)?"
    r"(pay|paying|buy)\b|\bwhat\s+we\s+(pay|are)|\bstreet\s+(pric|quot|m\W?rk)|\bon\s+our\s+streets?|"
    r"\bdelivered\s+(here|at\s+the\s+(elevator|mill|depot|station))|\bat\s+the\s+(elevator|mill)s?\b|\bfarmers'?\s*(pric|m\W?rk)|\bin\s+exchange\b",
    re.I)
WEAK_CUE = re.compile(
    r"\bfurn[il1|!][s5]h(ed|e)?\b|\bcorr?ected\b|\bpric\w*\s+paid\b|\bpaid\s+for\b|\bcash\s+(poultry|produce)|"
    r"\bbutter\s+(and|&)\s+eggs\b|^\W*(country\s+)?produce\b|\bretail\b|\bgrocer|\bselling\s+pric|\bpaid\s+here\b",
    re.I | re.M)
# a line that opens a new sub-block: a short market heading, a big-city dateline ("Kansas City, Kans., March 16."), or
# a short centred title line
SUBHEAD = re.compile(r"m\W?[a-z]?\W?r\W?k\W?[a-z]?\W?t|quotations|board\s+of\s+trade|\bgr[a-z]{0,2}[il1]n\b|live\s*stock|"
                     r"produce|poultry|prices|futures|provisions|cash|dairy|butter\s+and|creamery|elgin|" + _L, re.I)
ATTRIB = re.compile(r"^\W*(furn[il1|!][s5]h|corr?ected|quotations\s+furn|by\s|\(|\[)", re.I)
DEALER = re.compile(r"^\W*(furn[il1|!][s5]h(ed|e)?|corr?ected)\s+(by|hy|bv|weekly|daily|every)\b", re.I)
COMMOD_SUB = re.compile(r"^\W*(wheat|corn|oats|rye|barley|flour|hogs|cattle|sheep|butter|eggs|poultry|hay|potatoes|"
                        r"lard|pork|ribs|provisions|cheese|seeds?|flax|cotton|wool|hides)\W*$", re.I)
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d"
GAP = 0.035          # a vertical gap this large ends the column
EXTEND = 0.45        # look this far below a region's box
CROP_PAD = (0.008, 0.012)   # crop margin (x, y) in page fractions
BROKER = re.compile(r"board\s+of\s+trade|\bbroker|\bcommission\s+(co|house|merchant)|exchange\s+member", re.I)
ABBR_CITY = re.compile(r"\bk[ae]n?s?\W{0,3}c[il1]ty\b|\bn\.\s*y\.\s*c[il1]ty|\bst\.?\s*l(ou)?\.?\s*,", re.I)  # "Kan. City"
CUE_LINES = 3        # cues count in a sub-block's first lines only


def _prose(t):
    w = t.split()
    return len(w) >= 5 and not re.search(r"\d", t)


def column_lines(lines, box, extend=EXTEND):
    """The ALTO lines (locate.lines rows) of the column under a region's box: line centres inside the box's x-range,
    from the box's top down to EXTEND below its bottom, stopping at a large vertical gap or at running prose."""
    x0, y0, x1, y1 = box
    col = sorted((l for l in lines if x0 - 0.005 <= (l["x0"] + l["x1"]) / 2 <= x1 + 0.005
                  and l["x1"] - l["x0"] <= (x1 - x0) + 0.04 and y0 - 0.005 <= l["y0"] <= min(1.0, y1 + extend)),
                 key=lambda l: l["y0"])
    out, prose = [], 0
    for l in col:
        if out and l["y0"] - out[-1]["y1"] > GAP and l["y0"] > y1:
            break
        prose = prose + 1 if _prose(l["t"]) else 0
        out.append(l)
        if prose >= 3 and l["y0"] > y1:
            out = out[:-3]
            break
    return out


def _is_subhead(l, cx0, cx1):
    t = l["t"].strip()
    w = t.split()
    if not t or len(w) > 8 or ATTRIB.search(t) or COMMOD_SUB.search(t):
        return False
    digits = len(re.findall(r"\d", t))
    if cities_in(" ".join(w[:4])) and not PRICE_ROW.search(t) and (re.search(MONTH, t, re.I) or digits <= 1 and len(w) <= 6):
        return True                                    # "Kansas City Live Stock." / "Chicago, March 16."
    if digits > 2:
        return False
    centred = l["x0"] - cx0 > 0.012 and cx1 - l["x1"] > 0.012
    title = digits == 0 and t[:1].isupper() and len(w) <= 5 and any(len(re.sub(r"\W", "", x)) >= 4 for x in w)
    return bool(SUBHEAD.search(t)) and (len(w) <= 6 or centred) or (centred and title)


def split_subblocks(col):
    """Split column lines into sub-blocks at their headings: [{"lines": [...], "head": heading line or None}]."""
    if not col:
        return []
    cx0, cx1 = min(l["x0"] for l in col), max(l["x1"] for l in col)
    out = []
    for l in col:
        # "Furnished by <dealer>" / "Corrected by ..." right after price rows starts a dealer's own list
        dealer = bool(out) and len(out[-1]["lines"]) > 1 and bool(DEALER.search(l["t"])) \
            and bool(re.search(r"\d", out[-1]["lines"][-1]["t"]))
        if dealer:
            out.append({"head": l, "lines": [l]})
            continue
        if _is_subhead(l, cx0, cx1) or not out:
            if out and out[-1]["head"] is not None and len(out[-1]["lines"]) == 1 and l["y0"] - out[-1]["lines"][-1]["y1"] < 0.01:
                out[-1]["lines"].append(l)              # a two-line heading ("Local Grain" / "Market.")
                continue
            out.append({"head": l if _is_subhead(l, cx0, cx1) else None, "lines": [l]})
        else:
            out[-1]["lines"].append(l)
    return out


# Wire reports from the big terminal markets are what the filter skips (owner, 2026-12-09; notes/all_markets.md);
# a regional market's report printed in a paper near it (St. Joseph for White Cloud, Wichita for Dodge City) is read.
# The wire list is market_place_lookup's (the readers' own list, notes/all_markets.md): one list for both.
def _mpl():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import market_place_lookup
    return market_place_lookup


TERMINAL = _mpl().wire_names()
REGIONAL_HEAD = re.compile(r"^\W{0,4}([A-Z][A-Za-z.' ]{2,30}?)[,.]?\s+(?:(?:produce|grain|live\s*stock|cattle|hog|poultry)\s+)?"
                           r"(?:m\W?[a-z]?\W?rk\W?[a-z]?\W?ts?|quotations|prices|live\s*stock|grain)\b", re.I)
NOT_PLACE = GENERIC | set("""and or for at on from with potato potatoes vegetable vegetables horse mule mules apple apples fish
hay straw dairy creamery stock exchange board trade closing opening noon cash futures spot range world general
current wire telegraphic""".split())


# Regional market towns whose reports papers near them print (an explicit list: a "<Word> Market" heading is too often
# "Pork market", "Tallow market" or a garbled terminal name: 13 of 62 crops in the first try held only wire reports).
REGIONAL_LIST = ["st joseph", "south st joseph", "denver", "peoria", "indianapolis", "louisville", "wichita", "topeka",
            "sioux city", "lincoln", "des moines", "fort worth", "oklahoma city", "springfield", "quincy", "dubuque",
            "davenport", "cedar rapids", "hutchinson", "atchison", "leavenworth", "sedalia", "joplin", "salina",
            "grand rapids", "fort wayne", "terre haute", "evansville", "nashville", "memphis", "richmond", "columbus",
            "dayton", "lancaster", "albany", "rochester", "syracuse", "portland", "spokane", "salt lake", "galveston",
            "houston", "dallas", "atlanta", "savannah", "charleston", "norfolk", "wheeling", "lafayette", "bloomington"]
# ... plus the market cities (tiers A and B of data/market_cities.csv) that are not on the wire list
def _market_towns():
    try:
        return _mpl().market_towns()
    except OSError:     # data/market_cities.csv not checked out (a sparse clone): the explicit list alone
        return set()


REGIONAL = sorted((set(REGIONAL_LIST) | _market_towns()) - TERMINAL)


def regional_head(line):
    """A heading naming a regional market town (REGIONAL, OCR-fuzzy) that is not a big wire terminal: "St. Joseph Live
    Stock.", "Wichita Markets."."""
    m = REGIONAL_HEAD.search(line or "")
    if not m:
        return False
    words = _norm(m.group(1)).split()
    if not words or any(w in NOT_PLACE for w in words) or cities_in(m.group(1), cities="extended") & TERMINAL:
        return False
    w = "".join(words)
    for r in REGIONAL:
        k = r.replace(" ", "")
        if w == k or w.endswith(k) and len(w) - len(k) <= 5 or len(k) >= 6 and _lev(w, k, 1) <= 1:
            return True
    return False


def classify_subblock(sb, place=None, state=None):
    """"local", "distant" or None (no cue either way: it goes with the sub-block above it). Cues count only in the
    sub-block's first CUE_LINES lines (its heading and attribution): further down they are news or ads. A weak cue or
    the paper's town needs a market heading ("Local Grain Market.", "Cash Poultry and Produce.", "Emporia Prices") in
    those lines and no big city in them. Hand check of 41 reopened issues (notes/local_override.md): "here", "this
    city/market", "<anything> MARKET" headings ("Cattle Markets.", "Potato Market") and the town in a news line were
    false positives."""
    ls = [l["t"] for l in sb["lines"]]
    top = ls[:CUE_LINES]
    head = "\n".join(l for l in top if not PRICE_ROW.search(l))
    cs = cities_in(head) - home_cities(place, state)
    if STRONG_CUE.search("\n".join(top)):
        return "local"
    if cs:
        return "distant"
    near = "\n".join(l for l in ls[:CUE_LINES + 2] if not PRICE_ROW.search(l))
    if cities_in(near) - home_cities(place, state) or BROKER.search(near) or ABBR_CITY.search(near):
        return None            # "Furnished by A. J. Clark, broker, member Chicago board of trade": futures
    if any(regional_head(l) for l in top[:2]):
        return "regional"
    marketish = any(SUBHEAD.search(l) and len(l.split()) <= 8 or DEALER.search(l) for l in top[:2])
    if marketish and (WEAK_CUE.search("\n".join(top)) or _town_fuzzy("\n".join(top), place)):
        return "local"
    return None


def _listlike(lines):
    """A crop worth reading: at least 2 price lines, a third of its lines carry figures, little running prose."""
    import locate      # noqa: E402  (scripts/markets)
    n = len(lines)
    pr = sum(locate.feat(l["t"])[1] > 0 for l in lines)
    fig = sum(bool(re.search(r"\d", l["t"])) for l in lines)
    prose = sum(_prose(l["t"]) or len(l["t"].split()) >= 6 and not re.search(r"\d", l["t"]) for l in lines)
    return pr >= 2 and fig >= 0.33 * n and prose <= 0.25 * n


def local_subblocks(lines, box, place=None, state=None, keep_neutral=False):
    """Crops of the local part of the column under box: [(crop box, text, kind)], kind "local" (or, with keep_neutral,
    "other": sub-blocks with no cue that follow no distant one), and the number of distant sub-blocks seen.
    lines: locate.lines() of the page."""
    col = column_lines(lines, box)
    sbs = split_subblocks(col)
    cls, prev = [], None
    for sb in sbs:
        c = classify_subblock(sb, place, state)
        if c is None:     # no cue: a headless continuation goes with the block above; a new heading after a local
            c = ("local" if prev == "local" else "regional" if prev == "regional" and sb["head"] is None else
                 "distant" if prev == "distant" and sb["head"] is None else "other")
        cls.append(c)
        prev = c
    want = {"local", "regional", "other"} if keep_neutral else {"local", "regional"}
    crops, cur = [], None
    for sb, c in zip(sbs, cls):
        if c in want:
            if cur is None:
                cur = {"lines": [], "kind": c}
            cur["lines"] += sb["lines"]
            if c == "local":
                cur["kind"] = "local"
        elif cur is not None:
            crops.append(cur); cur = None
    if cur is not None:
        crops.append(cur)
    out = []
    for cr in crops:
        ls = cr["lines"]
        if not _listlike(ls):
            continue
        px, py = CROP_PAD
        b = [max(0.0, min(l["x0"] for l in ls) - px), max(0.0, ls[0]["y0"] - py),
             min(1.0, max(l["x1"] for l in ls) + px), min(1.0, ls[-1]["y1"] + py)]
        out.append(([round(v, 3) for v in b], "\n".join(l["t"] for l in ls), cr["kind"]))
    return out, cls.count("distant")


_LINES = {}


def page_lines(alto_path):
    """locate.lines() of an ALTO file, cached for a few pages (feeder threads share this); None if unreadable."""
    if not alto_path or not os.path.exists(alto_path):
        return None
    if alto_path not in _LINES:
        try:
            import locate   # noqa: E402
            ls = locate.lines(alto_path)
        except Exception:
            ls = None
        if len(_LINES) > 8:
            _LINES.clear()
        _LINES[alto_path] = ls
    return _LINES[alto_path]


def alto_url(iiif_base):
    """tile.loc.gov storage URL of a page's ALTO from its IIIF address (as prelocate.py builds it), or None."""
    if not iiif_base or "service:" not in iiif_base or "::" in iiif_base:
        return None
    return "https://tile.loc.gov/storage-services/service/" + iiif_base.split("service:")[1].replace(":", "/") + ".xml"


def _fetch_alto(url, dest):
    try:
        import prelocate   # noqa: E402  (its fetch() goes through the machine-wide LoC rate limiter)
        x = prelocate.fetch(url)
    except Exception:
        x = None
    if x and b"<alto" in x[:2000].lower():
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + f".{os.getpid()}.tmp"
        open(tmp, "wb").write(x)
        os.replace(tmp, dest)
        return dest
    return None


MAX_WIDTH = 0.3      # wider regions span several columns: not split


def override(reg, params, workdir=None, fetch=False, fetcher=None, narrow=True):
    """Second pass after the distant filter: for each dropped region whose page ALTO is available (fetched with
    fetch=True when missing), add crops of its column's local sub-blocks (source "local_override"); with narrow, crop a
    kept region that mixes distant and local sub-blocks down to the non-distant ones. Returns the new regions.json."""
    p0 = (params.get("pages") or [{}])[0]
    place, state = p0.get("place"), p0.get("state")
    bases = {pg.get("page_seq"): pg.get("iiif_base") for pg in (reg.get("pages") or []) + (params.get("pages") or [])
             if pg.get("iiif_base")}
    fetcher = fetcher or _fetch_alto

    def lines_of(r, may_fetch):
        f = os.path.join(workdir, "alto", (r.get("page_id") or "") + ".xml") if workdir else None
        if f and not os.path.exists(f) and may_fetch:
            u = alto_url(bases.get(r.get("page_seq")))
            if u:
                fetcher(u, f)
        return page_lines(f)

    df = reg.get("distant_filter") or {}
    added, narrowed, regions = [], [], []
    for r in reg.get("regions") or []:
        b = r.get("box")
        if not narrow or r.get("source") or not b or b[2] - b[0] > MAX_WIDTH:
            regions.append(r); continue
        hint = r.get("ocr_hint") or ""
        if not cities_in(head_text(hint)) - home_cities(place, state):
            regions.append(r); continue
        ls = lines_of(r, False)
        if not ls:
            regions.append(r); continue
        crops, nd = local_subblocks(ls, b, place, state, keep_neutral=True)
        inside = [c for c in crops if c[0][1] < b[3]]
        if not nd or not inside or sum(c[0][3] - c[0][1] for c in crops) > 0.8 * (b[3] - b[1]):
            regions.append(r); continue
        for cb, txt, kind in crops:
            regions.append({**r, "box": cb, "ocr_hint": txt[:160], "distant_hint": False, "narrowed_from": b})
        narrowed.append({"page_seq": r["page_seq"], "box": b, "crops": [c[0] for c in crops]})
    for d in df.get("dropped") or []:
        b = d.get("box")
        if not b or b[2] - b[0] > MAX_WIDTH:
            continue
        r = {"page_seq": d.get("page_seq"), "page_id": d.get("page_id") or _page_id(params, d.get("page_seq")), "box": b}
        ls = lines_of(r, fetch)
        if not ls:
            continue
        crops, _ = local_subblocks(ls, b, place, state)
        for cb, txt, kind in crops:
            if any(_covers(x["box"], cb) for x in regions + added if x.get("page_seq") == r["page_seq"]):
                continue
            added.append({"page_id": r["page_id"], "page_seq": r["page_seq"], "box": cb, "ocr_hint": txt[:160],
                          "distant_hint": False, "source": "local_override"})
    if not added and not narrowed:
        return reg
    df = {**df, "local_override": [{k: a[k] for k in ("page_seq", "box", "ocr_hint")} for a in added]}
    if narrowed:
        df["narrowed"] = narrowed
    return {**reg, "regions": regions + added, "distant_filter": df}


def _page_id(params, seq):
    for pg in params.get("pages") or []:
        if pg.get("page_seq") == seq:
            return pg.get("page_id")
    return None


def _covers(a, b):
    """True if box a holds most of box b."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    ar = (b[2] - b[0]) * (b[3] - b[1])
    return ar > 0 and ix * iy / ar > 0.8


def apply(reg, params, workdir=None):
    """feeder.py hook: drop distant regions from a regions.json dict, recording them in reg['distant_filter'].
    Uses each region's whole OCR text from workdir/alto/<page_id>.xml when prelocate.py cached it (bulk-OCR issues
    have no ALTO here and use the 160-character ocr_hint: a little less is dropped, see distant_filter.md)."""
    p0 = (params.get("pages") or [{}])[0]

    def text_of(r):
        f = os.path.join(workdir, "alto", (r.get("page_id") or "") + ".xml") if workdir else None
        return region_blocks(f, r["box"]) or r.get("ocr_hint") or ""
    kept, dropped = filter_regions(reg.get("regions") or [], p0.get("place"), p0.get("state"), text_of=text_of)
    if not dropped:
        return reg
    return {**reg, "regions": kept,
            "distant_filter": {"variant": DEFAULT, "dropped": [{k: r.get(k) for k in ("page_seq", "page_id", "box",
                                                                                      "ocr_hint", "distant_cities")}
                                                               for r in dropped]}}
