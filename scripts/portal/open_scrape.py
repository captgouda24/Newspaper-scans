"""Three more state newspaper sites beyond Chronicling America (CA), the tx/ok way: inventory -> claim-ordered monthly
sample -> fetch shards (OCR -> the project's region finder) -> Hugging Face portal/<site>/ -> reading queue.

  ga = Georgia Historic Newspapers (gahistoricnewspapers.galileo.usg.edu, Open ONI; images on iiif-ha.galib.uga.edu)
  ma = Digital Commonwealth, Massachusetts (www.digitalcommonwealth.org; BPL newspapers)
  nj = DigiFind-It (www.digifind-it.com/<library>/; New Jersey town libraries)

  python3 -I scripts/portal/open_scrape.py inventory --site ga [--hours H]  # -> data/portal/<site>/inventory.tsv.gz
  python3 -I scripts/portal/open_scrape.py sample --site ga                 # -> data/portal/<site>/sample.tsv.gz
  python3 -I scripts/portal/open_scrape.py fetch --site ga [--hours H] [--shard-size 100] [--max-issues N]
  python3 -I scripts/portal/open_scrape.py fetch --site ga --images-only [--hours H]  # ga on Actions: images -> raw/
  python3 -I scripts/portal/open_scrape.py ocr-plan --site ga [--max-jobs 20 --per-job 2]  # matrix of pending raw/
  python3 -I scripts/portal/open_scrape.py ocr --site ga --shards "S1 S2" [--hours H]      # raw/ -> ocr/ regions/ ...
  python3 -I scripts/portal/open_scrape.py ocr-purge --site ga [--no-upload = dry run]    # LFS blobs of OCR'd raw/
  python3 -I scripts/portal/open_scrape.py screen --site ga [--local DIR]   # local-market hit rates of fetched shards
  python3 -I scripts/portal/open_scrape.py report --site ga                 # beyond-CA issues 1830-1922 by decade
  python3 -I scripts/portal/open_scrape.py titles                          # data/portal/open_titles.tsv (reader)

Access rules (owner, 2026-12-13; notes/portal_open.md): never past a challenge (Turnstile, Cloudflare, altcha), honest
User-Agent, robots.txt disallows and crawl delays honoured (ROBOTS below, checked before EVERY request, redirects
included: we follow redirects ourselves, so a redirect into a disallowed path or a challenge is never requested), one
client per host (PACE). We stop (exit 75) on 403/429 or any challenge page.

Per site:
  ga  inventory: /newspapers.json (1 request) + /lccn/<lccn>.json per title NOT on CA (issue dates, place).
      fetch: /lccn/<lccn>/<date>/ed-<n>.json (IIIF manifest) + each page's image from the IIIF image server at
      IMG_W px wide; the site's OCR (/ocr/, *.txt, *.xml, /data/) is behind Turnstile or robots-disallowed and is
      NEVER requested: we run our own tesseract on the image. Images of pages with a candidate region are kept.
  ma  inventory: search.json?q="Newspapers from the Boston Public Library" sorted by title and date, 100 a page (no
      facet URLs: robots). fetch: the issue's IIIF manifest + ONE IIIF search-within request (OR of commodity words)
      on www (crawl-delay 5). The full-size images are only on iiif.digitalcommonwealth.org, whose robots.txt says
      "Disallow: /", so ma is a SCREEN ONLY (regions from the search hits' line snippets and boxes; no page images,
      not stageable for the reading queue).
  nj  inventory: <lib>/ home -> newspaper views -> year pages (1830-1922 only) -> issue PDF paths. fetch: the issue
      PDF (one request), its text layer (pdftotext -bbox) -> regions; pages with a region rendered to JPEG. The site
      says "Copyright Digifind-IT": every nj output goes to the PRIVATE dataset (PRIVATE_REPO), never the public one,
      and nj is not stageable until the terms are resolved.

Shards (same layout as unt_scrape.py, read by reading_stage.py): portal/<site>/page_images/<shard>.tar (+ .manifest
.jsonl), ocr/<shard>.jsonl.gz, regions/<shard>.jsonl.gz, done/<shard>.txt. Issue ids P<site>_<key>_<YYYYMMDD>.
"""
import argparse, collections, concurrent.futures as cf, csv, gzip, hashlib, html, io, json, os, re, shutil
import subprocess, sys, tarfile, tempfile, threading, time, urllib.parse
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, HERE)
ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"            # public
PRIVATE_REPO = "captgouda24/newspaper-scans-data"  # private (nj: "Copyright Digifind-IT")
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
YEAR_MIN, YEAR_MAX = 1830, 1922
IMG_W = 2600          # ga page images asked at this width (originals ~4500-5000 px): OCR and the reader's page
SITES = {
    "ga": {"name": "Georgia Historic Newspapers (Digital Library of Georgia)", "state": "Georgia",
           "base": "https://gahistoricnewspapers.galileo.usg.edu", "repo": REPO, "images": True},
    "ma": {"name": "Digital Commonwealth (Boston Public Library newspapers)", "state": "Massachusetts",
           "base": "https://www.digitalcommonwealth.org", "repo": REPO, "images": False},
    "nj": {"name": "DigiFind-It (New Jersey town libraries)", "state": "New Jersey",
           "base": "https://www.digifind-it.com", "repo": PRIVATE_REPO, "images": True},
}
# seconds between requests, one client per host (robots Crawl-delay where given; else a polite default)
PACE = {"gahistoricnewspapers.galileo.usg.edu": 2.0, "iiif-ha.galib.uga.edu": 1.0,
        "www.digitalcommonwealth.org": 5.2, "digitalcommonwealth.org": 5.2, "ark.digitalcommonwealth.org": 5.2,
        "www.digifind-it.com": 3.0}
# robots.txt Disallow rules (checked 2026-12-13), as regexes on the path+query; a host listed with None is off limits
ROBOTS = {
    "gahistoricnewspapers.galileo.usg.edu": [r"^/data/", r"\.pdf$", r"\.txt$", r"\.xml$",
                                             r"/ocr", r"turnstile"],          # + ours: OCR pages are Turnstile-gated
    "iiif-ha.galib.uga.edu": [],                                              # no robots.txt (404)
    "www.digitalcommonwealth.org": [r"^/(search|collections|institutions)/facet/", r"^/(search|collections|institutions)/range_limit",
                                    r"^/(search|collections).*f(%5B|\[)", r"^/downloads/", r"^/start_download/",
                                    r"^/saved_searches/", r"^/folders", r"^/bookmarks", r"^/users", r"^/feedback",
                                    r"^/item_feedback"],
    "ark.digitalcommonwealth.org": [],
    "iiif.digitalcommonwealth.org": None,                                     # robots.txt: Disallow: /
    "www.digifind-it.com": [],                                                # no robots.txt (404)
}
ROBOTS["digitalcommonwealth.org"] = ROBOTS["www.digitalcommonwealth.org"]
# one politeness clock per server: Digital Commonwealth's ark and apex hosts redirect to www (same server)
HOST_CLOCK = {"digitalcommonwealth.org": "www.digitalcommonwealth.org", "ark.digitalcommonwealth.org": "www.digitalcommonwealth.org"}
CHALLENGE = (b"challenge-platform", b"cf-chl", b"turnstile", b"altcha", b"validating your request", b"captcha",
             b"just a moment")
COMMODITY = ["wheat", "corn", "oats", "rye", "barley", "flour", "butter", "eggs", "cheese", "lard", "potatoes", "hay",
             "beef", "pork", "hogs", "cattle", "beans", "apples", "onions", "cotton", "wool", "hides", "poultry",
             "chickens", "turkeys", "meal", "bran", "molasses", "sugar", "coffee", "bacon", "hams", "markets"]
DIST = re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|"
                  r"milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? joseph|denver|"
                  r"cleveland|indianapolis|louisville|london|brighton|cambridge|watertown", re.I)
# DigiFind-It libraries (slug -> (town, state)); found by web search and the Newark Public Library's NJ newspaper
# inventory (2026-12-13). Non-NJ libraries on the same server are kept out (task: NJ).
DFI_LIBS = {"plainfield": "Plainfield", "woodbridge": "Woodbridge", "oldbridge": "Old Bridge", "eastorange": "East Orange",
            "secaucus": "Secaucus", "livingston": "Livingston", "hillside": "Hillside", "brunswick/south": "South Brunswick",
            "clark": "Clark", "belleville": "Belleville", "waldwick": "Waldwick", "redbank": "Red Bank",
            "cranford": "Cranford", "metuchen": "Metuchen", "wayne": "Wayne", "maplewood": "Maplewood",
            "maplewoodlibrarydigitalarchive": "Maplewood", "oghs": "Ocean Grove", "cranbury": "Cranbury",
            "elizabeth": "Elizabeth", "englewood": "Englewood", "millburn": "Millburn", "lyndhurst": "Lyndhurst",
            "matawan": "Matawan", "rahway": "Rahway", "summit": "Summit", "westfield": "Westfield",
            "hoboken": "Hoboken", "bernardsville/cdpl": "Bernardsville"}
# ga is fetched image-only (fetch --images-only: no OCR in the fetch job, so the one polite client is never held up
# by tesseract): portal/ga/raw/<shard>.tar (every page image + index.jsonl) + raw/<shard>.jsonl (the index). The
# ga_ocr workflow (.github/workflows/ga_ocr.yml, `ocr`) OCRs them in parallel on several runners and writes ocr/,
# regions/, page_images/, done/ under the same shard name, deleting the raw files in the same commit.
RAW = "raw"
_last = collections.defaultdict(float)
_nreq = [0]
_treq = [0.0]          # seconds spent in requests (transfer + server time, not the pacing waits)
_code = [""]


class Blocked(Exception):
    pass


def log(site, msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    d = ROOT / "work" / "portal" / site
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "log.txt", "a") as f:
        f.write(line + "\n")


def allowed(url):
    """True if robots.txt (ROBOTS) lets us fetch url. Unknown hosts are refused (we only fetch what we checked)."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https":
        return False
    rules = ROBOTS.get(u.netloc, None) if u.netloc in ROBOTS else None
    if rules is None:
        return False
    path = urllib.parse.unquote(u.path) + (("?" + urllib.parse.unquote(u.query)) if u.query else "")
    return not any(re.search(r, path, re.I) or re.search(r, u.path + ("?" + u.query if u.query else ""), re.I)
                   for r in rules)


def is_challenge(body, url=""):
    if "turnstile" in url.lower() or "challenge" in url.lower():
        return True
    head = (body or b"")[:6000].lower()
    htmlish = head.lstrip()[:15].startswith((b"<!doctype html", b"<html")) or b"<html" in head[:400]
    return htmlish and any(c in head for c in CHALLENGE)


def get(url, tries=4, max_time=300, accept_404=True):
    """One polite GET. Follows redirects itself (max 4), checking each target against ROBOTS and for challenges."""
    for k in range(tries):
        u = url
        for hop in range(5):
            if not allowed(u):
                raise Blocked(f"robots.txt (or a challenge path) forbids {u}")
            host = urllib.parse.urlsplit(u).netloc
            host = HOST_CLOCK.get(host, host)
            dt = PACE.get(host, 3.0) - (time.time() - _last[host])
            if dt > 0:
                time.sleep(dt)
            _last[host] = time.time()
            _nreq[0] += 1
            t_req = time.time()
            r = subprocess.run(["curl", "-s", "--max-time", str(max_time), "-A", UA, "-w",
                                "\n%{http_code} %{redirect_url}", u], capture_output=True)
            _treq[0] += time.time() - t_req
            body, _, tail = r.stdout.rpartition(b"\n")
            code, _, loc = tail.decode(errors="replace").partition(" ")
            _code[0] = code
            if code in ("301", "302", "303", "307", "308") and loc:
                if is_challenge(b"", loc):
                    raise Blocked(f"redirect to a challenge: {u} -> {loc}")
                u = loc
                continue
            break
        if r.returncode == 0 and code == "200" and body:
            if is_challenge(body, u):
                raise Blocked(f"challenge page at {u}")
            return body
        if code in ("403", "429"):
            raise Blocked(f"HTTP {code} at {u}")
        if code == "404" and accept_404:
            return None
        time.sleep(15 * 2 ** k)
    return None


def getj(url, **kw):
    b = get(url, **kw)
    return json.loads(b) if b else None


# ---------------------------------------------------------------- CA titles, market cities
_CA = {}


def ca_titles():
    if not _CA:
        with open(ROOT / "data" / "raw" / "ca_titles.csv", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        _CA["lccn"] = {r["lccn"].strip().lower() for r in rows}
        _CA["rows"] = rows
    return _CA


def norm_title(t):
    t = re.sub(r"\(.*?\)|\d{4}-\d{4}|\[.*?\]", " ", (t or "").lower())
    w = re.findall(r"[a-z]+", t)
    stop = {"the", "and", "of", "daily", "weekly", "semi", "tri", "new", "jersey", "nj", "n", "j", "evening", "morning",
            "sunday", "a"}
    return frozenset(x for x in w if x not in stop)


def on_ca_by_title(title, town, state):
    """Rough CA match for a paper without an LCCN (nj): a CA title of the same state and town whose normalized title
    words include all of this one's (or the reverse)."""
    nt, town = norm_title(title), (town or "").strip().lower()
    if not nt:
        return False
    for r in ca_titles()["rows"]:
        if r["state"] == state and town in [c.strip() for c in (r["city"] or "").lower().split(";")]:
            ct = norm_title(r["title"])
            if ct and (nt <= ct or ct <= nt):
                return True
    return False


_MC = {}


def market_city(state, town):
    if not _MC:
        with open(ROOT / "data" / "market_cities.csv", encoding="utf-8") as f:
            _MC["s"] = {(r["state"], r["city"].strip().lower()) for r in csv.DictReader(f) if r.get("exclude") == "1"}
    t = re.sub(r"^st\.? ", "saint ", re.sub(r"\s*\(.*\)\s*$", "", town or "").strip().lower())
    return (state, t) in _MC["s"]


# ---------------------------------------------------------------- inventory
INV_COLS = ["key", "date", "edition", "paper", "title", "lccn", "town", "county", "state", "language", "n_pages", "url",
            "rights", "in_ca"]


def _inv_paths(site):
    w = ROOT / "work" / "portal" / site
    w.mkdir(parents=True, exist_ok=True)
    return w / "inventory.partial.tsv", w / "inventory_state.json"


def _inv_append(part, rows):
    new = not part.exists()
    with open(part, "a", encoding="utf-8") as f:
        if new:
            f.write("\t".join(INV_COLS) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(k, "")).replace("\t", " ").replace("\n", " ") for k in INV_COLS) + "\n")


def _inv_finish(site, part):
    out = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    seen, n = set(), 0
    with open(part, encoding="utf-8") as f, gzip.open(out, "wt", encoding="utf-8") as g:
        for i, line in enumerate(f):
            k = tuple(line.split("\t")[:3])           # key, date, edition: a page re-read after a restart
            if i and k in seen:
                n += 1; continue
            seen.add(k); g.write(line)
    log(site, f"inventory written: {out} ({len(seen) - 1} rows, {n} duplicates dropped)")


def ga_titles_list(js):
    out = []
    for c in js.get("collections", []):
        m = re.search(r"/lccn/([^/.]+)\.json", c.get("@id", ""))
        if m:
            out.append((m.group(1), c.get("label", "")))
    return out


def ga_title_rows(js, lccn, in_ca):
    md = {}
    for m in js.get("metadata", []):
        v = m.get("value")
        if isinstance(v, list):
            v = "; ".join(str((x.get("@value") if isinstance(x, dict) else x) or "") for x in v)
        md[m.get("label")] = v
    rows = []
    for man in js.get("manifests", []):
        mm = re.search(r"/lccn/[^/]+/(\d{4}-\d\d-\d\d)/ed-(\d+)\.json", man.get("@id", ""))
        if not mm:
            continue
        rows.append({"key": lccn, "date": mm.group(1), "edition": mm.group(2), "paper": lccn,
                     "title": md.get("title") or js.get("label", ""), "lccn": lccn,
                     "town": (md.get("city") or "").split(";")[0].strip(),
                     "county": (md.get("county") or "").split(";")[0].strip(),
                     "state": (md.get("state") or "Georgia").split(";")[0].strip(),
                     "language": md.get("language") or "", "n_pages": "", "url": man["@id"], "rights": "",
                     "in_ca": int(in_ca)})
    return rows


def inv_ga(site, t_end):
    part, stf = _inv_paths(site)
    st = json.loads(stf.read_text()) if stf.exists() else {"done": [], "complete": False}
    base = SITES[site]["base"]
    titles = ga_titles_list(getj(f"{base}/newspapers.json"))
    ca = ca_titles()["lccn"]
    tl = ROOT / "data" / "portal" / site / "titles_all.tsv"
    tl.parent.mkdir(parents=True, exist_ok=True)
    with open(tl, "w", encoding="utf-8") as f:
        f.write("lccn\ttitle\tin_ca\n")
        for l, t in titles:
            f.write(f"{l}\t{t}\t{int(l.lower() in ca)}\n")
    done = set(st["done"])
    todo = [(l, t) for l, t in titles if l.lower() not in ca and l not in done]
    log(site, f"inventory: {len(titles)} titles, {sum(l.lower() in ca for l, _ in titles)} on CA (skipped), "
              f"{len(todo)} to list")
    for i, (l, t) in enumerate(todo):
        if t_end and time.time() > t_end:
            stf.write_text(json.dumps(st))
            return False
        js = getj(f"{base}/lccn/{l}.json")
        if js:
            _inv_append(part, ga_title_rows(js, l, False))
        st["done"].append(l)
        if i % 25 == 0:
            stf.write_text(json.dumps(st))
            log(site, f"inventory: {len(st['done'])} titles listed")
    st["complete"] = True
    stf.write_text(json.dumps(st))
    _inv_finish(site, part)
    return True


MA_Q = "https://www.digitalcommonwealth.org/search.json?q=%22Newspapers+from+the+Boston+Public+Library%22&per_page=100" \
       "&sort=title_info_primary_ssort+asc%2C+date_start_dtsi+asc&page={page}"


def ma_rows(js):
    rows = []
    for d in js.get("data", []):
        a = d.get("attributes", {})
        if d.get("type") != "DigitalObject" or "Newspapers" not in (a.get("genre_basic_ssim") or []):
            continue
        date = (a.get("date_edtf_ssm") or [""])[0][:10]
        geo = {}
        for g in a.get("subject_hiergeo_geojson_ssm") or []:
            try:
                geo = json.loads(g).get("properties", {}) or geo
            except Exception:
                pass
        lccn = (a.get("identifier_lccn_ssim") or [""])[0]
        title = a.get("admin_set_name_ssi") or a.get("title_info_primary_ssi") or a.get("title_info_primary_tsi") or ""
        town = geo.get("city") or (a.get("pubplace_tsi") or "").split(",")[0].strip()
        rows.append({"key": d["id"].split(":")[-1], "date": date, "edition": a.get("edition_number_tsi") or "1",
                     "paper": lccn or f"{title}|{town}", "title": title, "lccn": lccn, "town": town,
                     "county": (geo.get("county") or "").replace(" (county)", ""),
                     "state": geo.get("state") or "Massachusetts", "language": ";".join(a.get("lang_term_ssim") or []),
                     "n_pages": max(0, len([f for f in a.get("filenames_ssim") or [] if "_" not in f])),
                     "url": a.get("identifier_iiif_manifest_ss") or "", "rights": a.get("rightsstatement_ss") or "",
                     "in_ca": int(bool(lccn) and lccn.lower() in ca_titles()["lccn"])})
    return rows


def inv_ma(site, t_end):
    part, stf = _inv_paths(site)
    st = json.loads(stf.read_text()) if stf.exists() else {"page": 0, "total_pages": None, "complete": False}
    while True:
        if t_end and time.time() > t_end:
            stf.write_text(json.dumps(st))
            return False
        p = st["page"] + 1
        js = getj(MA_Q.format(page=p), max_time=300)
        if js is None:
            raise SystemExit(f"search page {p} failed")
        _inv_append(part, ma_rows(js))
        meta = js.get("meta", {}).get("pages", {})
        st["page"], st["total_pages"] = p, meta.get("total_pages")
        stf.write_text(json.dumps(st))
        if p % 20 == 0:
            log(site, f"inventory: page {p} of {st['total_pages']}")
        if meta.get("last_page?") or not js.get("data"):
            break
    st["complete"] = True
    stf.write_text(json.dumps(st))
    _inv_finish(site, part)
    return True


def dfi_view_ids(home_html):
    """The view ids listed in the home page's Newspapers section."""
    m = re.search(r"id=\"?newspapers\"?", home_html)
    if not m:
        return []
    sec = home_html[m.end():]
    e = re.search(r"<section|<!--\s*[A-Z]", sec)
    sec = sec[:e.start()] if e else sec
    return list(dict.fromkeys(re.findall(r"views/view\.php\?id=(\d+)", sec)))


def dfi_view(html_):
    title = ""
    m = re.search(r"<h[1-4][^>]*>\s*Newspapers\s*</h[1-4]>\s*<h[1-4][^>]*>(.*?)</h[1-4]>", html_, re.S | re.I)
    if m:
        title = re.sub(r"<[^>]+>|\s+", " ", m.group(1)).strip()
    if not title:
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_))
        m = re.search(r"Newspapers (.+?) \d+ Items", txt)
        title = m.group(1).strip() if m else ""
    years = sorted(set(int(y) for y in re.findall(r"view\.php\?id=\d+&(?:amp;)?yr=(\d{4})", html_)))
    return html.unescape(title), years


def dfi_pdfs(html_):
    out = []
    for p in re.findall(r"viewer\.html\?file=([^\"'&]+\.pdf)", html_, re.I):
        p = html.unescape(p)
        m = re.search(r"(\d{4}-\d\d-\d\d)", Path(p).name)
        if m:
            out.append((m.group(1), p))
    return list(dict.fromkeys(out))


def inv_nj(site, t_end):
    part, stf = _inv_paths(site)
    st = json.loads(stf.read_text()) if stf.exists() else {"done": [], "complete": False, "libs": {}}
    base = SITES[site]["base"]
    for lib, town in DFI_LIBS.items():
        if lib in st["libs"]:
            continue
        h = get(f"{base}/{lib}/")
        ids = dfi_view_ids(h.decode("utf-8", "replace")) if h else []
        st["libs"][lib] = ids
        stf.write_text(json.dumps(st))
        log(site, f"inventory: {lib}: {len(ids)} newspaper views")
    for lib, ids in st["libs"].items():
        town = DFI_LIBS[lib]
        for vid in ids:
            key = f"{lib}:{vid}"
            if key in st["done"]:
                continue
            if t_end and time.time() > t_end:
                stf.write_text(json.dumps(st))
                return False
            b = get(f"{base}/{lib}/views/view.php?id={vid}")
            if not b:
                st["done"].append(key); continue
            title, years = dfi_view(b.decode("utf-8", "replace"))
            in_ca = on_ca_by_title(title, town, "New Jersey")
            rows = []
            for y in years:
                if not (YEAR_MIN <= y <= YEAR_MAX):
                    continue
                yb = get(f"{base}/{lib}/views/view.php?id={vid}&yr={y}")
                for date, p in dfi_pdfs(yb.decode("utf-8", "replace") if yb else ""):
                    rows.append({"key": f"{lib.replace('/', '-')}-{vid}", "date": date, "edition": "1",
                                 "paper": f"{lib}:{vid}", "title": title, "lccn": "", "town": town, "county": "",
                                 "state": "New Jersey", "language": "English", "n_pages": "", "url": p,
                                 "rights": "Copyright Digifind-IT (no reuse terms)", "in_ca": int(in_ca)})
            _inv_append(part, rows)
            st["done"].append(key)
            stf.write_text(json.dumps(st))
            log(site, f"inventory: {lib} view {vid} '{title}': years {years[:1]}-{years[-1:]} "
                      f"{len(rows)} issues 1830-1922{' (on CA)' if in_ca else ''}")
    st["complete"] = True
    stf.write_text(json.dumps(st))
    if not part.exists():
        _inv_append(part, [])
    _inv_finish(site, part)
    return True


def inventory(site, hours):
    t_end = time.time() + hours * 3600 if hours else None
    return {"ga": inv_ga, "ma": inv_ma, "nj": inv_nj}[site](site, t_end)


# ---------------------------------------------------------------- sample
def nj_paper(r):
    """DigiFind-It paper key: library:view, except one paper scanned twice (Red Bank's "Echo Express (Light)" and
    "(Dark)"), which gets one key."""
    if re.search(r"\((light|dark)\)", r["title"], re.I):
        return r["paper"].split(":")[0] + ":" + re.sub(r"\s*\((light|dark)\)", "", r["title"], flags=re.I)
    return r["paper"]


def sample(site):
    inv = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    by, skipped = collections.defaultdict(list), collections.Counter()
    with gzip.open(inv, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            d = r["date"]
            if not re.match(r"\d{4}-\d\d-\d\d$", d) or not (YEAR_MIN <= int(d[:4]) <= YEAR_MAX):
                skipped["out_of_period"] += 1; continue
            if site == "nj":        # no LCCNs: the rough title + town match, recomputed here
                r["in_ca"] = int(on_ca_by_title(r["title"], r["town"], r["state"]))
                r["paper"] = nj_paper(r)
            if int(r["in_ca"] or 0):
                skipped["on_ca"] += 1; continue
            if market_city(r["state"], r["town"]):
                skipped["market_city"] += 1; continue
            by[(r["paper"], d[:7])].append(r)
    years = collections.defaultdict(set)
    picks = []
    for (paper, ym), L in by.items():
        L.sort(key=lambda r: (r["date"], r["edition"], r["key"]))
        years[(paper, ym[:4])].add(ym[5:])
        picks.append((paper, ym, L[0]))
    yearly = {k: next((m for m in ("10", "04", "07", "01") if m in ms), min(ms)) for k, ms in years.items()}
    rows = []
    for paper, ym, r in picks:
        m = ym[5:]
        layer = 1 if yearly[(paper, ym[:4])] == m else 2 if m in ("01", "04", "07", "10") else 3
        rows.append(dict(r, layer=layer, issue=issue_id(site, r)))
    rows.sort(key=lambda r: (r["layer"], r["date"], r["paper"]))
    out = ROOT / "data" / "portal" / site / "sample.tsv.gz"
    cols = ["issue", "layer"] + INV_COLS
    with gzip.open(out, "wt", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    log(site, f"sample: {len(rows)} issues, {len({r['paper'] for r in rows})} papers; layers "
              f"{dict(sorted(collections.Counter(r['layer'] for r in rows).items()))}; left out {dict(skipped)}")
    return rows


def issue_id(site, r):
    k = r["key"] if site != "ga" else f"{r['lccn']}e{r['edition']}"
    k = re.sub(r"[^A-Za-z0-9-]", "", k)
    return f"P{site}_{k}_{r['date'].replace('-', '')}"


# ---------------------------------------------------------------- OCR helpers
def words_to_alto(words, W, H):
    """Group word boxes [text, x, y, w, h] into lines and write a minimal ALTO for locate.lines() (unt_scrape.py)."""
    lines = []
    for w in sorted(words, key=lambda w: w[1]):
        yc, h = w[2] + w[4] / 2, max(w[4], 1)
        for L in lines:
            if abs(L["yc"] - yc) < 0.5 * max(L["h"], h) and -0.3 * h <= w[1] - L["x1"] < 0.9 * max(L["h"], h):
                L["w"].append(w); L["x1"] = w[1] + w[3]; L["yc"] = (L["yc"] + yc) / 2
                break
        else:
            lines.append({"yc": yc, "h": h, "x1": w[1] + w[3], "w": [w]})
    out = [f'<alto><Layout><Page WIDTH="{W}" HEIGHT="{H}"><PrintSpace>']
    for L in lines:
        x0 = min(w[1] for w in L["w"]); y0 = min(w[2] for w in L["w"])
        x1 = max(w[1] + w[3] for w in L["w"]); y1 = max(w[2] + w[4] for w in L["w"])
        att = f'HPOS="{x0}" VPOS="{y0}" WIDTH="{x1 - x0}" HEIGHT="{y1 - y0}"'
        s = "".join(f'<String CONTENT="{html.escape(w[0], quote=True)}"/>' for w in L["w"])
        out.append(f"<TextBlock {att}><TextLine {att}>{s}</TextLine></TextBlock>")
    out.append("</PrintSpace></Page></Layout></alto>")
    return "".join(out)


def tsv_words(tsv):
    """tesseract TSV -> [[text, x, y, w, h]] (level-5 words with confidence >= 0)."""
    out = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) >= 12 and p[0] == "5" and p[11].strip():
            try:
                if float(p[10]) < 0:
                    continue
                out.append([p[11].strip()] + [int(v) for v in p[6:10]])
            except ValueError:
                pass
    return out


def tesseract_words(img_path):
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    r = subprocess.run(["tesseract", str(img_path), "stdout", "-l", "eng", "--psm", "3", "tsv"], capture_output=True,
                       env=env, timeout=1200)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace")[-300:])
    return tsv_words(r.stdout.decode("utf-8", "replace"))


def jpeg_size(b):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    return Image.open(io.BytesIO(b)).size


def regions_of(issue, s, words, W, H, w, lccn, prelocate, lang=None):
    tmp = w / f"page{threading.get_ident()}.xml"
    tmp.write_text(words_to_alto(words, W, H))
    p = {"page_id": f"{issue}_s{s:02d}", "page_seq": s, "lccn": lccn}
    try:
        return prelocate.page_regions(str(tmp), p, langs=lang or ["eng"])
    except Exception as e:
        return {"page_seq": s, "ocr": True, "note": f"region finder failed: {e}"}, []
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------- fetch: per site
def fetch_ga(r, w, pool):
    """Manifest + page images now; OCR in the pool. Returns (meta, [(page_seq, W, H, file, src, future)])."""
    man = getj(r["url"])
    if not man:
        return None
    canv = man["sequences"][0]["canvases"]
    pages = []
    for s, c in enumerate(canv, 1):
        try:
            svc = c["images"][0]["resource"]["service"]["@id"]
        except (KeyError, IndexError, TypeError):      # a canvas without an image (seen 2026-12-13): no request
            pages.append((s, None, None, None, "", None)); continue
        W0 = int(c.get("width") or 0)
        width = min(W0, IMG_W) if W0 else IMG_W
        src = f"{svc}/full/{width},/0/default.jpg"
        b = get(src)
        if not b:
            pages.append((s, None, None, None, src, None)); continue
        fn = f"{r['issue']}_s{s:02d}.jpg"
        (w / "images" / fn).write_bytes(b)
        W, H = jpeg_size(b)
        pages.append((s, W, H, fn, src, pool.submit(tesseract_words, w / "images" / fn) if pool else None))
    return {"n_pages": len(canv)}, pages


def fetch_nj(r, w, pool):
    pdf_url = SITES["nj"]["base"] + urllib.parse.quote(r["url"])
    b = get(pdf_url, max_time=600)
    if not b:
        return None
    pdf = w / f"{r['issue']}.pdf"
    pdf.write_bytes(b)
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    n = int((re.search(r"Pages:\s+(\d+)", info) or [0, 0])[1])
    return {"n_pages": n, "pdf": str(pdf), "src": pdf_url}, [(s, None, None, None, pdf_url, pool.submit(pdf_page, pdf, s, w))
                                                             for s in range(1, n + 1)]


def pdf_page(pdf, s, w, dpi=200):
    """Words of PDF page s from its text layer in pixel units at dpi (tesseract on the rendering if no text layer), and
    the rendered JPEG path (rendered here; deleted later unless the page has a region)."""
    stem = w / "images" / f"{pdf.stem}_s{s:02d}"
    subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-jpeg", "-jpegopt", "quality=85", "-singlefile", "-f", str(s),
                    "-l", str(s), str(pdf), str(stem)], check=True, capture_output=True, timeout=600)
    img = stem.with_suffix(".jpg")
    r = subprocess.run(["pdftotext", "-bbox", "-f", str(s), "-l", str(s), str(pdf), "-"], capture_output=True,
                       timeout=600)
    k = dpi / 72.0
    words = []
    for m in re.finditer(rb'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
                         r.stdout):
        x0, y0, x1, y1 = (float(v) * k for v in m.groups()[:4])
        t = html.unescape(m.group(5).decode("utf-8", "replace")).strip()
        if t:
            words.append([t, int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0))])
    src = "pdf text layer"
    if len(words) < 50:
        words, src = tesseract_words(img), "tesseract"
    return {"words": words, "img": img.name, "size": jpeg_size(img.read_bytes()), "ocr_src": src}


# Digital Commonwealth's search-within matches pages with a minimum share of the query's words (a 6-word query
# found nothing on a page with 3 of them; "OR" does not help), but a 2-word query matches a page with either word.
# So three 2-word queries per issue, their hits merged (tested on Barre Gazette 1894-08-31, 2026-12-13).
MA_QUERIES = ("wheat+corn", "butter+eggs", "oats+potatoes")
MA_TERMS = MA_QUERIES[0]


def ma_screen(search, canvases):
    """Regions from IIIF search-within hits: per page, the hits' lines; a page is a candidate when its hit lines name
    >= 3 distinct commodity words (box = the union of those lines, padded), like the region finder's market_like."""
    order = {c["@id"]: (i + 1, c) for i, c in enumerate(canvases)}
    per = collections.defaultdict(list)
    for a in search.get("resources", []):
        on = a.get("on", "")
        m = re.search(r"^(.*?)#xywh=(\d+),(\d+),(\d+),(\d+)", on)
        if not m or m.group(1) not in order:
            continue
        per[m.group(1)].append(([int(v) for v in m.groups()[1:]], a.get("resource", {}).get("chars", "")))
    pages, regions = [], []
    for cid, hits in per.items():
        s, c = order[cid]
        W, H = float(c.get("width") or 1), float(c.get("height") or 1)
        lines = list(dict.fromkeys(t.strip() for _, t in hits))
        txt = " | ".join(lines)
        terms = {t for t in COMMODITY if re.search(rf"\b{t}\b", txt, re.I)}
        pages.append({"page_seq": s, "ocr": True, "search_hits": len(hits), "terms": sorted(terms)})
        if len(terms) >= 3:
            # cluster: the densest vertical band of hits (a market column), else all hits
            ys = sorted(b[1] for b, _ in hits)
            best = max(ys, key=lambda y: sum(1 for v in ys if y <= v <= y + 0.25 * H))
            band = [b for b, _ in hits if best <= b[1] <= best + 0.25 * H] or [b for b, _ in hits]
            x0 = min(b[0] for b in band) / W; y0 = min(b[1] for b in band) / H
            x1 = max(b[0] + b[2] for b in band) / W; y1 = max(b[1] + b[3] for b in band) / H
            box = [round(max(0, x0 - 0.05), 3), round(max(0, y0 - 0.04), 3), round(min(1, x1 + 0.05), 3),
                   round(min(1, y1 + 0.04), 3)]
            regions.append({"page_id": "", "page_seq": s, "box": box, "ocr_hint": txt[:300],
                            "distant_hint": bool(DIST.search(txt)), "source": "iiif search-within (site OCR)",
                            "terms": sorted(terms)})
    return sorted(pages, key=lambda p: p["page_seq"]), regions


def fetch_ma(r, w, pool):
    iid = r["key"]
    man = getj(f"https://www.digitalcommonwealth.org/search/commonwealth:{iid}/manifest")
    if not man:
        return None
    canv = man["sequences"][0]["canvases"]
    srch, seen, total = {"resources": []}, set(), 0
    for q in MA_QUERIES:
        js = getj(f"https://www.digitalcommonwealth.org/search/commonwealth:{iid}/iiif_search?q={q}") or {}
        total += (js.get("within") or {}).get("total") or 0
        for a in js.get("resources", []):
            if a.get("@id") not in seen:
                seen.add(a.get("@id")); srch["resources"].append(a)
    srch["within"] = {"total": total}
    pages, regs = ma_screen(srch, canv)
    for x in regs:
        x["page_id"] = f"{r['issue']}_s{x['page_seq']:02d}"
    return {"n_pages": len(canv), "search_total": (srch.get("within") or {}).get("total"), "pages": pages,
            "regions": regs}, []


# ---------------------------------------------------------------- fetch loop
def hf_list(site, sub, suffix):
    from huggingface_hub import HfApi
    try:
        return sorted(f.path for f in HfApi().list_repo_tree(SITES[site]["repo"], path_in_repo=f"portal/{site}/{sub}",
                                                             repo_type="dataset") if f.path.endswith(suffix))
    except Exception:
        return []


def hf_done(site):
    """Issues already fetched: done/<shard>.txt (OCR'd shards) plus raw/<shard>.jsonl (image-only shards that the
    ga_ocr workflow has not OCR'd yet). Returns (issues, number of shards)."""
    from huggingface_hub import hf_hub_download
    repo = SITES[site]["repo"]
    done = set()
    files = hf_list(site, "done", ".txt")
    for f in files:
        done |= set(Path(hf_hub_download(repo, f, repo_type="dataset")).read_text().split())
    raw = hf_list(site, RAW, ".jsonl")
    for f in raw:
        done |= {json.loads(l)["issue"] for l in open(hf_hub_download(repo, f, repo_type="dataset")) if l.strip()}
    return done, len(files) + len(raw)


def finish(site, r, meta, pages, w, prelocate):
    """OCR results -> regions; keep the images of pages with a region (or whose OCR failed); a shard record."""
    issue = r["issue"]
    out_pages, regs, ocr, imgs, no_ocr = [], [], [], [], []
    if site == "ma":
        out_pages, regs = meta["pages"], meta["regions"]
    for s, W, H, fn, src, fut in pages:
        if fut is None:
            out_pages.append({"page_seq": s, "ocr": False, "note": "image not served"}); continue
        try:
            res = fut.result()
        except Exception as e:
            res = None
            out_pages.append({"page_seq": s, "ocr": False, "note": f"OCR failed: {e}"[:300]}); no_ocr.append(s)
        if site == "nj" and res:
            fn, (W, H) = res["img"], res["size"]
        if res is not None:
            words = res["words"] if site == "nj" else res
            pg, rs = regions_of(issue, s, words, W, H, w, r["lccn"], prelocate)
            pg["ocr_source"] = res.get("ocr_src") if site == "nj" else "tesseract (ours)"
            out_pages.append(pg); regs += rs
            ocr.append({"issue": issue, "page_seq": s, "width": W, "height": H, "words": words})
        keep = any(x["page_seq"] == s for x in regs) or s in no_ocr
        if fn and not (w / "images" / fn).exists():
            out_pages.append({"page_seq": s, "ocr": False, "note": "image lost before packing"})
        elif fn:
            if keep:
                b = (w / "images" / fn).read_bytes()
                nf = f"{issue}_s{s:02d}.jpg"
                if fn != nf:
                    (w / "images" / fn).rename(w / "images" / nf)
                imgs.append({"page_seq": s, "file": nf, "width": W, "height": H, "bytes": len(b), "src_url": src,
                             "src_bytes": len(b), "regions": [x["box"] for x in regs if x["page_seq"] == s]})
            else:
                (w / "images" / fn).unlink(missing_ok=True)
    if meta.get("pdf"):
        Path(meta["pdf"]).unlink(missing_ok=True)
    rec = {"issue": issue, "pages": sorted(out_pages, key=lambda p: p["page_seq"]), "regions": regs,
           "pages_without_ocr": sorted(no_ocr), "n_pages": meta["n_pages"]}
    if site == "ma":
        rec["search_total"] = meta.get("search_total")
    m = {"issue": issue, "rank": int(r["layer"]), "lccn": r["lccn"], "date": r["date"], "edition": int(r["edition"] or 1),
         "n_pages": meta["n_pages"], "key": r["key"], "serial": r["title"], "town": r["town"], "county": r["county"],
         "state": r["state"], "in_ca": int(r["in_ca"] or 0), "paper": r["paper"], "language": r["language"],
         "source": SITES[site]["base"], "item_url": r["url"], "note": "" if regs else "no candidate region",
         "pages_skipped": [], "pages": imgs}
    return {"issue": issue, "ocr": ocr, "regions": rec, "manifest": m}


def fetch(site, hours, shard_size, max_issues, local=None, upload=True, sample_file=None, images_only=False):
    if images_only and site != "ga":
        sys.exit("--images-only: ga only")
    import prelocate  # noqa  (read-only use of the project's region finder)
    t_end = time.time() + hours * 3600 if hours else None
    done, n_shards = hf_done(site) if upload else (set(), 0)
    w = Path(local) if local else ROOT / "work" / "portal" / site / "fetch"
    (w / "images").mkdir(parents=True, exist_ok=True)
    local_done = w / "issues.jsonl"
    if local_done.exists():
        done |= {json.loads(l)["issue"] for l in open(local_done)}
    with gzip.open(sample_file or ROOT / "data" / "portal" / site / "sample.tsv.gz", "rt", encoding="utf-8") as f:
        todo = [r for r in csv.DictReader(f, delimiter="\t") if r["issue"] not in done]
    log(site, f"fetch: {len(done)} done, {len(todo)} to go, {n_shards} shards on HF")
    if not todo:
        (ROOT / "work" / "portal" / site / "ALL_DONE").touch()
    fx = {"ga": fetch_ga, "ma": fetch_ma, "nj": fetch_nj}[site]
    workers = max(1, (os.cpu_count() or 2))
    pool = cf.ThreadPoolExecutor(workers)
    raw_list = w / "raw.jsonl"
    if images_only and raw_list.exists():
        done |= {json.loads(l)["issue"] for l in open(raw_list)}
    pend = collections.deque()
    n, t0, n0 = 0, time.time(), _nreq[0]
    rc = 0

    def drain(all_=False):
        nonlocal n_shards
        while pend and (all_ or len(pend) > 2 or all(p[-1] is None or p[-1].done() for p in pend[0][2])):
            r, meta, pages = pend.popleft()
            rec = finish(site, r, meta, pages, w, prelocate)
            with open(local_done, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            if sum(1 for _ in open(local_done)) >= shard_size:
                n_shards = ship(site, w, n_shards, upload=upload)
    try:
        for r in todo:
            if (t_end and time.time() > t_end) or (max_issues and n >= max_issues):
                break
            if images_only and r["issue"] in done:
                continue
            try:
                res = fx(r, w, None if images_only else pool)
            except Blocked:
                raise
            except Exception as e:                       # one malformed item must not end the job
                log(site, f"{r['issue']}: skipped ({type(e).__name__}: {str(e)[:200]})"); continue
            if res is None:
                log(site, f"{r['issue']}: item missing (HTTP {_code[0]}), skipped"); continue
            n += 1
            if images_only:
                with open(raw_list, "a") as fh:
                    fh.write(json.dumps({"issue": r["issue"], "row": r, "meta": res[0],
                                         "pages": [list(p[:5]) for p in res[1]]}) + "\n")
                if sum(1 for _ in open(raw_list)) >= shard_size:
                    n_shards = ship_raw(site, w, n_shards, upload=upload)
            else:
                pend.append((r, res[0], res[1]))
                drain()
            if n % 20 == 0:
                log(site, f"{n} issues this run, {(_nreq[0] - n0) / n:.2f} requests and {(time.time() - t0) / n:.1f} s "
                          f"an issue ({_treq[0] / max(_nreq[0], 1):.1f} s a request in transfer)")
    except Blocked as e:
        log(site, f"STOPPED: {e}")
        rc = 75
    drain(all_=True)
    pool.shutdown()
    if images_only:
        ship_raw(site, w, n_shards, final=True, upload=upload)
    else:
        ship(site, w, n_shards, final=True, upload=upload)
    log(site, f"fetch: {n} issues this run, {(_nreq[0] - n0) / max(n, 1):.2f} requests an issue, "
              f"{(time.time() - t0) / max(n, 1):.1f} s an issue")
    if rc:
        sys.exit(rc)


_upload = [None]


def ship(site, w, n_shards, final=False, upload=True):
    """Pack pending issues into one shard and upload it (one HF commit, background thread) to the site's repo."""
    local_done = w / "issues.jsonl"
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    if not local_done.exists() or local_done.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(local_done)]
    shard = f"{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}"
    out = pack(w, recs, shard)
    held = w / f"{shard}.issues.jsonl"
    local_done.rename(held)
    if not upload:
        log(site, f"shard {shard}: {len(recs)} issues kept locally in {out}")
        return n_shards + 1
    commit_async(site, out, shard, len(recs), held, final=final)
    return n_shards + 1


def pack(w, recs, shard):
    """The shard's files (finish() records) under w/shards/<shard>/: page_images/ (tar of the kept pages + manifest),
    ocr/, regions/, done/. The kept images are moved out of w/images into the tar."""
    out = w / "shards" / shard
    out.mkdir(parents=True, exist_ok=True)
    man = "".join(json.dumps(r["manifest"]) + "\n" for r in recs).encode()
    files = {f"page_images/{shard}.manifest.jsonl": man,
             f"ocr/{shard}.jsonl.gz": gzip.compress("".join(json.dumps(o, ensure_ascii=False) + "\n" for r in recs
                                                            for o in r["ocr"]).encode()),
             f"regions/{shard}.jsonl.gz": gzip.compress("".join(json.dumps(r["regions"]) + "\n" for r in recs).encode()),
             f"done/{shard}.txt": "".join(r["issue"] + "\n" for r in recs).encode()}
    for k, v in files.items():
        (out / k).parent.mkdir(parents=True, exist_ok=True)
        (out / k).write_bytes(v)
    if any(r["manifest"]["pages"] for r in recs):
        tp = out / f"page_images/{shard}.tar"
        with tarfile.open(tp, "w") as t:
            ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(man); t.addfile(ti, io.BytesIO(man))
            for r in recs:
                for p in r["manifest"]["pages"]:
                    t.add(w / "images" / p["file"], arcname=p["file"])
        for r in recs:
            for p in r["manifest"]["pages"]:
                (w / "images" / p["file"]).unlink(missing_ok=True)
    return out


def commit_async(site, out, shard, n_issues, held=None, deletes=(), final=False, what="shard"):
    """Upload every file under out to portal/<site>/ (and delete `deletes`, repo paths) in ONE Hugging Face commit, in
    a background thread (the previous one is joined first; final: wait for this one). Retries with backoff (HF allows
    128 commits an hour a repo)."""
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    repo = SITES[site]["repo"]
    from huggingface_hub import HfApi, CommitOperationAdd, CommitOperationDelete
    adds = [CommitOperationAdd(f"portal/{site}/{p.relative_to(out)}", str(p)) for p in sorted(out.rglob("*"))
            if p.is_file()]

    def up():
        for k in range(6):
            try:
                api = HfApi()
                # (only files still there: a shard OCR'd twice by a race must not fail on a missing raw file)
                ops = adds + [CommitOperationDelete(d) for d in deletes
                              if api.file_exists(repo, d, repo_type="dataset")]
                api.create_commit(repo, repo_type="dataset", operations=ops,
                                      commit_message=f"portal/{site}: {what} {shard} ({n_issues} issues)")
                break
            except Exception as e:
                log(site, f"upload of {shard} failed ({str(e)[:300]}); retry"); time.sleep(60 * 2 ** k)
        else:
            log(site, f"upload of {shard} failed 6 times; kept in {out}"); return
        shutil.rmtree(out, ignore_errors=True)
        if held:
            held.unlink(missing_ok=True)
        log(site, f"shipped {what} {shard} to {repo}: {n_issues} issues")
    th = threading.Thread(target=up); th.start(); _upload[0] = th
    if final:
        th.join(); _upload[0] = None


def ship_raw(site, w, n_shards, final=False, upload=True):
    """Image-only shard (fetch --images-only): portal/<site>/raw/<shard>.tar (index.jsonl first, then every fetched
    page image) + raw/<shard>.jsonl (the index: issue, sample row, n_pages, [page_seq, W, H, file, src_url]); one
    commit, uploaded in the background while the fetch goes on."""
    raw_list = w / "raw.jsonl"
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    if not raw_list.exists() or raw_list.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(raw_list)]
    shard = f"{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}"
    out = w / "shards" / shard / RAW
    out.mkdir(parents=True, exist_ok=True)
    idx = raw_list.read_bytes()
    (out / f"{shard}.jsonl").write_bytes(idx)
    with tarfile.open(out / f"{shard}.tar", "w") as t:
        ti = tarfile.TarInfo("index.jsonl"); ti.size = len(idx); t.addfile(ti, io.BytesIO(idx))
        for r in recs:
            for p in r["pages"]:
                if p[3]:
                    t.add(w / "images" / p[3], arcname=p[3])
    for r in recs:
        for p in r["pages"]:
            if p[3]:
                (w / "images" / p[3]).unlink(missing_ok=True)
    held = w / f"{shard}.raw.jsonl"
    raw_list.rename(held)
    if not upload:
        log(site, f"raw shard {shard}: {len(recs)} issues kept locally in {out}")
        return n_shards + 1
    commit_async(site, out.parent, shard, len(recs), held, final=final, what="raw shard")
    return n_shards + 1


# ---------------------------------------------------------------- ocr (ga_ocr workflow: image-only shards -> OCR)
def ocr_pending(site):
    """Raw shards on HF not yet OCR'd (no done/<shard>.txt), oldest first, with their page counts unknown."""
    raw = {Path(p).name[:-len(".jsonl")] for p in hf_list(site, RAW, ".jsonl")}
    done = {Path(p).name[:-len(".txt")] for p in hf_list(site, "done", ".txt")}
    return sorted(raw - done)


def ocr_plan(site, max_jobs, per_job):
    """GitHub Actions matrix for ga_ocr.yml: the pending raw shards, round-robin, at most per_job a job (oldest first);
    no job when nothing is pending. Prints {"include": [{"job": k, "shards": "a b"}]}, and the count to stderr."""
    pend = ocr_pending(site)[:max_jobs * per_job]
    n = min(max_jobs, -(-len(pend) // per_job)) if pend else 0
    jobs = [{"job": k, "shards": " ".join(pend[k::n])} for k in range(n)]
    print(json.dumps({"include": jobs}))
    print(f"{len(ocr_pending(site)) if pend else 0} raw shards pending; {len(pend)} in {n} jobs", file=sys.stderr)


def ocr_purge(site, dry=False):
    """Free the storage of raw tars already OCR'd: their commit deleted them from the tree, but Git LFS keeps the
    blobs for the history. Permanently deletes the LFS objects of portal/<site>/raw/<shard>.tar ONLY when
    done/<shard>.txt exists and the tar is no longer in the tree (nothing else is ever touched)."""
    from huggingface_hub import HfApi
    api, repo = HfApi(), SITES[site]["repo"]
    pre = f"portal/{site}/{RAW}/"
    done = {Path(p).name[:-len(".txt")] for p in hf_list(site, "done", ".txt")}
    live = set(hf_list(site, RAW, ".tar"))
    gone = [f for f in api.list_lfs_files(repo, repo_type="dataset")
            if (f.filename or "").startswith(pre) and f.filename.endswith(".tar") and f.filename not in live
            and Path(f.filename).name[:-len(".tar")] in done]
    log(site, f"ocr-purge: {len(gone)} OCR'd raw tars to delete from LFS ({sum(f.size for f in gone) / 1e9:.2f} GB)"
              + (" (dry run)" if dry else ""))
    if dry:
        return
    def rm(part):
        try:
            api.permanently_delete_lfs_files(repo, part, repo_type="dataset")
            return True
        except Exception as e:
            log(site, f"ocr-purge: {len(part)} not deleted ({str(e)[:200]})")
            return False
    bad = 0
    for i in range(0, len(gone), 10):           # small batches; one at a time if a batch fails (a 500 once)
        part = gone[i:i + 10]
        if not rm(part):
            bad += sum(1 for f in part if not rm([f]))
    log(site, f"ocr-purge: done, {bad} left for the next run")


def ocr(site, shards, hours, local=None, upload=True):
    """OCR image-only shards (tesseract on every page, one process per CPU) -> regions (prelocate) -> the usual shard
    files under the same shard name, uploaded in one commit per shard that also deletes the raw files. local: read
    raw/<shard>.{tar,jsonl} from this folder instead of HF (and keep outputs with upload=False)."""
    import prelocate  # noqa
    from huggingface_hub import hf_hub_download
    t_end = time.time() + hours * 3600 if hours else None
    w = ROOT / "work" / "portal" / site / "ocr"
    (w / "images").mkdir(parents=True, exist_ok=True)
    repo = SITES[site]["repo"]
    done = {Path(p).name[:-len(".txt")] for p in hf_list(site, "done", ".txt")} if upload else set()
    pool = cf.ThreadPoolExecutor(max(1, os.cpu_count() or 2))
    s_page = 16.0                        # wall seconds a page, all CPUs busy (4-CPU runner: ~15)
    from huggingface_hub import HfApi
    for sh in shards:
        try:
            if upload and HfApi().file_exists(repo, f"portal/{site}/done/{sh}.txt", repo_type="dataset"):
                done.add(sh)
        except Exception:
            pass
        if sh in done:
            log(site, f"ocr {sh}: already done"); continue
        try:
            if local:
                idx_p, tar_p = Path(local) / RAW / f"{sh}.jsonl", Path(local) / RAW / f"{sh}.tar"
            else:
                idx_p = Path(hf_hub_download(repo, f"portal/{site}/{RAW}/{sh}.jsonl", repo_type="dataset",
                                             local_dir=str(w / "dl")))
            raws = [json.loads(l) for l in open(idx_p) if l.strip()]
        except Exception as e:
            log(site, f"ocr {sh}: index not loaded ({e})"); continue
        npg = sum(1 for r in raws for p in r["pages"] if p[3])
        if t_end and time.time() + 1.15 * npg * s_page + 300 > t_end:
            log(site, f"ocr {sh}: {npg} pages would not fit the time left; left for the next run"); break
        t0 = time.time()
        if not local:
            tar_p = Path(hf_hub_download(repo, f"portal/{site}/{RAW}/{sh}.tar", repo_type="dataset",
                                         local_dir=str(w / "dl")))
        with tarfile.open(tar_p) as t:
            for m in t.getmembers():
                if m.isfile() and m.name.endswith(".jpg") and "/" not in m.name:
                    with t.extractfile(m) as fh, open(w / "images" / m.name, "wb") as g:
                        shutil.copyfileobj(fh, g)
        if not local:
            tar_p.unlink(missing_ok=True)
        jobs = []
        for x in raws:
            pages = [(s, W, H, fn, src, pool.submit(tesseract_words, w / "images" / fn) if fn else None)
                     for s, W, H, fn, src in x["pages"]]
            jobs.append((x, pages))
        recs = [finish(site, x["row"], x["meta"], pages, w, prelocate) for x, pages in jobs]
        out = pack(w, recs, sh)
        for f in (w / "images").glob("*.jpg"):          # (finish() and pack() took them all; one shard at a time)
            f.unlink(missing_ok=True)
        dt = time.time() - t0
        s_page = dt / max(npg, 1)
        n_reg = sum(1 for r in recs if r["regions"]["regions"])
        log(site, f"ocr {sh}: {len(recs)} issues, {npg} pages in {dt / 60:.1f} min ({dt / max(npg, 1):.1f} s a page); "
                  f"{n_reg} issues with a candidate region")
        if upload:
            commit_async(site, out, sh, len(recs), deletes=[f"portal/{site}/{RAW}/{sh}.tar",
                                                            f"portal/{site}/{RAW}/{sh}.jsonl"], what="OCR'd shard")
        else:
            log(site, f"ocr {sh}: kept locally in {out}")
    pool.shutdown()
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    shutil.rmtree(w / "dl", ignore_errors=True)


# ---------------------------------------------------------------- screen (local-market hit rates)
COM_RX = re.compile(r"\b(wheat|corn|oats|cotton|butter|eggs|hogs|cattle|potatoes|lard|flour|hay|chickens|hens|bacon|"
                    r"rye|barley|seed|hides|wool|steers|cows|apples|onions|beans|sugar|coffee|meal|bran|turkeys|ducks|"
                    r"geese|cream|milk|calves|sheep|cheese|molasses|pork|beef|hams|poultry)\b", re.I)


def strong(x):
    """reading_stage.strong: non-distant, hint names >= 2 commodities with >= 4 digits."""
    h = x.get("ocr_hint", "")
    return (not x.get("distant_hint") and len({m.group(1).lower() for m in COM_RX.finditer(h)}) >= 2
            and len(re.findall(r"\d", h)) >= 4)


def screen(site, local=None):
    """Hit rates from the shards on HF (or a local shard folder): issues with a non-distant candidate ("local") and
    with a strong one, by decade."""
    recs, mans = [], {}
    if local:
        for p in Path(local).rglob("regions/*.jsonl.gz"):
            recs += [json.loads(l) for l in gzip.open(p, "rt")]
        for p in Path(local).rglob("page_images/*.manifest.jsonl"):
            mans.update({m["issue"]: m for m in map(json.loads, open(p))})
    else:
        from huggingface_hub import HfApi, hf_hub_download
        repo = SITES[site]["repo"]
        for sub, into in (("regions", recs), ("page_images", None)):
            for f in HfApi().list_repo_tree(repo, path_in_repo=f"portal/{site}/{sub}", repo_type="dataset"):
                if f.path.endswith(".jsonl.gz") and sub == "regions":
                    recs += [json.loads(l) for l in gzip.open(hf_hub_download(repo, f.path, repo_type="dataset"), "rt")]
                elif f.path.endswith(".manifest.jsonl"):
                    mans.update({m["issue"]: m for m in map(json.loads, open(hf_hub_download(repo, f.path,
                                                                                               repo_type="dataset")))})
    c = collections.defaultdict(collections.Counter)
    for r in recs:
        d = r["issue"][-8:-5] + "0s"
        loc = [x for x in r["regions"] if not x.get("distant_hint")]
        for k in (d, "all"):
            c[k]["issues"] += 1
            c[k]["local"] += bool(loc)
            c[k]["strong"] += any(strong(x) for x in loc)
            c[k]["pages_kept"] += len((mans.get(r["issue"]) or {}).get("pages") or [])
    out = {k: dict(v, local_rate=round(v["local"] / v["issues"], 3), strong_rate=round(v["strong"] / v["issues"], 3))
           for k, v in sorted(c.items())}
    print(json.dumps({"site": site, "by_decade": out}, indent=1))
    return out


# ---------------------------------------------------------------- inventory report
def report(site):
    """Issues and papers of the inventory dated 1830-1922 and NOT on CA, by decade (and the CA / market-city share)."""
    c, papers, tot, seen = collections.Counter(), collections.defaultdict(set), collections.Counter(), set()
    with gzip.open(ROOT / "data" / "portal" / site / "inventory.tsv.gz", "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            d = r["date"]
            tot["issues"] += 1
            if not re.match(r"\d{4}-", d) or not (YEAR_MIN <= int(d[:4]) <= YEAR_MAX):
                continue
            tot["in_period"] += 1
            on = int(r["in_ca"] or 0) if site != "nj" else int(on_ca_by_title(r["title"], r["town"], r["state"]))
            if on:
                tot["in_period_on_ca"] += 1; continue
            if market_city(r["state"], r["town"]):
                tot["in_period_market_city"] += 1; continue
            k = d[:3] + "0s"
            paper = nj_paper(r) if site == "nj" else r["paper"]
            if site == "nj" and (paper, d) in seen:
                continue                    # the same issue scanned twice (Light / Dark)
            seen.add((paper, d))
            c[k] += 1; papers[k].add(paper); papers["all"].add(paper)
    out = {"site": site, "totals": dict(tot), "beyond_ca_issues": sum(c.values()), "beyond_ca_papers": len(papers["all"]),
           "by_decade": {k: {"issues": c[k], "papers": len(papers[k])} for k in sorted(c)}}
    print(json.dumps(out, indent=1))
    return out


# ---------------------------------------------------------------- titles for the reader
def cmd_titles(out=None):
    """data/portal/open_titles.tsv: one row per paper of the ga / ma samples (reading_stage.py's title lookup)."""
    import reading_stage as RS
    cols = ["title_id", "site", "lccn", "title", "town", "county", "state", "language", "issues", "in_ca"]
    rows = []
    for site in ("ga", "ma"):
        f = ROOT / "data" / "portal" / site / "sample.tsv.gz"
        if not f.exists():
            continue
        by = collections.defaultdict(list)
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                by[RS.unt_title_id(site, r["lccn"], r["title"], r["town"])].append(r)
        for tid, L in sorted(by.items()):
            mc = lambda k: (collections.Counter(r[k] for r in L if r[k]).most_common(1) or [("", 0)])[0][0]
            lang = mc("language").split(";")[0].strip()
            rows.append({"title_id": tid, "site": site, "lccn": L[0]["lccn"], "title": mc("title"), "town": mc("town"),
                         "county": mc("county"), "state": mc("state"), "language": lang, "issues": len(L),
                         "in_ca": max(int(r["in_ca"] or 0) for r in L)})
    p = Path(out or ROOT / "data" / "portal" / "open_titles.tsv")
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, delimiter="\t", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    print(f"{p}: {len(rows)} papers")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch", "screen", "titles", "report", "ocr", "ocr-plan",
                                    "ocr-purge"])
    ap.add_argument("--site", choices=list(SITES))
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=100)
    ap.add_argument("--max-issues", type=int, default=0)
    ap.add_argument("--local", help="fetch: work folder (with --no-upload: shards stay here); screen: read shards here")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--sample", help="fetch: read the issues from this sample file instead (a test subset)")
    ap.add_argument("--images-only", action="store_true",
                    help="fetch (ga): page images only, shipped as raw/ shards for the ga_ocr workflow (no OCR here)")
    ap.add_argument("--shards", default="", help="ocr: raw shard names (space or comma separated)")
    ap.add_argument("--max-jobs", type=int, default=20, help="ocr-plan: at most this many OCR jobs")
    ap.add_argument("--per-job", type=int, default=2, help="ocr-plan: raw shards a job")
    a = ap.parse_args()
    if a.cmd == "titles":
        return cmd_titles()
    if not a.site:
        ap.error("--site is required")
    if a.cmd == "inventory":
        try:
            sys.exit(0 if inventory(a.site, a.hours) else 3)
        except Blocked as e:
            log(a.site, f"inventory STOPPED: {e}"); sys.exit(75)
    elif a.cmd == "sample":
        sample(a.site)
    elif a.cmd == "report":
        report(a.site)
    elif a.cmd == "fetch":
        fetch(a.site, a.hours, a.shard_size, a.max_issues, a.local, not a.no_upload, a.sample, a.images_only)
    elif a.cmd == "ocr-plan":
        ocr_plan(a.site, a.max_jobs, a.per_job)
    elif a.cmd == "ocr-purge":
        ocr_purge(a.site, a.no_upload)
    elif a.cmd == "ocr":
        ocr(a.site, [x for x in re.split(r"[\s,]+", a.shards) if x], a.hours, a.local, not a.no_upload)
    else:
        screen(a.site, a.local)


if __name__ == "__main__":
    main()
