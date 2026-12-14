"""Offline helpers for the Advantage inventory (scripts/portal/adv_inventory.py build, adv_scrape.py sample):
town -> GNIS place (county, coordinates), title -> Chronicling America title match, newspaper / non-newspaper flag.

  place(town, "IA")            {name, county, lat, lon[, approx]} or {}: the GNIS gazetteer of the state
                               (data/national/gazetteer_gnis_us.csv.gz), "St." = "Saint", "Le Mars" = "Lemars";
                               a page-file town with no GNIS match gets {} (the caller falls back to the host's town)
  ca_match(title, town, "IA")  (lccn, CA title, "y0-y1") of a CA title of the same state and town whose name matches
                               (data/raw/ca_titles.csv: words of the title without "the", the place and the years), or
                               None. Advantage titles carry no LCCN, so this is a name match: it flags, it does not prove.
  ca_years(lccn)               {year: issues} of a CA title (data/raw/ca_title_year_issues_1850_1922.csv + pre-1850
                               years from ca_title_year_issues.csv)
  ca_town_years("IA")          {(town key, year)} with any CA issue (all CA titles of the state, by their city)
"""
import collections, csv, gzip, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_G, _CA, _CAY = {}, {}, {}

# "plat" and "index" as whole words only, and "biography" not "Biograph": North Platte, Plattsmouth, Platte Valley,
# the Mitchell / Carroll / Doniphan Index and the Brownville Biograph are newspapers (fixed 2026-12-14)
NON_NEWS = re.compile(r"(?i)\b(year ?books?|annuals?|census|director(y|ies)|plat( ?books?)?\b|atlas|cemeter|obituar|"
                      r"minutes|scrap ?books?|catalog|school board|proceedings|church records|marriage|births?|deaths?|"
                      r"photograph|photos?|postcards?|maps?|histor(y|ies) of|history book|abstract|tax list|"
                      r"index (of|to)\b|(obituary|centennial|cemetery|burial|marriage|name|subject|slide) index|^index\b|"
                      r"newsletter|programs?|calendar|journal of the|commencement|school records|"
                      r"class of|alumni|souvenir|biograph(y|ies|ical)|yearly|board of supervisors|council)")
COLLEGE = re.compile(r"(?i)college|university|seminary|academy|high school|student|campus|collegian|normal school")


def gkey(name):
    name = re.sub(r"^\s*(st|ste)\.?\s+", "saint ", (name or "").lower())
    name = re.sub(r"^\s*ft\.?\s+", "fort ", name)
    name = re.sub(r"^\s*mt\.?\s+", "mount ", name)
    return re.sub(r"[^a-z]", "", name)


def gazetteer(st):
    if not _G:
        with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                _G.setdefault(r["state"], collections.defaultdict(list))[gkey(r["name"])].append(r)
    return _G.get(st) or {}


def place(town, st):
    """GNIS row of a town in a state: {name, county, lat, lon} or {}."""
    t = (town or "").replace("_", " ").strip()
    if not t or not st:
        return {}
    c = gazetteer(st).get(gkey(t), [])
    if not c and " " not in t:          # page file names drop spaces ("lemars", "councilbluffs"): same key anyway
        pass
    if not c:
        return {}
    g = c[0]
    return {"name": g["name"], "county": g["county"], "lat": g["lat"], "lon": g["lon"]}


NOT_TOWN = {"western", "eastern", "northern", "southern", "central", "republican", "democrat", "union", "star", "eagle",
            "news", "journal", "times", "call", "record", "banner", "observer", "herald", "enterprise", "leader", "echo",
            "press", "weekly", "daily", "loyalist", "rustler", "phonograph", "the", "independent", "advocate", "gazette",
            "tribune", "sun", "chief", "register", "reporter", "review", "county", "citizen", "democratic", "post",
            "courier", "free", "mirror", "argus", "sentinel", "messenger", "signal", "plaindealer", "standard",
            "advance", "report", "monitor", "vindicator", "transcript", "telegraph", "globe", "world", "item", "news-",
            "of", "and", "semi", "evening", "morning", "new", "old", "farmer", "farmers", "home", "city", "valley"}
HOST_NOISE = re.compile(r"(county|public|publiclibrary|library|memorial|lied|pl|historicalsociety|heritagesociety|"
                        r"newspapers?|archives?)$|^lied")


def county_mean(gz, m, approx, town=""):
    """The mean point of the gazetteer places of county m.group(1) (a regex match), or {}."""
    if not m:
        return {}
    cn = gkey(m.group(1))
    inc = [g for rs in gz.values() for g in rs if gkey(g["county"]) == cn]
    if not inc:
        return {}
    lat = sum(float(g["lat"]) for g in inc) / len(inc)
    lon = sum(float(g["lon"]) for g in inc) / len(inc)
    return {"name": town or inc[0]["county"] + " County", "county": inc[0]["county"], "lat": f"{lat:.6f}",
            "lon": f"{lon:.6f}", "approx": approx}


def place_fallback(title, town, host, st):
    """A place for a paper whose page-file town is not in GNIS: the longest run of title words that is a place of the
    state, else the mean of the places of a county the title names ("Richardson County Courier": approx
    "title_county"), else the host name without library words and the state's code / name, else the mean of a
    county's places when the town or the host is "<X> County" (approx "county"). {} if none."""
    from adv_inventory import STATES
    gz = gazetteer(st)
    words = re.findall(r"[A-Za-z.]+", title or "")
    skip = NOT_TOWN | set(STATES.get(st, "").lower().split())
    for n in range(min(3, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            ws = words[i:i + n]
            if all(w.lower().strip(".") in skip for w in ws):
                continue
            c = gz.get(gkey(" ".join(ws)), [])
            if c:
                g = c[0]
                return {"name": g["name"], "county": g["county"], "lat": g["lat"], "lon": g["lon"], "approx": "title"}
    for rx in (r"([A-Za-z.]+) County\b", r"([A-Za-z.]+ [A-Za-z.]+) County\b"):     # "Cass", "Red Willow"
        cm = county_mean(gz, re.search(rx, title or ""), "title_county")
        if cm:
            return cm
    h = (host or "").split(".")[0]
    suf = (st.lower(), re.sub(r"[^a-z]", "", STATES.get(st, "").lower()))
    for _ in range(4):
        h2 = HOST_NOISE.sub("", h)
        for x in suf:
            if x and h2.endswith(x) and len(h2) > len(x) + 2:
                h2 = h2[:-len(x)]
        if h2 == h:
            break
        h = h2
    c = gz.get(gkey(h), []) if h else []
    if c:
        g = c[0]
        return {"name": g["name"], "county": g["county"], "lat": g["lat"], "lon": g["lon"], "approx": "host"}
    hn = (host or "").split(".")[0]
    for x in suf:
        if x and hn.endswith(x) and len(hn) > len(x) + 6:
            hn = hn[:-len(x)]
            break
    m = re.match(r"(.+?)\s+county$", (town or "").strip(), re.I) or re.match(r"(.+?)county$", hn)
    cm = county_mean(gz, m, "county", town)
    if cm:
        return cm
    return {}


def state_guess(name, site_title):
    """State abbreviation from a host name suffix (polkcountyne -> NE, westonct -> CT) when no title tells; else ""."""
    from adv_inventory import STATES
    for ab in STATES:
        if name.endswith(ab.lower()) and len(name) > 4 and ab not in ("IN", "OR", "ME", "PA", "MA", "CO", "LA", "DE",
                                                                    "AL", "ID", "OK", "HI", "OH", "GA", "MO", "AR",
                                                                    "VA", "WA", "IA", "MN", "NC", "SC", "DC"):
            return ab
    for ab, nm in STATES.items():
        if re.search(r"\b" + re.escape(nm) + r"\b", site_title or ""):
            return ab
    return ""


def norm_title(t):
    t = re.sub(r"\(.*?\)", " ", t or "")
    t = re.sub(r"\b1[789]\d\d\b|\b19\?\?\b|-", " ", t)
    w = [x for x in re.findall(r"[a-z]+", t.lower()) if x not in ("the", "and", "a", "of", "weekly", "daily")]
    return w


ST_ABBR_CA = None


def _ca():
    if not _CA:
        from adv_inventory import STATES
        inv = {v: k for k, v in STATES.items()}
        with open(ROOT / "data/raw/ca_titles.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                st = inv.get(r["state"], "")
                _CA.setdefault(st, []).append((r["lccn"], r["title"], gkey(r["city"]), norm_title(r["title"]),
                                               (r["first_issue"] or "")[:4], (r["last_issue"] or "")[:4]))
    return _CA


def ca_match(title, town, st):
    """(lccn, CA title, "y0-y1") of the CA title of the same state and town with the most similar name (Jaccard of
    the title words >= 0.5 and at least one non-place word in common), or None."""
    tk = gkey(town)
    w = set(norm_title(title))
    tw = set(re.findall(r"[a-z]+", (town or "").lower()))
    best = None
    for lccn, t, city, cw, y0, y1 in _ca().get(st, []):
        if not tk or city != tk:
            continue
        cw = set(cw)
        if not w or not cw:
            continue
        j = len(w & cw) / len(w | cw)
        if j >= 0.5 and (w & cw) - tw and (best is None or j > best[0]):
            best = (j, lccn, t, f"{y0}-{y1}")
    return best[1:] if best else None


def ca_years(lccn):
    if not _CAY:
        for f in ("ca_title_year_issues.csv", "ca_title_year_issues_1850_1922.csv"):
            p = ROOT / "data/raw" / f
            if p.exists():
                with open(p, encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        _CAY.setdefault(r["lccn"], {})[int(r["year"])] = int(r["n_issues"])
    return _CAY.get(lccn, {})


def ca_town_years(st):
    """{(town key, year)} of the state's towns with a CA issue that year (any CA title, by its city)."""
    out = set()
    for lccn, t, city, cw, y0, y1 in _ca().get(st, []):
        ys = ca_years(lccn)
        if ys:
            out |= {(city, y) for y, n in ys.items() if n}
        elif y0.isdigit() and y1.isdigit():
            out |= {(city, y) for y in range(int(y0), int(y1) + 1)}
    return out


def is_newspaper(title):
    return not NON_NEWS.search(title or "") and not COLLEGE.search(title or "")
