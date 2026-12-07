"""Drop pre-located market regions that are distant (big-city) market reports, before a reader sees them (market_local).

A region whose OCR names a big distant market (Chicago, New York, St. Louis, ...; OCR-garbled spellings too) and has
no local cue (the paper's own town, "local", "home", "our market", "corrected", "paid for", "this place", "here") is
a distant market report: the reader would only note it with "rows": [], so it is dropped. A city's market is never
distant for a paper printed in or next to that city (NEAR below).

Replay test and the variant table: scripts/experiments/distant_filter_replay.py, output/cost_tests/distant_filter.md.
Used by feeder.py's pre-locate only with --distant-filter (off by default). Unit tests: scripts/tests/test_distant_filter.py.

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
            "distant_filter": {"variant": DEFAULT, "dropped": [{k: r.get(k) for k in ("page_seq", "box", "ocr_hint",
                                                                                      "distant_cities")}
                                                               for r in dropped]}}
