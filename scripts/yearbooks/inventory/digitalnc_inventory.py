#!/usr/bin/env python3
"""Inventory DigitalNC (North Carolina Digital Heritage Center) yearbooks, metadata only.

Access route (tested 2026-12-13): DigitalNC's own site cannot be read by a script. www.digitalnc.org (the
/collections/yearbooks/ listing) resets the TLS connection, and lib.digitalnc.org (the search/record/IIIF/OAI host and
its sitemap) answers every request with an AWS WAF JavaScript challenge (HTTP 202, x-amzn-waf-action: challenge);
robots.txt also disallows /search. We do not get around either. `probe` records the status of those routes.

DigitalNC's yearbooks were scanned by the Internet Archive's Chapel Hill scanning center and every one is published on
archive.org in the collection `ncdhc` (North Carolina Digital Heritage Center, sponsor/contributor fields), with the
DigitalNC partner in the `ncdhc_partner` field and the LC heading "<School> (<Town>, N.C.)--Students--Yearbooks." in
`subject`. So the inventory is the archive.org `ncdhc` collection, read with the IA scrape API (all 18,8xx items, 1000
per request, raw JSON pages cached), filtered to yearbooks (see is_yearbook()). Items DigitalNC holds only on its own
site (not on IA) are missing; this is noted in docs/yearbooks/inventory_parsing.md.

  python3 -I scripts/yearbooks/inventory/digitalnc_inventory.py probe     # record whether DigitalNC itself answers
  python3 -I scripts/yearbooks/inventory/digitalnc_inventory.py harvest   # IA scrape API -> cache (resumable)
  python3 -I scripts/yearbooks/inventory/digitalnc_inventory.py build     # CSV

Output: data/yearbooks/inventory/raw/digitalnc.csv (common inventory schema). County comes from the GNIS gazetteer in
data/national/gazetteer_gnis_us.csv.gz (town name unique within NC).
"""
import csv, gzip, json, os, re, sys, time, urllib.parse, urllib.request
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.environ.get("YB_CACHE", "/home/user/yb_cache/digitalnc")
OUT = os.path.join(REPO, "data/yearbooks/inventory/raw/digitalnc.csv")
GNIS = os.path.join(REPO, "data/national/gazetteer_gnis_us.csv.gz")
UA = "yearbook-inventory-research/1.0 (metadata harvest; polite, 1 req/s)"
DELAY = 1.2
FIELDS = "mediatype,identifier,title,date,year,creator,subject,collection,imagecount,ncdhc_partner,volume,coverage,description"
COLS = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source", "state_source",
        "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
STATE_ABBR = {"N.C.": "NC", "S.C.": "SC", "Va.": "VA", "Tenn.": "TN", "Ga.": "GA", "Md.": "MD", "W. Va.": "WV",
              "D.C.": "DC", "Ky.": "KY", "Ala.": "AL", "Fla.": "FL", "N.Y.": "NY", "Pa.": "PA"}
_last = [0.0]


def get(url, tries=6):
    for i in range(tries):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                return e.code, dict(e.headers), e.read()
            print(f"  retry {i+1}: {e}", file=sys.stderr, flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  retry {i+1}: {e}", file=sys.stderr, flush=True)
            if i >= 1 and "digitalnc" in url:
                return 0, {}, str(e).encode()
        time.sleep(min(120, 5 * 2 ** i))
    raise SystemExit("giving up on " + url)


def probe():
    os.makedirs(CACHE, exist_ok=True)
    out = {}
    for u in ["https://www.digitalnc.org/", "https://www.digitalnc.org/collections/yearbooks/",
              "https://lib.digitalnc.org/", "https://lib.digitalnc.org/robots.txt",
              "https://lib.digitalnc.org/sitemap_index.xml.gz", "https://lib.digitalnc.org/oai?verb=Identify"]:
        code, hdr, body = get(u, tries=2)
        out[u] = {"status": code, "waf": hdr.get("x-amzn-waf-action", ""), "bytes": len(body),
                  "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        print(u, out[u], flush=True)
    json.dump(out, open(os.path.join(CACHE, "probe.json"), "w"), indent=1)


def harvest():
    d = os.path.join(CACHE, "ia_scrape_v2")
    os.makedirs(d, exist_ok=True)
    n, cursor = 0, None
    while True:
        path = os.path.join(d, f"page_{n:04d}.json.gz")
        if os.path.exists(path):
            page = json.load(gzip.open(path))
        else:
            q = {"q": "collection:ncdhc", "fields": FIELDS, "count": "1000"}
            if cursor:
                q["cursor"] = cursor
            code, _, body = get("https://archive.org/services/search/v1/scrape?" + urllib.parse.urlencode(q))
            if code != 200:
                raise SystemExit(f"IA scrape HTTP {code}")
            page = json.loads(body)
            with gzip.open(path + ".tmp", "wb") as g:
                g.write(body)
            os.replace(path + ".tmp", path)
        print(f"page {n}: {len(page.get('items', []))} items, total {page.get('total')}", flush=True)
        cursor = page.get("cursor")
        n += 1
        if not cursor:
            break


def items():
    d = os.path.join(CACHE, "ia_scrape_v2")
    seen = set()
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json.gz"):
            for it in json.load(gzip.open(os.path.join(d, fn)))["items"]:
                if it["identifier"] not in seen:
                    seen.add(it["identifier"])
                    yield it


def aslist(x):
    return x if isinstance(x, list) else ([] if x is None else [x])


def is_yearbook(it):
    """Return the list of yearbook signals (empty: not a yearbook)."""
    hits = []
    subj = " | ".join(aslist(it.get("subject")))
    title = " ".join(aslist(it.get("title")))
    desc = " ".join(aslist(it.get("description")))[:500]
    if re.search(r"yearbooks?\b", subj, re.I):
        hits.append("subject:yearbooks")
    if re.search(r"\byear\s*-?books?\b", title, re.I):
        hits.append("title:yearbook")
    if re.search(r"\byear\s*-?book\b", desc, re.I):
        hits.append("description:yearbook")
    if re.search(r"--Students--Periodicals|annuals", subj, re.I) and re.search(r"school|college|academy|universit|"
                                                                                r"institute|seminary", subj, re.I):
        hits.append("subject:school_annual")
    return hits


ORGRE = re.compile(r"^(.*?)\s*\(([^()]*?)\)\s*(?:--|\.?$)")


def school_place(it):
    """School and town from the LC heading 'X High School (Town, N.C.)--Students--Yearbooks.' (subject, creator)."""
    cands = [s for s in aslist(it.get("subject")) if re.search(r"yearbooks|students", s, re.I)]
    cands += aslist(it.get("subject")) + aslist(it.get("creator"))
    for c in cands:
        m = ORGRE.match(c.strip())
        if m:
            school, inner = m.group(1).strip(), m.group(2)
            pm = re.match(r"(.+?),\s*((?:[A-Z][a-z]?\.\s?)+[A-Z]?[a-z]*\.?)$", inner)
            if pm and pm.group(2).replace(" ", "") in {k.replace(" ", "") for k in STATE_ABBR}:
                ab = pm.group(2)
                st = next(v for k, v in STATE_ABBR.items() if k.replace(" ", "") == ab.replace(" ", ""))
                return school, pm.group(1).strip(), st, "lc_heading"
            if re.fullmatch(r"(?:[A-Z][a-z]?\.\s?)+", inner.strip()) or inner.strip() in STATE_ABBR:
                return school, "", STATE_ABBR.get(inner.strip(), ""), "lc_heading_state_only"
    town = ""
    for s in aslist(it.get("subject")):
        m = re.match(r"\s*[\w ]*yearbooks--North Carolina--([^-]+?)\.?\s*$", s, re.I)
        if m:
            town = m.group(1).strip()
            break
    cr = aslist(it.get("creator"))
    if cr and town:
        return re.sub(r"\.$", "", cr[0].split("--")[0]).strip(), town, "NC", "lc_genre_heading"
    if cr:
        return re.sub(r"\.$", "", cr[0].split("--")[0]).strip(), "", "", "creator"
    s = [x.split("--")[0] for x in aslist(it.get("subject")) if re.search(r"yearbooks", x, re.I)]
    if s:
        return s[0].strip(), "", "", "subject"
    return "", "", "", "none"


COLLEGE = re.compile(r"\b(college|university|seminary|institute|normal|school of nursing|nursing school|"
                     r"theological|bible school|school of medicine|law school)\b", re.I)
JUNIOR = re.compile(r"\b(junior high|jr\.? high|middle school|intermediate school)\b", re.I)
ELEM = re.compile(r"\b(elementary|grammar school|primary school|grade school|graded school)\b", re.I)
HIGH = re.compile(r"\b(high school|high|h\.\s?s\.|senior high|city schools|public schools?)\b", re.I)


def classify(school, title, subjects):
    notes = []
    subj = " | ".join(subjects)
    text = f"{school} | {title}"
    m = COLLEGE.search(school) or (not school and COLLEGE.search(title))
    if m:
        lvl = "college"
        notes.append("college_kw:" + m.group(1).lower())
    elif JUNIOR.search(text):
        lvl = "junior_high"
    elif re.search(r"high school", text, re.I) or re.search(r"High school yearbooks", subj):
        lvl = "high_school"
    elif ELEM.search(text):
        lvl = "elementary"
    elif HIGH.search(text):
        lvl = "high_school"
        notes.append("high_school_weak_kw")
    elif re.search(r"College yearbooks|Universities and colleges", subj):
        lvl = "college"
        notes.append("college_from_subject")
    elif re.search(r"\bacademy\b|\bschool\b", text, re.I):
        lvl = "unknown"
        notes.append("school_or_academy_unclassified")
    else:
        lvl = "unknown"
    if lvl != "college" and re.search(r"College yearbooks", subj):
        notes.append("lc_says_college_yearbook")
    if lvl == "college" and re.search(r"High school yearbooks", subj):
        notes.append("lc_says_high_school_yearbook")
    if ELEM.search(text) and lvl != "elementary":
        notes.append("also_elementary_kw")
    return lvl, notes


def grad_year(it):
    title = " ".join(aslist(it.get("title")))
    m = re.search(r"\[(?:[^\]]*?)\b(1[89]\d\d|20\d\d)\s*[-/]\s*(\d{2,4})\b", title)
    if m:
        a, b = m.group(1), m.group(2)
        b = int(a[:4 - len(b)] + b) if len(b) < 4 else int(b)
        return b, "title_range_end"
    m = re.search(r"\[[^\]]*?\b(1[89]\d\d|20\d\d)\b[^\]]*\]", title)
    if m:
        return int(m.group(1)), "title_bracket"
    d = aslist(it.get("date"))
    if d and re.match(r"\d{4}", str(d[0])):
        m2 = re.match(r"(\d{4})(?:\s*-\s*(\d{4}))?", str(d[0]))
        return int(m2.group(2) or m2.group(1)), "ia_date" + ("_range_end" if m2.group(2) else "")
    if it.get("year"):
        return int(str(it["year"])[:4]), "ia_year"
    ys = re.findall(r"\b(1[89]\d\d|20\d\d)\b", title)
    if ys:
        return int(ys[-1]), "title"
    m = re.search(r"[a-z](1[89]\d\d|19\d\d|20[0-2]\d)", it["identifier"])
    if m:
        return int(m.group(1)), "ia_identifier"
    return "", "none"


def gnis_counties(state="NC"):
    idx = defaultdict(set)
    with gzip.open(GNIS, "rt") as fh:
        for r in csv.DictReader(fh):
            if r["state"] == state and r["county"]:
                idx[norm(r["name"])].add(r["county"])
    return idx


def norm(s):
    s = s.lower().replace("saint ", "st. ").replace("mount ", "mt. ")
    return re.sub(r"[^a-z0-9]", "", s)


def resolve_ambiguous(rows):
    """A town in several NC counties (GNIS): take the county named in the DigitalNC partner's name, else the county
    where the same partner's unambiguous towns mostly lie
    (>= 60% of them; same school's other volumes count first)."""
    by_school, by_partner = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["county"]:
            by_school[r["school"]][r["county"]] += 1
            by_partner[r["contributor"]][r["county"]] += 1
    for r in rows:
        amb = [n for n in r["notes"].split(";") if n.startswith("county_ambiguous:")]
        if not amb or r["county"]:
            continue
        cands = amb[0].split(":", 1)[1].split("|")
        pick, how = "", ""
        named = [c for c in cands if re.search(r"\b%s\b" % re.escape(c), r["contributor"] + " " + r["school"])]
        if len(named) == 1:
            pick, how = named[0], "name"
        else:
            for tab, lab in ((by_school[r["school"]], "school"), (by_partner[r["contributor"]], "partner")):
                sc = sorted(((tab.get(c, 0), c) for c in cands), reverse=True)
                tot = sum(tab.values())
                if sc[0][0] > 0 and sc[0][0] >= 0.6 * tot and (len(sc) == 1 or sc[0][0] > sc[1][0]):
                    pick, how = sc[0][1], lab + "_majority"
                    break
        if pick:
            r["county"] = pick
            r["notes"] += ";county_resolved_by_" + how


def build():
    gaz = gnis_counties("NC")
    rows, skipped = [], 0
    for it in items():
        hits = is_yearbook(it)
        if not hits:
            skipped += 1
            continue
        title = " ".join(aslist(it.get("title")))
        subjects = aslist(it.get("subject"))
        school, town, st, how = school_place(it)
        notes = [] if how in ("lc_heading", "lc_genre_heading") else ["place_from_" + how]
        county = ""
        state_source = how if st else "default_ncdhc"
        if not st:
            st = "NC"
        if st == "NC" and town:
            cs = gaz.get(norm(town), set())
            if len(cs) == 1:
                county = next(iter(cs))
            elif len(cs) > 1:
                notes.append("county_ambiguous:" + "|".join(sorted(cs)))
            else:
                notes.append("town_not_in_gnis")
        elif st != "NC":
            notes.append("non_nc_state")
        if not town:
            notes.append("no_town")
        year, ysrc = grad_year(it)
        lvl, cn = classify(school, title, subjects)
        notes += cn
        doc_type = "yearbook" if any(h in hits for h in ("subject:yearbooks", "title:yearbook")) else \
            "possible_yearbook"
        if it.get("mediatype") == "collection":
            doc_type = "collection_record"
        elif re.search(r"\b(catalog(ue)?|bulletin|directory|handbook|register|announcements?|commencement|"
                       r"program|newsletter|magazine|literary)\b", title, re.I):
            doc_type = "other_school_publication"
        elif not school and re.search(r"north carolina year ?book", title, re.I):
            doc_type = "non_school_yearbook"
        colls = [c for c in aslist(it.get("collection")) if c not in ("ncdhc", "unclibraries", "americana")]
        rows.append({"source": "digitalnc", "id": it["identifier"],
                     "url": "https://archive.org/details/" + it["identifier"], "title": title, "school": school,
                     "town": town, "county": county, "state": st, "year": year, "year_source": ysrc,
                     "state_source": state_source, "level": lvl, "doc_type": doc_type,
                     "page_count": it.get("imagecount", ""), "contributor": it.get("ncdhc_partner", ""),
                     "collection": ";".join(colls), "query_hits": ";".join(hits),
                     "notes": ";".join(["via_internet_archive_ncdhc"] + notes)})
    resolve_ambiguous(rows)
    rows.sort(key=lambda r: (str(r["year"]), r["school"], r["id"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT} ({skipped} non-yearbook ncdhc items skipped)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "harvest"
    {"probe": probe, "harvest": harvest, "build": build}[cmd]()
