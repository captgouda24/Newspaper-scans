#!/usr/bin/env python3
"""Inventory of the KCHistory.org (Kansas City Public Library, Missouri Valley Special Collections)
yearbook collection. Metadata only, no images.

Access route (see docs/yearbooks/inventory_parsing.md):
  KCHistory runs on AM Digital's Quartex platform (not CONTENTdm/Islandora). The collection list
  page (/collections/digital-collections/list/collections/63 = "Yearbooks") is filled in by
  JavaScript from a token-authenticated API, which we do NOT use. Instead we use the public XML
  sitemaps the site publishes for crawlers (robots.txt points to /sitemap.xml; it indexes
  /sitemap_urls?type=DOCUMENT&skip=N&take=10000, ~173k document URLs whose slug is the title).
  Yearbook titles all follow "<School> Yearbook - <Annual name>", so we keep slugs containing
  "yearbook", then fetch each public detail page (/Documents/Detail/<slug>/<id>) once. The page
  embeds the record's metadata as JSON (`allMetadata`: Title, Description, Item Type, Local
  Subject = school, Date, Identifier, ...) and the page list (`viewerItems`, one entry per scanned
  page image), from which we take page_count. Only records whose Item Type is "Yearbook" or that sit
  in the "Yearbooks" collection are written out; the rest are logged as excluded.

Cache: $YB_CACHE/kchistory/ (default /home/user/yb_cache/kchistory/): sitemaps as XML, detail pages
gzipped. Rerunning re-parses from cache (resumable); delete the cache to refresh.
Also queries the Internet Archive search API once per annual name to note possible IA mirrors.
Rate limit: >= 1.2 s between requests to each host.

Output: data/yearbooks/inventory/raw/kchistory.csv (common inventory schema).
"""
import csv
import gzip
import html
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "data/yearbooks/inventory/raw/kchistory.csv"
CACHE = Path(os.environ.get("YB_CACHE", "/home/user/yb_cache")) / "kchistory"
BASE = "https://www.kchistory.org"
SCHEMA = ["source", "id", "url", "title", "school", "town", "county", "state", "year", "year_source",
          "state_source", "level", "doc_type", "page_count", "contributor", "collection", "query_hits", "notes"]
UA = "Mozilla/5.0 (compatible; yearbook-inventory/0.1; academic research, metadata only)"
S = requests.Session()
S.headers["User-Agent"] = UA
_last = defaultdict(float)
DELAY = 1.2

# school (Local Subject value, lower-cased) -> (town, county, state, level, note)
KC_MO = ("Kansas City", "Jackson", "MO")
SCHOOLS = {
    "barstow school": (*KC_MO, "high_school", "private K-12 school"),
    "bishop hogan high school": (*KC_MO, "high_school", ""),
    "bishop lillis high school": (*KC_MO, "high_school", ""),
    "bishop miege high school": ("Roeland Park", "Johnson", "KS", "high_school", ""),
    "blue springs high school": ("Blue Springs", "Jackson", "MO", "high_school", ""),
    "blue springs south high school": ("Blue Springs", "Jackson", "MO", "high_school", ""),
    "center high school": (*KC_MO, "high_school", "Center School District"),
    "central high school - saint joseph, missouri": ("St. Joseph", "Buchanan", "MO", "high_school", ""),
    "central high school": (*KC_MO, "high_school", ""),
    "christian brothers college military high school": ("St. Louis", "St. Louis City", "MO", "high_school", ""),
    "de la salle military academy": (*KC_MO, "high_school", ""),
    "de la salle high school": (*KC_MO, "high_school", ""),
    "delasalle education center": (*KC_MO, "high_school", "alternative high school"),
    "east high school": (*KC_MO, "high_school", ""),
    "f. l. schlagle high school": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
    "grandview high school": ("Grandview", "Jackson", "MO", "high_school", ""),
    "hickman mills high school": (*KC_MO, "high_school", ""),
    "independence high school": ("Independence", "Jackson", "MO", "high_school", ""),
    "j. c. harmon high school": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
    "kansas city high school": ("Kansas City", "Wyandotte", "KS", "high_school",
                                "Kansas City, KS (Local Subject: Kansas City, Kansas Public Schools)"),
    "lawrence high school": ("Lawrence", "Douglas", "KS", "high_school", ""),
    "lee's summit high school": ("Lee's Summit", "Jackson", "MO", "high_school", ""),
    "liberty high school": ("Liberty", "Clay", "MO", "high_school", ""),
    "lincoln high school": (*KC_MO, "high_school", "Black high school (segregated era)"),
    "loretto academy": (*KC_MO, "high_school", "Catholic girls' academy"),
    "manhattan high school": ("Manhattan", "Riley", "KS", "high_school", ""),
    "manual high school": (*KC_MO, "high_school", "Manual Training HS"),
    "marshall high school": ("Marshall", "Saline", "MO", "high_school", ""),
    "north kansas city high school": ("North Kansas City", "Clay", "MO", "high_school", ""),
    "northeast high school": (*KC_MO, "high_school", ""),
    "notre dame de sion": (*KC_MO, "high_school", ""),
    "oak park high school": ("Kansas City", "Clay", "MO", "high_school", ""),
    "olathe east high school": ("Olathe", "Johnson", "KS", "high_school", ""),
    "olathe south high school": ("Olathe", "Johnson", "KS", "high_school", ""),
    "park hill high school": ("Kansas City", "Platte", "MO", "high_school", ""),
    "park hill south high school": ("Riverside", "Platte", "MO", "high_school", ""),
    "paseo high school": (*KC_MO, "high_school", ""),
    "pembroke hill country day school": (*KC_MO, "high_school", "Pembroke-Country Day (boys' prep)"),
    "r. t. coles school": (*KC_MO, "high_school", "R. T. Coles (junior high / vocational HS); check level"),
    "raytown high school": ("Raytown", "Jackson", "MO", "high_school", ""),
    "raytown south high school": ("Raytown", "Jackson", "MO", "high_school", ""),
    "rockhurst high school": (*KC_MO, "high_school", ""),
    "rosedale high school": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
    "ruskin high school": (*KC_MO, "high_school", ""),
    "saint mary's high school": ("", "", "MO", "high_school", "town not determined (St. Mary's HS)"),
    "saint michael the archangel catholic high school": ("Lee's Summit", "Jackson", "MO", "high_school", ""),
    "saint pius x high school": ("Kansas City", "Clay", "MO", "high_school", ""),
    "saint teresa's academy": (*KC_MO, "high_school", "Catholic girls' academy"),
    "shawnee mission east high school": ("Prairie Village", "Johnson", "KS", "high_school", ""),
    "shawnee mission high school": ("Merriam", "Johnson", "KS", "high_school",
                                    "Shawnee Mission Rural HS (pre-split)"),
    "shawnee mission north high school": ("Overland Park", "Johnson", "KS", "high_school", ""),
    "shawnee mission northwest high school": ("Shawnee", "Johnson", "KS", "high_school", ""),
    "shawnee mission south high school": ("Overland Park", "Johnson", "KS", "high_school", ""),
    "shawnee mission west high school": ("Overland Park", "Johnson", "KS", "high_school", ""),
    "smithville high school": ("Smithville", "Clay", "MO", "high_school", ""),
    "southeast high school": (*KC_MO, "high_school", ""),
    "southwest high school": (*KC_MO, "high_school", ""),
    "sumner high school": ("Kansas City", "Wyandotte", "KS", "high_school", "Black high school (segregated era)"),
    "sumner academy of arts and science": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
    "sunset hill school": (*KC_MO, "high_school", "private girls' school"),
    "truman high school": ("Independence", "Jackson", "MO", "high_school", ""),
    "van horn high school": ("Independence", "Jackson", "MO", "high_school", ""),
    "washington high school": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
    "west high school": (*KC_MO, "high_school", ""),
    "westport high school": (*KC_MO, "high_school", ""),
    "william chrisman high school": ("Independence", "Jackson", "MO", "high_school", ""),
    "winnetonka high school": ("Kansas City", "Clay", "MO", "high_school", ""),
    "wyandotte high school": ("Kansas City", "Wyandotte", "KS", "high_school", ""),
}


def polite_get(url, **kw):
    host = re.match(r"https?://([^/]+)", url).group(1)
    wait = DELAY - (time.time() - _last[host])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(5):
        try:
            r = S.get(url, timeout=120, **kw)
            _last[host] = time.time()
            if r.status_code == 200:
                return r
            print(f"HTTP {r.status_code} {url}", file=sys.stderr)
            if r.status_code in (403, 404, 410):
                return r
        except requests.RequestException as e:
            print(f"error {e} {url}", file=sys.stderr)
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(url)


def cached_text(url, path, gz=False):
    if path.exists():
        return gzip.decompress(path.read_bytes()).decode() if gz else path.read_text()
    r = polite_get(url)
    if r.status_code != 200:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(gzip.compress(r.content) if gz else r.content)
    tmp.replace(path)
    return r.text


def doc_urls():
    idx = cached_text(f"{BASE}/sitemap.xml", CACHE / "sitemap.xml")
    urls = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", idx):
        loc = html.unescape(loc)
        m = re.search(r"type=DOCUMENT&skip=(\d+)", loc)
        if not m:
            continue
        sm = cached_text(loc, CACHE / "sitemaps" / f"sm_{m.group(1)}.xml")
        urls += re.findall(r"<loc>([^<]+/Documents/Detail/[^<]+)</loc>", sm)
    return sorted(set(urls))


def parse_detail(text):
    m = re.search(r"allMetadata:\s*(\[.*?\]),\s*\n", text, re.S)
    meta = {}
    for f in json.loads(m.group(1)) if m else []:
        val = f.get("value")
        if val is None and f.get("tags"):
            val = f["tags"]
        meta[f["name"]] = val
    m = re.search(r"var viewerItems\s*=\s*(\[.*?\]);\s*\n", text, re.S)
    items = json.loads(m.group(1)) if m else []
    colls = re.findall(r'href="/documents/filter/[^"]*" class="tag">([^<]+)</a>',
                       text[text.find("tag-group collections"):][:3000]) if "tag-group collections" in text else []
    return meta, items, [html.unescape(c) for c in colls]


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def grad_year(meta, title):
    for field, src in ((meta.get("Date"), "date_field"),):
        s = str(field or "")
        m = re.search(r"\b(1[89]\d\d|20\d\d)\s*[-/–]\s*(1[89]\d\d|20\d\d|\d\d)\b", s)
        if m:
            a, b = m.group(1), m.group(2)
            b = int(a[:2] + b) if len(b) == 2 else int(b)
            if int(a) < b <= int(a) + 1:
                return b, src + "_range_end"
        m = re.search(r"\b(1[89]\d\d|20\d\d)\b", s)
        if m:
            return int(m.group(1)), src
    desc = " ".join(as_list(meta.get("Description")))
    m = re.search(r"class of (1[89]\d\d|20\d\d)", desc, re.I)
    if m:
        return int(m.group(1)), "description_class_of"
    m = re.search(r"\b(1[89]\d\d|20\d\d)\b", (meta.get("Identifier") or "") + " " + title)
    if m:
        return int(m.group(1)), "identifier"
    return "", ""


def ia_mirrors(annuals):
    """One IA search per annual name; return {annual_name_lower: [(identifier, year, title)]}."""
    out = {}
    for name in sorted(annuals):
        key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        p = CACHE / "ia" / f"{key}.json"
        if p.exists():
            data = json.loads(p.read_text())
        else:
            q = f'title:("{name}") AND mediatype:texts AND (Kansas OR Missouri OR "Kansas City")'
            r = polite_get("https://archive.org/advancedsearch.php",
                           params={"q": q, "fl[]": ["identifier", "title", "year", "date", "collection"],
                                   "rows": 500, "output": "json"})
            data = r.json() if r.status_code == 200 else {}
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(data))
        out[name.lower()] = [(d["identifier"], str(d.get("year") or d.get("date") or "")[:4], d.get("title", ""))
                             for d in data.get("response", {}).get("docs", [])]
    return out


def main():
    urls = doc_urls()
    cands = [u for u in urls if "yearbook" in u.lower()]
    print(f"{len(urls)} documents in sitemaps; {len(cands)} with 'yearbook' in slug", file=sys.stderr)
    recs, excluded = [], []
    for i, u in enumerate(cands):
        did = u.rstrip("/").split("/")[-1]
        text = cached_text(u, CACHE / "detail" / f"{did}.html.gz", gz=True)
        if i % 50 == 0:
            print(f"  {i}/{len(cands)}", file=sys.stderr)
        if text is None:
            excluded.append((u, "fetch failed"))
            continue
        meta, items, colls = parse_detail(text)
        itype = as_list(meta.get("Item Type"))
        if "Yearbook" not in itype and "Yearbooks" not in colls:
            excluded.append((u, f"item type {itype}, collections {colls}"))
            continue
        recs.append((u, did, meta, items, colls))
    for u, why in excluded:
        print(f"excluded {u}: {why}", file=sys.stderr)

    annual_of = {}
    for u, did, meta, items, colls in recs:
        t = meta.get("Title") or ""
        annual_of[did] = t.split(" - ", 1)[1].strip() if " - " in t else ""
    generic = {"", "yearbook"}
    annuals = {a.removeprefix("The ").strip() for a in annual_of.values() if a.lower() not in generic}
    ia = ia_mirrors(annuals)

    rows = []
    for u, did, meta, items, colls in recs:
        title = meta.get("Title") or ""
        school = "; ".join(as_list(meta.get("Local Subject")))
        keys = [k.strip().lower() for k in as_list(meta.get("Local Subject"))]
        sch_key = next((k for k in keys if k in SCHOOLS), keys[0] if keys else "")
        town, county, state, level, snote = SCHOOLS.get(sch_key, ("", "", "", "unknown", "school not in lookup"))
        if not state:
            if re.search(r"kansas city, kansas|\bKS\b", title + school):
                state = "KS"
        year, ysrc = grad_year(meta, title)
        notes = [n for n in [snote] if n]
        imgs = [it for it in items if (it.get("fileTypeValue") or "") == "image"]
        page_count = len(imgs)
        if not imgs and items and all((it.get("mimeType") or "") == "application/pdf" for it in items):
            page_count = ""
            notes.append("single PDF without page images; page count unknown")
        elif len(items) != len(imgs):
            notes.append(f"viewer items {len(items)} (images {len(imgs)})")
        if meta.get("Identifier"):
            notes.append(f"identifier {meta['Identifier']}")
        annual = annual_of[did].removeprefix("The ").strip().lower()
        hits = [h for h in ia.get(annual, []) if year and h[1] == str(year)]
        if hits:
            notes.append("possible IA copy: " + ", ".join(h[0] for h in hits[:3]))
        rows.append({
            "source": "kchistory", "id": did, "url": f"{BASE}/Documents/Detail/{u.split('/Detail/')[1]}",
            "title": title, "school": school, "town": town, "county": county, "state": state,
            "year": year, "year_source": ysrc, "state_source": "school_lookup" if state else "",
            "level": level, "doc_type": "yearbook", "page_count": page_count,
            "contributor": "Missouri Valley Special Collections, Kansas City Public Library",
            "collection": "; ".join(colls) or "Yearbooks",
            "query_hits": "sitemap slug 'yearbook'; " + "Item Type=" + ",".join(as_list(meta.get("Item Type"))),
            "notes": "; ".join(notes),
        })
    rows.sort(key=lambda r: (r["school"], str(r["year"]), r["id"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SCHEMA)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {OUT}; excluded {len(excluded)}", file=sys.stderr)


if __name__ == "__main__":
    main()
