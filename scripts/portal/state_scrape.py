"""Scrape two open state newspaper portals to Hugging Face, politely and resumably, in the shard format of the UNT
scrape (scripts/portal/unt_scrape.py on claude/nebraska-sources: portal/<site>/{done,regions,ocr,page_images}/):
  fl = Florida Digital Newspaper Library, UF Digital Collections (JSON API api.patron.uflib.ufl.edu, files on
       ufdcimages.uflib.ufl.edu)
  sc = Historic Newspapers of South Carolina, University of South Carolina Libraries (historicnewspapers.sc.edu, an
       Open ONI / chronam site)

  python3 -I scripts/portal/state_scrape.py inventory --site fl   # -> data/portal/fl/inventory.tsv.gz, fl_titles.tsv
  python3 -I scripts/portal/state_scrape.py sample --site fl      # -> data/portal/fl/sample.tsv.gz (claim order)
  python3 -I scripts/portal/state_scrape.py fetch --site fl [--hours H] [--shard-size 200] [--max-issues N]
                                                                 [--local-ship DIR]   (write shards to DIR, no HF)

Self-contained (no import of unt_scrape.py, which lives on another branch); reads scripts/markets/prelocate.py (the
project's region finder) and, for the CA match and the town lookup, data/raw/ca_titles.csv and the GNIS gazetteer.

Access basis (notes/portal_fl_sc.md, checked 2026-12-13): one client, one request at a time over all of a site's hosts,
>= 3.2 s apart, User-Agent naming the project; stop (exit 75) on any 403/429 or challenge page, never get round one.
  fl: no robots.txt on api.patron / ufdcimages (404 / 502); ufdc.ufl.edu's robots.txt disallows only *.jp2 / *.dzi and a
      few paths, none used here. Items: "presumed to be in the public domain", UF claims no copyright interest.
  sc: robots.txt Crawl-delay 3; disallows /data/, /images/tiles/, /search/, *.pdf, *.txt, *.xml, *print, *thumbnail.jpg.
      Used: /newspapers.json, /lccn/<lccn>.json, /lccn/<lccn>/<date>/ed-<n>.json, .../seq-<n>/coordinates/ (word boxes,
      JSON) and .../seq-<n>.jp2 (allowed). No reuse statement beyond a USC copyright notice for the site; the papers
      are pre-1923 (public domain in the US).

inventory: every issue dated 1830-1922 of the site's newspaper titles (fl: Florida titles of the FDNL list only; the
  list also holds Caribbean and other papers), one row per issue (unt_scrape.py's columns + in_ca, src); titles table
  data/portal/<site>_titles.tsv (title id as reading_stage.py's, town, county, state, LCCN, coordinates, in_ca, issue
  counts). in_ca: sc by LCCN in data/raw/ca_titles.csv; fl has no LCCNs, so by normalized title + town against CA's
  Florida titles (the CA LCCN is then kept). Responses are cached under work/portal/<site>/inv_cache/ (resumable).
sample: one issue per paper per month, layers as unt_scrape.py: 1 one issue per paper-year (October, else April, July,
  January, else the first month), 2 quarterly, 3 the other months; papers not in CA first within a layer, then by date.
fetch: per issue
  fl: ONE request, the issue PDF (<bibid>_<vid>.pdf: page images + a word-level text layer); pdftotext -bbox -> words ->
      minimal ALTO -> prelocate.page_regions; pages with a candidate region (or without a text layer) rendered from
      the PDF to a grey JPEG ~2,700 px wide. No PDF: the page JPEGs (00001.jpg ...) of the downloads list, no OCR.
  sc: the issue JSON, each page's word coordinates (/coordinates/ JSON: word -> boxes), and the JP2 of pages with a
      candidate region (or without coordinates), converted to a grey JPEG ~2,700 px wide.
  Shards (HF captgouda24/newspaper-ads-data, public): portal/<site>/page_images/<shard>.tar (+ .manifest.jsonl),
  ocr/<shard>.jsonl.gz, regions/<shard>.jsonl.gz, done/<shard>.txt -- the same schema as portal/tx/.
Issue ids: P<site>_<key>_<YYYYMMDD>; key fl "<bibid>_<vid>" (Pfl_UF00087347_00315_18890101), sc "<lccn>e<ed>"
(Psc_sn92065673e1_18771011).
"""
import argparse, collections, csv, gzip, hashlib, html, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
import threading, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, HERE)
ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
FL_API, FL_FILES = "https://api.patron.uflib.ufl.edu", "https://ufdcimages.uflib.ufl.edu"
SC_BASE = "https://historicnewspapers.sc.edu"
SITES = {"fl": {"state": "Florida", "abbr": "FL", "source": "https://ufdc.ufl.edu", "host": "ufdc.ufl.edu",
                "partner": "University of Florida George A. Smathers Libraries (Florida Digital Newspaper Library)"},
         "sc": {"state": "South Carolina", "abbr": "SC", "source": SC_BASE, "host": "historicnewspapers.sc.edu",
                "partner": "University of South Carolina Libraries (Historic Newspapers of South Carolina)"}}
YEAR_MIN, YEAR_MAX = 1830, 1922     # inventory and sample (owner 2026-12-13: pre-1870 years as a before-period)
PACE = 3.2                          # s between requests, whatever the host (sc robots: Crawl-delay 3)
IMG_WIDTH = 2700                    # stored page JPEG width (UNT serves ~2,000 px; SC JP2s are ~8,000 px)
DEAD_AFTER = 3                      # issues in a row whose first request fails (not 404) -> stop as refused (exit 75)
CHALLENGE = (b"challenge-platform", b"altcha", b"validating your request", b"turnstile", b"cf-chl", b"just a moment")
FIELDS = ["ark", "date", "serial", "lccn", "state", "county", "town", "pub_place", "pages", "language", "rights",
          "access", "partner", "in_ca", "src"]
TITLE_COLS = ["title_id", "site", "lccn", "title", "town", "county", "state", "language", "lat", "lon", "first_issue",
              "last_issue", "issues", "issues_1870_1922", "in_ca", "ca_lccn", "source_id", "pub_place"]
_last, _code, _nreq = [0.0], [""], [0]


class Blocked(Exception):
    pass


def log(site, msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    d = ROOT / "work" / "portal" / site
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "log.txt", "a") as f:
        f.write(line + "\n")


def is_challenge(body):
    head = body[:5000].lower()
    html_page = head.lstrip()[:14] == b"<!doctype html" or head.lstrip()[:5] == b"<html"
    return b"captcha" in head or (html_page and any(c in head for c in CHALLENGE))


def get(url, tries=4, max_time=300, to_file=None):
    """One request at a time, >= PACE s apart (start to start). 200 -> body (or True when written to to_file);
    404 -> None; 403/429/challenge page -> Blocked; other failures retried with back-off, then None."""
    for k in range(tries):
        dt = PACE - (time.time() - _last[0])
        if dt > 0:
            time.sleep(dt)
        _last[0] = time.time()
        _nreq[0] += 1
        cmd = ["curl", "-sL", "--max-time", str(max_time), "-A", UA, "-w", "\n%{http_code}", url]
        if to_file:
            cmd = ["curl", "-sL", "--max-time", str(max_time), "-A", UA, "-o", str(to_file), "-w", "%{http_code}", url]
        r = subprocess.run(cmd, capture_output=True)
        if to_file:
            body, code = b"", r.stdout.strip()[-3:]
        else:
            body, _, code = r.stdout.rpartition(b"\n")
        _code[0] = code.decode(errors="replace")
        if r.returncode == 0 and code == b"200":
            if to_file:
                with open(to_file, "rb") as fh:
                    if is_challenge(fh.read(5000)):
                        raise Blocked(f"challenge page at {url}")
                return True
            if body:
                if is_challenge(body):
                    raise Blocked(f"challenge page at {url}")
                return body
        if code in (b"403", b"429"):
            raise Blocked(f"HTTP {code.decode()} at {url}")
        if code == b"404":
            return None
        time.sleep(15 * 2 ** k)
    return None


def get_json(url, **kw):
    b = get(url, **kw)
    return json.loads(b) if b else None


# ---------------------------------------------------------------- names and places
def norm_title(t):
    """CA-style title -> key: no "(Place, St.) 1890-1922" tail, no leading article, letters and digits only."""
    t = re.sub(r"\s*\(.*$", "", t or "").lower()
    t = re.sub(r"^(the|la|el|der|die)\s+", "", t.strip())
    return re.sub(r"[^a-z0-9]", "", t)


def gkey(name):
    name = re.sub(r"^\s*(st|ste)\.?\s+", "saint ", (name or "").lower())
    return re.sub(r"[^a-z]", "", name)


_GAZ = {}


def gazetteer(abbr):
    if abbr not in _GAZ:
        g = collections.defaultdict(list)
        f = ROOT / "data" / "national" / "gazetteer_gnis_us.csv.gz"
        if f.exists():
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["state"] == abbr:
                        g[gkey(r["name"])].append(r)
        _GAZ[abbr] = g
    return _GAZ[abbr]


def fl_town(place, gz=None):
    """Town of a UF PlaceOfPublication ("DeLand Volusia Co. Fla", "Key West, Fla.", "Fernandina [Fla.]",
    "Jacksonville, FL"): the longest run of leading words (<= 3) that is a Florida GNIS place, else the first part
    before a comma / bracket / "Co." with the state words dropped."""
    p = re.sub(r"[\[\]]", " ", place or "")
    p = re.sub(r"\b(Fla|Florida|FL|Fl)\b\.?", " ", p)
    first = re.split(r",|;|:|\bCo\b\.?|\bCounty\b", p)[0].strip(" .")
    words = re.findall(r"[A-Za-z.'-]+", first)
    gz = gz if gz is not None else gazetteer("FL")
    for n in range(min(3, len(words)), 0, -1):
        c = gz.get(gkey(" ".join(words[:n])))
        if c:
            return c[0]["name"]
    return " ".join(words)


def ca_index(state):
    """{norm title: [(lccn, city)]} and the LCCN set of Chronicling America's titles (data/raw/ca_titles.csv)."""
    by, lccns = collections.defaultdict(list), set()
    with open(ROOT / "data" / "raw" / "ca_titles.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            lccns.add(r["lccn"].strip().lower())
            if r["state"] == state:
                by[norm_title(r["title"])].append((r["lccn"], r["city"]))
    return by, lccns


def ca_match(by, title, town):
    """CA LCCN of a title without an LCCN: same normalized title and same town (or no town on our side)."""
    for lccn, city in by.get(norm_title(title), []):
        if not town or gkey(city) == gkey(town) or gkey(town).startswith(gkey(city)) or gkey(city).startswith(gkey(town)):
            return lccn
    return ""


def title_id(site, lccn, serial="", town=""):
    """reading_stage.py's unt_title_id: site + LCCN, else site + "x" + 10 hex of SHA-1("<serial>|<town>")."""
    l = re.sub(r"[^a-z0-9]", "", (lccn or "").lower())
    if l:
        return site + l
    return site + "x" + hashlib.sha1(f"{serial or ''}|{town or ''}".encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- inventory
def cached(site, key, url):
    d = ROOT / "work" / "portal" / site / "inv_cache"
    d.mkdir(parents=True, exist_ok=True)
    f = d / (re.sub(r"[^A-Za-z0-9_.-]", "_", key) + ".json")
    if f.exists():
        return json.loads(f.read_text())
    v = get_json(url, max_time=600)
    if v is not None:
        f.write_text(json.dumps(v))
    return v


MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december"])}


def fl_dates(tree):
    """[(vid, YYYY-MM-DD or "")] of a /serialhierarchy answer (year -> month -> {vid, text "January 1, 1889"})."""
    out = []

    def walk(n, keys):
        if isinstance(n, list):
            for x in n:
                walk(x, keys)
        elif isinstance(n, dict):
            if "vid" in n:
                out.append((n["vid"], parse_date(n.get("text", ""), keys)))
            for k in ("values", "children"):
                if isinstance(n.get(k), list):
                    walk(n[k], keys + [str(n.get("key", ""))])
    walk(tree, [])
    return out


def parse_date(text, keys=()):
    m = re.search(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", text or "")
    if m and m.group(1).lower() in MONTHS:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
    m = re.search(r"(\d{4})-(\d\d)-(\d\d)", text or "")
    if m:
        return m.group(0)
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", text or "")
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return ""


def in_window(d):
    return bool(re.match(r"\d{4}-\d\d-\d\d$", d or "")) and YEAR_MIN <= int(d[:4]) <= YEAR_MAX


FL_BOX = (24.3, 31.1, -87.7, -79.8)       # lat min/max, lon min/max


def is_florida(place, coords):
    if re.search(r"\bFla\b|Florida|,\s*FL\b|\bFl\.", place or ""):
        return True
    if place:
        return False
    for c in coords or []:
        try:
            lat, lon = (float(x) for x in c.split(","))
        except ValueError:
            continue
        if FL_BOX[0] <= lat <= FL_BOX[1] and FL_BOX[2] <= lon <= FL_BOX[3]:
            return True
    return False


def inventory_fl():
    site, rows, titles, skipped = "fl", [], [], collections.Counter()
    by, _ = ca_index("Florida")
    gz = gazetteer("FL")
    lst = cached(site, "fdnl_titles_list", f"{FL_API}/fdnl_titles_list") or []
    for t in sorted(lst, key=lambda t: t["bibid"]):
        lo, hi = (t.get("min_date") or "")[:4], (t.get("max_date") or "")[:4]
        if lo and hi and (hi < str(YEAR_MIN) or lo > str(YEAR_MAX)):
            skipped["outside 1830-1922 by the list's dates"] += 1
            continue
        b = t["bibid"]
        head = cached(site, f"vids_{b}", f"{FL_API}/all_vids_in_bibid?bibid={b}&size=1&start=0") or []
        h = head[0] if head else {}
        place = h.get("PlaceOfPublication") or ""
        if isinstance(place, list):
            place = "; ".join(map(str, place))
        if not is_florida(place, t.get("coordinates")):
            skipped["not Florida"] += 1
            continue
        tree = cached(site, f"tree_{b}", f"{FL_API}/serialhierarchy?bibid={b}") or []
        ds = fl_dates(tree)
        if not ds and t.get("vids_per_bibid") == 1:     # a one-issue title has no hierarchy: the list's date
            ds = [(t["vid"], t.get("min_date") or "")]
        win = [(v, d) for v, d in ds if in_window(d)]
        if not win:
            skipped["no issue dated 1830-1922"] += 1
            continue
        serial = t.get("title") or h.get("title") or ""
        town = fl_town(place, gz)
        county = t.get("county") or ""
        if not county:
            c = gz.get(gkey(town))
            county = c[0]["county"] if c else ""
        ca = ca_match(by, serial, town)
        lat, lon = (t.get("coordinates") or [","])[0].split(",")[:2] if t.get("coordinates") else ("", "")
        for v, d in win:
            rows.append(dict(ark=f"{b}_{v}", date=d, serial=serial, lccn=ca, state="Florida", county=county, town=town,
                             pub_place=place, pages="", language="eng", rights="presumed public domain (UF)",
                             access="public", partner=SITES[site]["partner"], in_ca=int(bool(ca)), src=f"{b}/{v}"))
        dates = sorted(d for _, d in win)
        titles.append(dict(title_id=title_id(site, ca, serial, town), site=site, lccn=ca, title=serial, town=town,
                           county=county, state="Florida", language="eng", lat=lat, lon=lon, first_issue=dates[0],
                           last_issue=dates[-1], issues=len(win),
                           issues_1870_1922=sum(1 for d in dates if d >= "1870"), in_ca=int(bool(ca)), ca_lccn=ca,
                           source_id=b, pub_place=place))
        skipped["undated vids (left out)"] += sum(1 for _, d in ds if not d)
    log(site, f"inventory: {len(titles)} Florida titles, {len(rows)} issues 1830-1922; not kept: {dict(skipped)}")
    return rows, titles


def inventory_sc():
    site, rows, titles, skipped = "sc", [], [], collections.Counter()
    _, lccns = ca_index("South Carolina")
    gz = gazetteer("SC")
    lst = (cached(site, "newspapers", f"{SC_BASE}/newspapers.json") or {}).get("newspapers", [])
    for t in sorted(lst, key=lambda t: t["lccn"]):
        l = t["lccn"]
        d = cached(site, f"title_{l}", f"{SC_BASE}/lccn/{l}.json")
        if not d:
            skipped["title JSON missing"] += 1
            continue
        pl = (d.get("place") or [""])[0].split("--")
        state = pl[0] if pl and pl[0] else "South Carolina"
        county, town = (pl[1] if len(pl) > 1 else ""), (pl[2] if len(pl) > 2 else "")
        if state != "South Carolina":
            skipped["not South Carolina"] += 1
            continue
        win = []
        for i in d.get("issues") or []:
            m = re.search(r"/lccn/([^/]+)/(\d{4}-\d\d-\d\d)/ed-(\d+)\.json", i.get("url", ""))
            dt = i.get("date_issued", "")
            if m and in_window(dt):
                win.append((dt, int(m.group(3))))
        if not win:
            skipped["no issue dated 1830-1922"] += 1
            continue
        in_ca = int(l.lower() in lccns)
        g = (gz.get(gkey(town)) or [{}])
        g = sorted(g, key=lambda r: (r.get("county") or "").lower() != county.lower())[0] if g[0] else {}
        for dt, ed in win:
            rows.append(dict(ark=f"{l}e{ed}", date=dt, serial=d.get("name", ""), lccn=l, state=state, county=county,
                             town=town, pub_place=d.get("place_of_publication", ""), pages="", language="eng",
                             rights="", access="public", partner=SITES[site]["partner"], in_ca=in_ca,
                             src=f"/lccn/{l}/{dt}/ed-{ed}"))
        dates = sorted(dt for dt, _ in win)
        titles.append(dict(title_id=title_id(site, l), site=site, lccn=l, title=d.get("name", ""), town=town,
                           county=county, state=state, language="eng", lat=g.get("lat", ""), lon=g.get("lon", ""),
                           first_issue=dates[0], last_issue=dates[-1], issues=len(win),
                           issues_1870_1922=sum(1 for x in dates if x >= "1870"), in_ca=in_ca,
                           ca_lccn=l if in_ca else "", source_id=l, pub_place=d.get("place_of_publication", "")))
    log(site, f"inventory: {len(titles)} titles, {len(rows)} issues 1830-1922; not kept: {dict(skipped)}")
    return rows, titles


def inventory(site):
    rows, titles = (inventory_fl if site == "fl" else inventory_sc)()
    rows.sort(key=lambda r: (r["src"].split("/")[0] if site == "fl" else r["lccn"], r["date"], r["ark"]))
    out = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows({k: str(v).replace("\t", " ").replace("\n", " ") for k, v in r.items()} for r in rows)
    with open(ROOT / "data" / "portal" / f"{site}_titles.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, TITLE_COLS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(titles, key=lambda t: t["title_id"]))
    log(site, f"inventory written: {out} ({len(rows)} issues), data/portal/{site}_titles.tsv ({len(titles)} titles)")


# ---------------------------------------------------------------- sample
def sample_rows(site, inv_rows):
    """Claim-ordered monthly sample (unt_scrape.py's rule, YEAR_MIN-YEAR_MAX)."""
    by = collections.defaultdict(list)
    for r in inv_rows:
        if not in_window(r["date"]) or r.get("access") not in ("", "public"):
            continue
        paper = r["lccn"] or f"{r['serial']}|{r['town']}"
        by[(paper, r["date"][:7])].append(r)
    picks, years = [], collections.defaultdict(set)
    for (paper, ym), L in by.items():
        L.sort(key=lambda r: (r["date"], r["ark"]))
        years[(paper, ym[:4])].add(ym[5:])
        picks.append((paper, ym, L[0]))
    yearly = {k: next((m for m in ("10", "04", "07", "01") if m in ms), min(ms)) for k, ms in years.items()}
    rows = []
    for paper, ym, r in picks:
        m = ym[5:]
        layer = 1 if yearly[(paper, ym[:4])] == m else 2 if m in ("01", "04", "07", "10") else 3
        rows.append(dict(r, paper=paper, layer=layer, in_ca=int(r.get("in_ca") or 0),
                         issue=f"P{site}_{r['ark']}_{r['date'].replace('-', '')}"))
    rows.sort(key=lambda r: (r["layer"], r["in_ca"], r["date"], r["paper"]))
    return rows


SAMPLE_COLS = ["issue", "layer", "paper"] + FIELDS


def sample(site):
    with gzip.open(ROOT / "data" / "portal" / site / "inventory.tsv.gz", "rt", encoding="utf-8") as f:
        rows = sample_rows(site, list(csv.DictReader(f, delimiter="\t")))
    out = ROOT / "data" / "portal" / site / "sample.tsv.gz"
    with gzip.open(out, "wt", encoding="utf-8") as f:
        w = csv.DictWriter(f, SAMPLE_COLS, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    c = collections.Counter((r["layer"], r["in_ca"]) for r in rows)
    log(site, f"sample: {len(rows)} issues; by (layer, in_ca): {dict(sorted(c.items()))}; "
              f"{len({r['paper'] for r in rows})} papers")


# ---------------------------------------------------------------- page text -> regions
def words_to_alto(words, W, H):
    """Group word boxes into lines (same row, close gaps) and write a minimal ALTO for locate.lines() (as unt_scrape)."""
    ws = sorted(words, key=lambda w: (w[2] + w[4] / 2, w[1]))
    lines = []
    for w in sorted(ws, key=lambda w: w[1]):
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


def bbox_pages(xhtml):
    """pdftotext -bbox output -> [(W, H, [[text, x, y, w, h]])] per page, in tenths of a PDF point (integers)."""
    pages = []
    for m in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', xhtml, re.S):
        ws = []
        for w in re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',
                             m.group(3), re.S):
            x0, y0, x1, y1 = (round(float(v) * 10) for v in w.groups()[:4])
            t = html.unescape(w.group(5)).strip()
            if t and x1 > x0 and y1 > y0:
                ws.append([t, x0, y0, x1 - x0, y1 - y0])
        pages.append((round(float(m.group(1)) * 10), round(float(m.group(2)) * 10), ws))
    return pages


def coords_words(d):
    """ONI /coordinates/ JSON ({"width", "height", "coords": {word: [[x, y, w, h], ...]}}) -> (W, H, words)."""
    ws = []
    for t, boxes in (d.get("coords") or {}).items():
        for b in boxes:
            try:
                x, y, w, h = (int(float(v)) for v in b[:4])
            except (TypeError, ValueError):
                continue
            if w > 0 and h > 0:
                ws.append([t, x, y, w, h])
    return int(float(d.get("width") or 0)), int(float(d.get("height") or 0)), ws


def regions_of(issue, s, lccn, words, W, H, work, prelocate):
    tmp = work / "page.xml"
    tmp.write_text(words_to_alto(words, W, H))
    p = {"page_id": f"{issue}_s{s:02d}", "page_seq": s, "lccn": lccn}
    try:
        return prelocate.page_regions(str(tmp), p, langs=None)
    except Exception as e:
        return {"page_seq": s, "ocr": True, "note": f"region finder failed: {e}"}, []


def to_jpeg(src, dst, width=IMG_WIDTH):
    """Any image Pillow reads (JP2, JPEG, PNG) -> grey JPEG at most `width` px wide (integer reduction). (w, h)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(src)
    k = max(1, -(-im.size[0] // width))
    if k > 1:
        im = im.reduce(k)
    im = im.convert("L")
    im.save(dst, "JPEG", quality=85, optimize=True)
    return im.size


def fl_path(bibid, vid):
    return "/".join([bibid[i:i + 2] for i in range(0, 10, 2)] + [vid])


def fl_downloads(dl):
    """The UFDC downloads answer as {ext: [file names]}: it is a dict for most items, but a plain list (of names, or
    of {"name"/"file"/"filename": ...} objects) for some (seen on Actions 2026-12-13); anything else -> {}."""
    if isinstance(dl, dict):
        return {k: v if isinstance(v, list) else [] for k, v in dl.items()}
    out = collections.defaultdict(list)
    for x in dl if isinstance(dl, list) else []:
        if isinstance(x, dict):
            x = x.get("name") or x.get("file") or x.get("filename") or x.get("url") or ""
        if isinstance(x, str) and "." in x:
            name = x.rsplit("/", 1)[-1]
            out[name.rsplit(".", 1)[-1].lower()].append(name)
    return dict(out)


def fetch_issue_fl(r, w, prelocate):
    bibid, vid = r["ark"].rsplit("_", 1)
    base = f"{FL_FILES}/{fl_path(bibid, vid)}"
    pdf = w / "issue.pdf"
    pdf.unlink(missing_ok=True)
    src_pdf = f"{base}/{bibid}_{vid}.pdf"
    ok = get(src_pdf, max_time=900, to_file=pdf)
    pages, regs, no_ocr, ocr_lines, imgs = {}, [], [], [], []
    (w / "images").mkdir(exist_ok=True)
    dl = None
    if not ok and _code[0] == "404":    # another PDF name (e.g. 1831011101.pdf), else the page JPEGs without OCR
        dl = fl_downloads(get_json(f"{FL_API}/{bibid}/{vid}/downloads"))
        other = [f for f in dl.get("pdf") or [] if re.match(r"^[\w.-]+\.pdf$", f)]
        if other:
            src_pdf = f"{base}/{other[0]}"
            ok = get(src_pdf, max_time=900, to_file=pdf)
            dl = None if ok else dl
    if not ok:
        if dl is None:
            return None
        n = len(dl.get("jp2") or []) or sum(1 for t in dl.get("txt") or [] if re.match(r"\d{5}\.txt$", t))
        if not n:
            _code[0] = "404"            # an item without files: missing, not a dead host
            return None
        for s in range(1, n + 1):
            pages[s] = {"page_seq": s, "ocr": False, "note": "no issue PDF on UFDC"}; no_ocr.append(s)
            f = w / "images" / f"{r['issue']}_s{s:02d}.jpg"
            raw = w / "page.raw"
            if get(f"{base}/{s:05d}.jpg", to_file=raw):
                W, H = to_jpeg(raw, f)
                imgs.append({"page_seq": s, "file": f.name, "width": W, "height": H, "bytes": f.stat().st_size,
                             "src_url": f"{base}/{s:05d}.jpg", "src_bytes": raw.stat().st_size, "regions": []})
            raw.unlink(missing_ok=True)
        return record("fl", r, pages, regs, no_ocr, ocr_lines, imgs, n, src_pdf=None)
    try:
        txt = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, timeout=600).stdout
        pp = bbox_pages(txt.decode("utf-8", "replace"))
    except Exception as e:
        log("fl", f"{r['issue']}: pdftotext failed ({e})")
        pp = []
    n = len(pp)
    if not n:
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", info)
        n = int(m.group(1)) if m else 0
        pp = [(0, 0, [])] * n
    if not n:
        pdf.unlink(missing_ok=True)
        return None
    for s, (W, H, words) in enumerate(pp, 1):
        if len(words) < 20:
            pages[s] = {"page_seq": s, "ocr": False, "note": "no text layer in the PDF"}; no_ocr.append(s)
            continue
        ocr_lines.append({"issue": r["issue"], "page_seq": s, "width": W, "height": H, "words": words})
        pg, rs = regions_of(r["issue"], s, r["lccn"], words, W, H, w, prelocate)
        pg["src_pdf_page"] = s
        pages[s] = pg; regs += rs
    want = sorted({x["page_seq"] for x in regs}) or sorted(no_ocr)
    for s in want:
        W0 = pp[s - 1][0] / 10 or 1800
        dpi = max(50, min(300, round(IMG_WIDTH / (W0 / 72))))
        stem = w / "page"
        try:
            subprocess.run(["pdftoppm", "-f", str(s), "-l", str(s), "-r", str(dpi), "-gray", "-jpeg", "-jpegopt",
                            "quality=85", "-singlefile", str(pdf), str(stem)], check=True, capture_output=True,
                           timeout=600)
        except Exception as e:
            log("fl", f"{r['issue']} p{s}: render failed ({e})")
            continue
        f = w / "images" / f"{r['issue']}_s{s:02d}.jpg"
        shutil.move(str(stem) + ".jpg", f)
        from PIL import Image
        W, H = Image.open(f).size
        imgs.append({"page_seq": s, "file": f.name, "width": W, "height": H, "bytes": f.stat().st_size,
                     "src_url": f"{src_pdf}#page={s}", "src_bytes": pdf.stat().st_size,
                     "regions": [x["box"] for x in regs if x["page_seq"] == s]})
    pdf.unlink(missing_ok=True)
    return record("fl", r, pages, regs, no_ocr, ocr_lines, imgs, n, src_pdf=src_pdf)


def fetch_issue_sc(r, w, prelocate):
    src = r["src"]
    iss = get_json(f"{SC_BASE}{src}.json")
    if not iss:
        return None
    seqs = sorted(int(p["sequence"]) for p in iss.get("pages") or [] if str(p.get("sequence", "")).isdigit())
    if not seqs:
        return None
    n = max(seqs)
    usual = [int(x) for x in (r.get("usual_pages") or "").split(",") if x.strip().isdigit() and int(x) in seqs]
    order = usual + [s for s in seqs if s not in usual]
    pages, regs, no_ocr, ocr_lines, skipped, imgs = {}, [], [], [], [], []
    for i, s in enumerate(order):
        if usual and i == len(usual) and any(not x.get("distant_hint") for x in regs):
            skipped = order[i:]
            break
        c = get_json(f"{SC_BASE}{src}/seq-{s}/coordinates/")
        W, H, words = coords_words(c or {})
        if len(words) < 20 or not W or not H:
            pages[s] = {"page_seq": s, "ocr": False, "note": "no word coordinates on the site"}; no_ocr.append(s)
            continue
        ocr_lines.append({"issue": r["issue"], "page_seq": s, "width": W, "height": H, "words": words})
        pg, rs = regions_of(r["issue"], s, r["lccn"], words, W, H, w, prelocate)
        pages[s] = pg; regs += rs
    want = sorted({x["page_seq"] for x in regs}) or sorted(no_ocr)
    (w / "images").mkdir(exist_ok=True)
    for s in want:
        raw = w / "page.jp2"
        url = f"{SC_BASE}{src}/seq-{s}.jp2"
        if not get(url, max_time=600, to_file=raw):
            continue
        f = w / "images" / f"{r['issue']}_s{s:02d}.jpg"
        try:
            W, H = to_jpeg(raw, f)
        except Exception as e:
            log("sc", f"{r['issue']} p{s}: JP2 not readable ({e})")
            continue
        imgs.append({"page_seq": s, "file": f.name, "width": W, "height": H, "bytes": f.stat().st_size,
                     "src_url": url, "src_bytes": raw.stat().st_size,
                     "regions": [x["box"] for x in regs if x["page_seq"] == s]})
        raw.unlink(missing_ok=True)
    rec = record("sc", r, pages, regs, no_ocr, ocr_lines, imgs, n, skipped=skipped)
    if usual:
        rec["regions"]["page_filter"] = {"usual_pages": usual, "skipped": sorted(skipped),
                                         "rule": "usual pages first; the rest skipped only when a usual page has a "
                                                 "non-distant candidate region"}
    return rec


def record(site, r, pages, regs, no_ocr, ocr_lines, imgs, n, skipped=(), src_pdf=None):
    reg = {"issue": r["issue"], "pages": [pages[s] for s in sorted(pages)], "regions": regs,
           "pages_without_ocr": sorted(no_ocr), "n_pages": n}
    man = {"issue": r["issue"], "rank": int(r["layer"]), "lccn": r["lccn"], "date": r["date"], "edition": 1,
           "n_pages": n, "ark": r["ark"], "serial": r["serial"], "town": r["town"], "county": r["county"],
           "state": r["state"], "in_ca": int(r.get("in_ca") or 0), "source": SITES[site]["source"],
           "host": SITES[site]["host"], "partner": SITES[site]["partner"],
           "note": "" if regs else "no candidate region", "pages_skipped": sorted(skipped), "pages": imgs}
    if site == "sc":
        m = re.search(r"e(\d+)$", r["ark"])
        man["edition"] = int(m.group(1)) if m else 1
    if src_pdf:
        man["src_pdf"] = src_pdf
    return {"issue": r["issue"], "ocr": ocr_lines, "regions": reg, "manifest": man}


# ---------------------------------------------------------------- shards
def hf_done(site):
    done, n = set(), 0
    try:
        from huggingface_hub import HfApi, hf_hub_download
        files = [f.path for f in HfApi().list_repo_tree(REPO, path_in_repo=f"portal/{site}/done", repo_type="dataset")
                 if f.path.endswith(".txt")]
        for f in files:
            done |= set(Path(hf_hub_download(REPO, f, repo_type="dataset")).read_text().split())
        n = len(files)
    except Exception as e:
        if "404" not in str(e) and "not found" not in str(e).lower():
            log(site, f"done lists on HF not read ({e})")
    return done, n


_upload = [None]


def ship(site, w, n_shards, final=False, local=None):
    """Pack the pending issues into a shard and upload it in one HF commit (background thread), as unt_scrape.ship;
    with `local`, write the shard's files under local/portal/<site>/ instead (tests, no HF)."""
    local_done = w / "issues.jsonl"
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    if not local_done.exists() or local_done.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(local_done)]
    shard = f"{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}"
    tp = w / f"{shard}.tar"
    man = "".join(json.dumps(r["manifest"]) + "\n" for r in recs).encode()
    with tarfile.open(tp, "w") as t:
        ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(man); t.addfile(ti, io.BytesIO(man))
        for r in recs:
            for p in r["manifest"]["pages"]:
                t.add(w / "images" / p["file"], arcname=p["file"])
    ocr = gzip.compress("".join(json.dumps(o, ensure_ascii=False) + "\n" for r in recs for o in r["ocr"]).encode())
    reg = gzip.compress("".join(json.dumps(r["regions"]) + "\n" for r in recs).encode())
    ids = "".join(r["issue"] + "\n" for r in recs).encode()
    for r in recs:
        for p in r["manifest"]["pages"]:
            (w / "images" / p["file"]).unlink(missing_ok=True)
    held = w / f"{shard}.issues.jsonl"
    local_done.rename(held)
    pre = f"portal/{site}/"
    files = {pre + f"page_images/{shard}.tar": tp, pre + f"page_images/{shard}.manifest.jsonl": man,
             pre + f"ocr/{shard}.jsonl.gz": ocr, pre + f"regions/{shard}.jsonl.gz": reg, pre + f"done/{shard}.txt": ids}
    n_img = sum(len(r["manifest"]["pages"]) for r in recs)
    for k in files:
        assert k.startswith(pre), k

    def up():
        if local:
            for k, v in files.items():
                d = Path(local) / k
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(v, d) if isinstance(v, Path) else d.write_bytes(v)
        else:
            from huggingface_hub import HfApi, CommitOperationAdd
            ops = [CommitOperationAdd(k, str(v) if isinstance(v, Path) else v) for k, v in files.items()]
            for k in range(5):
                try:
                    HfApi().create_commit(REPO, repo_type="dataset", operations=ops,
                                          commit_message=f"portal/{site}: shard {shard} ({len(recs)} issues)")
                    break
                except Exception as e:
                    log(site, f"upload of {shard} failed ({e}); retry")
                    time.sleep(60 * 2 ** k)
            else:
                log(site, f"upload of {shard} failed 5 times; keeping {tp.name} and {held.name}")
                return
        nb = tp.stat().st_size
        tp.unlink(); held.unlink()
        log(site, f"shipped {shard}{' (local)' if local else ''}: {len(recs)} issues, {n_img} images, {nb / 1e6:.0f} MB")
    th = threading.Thread(target=up)
    th.start()
    _upload[0] = th
    if final:
        th.join(); _upload[0] = None
    return n_shards + 1


def fetch_plan(site, done, weekly_on=False):
    with gzip.open(ROOT / "data" / "portal" / site / "sample.tsv.gz", "rt", encoding="utf-8") as f:
        sample_ = list(csv.DictReader(f, delimiter="\t"))
    if weekly_on:
        try:
            import weekly            # scripts/portal/weekly.py (branch claude/nebraska-sources)
            results = weekly.load_results(site)
            status = weekly.screen(sample_, results)
            with gzip.open(ROOT / "data" / "portal" / site / "inventory.tsv.gz", "rt", encoding="utf-8") as f:
                inv = list(csv.DictReader(f, delimiter="\t"))
            rows = weekly.weekly_rows(site, inv, sample_, results, status)
            return weekly.plan(sample_, rows, status, done | set(results))
        except ImportError:
            log(site, "weekly.py not here: the monthly sample only")
    return [("M", r) for r in sample_ if r["issue"] not in done]


def fetch(site, hours, shard_size, max_issues, weekly_on=False, local=None, only=None):
    import prelocate  # noqa  (read-only use of the project's region finder)
    t_end = time.time() + hours * 3600 if hours else None
    done, n_shards = (set(), 0) if local else hf_done(site)
    w = ROOT / "work" / "portal" / site / "fetch"
    w.mkdir(parents=True, exist_ok=True)
    local_done = w / "issues.jsonl"
    pending = [json.loads(l) for l in open(local_done)] if local_done.exists() else []
    done |= {p["issue"] for p in pending}
    todo = fetch_plan(site, done, weekly_on)
    if only:
        todo = [x for x in todo if only(x[1])]
    log(site, f"fetch: {len(done)} issues done, {len(todo)} to go, {n_shards} shards on HF")
    if not todo:
        (w.parent / "ALL_DONE").touch()
    fn = fetch_issue_fl if site == "fl" else fetch_issue_sc
    n, dead, stats = 0, 0, collections.Counter()
    for tier, r in todo:
        if (t_end and time.time() > t_end) or (max_issues and n >= max_issues):
            break
        n0, t0 = _nreq[0], time.time()
        try:
            rec = fn(r, w, prelocate)
        except Blocked as e:
            log(site, f"STOPPED: {e}")
            ship(site, w, n_shards, final=True, local=local)
            sys.exit(75)
        except Exception as e:      # one odd issue must not end the job and lose the unshipped ones
            log(site, f"{r['issue']}: skipped after an error ({type(e).__name__}: {str(e)[:200]})")
            stats["errors"] += 1
            if stats["errors"] >= 50:
                log(site, "STOPPED: 50 issues failed with errors this run")
                ship(site, w, n_shards, final=True, local=local)
                sys.exit(1)
            continue
        if rec is None:
            dead = dead + 1 if _code[0] != "404" else 0
            log(site, f"{r['issue']}: issue missing (HTTP {_code[0]}), skipped ({dead} in a row)")
            if dead >= DEAD_AFTER:
                log(site, f"STOPPED: {dead} issues in a row without an answer: host unreachable from here")
                ship(site, w, n_shards, final=True, local=local)
                sys.exit(75)
            continue
        dead = 0
        rec["manifest"]["requests"] = _nreq[0] - n0
        rec["manifest"]["tier"] = tier
        stats["n"] += 1; stats["req"] += _nreq[0] - n0; stats["s"] += time.time() - t0
        stats["hit"] += int(any(not x.get("distant_hint") for x in rec["regions"]["regions"]))
        with open(local_done, "a") as f:
            f.write(json.dumps(rec) + "\n")
        n += 1
        if n % 25 == 0:
            log(site, f"{n} issues: {stats['req'] / stats['n']:.2f} requests and {stats['s'] / stats['n']:.1f} s an "
                      f"issue, {stats['hit']} with a local candidate")
        if sum(1 for _ in open(local_done)) >= shard_size:
            n_shards = ship(site, w, n_shards, local=local)
    ship(site, w, n_shards, final=True, local=local)
    if stats["n"]:
        log(site, f"fetch: stopped after {n} issues this run; {stats['req'] / stats['n']:.2f} requests and "
                  f"{stats['s'] / stats['n']:.1f} s an issue; {stats['hit']} with a local (non-distant) candidate")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch"])
    ap.add_argument("--site", choices=list(SITES), required=True)
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=200)
    ap.add_argument("--max-issues", type=int, default=0)
    ap.add_argument("--weekly", action="store_true", help="weekly fill after screening (needs weekly.py)")
    ap.add_argument("--local-ship", help="write shards under this folder instead of uploading (tests)")
    ap.add_argument("--not-in-ca", action="store_true", help="only issues of papers not on Chronicling America")
    ap.add_argument("--min-year", type=int, default=0, help="only issues from this year on (tests)")
    a = ap.parse_args()
    try:
        if a.cmd == "inventory":
            inventory(a.site)
        elif a.cmd == "sample":
            sample(a.site)
        else:
            fetch(a.site, a.hours, a.shard_size, a.max_issues, a.weekly, a.local_ship,
                  lambda r: (not a.not_in_ca or r.get("in_ca") in ("0", 0, "")) and int(r["date"][:4]) >= a.min_year)
    except Blocked as e:
        log(a.site, f"STOPPED: {e}")
        sys.exit(75)


if __name__ == "__main__":
    main()
