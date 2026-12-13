#!/usr/bin/env python3
"""Inventory every yearbook on the Portal to Texas History (texashistory.unt.edu), metadata only.

Access route: the Portal's search pages (/search/, /explore/) sit behind an ALTCHA proof-of-work bot challenge
("/dam/ Validating your request"), so they are not used. The OAI-PMH endpoint (https://texashistory.unt.edu/oai/) is
open but has no set by resource type (sets are partner:<code>, collection:<code>, access_rights:<x>). So we harvest
the whole repository with ListRecords&metadataPrefix=oai_dc (1000 records a page, ~1.5 MB) and keep the records with
<dc:type>Yearbook</dc:type> (UNTL resourceType text_yearbook). Each raw page is cached gzipped under
<cache>/oai_dc/page_<n>.xml.gz with the resumption token chain in <cache>/state.json, so the harvest resumes where it
stopped. Records that are yearbooks are also copied to <cache>/yearbooks.jsonl (parsed fields) as pages are read.

  nice -n 19 python3 -I scripts/yearbooks/inventory/texas_portal_inventory.py harvest   # resumable, >= 1 s/request
  python3 -I scripts/yearbooks/inventory/texas_portal_inventory.py build                 # CSV from the cache

Output: data/yearbooks/inventory/raw/texas_portal.csv (common inventory schema).
"""
import csv, gzip, json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.environ.get("YB_CACHE", "/home/user/yb_cache/texas_portal")
OUT = os.path.join(REPO, "data/yearbooks/inventory/raw/texas_portal.csv")
BASE = "https://texashistory.unt.edu/oai/"
UA = "yearbook-inventory-research/1.0 (metadata harvest; polite, 1 req/s)"
DELAY = 1.2
COLS = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source", "state_source",
        "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
NS = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/",
      "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/"}
STATES = {"Texas": "TX", "Oklahoma": "OK", "Louisiana": "LA", "New Mexico": "NM", "Arkansas": "AR",
          "Kansas": "KS", "Colorado": "CO", "Missouri": "MO", "Mississippi": "MS", "Tennessee": "TN",
          "Alabama": "AL", "Georgia": "GA", "California": "CA", "Illinois": "IL", "Arizona": "AZ"}

_last = [0.0]


def fetch(params, tries=6):
    url = BASE + "?" + "&".join(f"{k}={v}" for k, v in params.items())
    for i in range(tries):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
            if b"<OAI-PMH" not in data[:2000]:
                raise RuntimeError("not an OAI response (bot challenge?): " + data[:200].decode("utf8", "replace"))
            return data
        except Exception as e:  # noqa: BLE001
            print(f"  retry {i+1}: {e}", file=sys.stderr, flush=True)
            time.sleep(min(300, 10 * 2 ** i))
    raise SystemExit("giving up on " + url)


def token_of(root):
    t = root.find(".//oai:resumptionToken", NS)
    return (t.text or "").strip() if t is not None and t.text else ""


def sets():
    path = os.path.join(CACHE, "sets.json")
    if os.path.exists(path):
        return json.load(open(path))
    out, tok = {}, None
    while True:
        p = {"verb": "ListSets"} if not tok else {"verb": "ListSets", "resumptionToken": tok}
        root = ET.fromstring(fetch(p))
        for s in root.iter("{%s}set" % NS["oai"]):
            out[s.findtext("oai:setSpec", "", NS)] = s.findtext("oai:setName", "", NS)
        tok = token_of(root)
        if not tok:
            break
    json.dump(out, open(path, "w"), indent=0)
    return out


def parse_page(data):
    root = ET.fromstring(data)
    recs = []
    for rec in root.iter("{%s}record" % NS["oai"]):
        h = rec.find("oai:header", NS)
        if h is None or h.get("status") == "deleted":
            continue
        dc = rec.find(".//oai_dc:dc", NS)
        if dc is None:
            continue
        f = {}
        for el in dc:
            k = el.tag.split("}")[1]
            f.setdefault(k, []).append((el.text or "").strip())
        types = [t.lower() for t in f.get("type", [])]
        if not any("yearbook" in t for t in types):
            continue
        f["_id"] = h.findtext("oai:identifier", "", NS)
        f["_sets"] = [s.text for s in h.findall("oai:setSpec", NS)]
        recs.append(f)
    return root, recs


def harvest():
    os.makedirs(os.path.join(CACHE, "oai_dc"), exist_ok=True)
    sets()
    st_path = os.path.join(CACHE, "state.json")
    st = json.load(open(st_path)) if os.path.exists(st_path) else {"next_page": 0, "token": None, "done": False,
                                                                     "records": 0, "yearbooks": 0}
    yb = open(os.path.join(CACHE, "yearbooks.jsonl"), "a")
    while not st["done"]:
        n = st["next_page"]
        path = os.path.join(CACHE, "oai_dc", f"page_{n:05d}.xml.gz")
        if os.path.exists(path):
            data = gzip.open(path).read()
        else:
            p = {"verb": "ListRecords", "metadataPrefix": "oai_dc"} if n == 0 else \
                {"verb": "ListRecords", "resumptionToken": st["token"]}
            data = fetch(p)
            tmp = path + ".tmp"
            with gzip.open(tmp, "wb") as g:
                g.write(data)
            os.replace(tmp, path)
        root, recs = parse_page(data)
        for r in recs:
            yb.write(json.dumps(r) + "\n")
        yb.flush()
        st["records"] += len(root.findall(".//oai:record", NS))
        st["yearbooks"] += len(recs)
        tok = token_of(root)
        st["next_page"] = n + 1
        st["token"] = tok
        st["done"] = not tok
        json.dump(st, open(st_path + ".tmp", "w"))
        os.replace(st_path + ".tmp", st_path)
        if n % 20 == 0:
            print(f"page {n}: records {st['records']} yearbooks {st['yearbooks']} token {tok}", flush=True)
    print("harvest done", st, flush=True)


# ---------------------------------------------------------------- parsing

COLLEGE = re.compile(r"\b(college|university|seminary|institute|normal|academy of medicine|school of nursing|"
                     r"nursing school|medical|law school|theological|bible school|a\s*&\s*m)\b", re.I)
JUNIOR = re.compile(r"\b(junior high|junior school|jr\.? high|intermediate school|middle school)\b", re.I)
ELEM = re.compile(r"\b(elementary|grammar school|primary school|grade school|ward school)\b", re.I)
HIGH = re.compile(r"\b(high school|high|h\.\s?s\.|senior high|isd|independent school district|"
                  r"public schools?|schools)\b", re.I)
ORG = re.compile(r"\b(school|college|university|academy|institute|seminary|isd|independent school district|"
                 r"high|class of|senior class|student|normal)\b", re.I)


def classify(school, title, subjects):
    text = f"{school} | {title}"
    subj = " | ".join(subjects).lower()
    notes = []
    m = COLLEGE.search(school) or (not school and COLLEGE.search(title))
    if m:
        lvl = "college"
        notes.append("college_kw:" + m.group(1).lower())
        if HIGH.search(school) and re.search(r"high school", school, re.I):
            notes.append("also_high_school_kw")
    elif JUNIOR.search(text):
        lvl = "junior_high"
    elif re.search(r"high school", text, re.I) or "high schools" in subj:
        lvl = "high_school"
    elif ELEM.search(text):
        lvl = "elementary"
    elif HIGH.search(text):
        lvl = "high_school"
        notes.append("high_school_weak_kw")
    elif "universities and colleges" in subj or "college" in subj:
        lvl = "college"
        notes.append("college_from_subject")
    else:
        lvl = "unknown"
    if lvl != "college" and COLLEGE.search(title) and not m:
        notes.append("college_kw_in_title")
    if ELEM.search(text) and lvl != "elementary":
        notes.append("also_elementary_kw")
    if JUNIOR.search(text) and lvl != "junior_high":
        notes.append("also_junior_high_kw")
    return lvl, notes


def grad_year(f):
    """Graduation year: end of the coverage date range (2009/2010 -> 2010), else dc:date, else title."""
    for c in f.get("coverage", []):
        m = re.fullmatch(r"(\d{4})(?:-\d\d(?:-\d\d)?)?(?:/(\d{4})(?:-\d\d(?:-\d\d)?)?)?", c.strip())
        if m:
            return int(m.group(2) or m.group(1)), "coverage_date" + ("_range_end" if m.group(2) else "")
    for d in f.get("date", []):
        m = re.match(r"(\d{4})", d)
        if m:
            return int(m.group(1)), "dc_date"
    for t in f.get("title", []):
        ys = re.findall(r"\b(1[89]\d\d|20\d\d)\b", t)
        if ys:
            return int(ys[-1]), "title"
    return "", "none"


def place(f):
    for c in f.get("coverage", []):
        parts = [p.strip() for p in c.split(" - ")]
        if len(parts) >= 2 and parts[0] == "United States":
            st = STATES.get(parts[1], parts[1])
            county = town = ""
            for p in parts[2:]:
                if re.search(r"\b(County|Parish)$", p):
                    county = re.sub(r"\s+(County|Parish)$", "", p)
                else:
                    town = p
            if len(parts) >= 3 or st:
                return town, county, st, "coverage"
    return "", "", "TX", "default_portal"


def school_name(f):
    title = f.get("title", [""])[0]
    for c in f.get("creator", []) + f.get("publisher", []):
        if ORG.search(c):
            return c, "creator"
    m = re.search(r"yearbook (?:of|for) (?:the )?(.+?)(?:,\s*\d{4}|,\s*[A-Z][a-z]+,? Texas|$)", title, re.I)
    if m:
        return m.group(1).strip(), "title"
    cr = f.get("creator", []) + f.get("publisher", [])
    if cr:
        return cr[0], "creator_first"
    return "", "none"


def pages(f):
    for x in f.get("format", []) + f.get("description", []):
        m = re.search(r"(\d[\d,]*)\s*(?:\[\d+\]\s*)?(?:p\b|p\.|pages)", x)
        if m:
            return int(m.group(1).replace(",", ""))
    return ""


def norm(s):
    s = s.lower().replace("saint ", "st. ").replace("mount ", "mt. ")
    return re.sub(r"[^a-z0-9]", "", s)


def gnis_counties(state="TX"):
    idx = {}
    with gzip.open(os.path.join(REPO, "data/national/gazetteer_gnis_us.csv.gz"), "rt") as fh:
        for r in csv.DictReader(fh):
            if r["state"] == state and r["county"]:
                idx.setdefault(norm(r["name"]), set()).add(r["county"])
    return idx


def build():
    allsets = sets()
    gaz = gnis_counties("TX")
    src = os.path.join(CACHE, "yearbooks.jsonl")
    seen, rows = set(), []
    for line in open(src):
        f = json.loads(line)
        if f["_id"] in seen:
            continue
        seen.add(f["_id"])
        ark = f["_id"].split("/")[-1]
        url = next((i for i in f.get("identifier", []) if i.startswith("https://texashistory.unt.edu/ark:")),
                   f"https://texashistory.unt.edu/ark:/67531/{ark}/")
        title = f.get("title", [""])[0]
        school, school_src = school_name(f)
        town, county, st, st_src = place(f)
        year, ysrc = grad_year(f)
        lvl, notes = classify(school, title, f.get("subject", []))
        if school_src != "creator":
            notes.append("school_from_" + school_src)
        partners = [allsets.get(s, s) for s in f["_sets"] if s.startswith("partner:")]
        colls = [allsets.get(s, s) for s in f["_sets"] if s.startswith("collection:")]
        if not town:
            for c in [school] + f.get("creator", []) + f.get("publisher", []) + [title]:
                m = re.search(r"\(([A-Z][A-Za-z .'-]+?),\s*Tex(?:as|\.)?\)", c) or \
                    re.search(r",\s*([A-Z][A-Za-z .'-]+?),\s*Texas\b", c)
                if m:
                    town = m.group(1).strip()
                    notes.append("town_from_name")
                    break
        if town and not county and st == "TX":
            cs = gaz.get(norm(town), set())
            if len(cs) == 1:
                county = next(iter(cs))
                notes.append("county_from_gnis")
            elif len(cs) > 1:
                notes.append("county_ambiguous:" + "|".join(sorted(cs)))
        if st != "TX":
            notes.append("non_texas_coverage")
        if not town:
            notes.append("no_town")
        types = f.get("type", [])
        doc_type = "yearbook" if "Yearbook" in types else ";".join(types)
        both = f"{school} | {title}"
        if re.search(r"\b(field|army air|air force|flying school|air base|refresher school|cadets? class|"
                     r"aviation|naval|navy)\b", both, re.I) and lvl == "unknown":
            doc_type = "military_training_yearbook"
        elif re.search(r"\b(club|church|society|sisterhood|fire department|police|association|lodge|"
                       r"missionary|home demonstration|chapter|league)\b", both, re.I) and lvl not in (
                "college", "high_school", "junior_high"):
            doc_type = "organization_yearbook"
        rows.append({"source": "texas_portal", "id": ark, "url": url, "title": title, "school": school,
                     "town": town, "county": county, "state": st, "year": year, "year_source": ysrc,
                     "state_source": st_src, "level": lvl, "doc_type": doc_type, "page_count": pages(f), "contributor": "; ".join(partners),
                     "collection": "; ".join(colls), "query_hits": "oai_dc:dc_type=Yearbook",
                     "notes": ";".join(notes)})
    rows.sort(key=lambda r: (str(r["year"]), r["school"], r["id"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "harvest"
    {"harvest": harvest, "build": build}[cmd]()
