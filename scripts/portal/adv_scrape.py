"""Scrape a monthly sample of the papers on Advantage Archives' older platform (*.advantage-preservation.com), every
state, to Hugging Face. The owner confirmed (2026-12-09) these sites may be scraped (and 2026-12-13: "Anything which we
can scrape not behind something preventing us, we scrape"); robots.txt there names only Twitterbot; no bot check. The
newer platform (*.historyarchives.online) sits behind Cloudflare Turnstile and is never requested.

  python3 -I scripts/portal/adv_inventory.py ...                # hosts + titles of every state (data/portal/adv/
                                                                #   hosts.csv, titles_all.tsv, title_years.tsv.gz)
  python3 -I scripts/portal/adv_scrape.py inventory              # Nebraska's 29 first hosts only (the 2026-12-09 list)
  python3 -I scripts/portal/adv_scrape.py sample                 # -> data/portal/adv/sample.tsv.gz (claim order)
  python3 -I scripts/portal/adv_scrape.py fetch [--hours H] [--shard-size 100] [--states IA,KS] [--hosts h1,h2]

All hosts are one server (all resolve to 20.9.56.175, IIS): one client, one request at a time, project User-Agent,
adaptive pace (>= 1 s between requests, idle >= the server's answer time after each, back-off on slow answers, 5xx and
429 with Retry-After honored; --min-pace 0 = the old fixed 3 s pace); stop on 403 or on 429/503 that persists.

How the platform serves pages (tested 2026-12-09):
  browse a month:  /search?t=<pubID>&i=t&bdd=<decade>&by=<year>&bm=<month>&bcn=<result page>   (10 page hits a page,
                   each a link /viewer/?...&fn=<title>_usa_<state>_<town>_<yyyymmdd>_<lang>_<page>&...)
  one page:        the viewer page's iframe names PubdateId=<n>; /viewer/GetPdfFile?<n> = that page as a PDF
                   (1-bit JBIG2 300 ppi + OCR text layer). PubdateIds of one issue's pages are consecutive; we read
                   the ids of the first and last page and fall back to one viewer request per page if they are not.
Sample (`sample`): Nebraska's rows are the 2026-12-09 sample as it was (titles with >= 100 pages and >= 50 pages a year,
1850-1922; their unit ids are in the done lists on HF). Every other state, from the inventory: newspaper titles
(adv_places.is_newspaper), every year up to 1922 (scripts/markets/years.py: no lower bound, the railroad study's before-periods) in which the
browse facets show >= MIN_YEAR_PAGES pages, one issue per title per month, the month's first issue; a title-year whose
title Chronicling America has (name match in the same town, adv_places.ca_match) with >= CA_YEAR_ISSUES issues that year
is left out (CA's own reader covers it). Titles whose page files are named scan_<from>_<to>_<n> (no town or issue date;
44 in Iowa) are left out until there is another way to date their issues. Claim order within a state: layer 1 one issue per title-year (October, else
April, July, January), 2 quarterly, 3 other months; within a layer, title-years whose town has no Chronicling America
issue that year first (gap). States in turn ("group"): Nebraska, Iowa, then the others by expected yield (gap
title-years with an Advantage newspaper, most first); `fetch` works through one group before the next.
Weekly fill (default; --no-weekly for the monthly sample alone): once a town-decade is open (scripts/portal/weekly.py
rules: a strong region or >= 2 issues with a non-distant candidate among its fetched monthly units), each of its
town-months gets a rest-of-month unit <unit>_rest for the town's title with the best hit rate: the month browsed in
full, every issue after the monthly one fetched with page targeting (the title's usual pages first, the others only if
no usual page shows a non-distant candidate). Order within a group: monthly units of undecided town-decades, open
ones' monthly units, rest-of-month units, empty ones' monthly units (weekly_plan).
Per issue: every page's PDF -> pdftotext -bbox-layout -> minimal ALTO -> scripts/markets/prelocate.page_regions;
keep the PDFs of pages with a candidate region (else all pages when the issue has no text layer).
HF (captgouda24/newspaper-ads-data): portal/adv/pages/<shard>.tar (manifest.jsonl + PDFs), portal/adv/ocr/<shard>.jsonl.gz
(words with boxes, every page), portal/adv/regions/<shard>.jsonl.gz, portal/adv/done/<shard>.txt (sample units done,
including empty months). Unit id: Padv_<host>_<pubID>_<YYYYMM>. ADV_SHIP_DIR=<folder>: shards are written there in the
same layout instead of uploaded (a local dry run; the done lists are still read from HF). Manifest lines carry the paper's state, town and county.
Where shards go (ship_repo): the project's own token (GitHub Actions; ADV_SHIP_REPO=captgouda24/newspaper-ads-data, or
a token of the captgouda24 account) uploads straight to captgouda24/newspaper-ads-data. A volunteer's token uploads to
the volunteer's OWN public dataset, <their HF user>/newspaper-scans-shards (ADV_SHIP_REPO=<user>/<name> picks another
of their own), in the same layout; the adv_fetch done record names repo, path and sha256 of every file, and
scripts/portal/adv_mirror.py (GitHub Actions, the project's token) checks the sha256 and copies them into
captgouda24/newspaper-ads-data. Volunteers never get write access to a captgouda24 repository.
"""
import argparse, collections, csv, gzip, html, io, json, os, re, subprocess, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, HERE)
import unt_scrape as U  # noqa: E402  (get(), pacing, Blocked)

U.UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"

ROOT = Path(HERE).parents[1]
REPO = U.REPO
NEB = ROOT / "output" / "analysis_panel" / "nebraska"
D = ROOT / "data" / "portal" / "adv"
W = ROOT / "work" / "portal" / "adv"
U.PACE = 3.0        # fixed pace (--min-pace 0); the default is adaptive pacing from MIN_PACE (unt_scrape.AdaptivePace)
MIN_PACE = 1.0      # `fetch` (one client, by hand only): at most 1 request/s to the one server behind all hosts. The
                    # Actions job and volunteers use fetch-block (adv_fetch): fixed BLOCK_PACE 3 s, at most queue.py
                    # ADV_FETCH_CAP = 5 clients, ~1.7 requests/s in all (owner, 2026-12-13)
SLOW = 5.0          # an answer slower than this (s) raises the pace (answers were 0.4-1.1 s from here, 2026-12-12)
GAP = 0.2       # max gap (x line height) between fragments of one letter-spaced word
import adv_inventory as _AI  # noqa: E402
Y_LO, Y_HI = _AI.Y_LO, _AI.Y_HI     # sample years outside Nebraska's first sample: scripts/markets/years.py (no lower
                                    # bound: the railroad study's before-periods; Nebraska's 2026-12-09 rows: 1850-1922)
MIN_YEAR_PAGES = 40         # a title-year with fewer pages (browse facets) is not sampled (a few stray issues)
CA_YEAR_ISSUES = 12         # a title-year Chronicling America has with >= this many issues is left to CA's reader
FIRST_GROUPS = ["Nebraska", "Iowa"]     # then the other states by expected yield


def log(msg):
    U.log("adv", msg)


def hosts():
    """Nebraska's first 29 hosts (the 2026-12-09 inventory). Every state: data/portal/adv/hosts.csv (adv_inventory.py)."""
    with open(NEB / "nebraska_digitized_newspapers.csv") as f:
        return sorted({r["host"] for r in csv.DictReader(f) if r["host"].endswith("advantage-preservation.com")})


# ---------------------------------------------------------------- inventory
def inventory():
    D.mkdir(parents=True, exist_ok=True)
    rows = []
    for h in hosts():
        body = U.get(f"https://{h}/")
        if not body:
            log(f"{h}: home page failed"); continue
        s = body.decode("utf-8", "replace")
        seen = set()
        found = []
        for m in re.finditer(r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
                             r"<label[^>]*>([\d,]+)&nbsp;Pages<br />(\d{4})-(\d{4})", s):
            found.append((m.group(1), m.group(2), m.group(4), m.group(5), m.group(3)))
        for m in re.finditer(r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
                             r"<span>\s*&#40;(\d{4})-(\d{4})&#41;\s*&nbsp;\s*([\d,]+)\s*Pages", s):
            found.append(m.groups())
        for name, pid, y0, y1, pages in found:
            if pid in seen:
                continue
            seen.add(pid)
            rows.append(dict(host=h, pub_id=pid, title=html.unescape(name).replace("\\'", "'"), y0=y0, y1=y1,
                             pages=pages.replace(",", "")))
        log(f"{h}: {len(seen)} titles")
    with open(D / "titles.tsv", "w") as f:
        w = csv.DictWriter(f, ["host", "pub_id", "title", "y0", "y1", "pages"], delimiter="\t")
        w.writeheader(); w.writerows(rows)
    log(f"inventory: {len(rows)} titles on {len(hosts())} hosts")


# ---------------------------------------------------------------- sample
def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def sample_nebraska():
    neb = {}
    with open(NEB / "nebraska_digitized_newspapers.csv") as f:
        for r in csv.DictReader(f):
            neb.setdefault((r["host"], norm(r["title"])), r["town"])
    gap = set()
    with open(NEB / "gap_town_years.csv") as f:
        for r in csv.DictReader(f):
            gap.add((r["town"], int(r["year"])))
    """The 2026-12-09 Nebraska sample (needs output/analysis_panel/nebraska/ of branch claude/nebraska-sources); its
    rows are kept as they are by sample()."""
    units = []
    with open(D / "titles.tsv") as f:
        for t in csv.DictReader(f, delimiter="\t"):
            if t["pub_id"].count(","):
                continue
            n_yrs = int(t["y1"]) - int(t["y0"]) + 1
            if int(t["pages"]) < 100 or int(t["pages"]) / n_yrs < 50:
                continue        # "thin": a few stray issues (as in the analysis panel); months would mostly be empty
            town = neb.get((t["host"], norm(t["title"])), "")
            for y in range(max(1850, int(t["y0"])), min(1922, int(t["y1"])) + 1):
                g = int((town, y) in gap)
                for m in range(1, 13):
                    layer = 1 if m == 10 else 2 if m in (1, 4, 7) else 3
                    units.append(dict(unit=f"Padv_{t['host'].split('.')[0]}_{t['pub_id']}_{y}{m:02d}", host=t["host"],
                                      pub_id=t["pub_id"], title=t["title"], town=town, year=y, month=m, layer=layer,
                                      gap=g, title_pages=t["pages"]))
    # layer 1 falls back to Apr/Jul/Jan when October is empty (handled in fetch: the fallbacks are layer 2 units)
    units.sort(key=lambda u: (u["layer"], -u["gap"], u["year"], u["host"], u["pub_id"], u["month"]))
    with gzip.open(D / "sample.tsv.gz", "wt") as f:
        w = csv.DictWriter(f, list(units[0]), delimiter="\t")
        w.writeheader(); w.writerows(units)
    c = collections.Counter((u["layer"], u["gap"]) for u in units)
    log(f"sample: {len(units)} title-months; (layer, gap): {dict(sorted(c.items()))}")


SAMPLE_COLS = ["unit", "host", "pub_id", "title", "town", "year", "month", "layer", "gap", "title_pages", "state",
               "st", "county", "group", "in_ca", "gapfill"]
# gapfill: priority (1 first) of a Nebraska gap-fill unit (scripts/portal/adv_gapfill.py: a few title-months for a
# county-year without a local price); empty for the regular sample. weekly_plan fetches gap-fill units first (tier G).


def state_groups(units):
    """{state: group}: FIRST_GROUPS in order, then the other states by expected yield (title-years of layer 1 whose
    town has no Chronicling America issue that year, most first; ties: more title-years)."""
    gap, ty = collections.Counter(), collections.Counter()
    for u in units:
        if str(u["layer"]) == "1":
            ty[u["state"]] += 1
            gap[u["state"]] += int(u["gap"])
    rest = sorted((s for s in ty if s not in FIRST_GROUPS), key=lambda s: (-gap[s], -ty[s], s))
    return {s: i for i, s in enumerate(FIRST_GROUPS + rest)}


def sample(titles_path=None, years_path=None, out=None):
    """data/portal/adv/sample.tsv.gz: Nebraska's 2026-12-09 rows as they are, then every other title of the inventory
    (titles_all.tsv, title_years.tsv.gz from adv_inventory.py build); see the docstring for the rules."""
    import adv_places as AP
    out = Path(out or D / "sample.tsv.gz")
    titles_path = Path(titles_path or D / "titles_all.tsv")
    years_path = Path(years_path or D / "title_years.tsv.gz")
    with open(titles_path, encoding="utf-8") as f:
        trows = list(csv.DictReader(f, delimiter="\t"))
    tinfo = {(t["host"], t["pub_id"]): t for t in trows}
    old = []
    if out.exists():
        with gzip.open(out, "rt", encoding="utf-8") as f:
            old = [r for r in csv.DictReader(f, delimiter="\t") if r.get("state", "Nebraska") in ("", "Nebraska")
                   and r.get("group", "0") in ("", "0") and r["unit"].count("_") == 3 and int(r["year"]) >= 1850]
    keep = set()
    for r in old:           # Nebraska's first sample: unit ids already in the done lists; town as it was
        t = tinfo.get((r["host"], r["pub_id"]), {})
        r.update(state="Nebraska", st="NE", county=r.get("county") or t.get("county", ""), in_ca=r.get("in_ca") or "0")
        if not str(r.get("gapfill") or "").strip():     # a title with only gap-fill rows still gets its sample
            keep.add((r["host"], r["pub_id"]))
    yp = collections.defaultdict(dict)
    with gzip.open(years_path, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            yp[(r["host"], r["pub_id"])][int(r["year"])] = int(r["pages"])
    new, skipped = [], collections.Counter()
    gaps = {}
    for t in trows:
        k = (t["host"], t["pub_id"])
        if k in keep or "," in t["pub_id"] or t["in_period"] != "1" or not t["st"]:
            continue
        if t["newspaper"] != "1":
            skipped["not a newspaper"] += 1; continue
        if t.get("page_names") == "scan":     # scan_<from>_<to>_<n> page files: no issue date to browse a month by
            skipped["scan-named titles"] += 1; continue
        if t["st"] not in gaps:
            gaps[t["st"]] = AP.ca_town_years(t["st"])
        cay = AP.ca_years(t["ca_lccn"]) if t["ca_lccn"] else {}
        tk = AP.gkey(t["town"])
        for y, pages in sorted(yp.get(k, {}).items()):
            if not (Y_LO <= y <= Y_HI) or pages < MIN_YEAR_PAGES:
                continue
            if cay.get(y, 0) >= CA_YEAR_ISSUES:
                skipped["title-years on CA"] += 1; continue
            g = int((tk, y) not in gaps[t["st"]])
            for m in range(1, 13):
                layer = 1 if m == 10 else 2 if m in (1, 4, 7) else 3
                new.append(dict(unit=f"Padv_{t['host'].split('.')[0]}_{t['pub_id']}_{y}{m:02d}", host=t["host"],
                                pub_id=t["pub_id"], title=t["title"], town=t["town"], year=y, month=m, layer=layer,
                                gap=g, title_pages=t["pages"], state=t["state"], st=t["st"], county=t["county"],
                                in_ca=int(bool(t["ca_lccn"]))))
    units = old + new
    grp = state_groups(units)
    for u in units:
        u["group"] = grp[u["state"]]
    units.sort(key=lambda u: (int(u["group"]), int(u["layer"]), -int(u["gap"]), int(u["year"]), u["host"],
                              u["pub_id"], int(u["month"])))
    seen = set()
    units = [u for u in units if not (u["unit"] in seen or seen.add(u["unit"]))]
    with gzip.open(out, "wt", encoding="utf-8") as f:
        w = csv.DictWriter(f, SAMPLE_COLS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        w.writeheader(); w.writerows(units)
    c = collections.Counter(u["state"] for u in units)
    log(f"sample: {len(units)} title-months ({len(old)} Nebraska 2026-12-09 rows kept); groups "
        f"{[(s, c[s]) for s, _ in sorted(grp.items(), key=lambda kv: kv[1])]}; skipped {dict(skipped)}")
    return units


# ---------------------------------------------------------------- fetch
def bbox_to_alto(xhtml):
    """pdftotext -bbox-layout output (one page) -> (minimal ALTO, words [[text,x,y,w,h]] in points)."""
    pg = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', xhtml)
    PW, PH = float(pg.group(1)), float(pg.group(2))
    out = [f'<alto><Layout><Page WIDTH="{PW}" HEIGHT="{PH}"><PrintSpace>']
    words = []
    for b in re.finditer(r'<block xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</block>', xhtml, re.S):
        bx0, by0, bx1, by1 = map(float, b.groups()[:4])
        out.append(f'<TextBlock HPOS="{bx0}" VPOS="{by0}" WIDTH="{bx1 - bx0}" HEIGHT="{by1 - by0}">')
        for l in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', b.group(5), re.S):
            x0, y0, x1, y1 = map(float, l.groups()[:4])
            lw = []      # merge letter-spaced fragments ("w h e a t") that the PDF text layer splits
            for wd in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', l.group(5)):
                a, bb, c, d = map(float, wd.groups()[:4]); t = html.unescape(wd.group(5))
                if lw and (len(t) <= 2 or len(lw[-1][0]) <= 2) and a - lw[-1][2] < GAP * (d - bb):
                    q = lw[-1]; q[0] += t; q[2] = max(q[2], c); q[1] = min(q[1], bb); q[3] = max(q[3], d)
                else:
                    lw.append([t, bb, c, d, a])
            ss = []
            for t, bb, c, d, a in lw:
                words.append([t, round(a, 1), round(bb, 1), round(c - a, 1), round(d - bb, 1)])
                ss.append(f'<String CONTENT="{html.escape(t, quote=True)}"/>')
            out.append(f'<TextLine HPOS="{x0}" VPOS="{y0}" WIDTH="{x1 - x0}" HEIGHT="{y1 - y0}">{"".join(ss)}</TextLine>')
        out.append("</TextBlock>")
    out.append("</PrintSpace></Page></Layout></alto>")
    return "".join(out), words, PW, PH


def month_issue(u):
    """First issue of the month: (date, [(page, viewer_url)]) or None if the month has no pages."""
    h, pid, y, m = u["host"], u["pub_id"], int(u["year"]), int(u["month"])
    hits = []
    for bcn in (1, 2, 3):
        body = U.get(f"https://{h}/search?t={pid}&i=t&bdd={y // 10 * 10}&by={y}&bm={m}&bcn={bcn}")
        if not body:
            break
        s = html.unescape(html.unescape(body.decode("utf-8", "replace")))
        L = re.findall(r'href = "(https?://[^"]*/viewer/\?[^"]*fn=([^"&]*?)_(\d{8})_[a-z]+_(\d+)&[^"]*)"', s)
        if not L:
            break
        hits += [(d, int(p), url) for url, fn, d, p in L]
        first = min(d for d, _, _ in hits)
        if any(d != first for _, _, d, _ in L) or len(L) < 10:
            break          # the first issue's pages are complete on the pages read so far
    if not hits:
        return None
    first = min(d for d, _, _ in hits)
    pages = sorted({(p, url) for d, p, url in hits if d == first})
    return first, pages


def year_count(u):
    """Number of page hits the title has in the unit's year (one request); None if unreadable."""
    y = int(u["year"])
    body = U.get(f"https://{u['host']}/search?t={u['pub_id']}&i=t&bdd={y // 10 * 10}&by={y}&bcn=1")
    m = re.search(rb'name="BrowseResultCount" type="hidden" value="(\d+)"', body or b"")
    return int(m.group(1)) if m else None


def pubdate_id(url):
    body = U.get(url)
    m = re.search(rb"PubdateId=(\d+)", body or b"")
    return int(m.group(1)) if m else None


def page_ids(pages):
    """{page: PubdateId} for one issue's [(page, viewer_url)]: first and last page's viewer (ids are consecutive), else
    one viewer request per page."""
    p0, plast = pages[0], pages[-1]
    i0 = pubdate_id(p0[1])
    il = pubdate_id(plast[1]) if len(pages) > 1 else i0
    if i0 is not None and il is not None and il - i0 == plast[0] - p0[0]:
        return {p: i0 + (p - p0[0]) for p, _ in pages}
    return {p: pubdate_id(url) for p, url in pages}


def fetch_issue(u, date, pages, prelocate, usual=()):
    """One issue's page PDFs -> text -> regions. With usual pages: those first; the others are skipped when a usual
    page shows a non-distant candidate region (recorded in page_filter), else read as usual."""
    ids = page_ids(pages)
    issue = f"{u['unit']}_{date}"
    (W / "pdf").mkdir(parents=True, exist_ok=True)
    pgs, regs, no_text, ocr, keep = [], [], [], [], []
    have = [p for p, _ in pages]
    usual = [p for p in usual if p in have]
    order = usual + [p for p in have if p not in usual]
    skipped = []
    for i, p in enumerate(order):
        if usual and i == len(usual) and any(not x.get("distant_hint") for x in regs):
            skipped = order[i:]
            break
        if ids.get(p) is None:
            pgs.append({"page_seq": p, "ocr": False, "note": "no PubdateId"}); continue
        src = f"https://{u['host']}/viewer/GetPdfFile?{ids[p]}"
        body = U.get(src)
        if not body or not body.startswith(b"%PDF"):
            pgs.append({"page_seq": p, "ocr": False, "note": "PDF missing"}); continue
        fp = W / "pdf" / f"{issue}_s{p:02d}.pdf"
        fp.write_bytes(body)
        r = subprocess.run(["pdftotext", "-bbox-layout", str(fp), "-"], capture_output=True)
        xh = r.stdout.decode("utf-8", "replace")
        alto, words, PW, PH = bbox_to_alto(xh) if "<page" in xh else ("", [], 0, 0)
        if len(words) < 20:
            pgs.append({"page_seq": p, "ocr": False, "note": "no text layer", "src_url": src}); no_text.append(p)
            keep.append((p, fp, src, [])); continue
        ocr.append({"issue": issue, "page_seq": p, "width": PW, "height": PH, "units": "pt", "words": words})
        tmp = W / "page.xml"; tmp.write_text(alto)
        try:
            pg, rs = prelocate.page_regions(str(tmp), {"page_id": f"{issue}_s{p:02d}", "page_seq": p, "lccn": ""})
        except Exception as e:
            pg, rs = {"page_seq": p, "ocr": True, "note": f"region finder failed: {e}"}, []
        pg["src_url"] = src
        pgs.append(pg); regs += rs
        if rs:
            keep.append((p, fp, src, [x["box"] for x in rs]))
    if regs:
        keep = [k for k in keep if k[3]]
    kept = {k[1] for k in keep}
    for f in (W / "pdf").glob(f"{issue}_s*.pdf"):
        if f not in kept:
            f.unlink()
    files = [{"page_seq": p, "file": fp.name, "bytes": fp.stat().st_size, "src_url": src, "regions": rb}
             for p, fp, src, rb in keep]
    reg = {"issue": issue, "pages": sorted(pgs, key=lambda x: x["page_seq"]), "regions": regs,
           "pages_without_ocr": no_text}
    if usual:
        reg["page_filter"] = {"usual_pages": usual, "skipped": sorted(skipped),
                              "rule": "usual pages first; the rest skipped only when a usual page has a non-distant "
                                      "candidate region (scripts/portal/weekly.py)"}
    return {"unit": u["unit"], "issue": issue, "ocr": ocr, "regions": reg,
            "manifest": {"issue": issue, "unit": u["unit"], "rank": int(u["layer"]), "host": u["host"],
                         "pub_id": u["pub_id"], "title": u["title"], "town": u["town"],
                         "state": u.get("state") or "Nebraska", "county": u.get("county", ""),
                         "in_ca": int(u.get("in_ca") or 0), "gapfill": str(u.get("gapfill") or "").strip(),
                         "date": f"{date[:4]}-{date[4:6]}-{date[6:]}", "n_pages": len(pages), "gap": int(u["gap"]),
                         "source": f"https://{u['host']}", "note": "" if regs else "no candidate region",
                         "pages_skipped": sorted(skipped), "pages": files}}


def fetch_unit(u, prelocate):
    mi = month_issue(u)
    if mi is None:
        return {"unit": u["unit"], "empty": True}
    date, pages = mi
    return fetch_issue(u, date, pages, prelocate)


def month_issues(u, max_pages=12):
    """Every issue of the unit's month: {date: [(page, viewer_url)]} (all browse result pages, 10 page hits each)."""
    h, pid, y, m = u["host"], u["pub_id"], int(u["year"]), int(u["month"])
    hits = []
    for bcn in range(1, max_pages + 1):
        body = U.get(f"https://{h}/search?t={pid}&i=t&bdd={y // 10 * 10}&by={y}&bm={m}&bcn={bcn}")
        if not body:
            break
        s = html.unescape(html.unescape(body.decode("utf-8", "replace")))
        L = re.findall(r'href = "(https?://[^"]*/viewer/\?[^"]*fn=([^"&]*?)_(\d{8})_[a-z]+_(\d+)&[^"]*)"', s)
        if not L:
            break
        hits += [(d, int(p), url) for url, fn, d, p in L]
        if len(L) < 10:
            break
    by = collections.defaultdict(set)
    for d, p, url in hits:
        by[d].add((p, url))
    return {d: sorted(v) for d, v in by.items()}


def fetch_rest(u, prelocate):
    """Weekly fill for one title-month: every issue of the month after the monthly sample's (first) issue, with page
    targeting. Returns a list of issue records (possibly empty)."""
    first = u["first_issue"].rsplit("_", 1)[1]
    usual = [int(x) for x in (u.get("usual_pages") or "").split(",") if x.strip().isdigit()]
    out = []
    for date, pages in sorted(month_issues(u).items()):
        if date == first:
            continue
        rec = fetch_issue(u, date, pages, prelocate, usual)
        out.append(rec)
    return out


# ---------------------------------------------------------------- weekly plan (town-decade screen, rest-of-month units)
def weekly_plan(units, done, results):
    """Fetch order [(tier, unit)] for units not done: G gap-fill units (sample column gapfill, by priority, layer,
    year; scripts/portal/adv_gapfill.py), A monthly units of pending town-decades, B monthly units of open
    ones, W rest-of-month units (weekly fill) of open town-decades, C monthly units of empty ones.
    Town-decade screen and usual pages as scripts/portal/weekly.py; a rest unit is made for each town-month of an open
    decade whose monthly unit gave an issue, for the town's title with the best hit rate that month, so the town gets
    one paper per week."""
    import weekly as WK
    st = collections.defaultdict(lambda: {"fetched": 0, "hits": 0, "strong": 0, "monthly": 0,
                                          "papers": collections.defaultdict(lambda: [0, 0])})
    tk = lambda u: (u.get("state") or "Nebraska", u["town"] or u["host"], int(u["year"]) // 10 * 10)
    table = collections.defaultdict(list)
    for u in units:
        s = st[tk(u)]
        what = done.get(u["unit"])
        if what == "empty":
            continue
        s["monthly"] += 1
        rec = results.get(what) if what else None
        if rec is None:
            continue
        hp = WK.hit_pages(rec)
        s["fetched"] += 1; s["hits"] += bool(hp); s["strong"] += any(WK.strong(x) for x in rec["regions"])
        pp = s["papers"][u["pub_id"] + u["host"]]; pp[0] += 1; pp[1] += bool(hp)
        if hp:
            table[u["host"] + u["pub_id"]].append((int(u["year"]), len(rec["pages"]), hp))
    for s in st.values():
        s["status"] = ("open" if s["strong"] >= 1 or s["hits"] >= WK.OPEN_HITS else
                       "empty" if s["fetched"] >= min(WK.SCREEN_MIN, max(s["monthly"], 1)) else "pending")
    A, B, C, Gf, rest = [], [], [], [], {}
    for u in units:
        k = tk(u)
        status = st[k]["status"]
        what = done.get(u["unit"])
        if what is None:
            if str(u.get("gapfill") or "").strip():
                Gf.append(u)
                continue
            (A if status == "pending" else B if status == "open" else C).append(u)
        elif what != "empty" and status == "open":
            f, h = st[k]["papers"][u["pub_id"] + u["host"]]
            score = (h / f if f else 0, f)
            tm = (k[:2], u["year"], u["month"])
            if tm not in rest or score > rest[tm][0]:
                ru = dict(u, unit=u["unit"] + "_rest", layer="5", first_issue=what,
                          usual_pages=",".join(map(str, WK.usual_pages(table, u["host"] + u["pub_id"], int(u["year"])))))
                rest[tm] = (score, ru)
    Wl = sorted((ru for _, ru in rest.values() if ru["unit"] not in done), key=lambda x: (x["year"], x["month"], x["unit"]))
    Gf.sort(key=lambda u: (int(u["gapfill"]), int(u["layer"]), int(u["year"])))
    return ([("G", u) for u in Gf] + [("A", u) for u in A] + [("B", u) for u in B] + [("W", u) for u in Wl] +
            [("C", u) for u in C]), st


_upload = [None]     # the shard upload running in the background (one at a time)
SHIPPED = []         # shards uploaded by this process
SHIPPED_FILES = []   # [{"repo", "path", "sha256", "bytes"}] of every file uploaded by this process (adv_fetch done record)
VOLUNTEER_REPO_NAME = "newspaper-scans-shards"
_ship_repo = [None]


def ship_repo():
    """The HF dataset this process uploads its shards to: ADV_SHIP_REPO if set; the project's REPO for the project's
    own account (its owner); else the token owner's own public dataset <user>/newspaper-scans-shards (created if
    missing). Raises if there is no usable token."""
    if _ship_repo[0]:
        return _ship_repo[0]
    from huggingface_hub import HfApi
    repo = os.environ.get("ADV_SHIP_REPO", "").strip()
    api = HfApi()
    if not repo:
        user = api.whoami()["name"]
        repo = REPO if user == REPO.split("/")[0] else f"{user}/{VOLUNTEER_REPO_NAME}"
    if repo != REPO:
        api.create_repo(repo, repo_type="dataset", private=False, exist_ok=True)
    _ship_repo[0] = repo
    return repo


def sha256_of(src):
    import hashlib
    h, n = hashlib.sha256(), 0
    if isinstance(src, (str, Path)):
        with open(src, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b); n += len(b)
    else:
        b = src.getvalue() if hasattr(src, "getvalue") else bytes(src)
        h.update(b); n = len(b)
    return h.hexdigest(), n
SHARD_TAG = [""]     # fetch-block: a suffix that keeps shard names of clients working at once apart


def ship(n_shards, final=False):
    """Pack the pending units into shard n_shards and upload it in one HF commit in a background thread, so fetching
    goes on meanwhile (a 100-unit shard took ~1 min to upload, ~2.5% of a job with the server idle). The previous
    upload is waited for first; final=True also waits for this one. The PDFs go into the tar at once and are deleted."""
    import threading
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    pend = W / "units.jsonl"
    if not pend.exists() or pend.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(pend)]
    full = [r for r in recs if not r.get("empty")]
    from huggingface_hub import HfApi, CommitOperationAdd
    shard = f"{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}" + (f"_{SHARD_TAG[0]}" if SHARD_TAG[0] else "")
    tp = W / f"{shard}.tar"
    man = "".join(json.dumps(r["manifest"]) + "\n" for r in full).encode()
    with tarfile.open(tp, "w") as t:
        ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(man); t.addfile(ti, io.BytesIO(man))
        for r in full:
            for p in r["manifest"]["pages"]:
                t.add(W / "pdf" / p["file"], arcname=p["file"])
    ocr = gzip.compress("".join(json.dumps(o, ensure_ascii=False) + "\n" for r in full for o in r["ocr"]).encode())
    reg = gzip.compress("".join(json.dumps(r["regions"]) + "\n" for r in full).encode())
    ids = "".join(r["unit"] + ("\tempty" if r.get("empty") else "\t" + r["issue"]) + "\n" for r in recs).encode()
    for r in full:
        for p in r["manifest"]["pages"]:
            (W / "pdf" / p["file"]).unlink(missing_ok=True)
    held = W / f"{shard}.units.jsonl"          # kept until the upload succeeds
    pend.rename(held)
    pre = "portal/adv/"
    ops = [CommitOperationAdd(pre + f"pages/{shard}.tar", str(tp)),
           CommitOperationAdd(pre + f"pages/{shard}.manifest.jsonl", man),
           CommitOperationAdd(pre + f"ocr/{shard}.jsonl.gz", ocr),
           CommitOperationAdd(pre + f"regions/{shard}.jsonl.gz", reg),
           CommitOperationAdd(pre + f"done/{shard}.txt", ids)]

    local = os.environ.get("ADV_SHIP_DIR")     # a dry run's shards: the HF layout in a local folder, no upload
    sums = [(o.path_in_repo,) + sha256_of(o.path_or_fileobj) for o in ops]

    def up():
        if local:
            for o in ops:
                dst = Path(local) / o.path_in_repo
                dst.parent.mkdir(parents=True, exist_ok=True)
                src = o.path_or_fileobj
                dst.write_bytes(Path(src).read_bytes() if isinstance(src, (str, Path)) else
                                src.getvalue() if hasattr(src, "getvalue") else bytes(src))
            tp.unlink(); held.unlink()
            SHIPPED.append(shard)
            SHIPPED_FILES.extend({"repo": "local:" + str(local), "path": pth, "sha256": h, "bytes": nb_}
                                 for pth, h, nb_ in sums)
            log(f"shipped {shard} to {local} (ADV_SHIP_DIR, not uploaded): {len(recs)} units, {len(full)} issues")
            return
        repo = ship_repo()
        for k in range(5):
            try:
                HfApi().create_commit(repo, repo_type="dataset", operations=ops,
                                      commit_message=f"portal/adv: shard {shard} ({len(full)} issues, {len(recs)} units)")
                break
            except Exception as e:
                log(f"upload of {shard} failed ({e}); retry"); time.sleep(60 * 2 ** k)
        else:
            log(f"upload of {shard} failed 5 times; keeping {tp.name} and {held.name}"); return
        nb = tp.stat().st_size
        tp.unlink(); held.unlink()
        SHIPPED.append(shard)
        SHIPPED_FILES.extend({"repo": repo, "path": pth, "sha256": h, "bytes": nb_} for pth, h, nb_ in sums)
        log(f"shipped {shard} to {repo}: {len(recs)} units, {len(full)} issues, {nb / 1e6:.0f} MB")
    th = threading.Thread(target=up)
    th.start()
    _upload[0] = th
    if final:
        th.join(); _upload[0] = None
    return n_shards + 1


def hf_done():
    from huggingface_hub import HfApi, hf_hub_download
    done, n = {}, 0
    try:
        files = [f.path for f in HfApi().list_repo_tree(REPO, path_in_repo="portal/adv/done", repo_type="dataset")
                 if f.path.endswith(".txt")]
    except Exception:
        files = []
    for f in files:
        n += 1
        for line in Path(hf_hub_download(REPO, f, repo_type="dataset")).read_text().splitlines():
            unit, _, what = line.partition("\t")
            done[unit] = what
    return done, n


def group_order(todo):
    """Stable sort of the fetch order by state group (Nebraska, Iowa, then the others by expected yield): the tiers
    (A, B, W, C) apply within each group."""
    return sorted(todo, key=lambda tu: int(tu[1].get("group") or 0))


def fetch(hours, shard_size, max_units, weekly_on=True, min_pace=MIN_PACE, states=None, only_hosts=None,
          sample_path=None):
    import prelocate  # noqa
    if min_pace > 0:
        U.ADAPT = U.AdaptivePace(min_pace=max(1.0, min_pace), slow=SLOW, rest_cap=3.0)
        log(f"pacing: adaptive, >= {U.ADAPT.min:.1f} s between requests (all hosts are one server, "
            f"20.9.56.175; one client), idle >= the server's answer time after each answer, back-off on slow/5xx/429")
    else:
        log(f"pacing: fixed {U.PACE:.1f} s")
    W.mkdir(parents=True, exist_ok=True)
    t_end = time.time() + hours * 3600 if hours else None
    done, n_shards = hf_done()
    pend = W / "units.jsonl"
    if pend.exists():
        for l in open(pend):
            r = json.loads(l); done[r["unit"]] = "empty" if r.get("empty") else r["issue"]
    with gzip.open(sample_path or D / "sample.tsv.gz", "rt") as f:
        units = list(csv.DictReader(f, delimiter="\t"))
    if states:
        units = [v for v in units if (v.get("st") or "NE") in states or (v.get("state") or "Nebraska") in states]
    if only_hosts:
        units = [v for v in units if v["host"].split(".")[0] in only_hosts or v["host"] in only_hosts]
    by_year = collections.defaultdict(list)
    for v in units:
        by_year[f"Padv_{v['host'].split('.')[0]}_{v['pub_id']}_{v['year']}"].append(v)
    empty_years = set()
    if weekly_on:
        import weekly as WK
        todo, st = weekly_plan(units, done, WK.load_results("adv"))
        log(f"plan: town-decades {dict(collections.Counter(s['status'] for s in st.values()))}; to fetch by tier "
            f"{dict(collections.Counter(t for t, _ in todo))} (G gap-fill, A screening, B open monthly, W rest-of-month weekly "
            f"fill, C empty monthly)")
    else:
        todo = [("M", u) for u in units if u["unit"] not in done]
    todo = group_order(todo)
    if todo:
        log(f"first group to fetch: {todo[0][1].get('state') or 'Nebraska'}; units to go by state: " + ", ".join(
            f"{k} {v}" for k, v in collections.Counter(u.get("state") or "Nebraska" for _, u in todo).most_common()))
    log(f"fetch: {len(done)} units done, {len(todo)} to go, {n_shards} shards on HF")
    if not todo:
        (W / "ALL_DONE").touch()
    n, stats = 0, collections.Counter()
    for tier, u in todo:
        if u["unit"] in done:
            continue
        if (t_end and time.time() > t_end) or (max_units and n >= max_units):
            break
        key = f"Padv_{u['host'].split('.')[0]}_{u['pub_id']}_{u['year']}"
        n0 = U._nreq[0]
        try:
            if tier == "W":
                recs = fetch_rest(u, prelocate) or [{"unit": u["unit"], "empty": True, "note": "no other issue"}]
            else:
                recs = [fetch_unit(u, prelocate)]
        except U.Blocked as e:
            log(f"STOPPED: {e}"); ship(n_shards, final=True); sys.exit(75)
        rec = recs[0]
        full = [r for r in recs if not r.get("empty")]
        stats[tier + "_req"] += U._nreq[0] - n0; stats[tier + "_iss"] += len(full); stats[tier + "_units"] += 1
        if tier != "W" and rec.get("empty") and key not in empty_years:
            if year_count(u) == 0:        # the whole title-year is missing: mark its other months too
                empty_years.add(key)
        if tier != "W" and rec.get("empty") and key in empty_years:
            recs += [{"unit": v["unit"], "empty": True, "note": "year empty"} for v in by_year.get(key, [])
                     if v["unit"] not in done and v["unit"] != u["unit"]]
        with open(pend, "a") as f:
            for r2 in recs:
                f.write(json.dumps(r2) + "\n")
                done[r2["unit"]] = "empty" if r2.get("empty") else r2["issue"]
        n += 1
        if n % 50 == 0:
            if U.ADAPT:
                log("server: " + U.ADAPT.report())
            log("requests per issue so far: " + ", ".join(
                f"{t} {stats[t + '_req'] / stats[t + '_iss']:.2f} ({stats[t + '_iss']} issues, {stats[t + '_units']} units)"
                for t in "GABWCM" if stats[t + "_iss"]))
        if sum(1 for _ in open(pend)) >= shard_size:
            n_shards = ship(n_shards)
    ship(n_shards, final=True)
    if U.ADAPT:
        log("server: " + U.ADAPT.report())
    log(f"fetch: stopped after {n} units this run; requests per issue: " + ", ".join(
        f"{t} {stats[t + '_req'] / stats[t + '_iss']:.2f} ({stats[t + '_iss']} issues, {stats[t + '_units']} units)"
        for t in "GABWCM" if stats[t + "_iss"]))


# ---------------------------------------------------------------- fetch-block: one adv_fetch task (scripts/portal/adv_fetch.py)
# The cooperative fetch (scripts/queue.py claim --type adv_fetch) gives each client one host and a block of units. Rules
# for each client: a fixed BLOCK_PACE s between requests (no adaptive speed-up), the honest User-Agent, and on any 429,
# 503, answer slower than BLOCK_SLOW s, no answer, 403, challenge page or redirect off the platform it stops at once
# (exit 75, signal.json in the results folder): the worker then releases the claim and pauses every client
# (queue.py adv-signal). SIGTERM (the worker saw a pause set by another client) ships what is fetched and exits 76.
BLOCK_PACE = 3.0
BLOCK_SLOW = 10.0
BLOCK_RETRIES = 3       # other errors (5xx other than 503, reset connections) are retried this often, 15 s apart, then
                        # signalled


class Signal(Exception):
    def __init__(self, code, seconds, url, retry_after=0.0):
        super().__init__(f"{code} ({seconds:.1f} s) at {url}")
        self.code, self.seconds, self.url, self.retry_after = code, seconds, url, retry_after or 0.0


def strict_get(url, tries=BLOCK_RETRIES, max_time=60):
    """U.get for fetch-block: fixed pace, redirects followed only within *.advantage-preservation.com, and Signal on
    any sign of a loaded or refusing server instead of slowing down and going on."""
    import tempfile
    hdr = os.path.join(tempfile.gettempdir(), f"adv_hdr{os.getpid()}")
    on_platform = lambda x: re.match(r"https?://[^/]*advantage-preservation\.com(/|$)", x or "")
    k = hops = 0
    while True:
        dt_ = BLOCK_PACE - (time.time() - U._last[0])
        if dt_ > 0:
            time.sleep(dt_)
        U._last[0] = time.time()
        U._nreq[0] += 1
        r = subprocess.run(["curl", "-s", "--max-time", str(max_time), "-A", U.UA, "-D", hdr,
                            "-w", "\n%{http_code} %{redirect_url}", url], capture_output=True)
        t = time.time() - U._last[0]
        body, _, tail = r.stdout.rpartition(b"\n")
        code, _, loc = tail.decode(errors="replace").strip().partition(" ")
        U._code[0] = code
        if code in ("429", "503"):
            raise Signal(code, t, url, U._retry_after(hdr))
        if code == "000" or r.returncode == 28:
            raise Signal("timeout", t, url)
        if code == "403":
            raise Signal("403", t, url)
        if t > BLOCK_SLOW:
            raise Signal("slow", t, url)
        if code[:1] == "3":
            if not on_platform(loc) or hops >= 3:
                raise Signal("moved", t, loc or url)
            url, hops = loc, hops + 1
            continue
        if code == "200" and body:
            head = body[:5000].lower()
            page = head.lstrip()[:14] == b"<!doctype html" or head.lstrip()[:5] == b"<html"
            if b"captcha" in head or (page and any(c in head for c in U.CHALLENGE)):
                raise Signal("challenge", t, url)
            return body
        if code == "404":
            return None
        k += 1
        if k >= tries:
            raise Signal(code or "error", t, url)
        time.sleep(15)


def block_units(params, sample_rows):
    """The block's unit dicts: sample rows, and rest-of-month units ({"unit": <id>_rest, "first_issue",
    "usual_pages"}) rebuilt from their monthly unit's row."""
    by = {r["unit"]: r for r in sample_rows}
    out = []
    for x in params["units"]:
        if isinstance(x, str):
            if x in by:
                out.append(("M", by[x]))
        else:
            base = by.get(x["unit"][:-len("_rest")])
            if base:
                out.append(("W", dict(base, unit=x["unit"], layer="5", first_issue=x["first_issue"],
                                      usual_pages=x.get("usual_pages", ""))))
    return out


def fetch_block(block_path, results, shard_size=100, sample_path=None):
    """One adv_fetch task: fetch the block's units that are not done yet, ship them, write summary.json (and
    signal.json on a stop) to `results`. Exit code 0 done, 75 a server signal, 76 stopped by SIGTERM."""
    import prelocate  # noqa
    import signal as _sig
    global W
    params = json.loads(Path(block_path).read_text())
    tid = params.get("task_id") or Path(block_path).stem
    W = W / "af" / re.sub(r"[^A-Za-z0-9_.-]", "_", tid)
    W.mkdir(parents=True, exist_ok=True)
    res = Path(results); res.mkdir(parents=True, exist_ok=True)
    U.ADAPT = None
    U.get = strict_get
    SHARD_TAG[0] = re.sub(r"[^A-Za-z0-9]", "", tid.split("_")[-1])[:10]
    stop = [False]
    _sig.signal(_sig.SIGTERM, lambda *_: stop.__setitem__(0, True))
    t0 = time.time()
    done, n_shards = hf_done()
    pend = W / "units.jsonl"
    if pend.exists():
        for l in open(pend):
            r = json.loads(l); done[r["unit"]] = "empty" if r.get("empty") else r["issue"]
    with gzip.open(sample_path or D / "sample.tsv.gz", "rt") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r["host"] == params["host"]]
    todo = block_units(params, rows)
    by_year = collections.defaultdict(list)
    for v in rows:
        by_year[f"Padv_{v['host'].split('.')[0]}_{v['pub_id']}_{v['year']}"].append(v)
    log(f"fetch-block {tid}: host {params['host']}, {len(todo)} units ({sum(u['unit'] in done for _, u in todo)} "
        f"done already); fixed pace {BLOCK_PACE:.0f} s, stop on 429/503/slow (> {BLOCK_SLOW:.0f} s)")
    n = iss = 0
    n0 = U._nreq[0]
    sig, rc = None, 0
    for tier, u in todo:
        if u["unit"] in done:
            continue
        if stop[0]:
            rc = 76; break
        key = f"Padv_{u['host'].split('.')[0]}_{u['pub_id']}_{u['year']}"
        try:
            if tier == "W":
                recs = fetch_rest(u, prelocate) or [{"unit": u["unit"], "empty": True, "note": "no other issue"}]
            else:
                recs = [fetch_unit(u, prelocate)]
                if recs[0].get("empty") and year_count(u) == 0:   # the whole title-year is missing
                    recs += [{"unit": v["unit"], "empty": True, "note": "year empty"} for v in by_year.get(key, [])
                             if v["unit"] not in done and v["unit"] != u["unit"]]
        except Signal as e:
            sig, rc = e, 75
            log(f"fetch-block {tid}: SIGNAL {e}; stopping and shipping what is fetched")
            break
        with open(pend, "a") as f:
            for r2 in recs:
                f.write(json.dumps(r2) + "\n")
                done[r2["unit"]] = "empty" if r2.get("empty") else r2["issue"]
        n += 1
        iss += sum(1 for r2 in recs if not r2.get("empty"))
        if sum(1 for _ in open(pend)) >= shard_size:
            n_shards = ship(n_shards)
    ship(n_shards, final=True)
    left = sum(1 for _, u in todo if u["unit"] not in done)
    summ = {"task_id": tid, "host": params["host"], "shards": SHIPPED, "files": SHIPPED_FILES,
            "repo": SHIPPED_FILES[0]["repo"] if SHIPPED_FILES else "", "units_fetched": n, "issues": iss,
            "units_left": left, "requests": U._nreq[0] - n0, "seconds": round(time.time() - t0),
            "stopped": {75: "signal", 76: "paused"}.get(rc, "")}
    (res / "summary.json").write_text(json.dumps(summ, indent=1))
    if sig:
        (res / "signal.json").write_text(json.dumps({"code": sig.code, "seconds": sig.seconds, "url": sig.url,
                                                     "retry_after": sig.retry_after}))
    if rc == 0 and left:
        rc = 3      # units left without a signal (should not happen): the worker releases the block
    log(f"fetch-block {tid}: {n} units, {iss} issues, {summ['requests']} requests in {summ['seconds']} s; shards "
        f"{', '.join(SHIPPED) or 'none'}; exit {rc}")
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch", "fetch-block"])
    ap.add_argument("--block", default="", help="fetch-block: the claim's params as JSON (host, units)")
    ap.add_argument("--results", default="", help="fetch-block: folder for summary.json (and signal.json)")
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=100)
    ap.add_argument("--max-units", type=int, default=0)
    ap.add_argument("--no-weekly", action="store_true", help="monthly sample only, in claim order")
    ap.add_argument("--min-pace", type=float, default=MIN_PACE,
                    help="adaptive pacing floor in s (>= 1.0); 0 = the old fixed 3 s pace")
    ap.add_argument("--states", default="", help="fetch only these states (two-letter codes or names, comma-separated)")
    ap.add_argument("--hosts", default="", help="fetch only these hosts (name before .advantage-preservation.com)")
    ap.add_argument("--sample", default="", help="sample file (default data/portal/adv/sample.tsv.gz)")
    a = ap.parse_args()
    sp = lambda x: {v.strip() for v in x.split(",") if v.strip()} or None
    if a.cmd == "fetch-block":
        sys.exit(fetch_block(a.block, a.results, a.shard_size, a.sample or None))
    {"inventory": inventory, "sample": sample}.get(a.cmd, lambda: fetch(a.hours, a.shard_size, a.max_units,
                                                                         not a.no_weekly, a.min_pace, sp(a.states),
                                                                         sp(a.hosts), a.sample or None))()


if __name__ == "__main__":
    main()
