"""Scrape newspaper pages from UNT's two state portals to Hugging Face, politely and resumably:
  tx = The Portal to Texas History (texashistory.unt.edu), set collection:TDNP
  ok = The Gateway to Oklahoma History (gateway.okhistory.org), set collection:ODNP

  python3 -I scripts/portal/unt_scrape.py inventory --site tx     # OAI-PMH -> data/portal/<site>/inventory.tsv.gz
  python3 -I scripts/portal/unt_scrape.py sample --site tx        # -> data/portal/<site>/sample.tsv.gz (claim order)
  python3 -I scripts/portal/unt_scrape.py fetch --site tx [--hours H] [--shard-size 200]

Access basis (notes/portal_unt.md): robots.txt for User-agent * disallows only /stats/, /feedback/ and */zoom/, with
"Crawl-delay: 3" and "Request-rate: 1/3": we make one request at a time per host, at least 3 s apart, with a
User-Agent naming this project. Terms of use: content is offered "for use in research, teaching, and private
study"; credit the partner and the portal. Newspaper records carry rightsstatements.org NoC-US (no known copyright
in the US) for our period. We stop on any 403/429 or challenge page.

inventory: OAI-PMH ListRecords (metadataPrefix=untl) over the newspaper set; keeps resourceType text_newspaper; one row
  per issue: ark, serial, lccn, date, place (county / town), pages (from the physical description), language,
  rights, partner. Resumption token checkpointed in work/portal/<site>/oai_state.json.
sample: issues dated 1850-1922; one issue per paper (lccn, else serial title + place) per month. Claim order by layer:
  1 one issue per paper-year (October, else April, July, January, else first month), 2 quarterly (Jan/Apr/Jul/Oct),
  3 the other months; within a layer, papers whose LCCN is NOT in Chronicling America first (data/raw/ca_titles.csv),
  then by date.
fetch: per issue, every page's word OCR (IIIF annotation list /m1/<n>/annotations/ocr/) -> lines -> minimal ALTO ->
  the project's market-region finder (scripts/markets/prelocate.page_regions, read only); then the page image
  (IIIF full/max, the largest the portal serves, ~2000 px wide) for pages with a candidate region, or for every page
  without OCR. Shards of --shard-size issues go to HF dataset captgouda24/newspaper-ads-data:
    portal/<site>/page_images/<shard>.tar  (manifest.jsonl + JPEGs; manifest schema as market_local/page_images)
    portal/<site>/ocr/<shard>.jsonl.gz     (one line per page: issue, page_seq, width, height, words [[text,x,y,w,h]])
    portal/<site>/regions/<shard>.jsonl.gz (bulk_regions schema; iiif_base per page)
    portal/<site>/done/<shard>.txt         (issue ids in the shard: the resume list, read back from HF at start)
Issue ids: P<site>_<ark id>_<YYYYMMDD>, e.g. Ptx_metapth18873_18961003.
"""
import argparse, collections, csv, gzip, html, io, json, os, re, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, HERE)
ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
UA = "newspaper-scans-research (historical farm-price study; github.com/captgouda24/Newspaper-scans)"
SITES = {"tx": ("https://texashistory.unt.edu", "collection:TDNP"),
         "ok": ("https://gateway.okhistory.org", "collection:ODNP")}
PACE = 3.2          # seconds between requests to one host (robots: Crawl-delay 3, Request-rate 1/3)
_last = [0.0]
_code = [""]        # HTTP status of the last request ("000": no answer)
_nreq = [0]         # HTTP requests made (every attempt counts): requests per issue are logged from this
DEAD_AFTER = 3      # consecutive issues whose manifest cannot be fetched (not 404) -> stop as refused (exit 75)
# Why: on 2026-12-10 03:22-08:51 and 2026-12-11 11:27-16:57 (tx) and 2026-12-10 19:39 - 12-11 06:18 (ok) whole
# 5.3-hour jobs got no manifest at all, ~12.7 min an issue in retries, and shipped nothing (22 job-hours lost); each
# time the next job (a new runner) worked at once. Now the job stops after DEAD_AFTER such issues and the workflow's
# refusal path waits 55 minutes before the next run, as for a 403/429.
CHALLENGE = (b"challenge-platform", b"altcha", b"validating your request")   # bot-check pages (UNT "DAM": altcha)


class Blocked(Exception):
    pass


def log(site, msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    d = ROOT / "work" / "portal" / site
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "log.txt", "a") as f:
        f.write(line + "\n")


# Adaptive pacing (opt-in; tx/ok keep the fixed robots.txt pace above). Set ADAPT = AdaptivePace(...) to use it.
# Rules, for one client per server: (1) start-to-start interval >= pace, and pace >= min_pace (adv/unl: 1.0 s, i.e.
# at most 1 request/s); (2) after every answer we stay idle at least as long as the server took (rest=1.0), so we
# occupy the server at most half the time; (3) a slow answer (> slow s) or a 5xx/429 multiplies the pace (x1.25 / x2,
# capped at max_pace); every fast 200 lets it decay 10% back toward min_pace (so the pace only climbs while more than
# ~1/3 of answers are slow; the first version, x1.5 up / 3% down, ratcheted to the cap on occasional slow answers); (4) Retry-After (seconds or HTTP date) is
# honored (up to 15 min); 429 or 503 answered on every try -> Blocked; rest_cap: the rest of rule (2) never pushes the
# start-to-start interval past this (the site's earlier fixed pace), so a server answering in 1.5-3 s is not read
# more slowly than before (back-off on slow answers and errors still applies) (the job stops; the workflow waits 55 min).
class AdaptivePace:
    def __init__(self, min_pace=1.0, max_pace=30.0, rest=1.0, slow=5.0, rest_cap=None):
        self.min, self.max, self.rest, self.slow, self.cap = min_pace, max_pace, rest, slow, rest_cap
        self.pace = min_pace
        self.next_ok = 0.0
        self.stats = collections.Counter()
        self.rt = []                    # response times since the last report
        self.errs = 0                   # consecutive 429/5xx/no-answer

    def wait(self):
        dt = max(_last[0] + self.pace, self.next_ok) - time.time()
        if dt > 0:
            time.sleep(dt)

    def done(self, t, code, retry_after=None):
        self.stats["req"] += 1
        self.rt.append(t)
        self.next_ok = time.time() + self.rest * t
        if self.cap:            # the rest rule alone never makes the cadence slower than the site's old fixed pace
            self.next_ok = min(self.next_ok, _last[0] + self.cap)
        if code == b"200" or code == b"404":
            if t > self.slow:
                self.pace = min(self.max, self.pace * 1.25); self.stats["slow"] += 1
            else:
                self.pace = max(self.min, self.pace * 0.9)
        elif code in (b"429", b"503") or code[:1] == b"5" or code == b"000":
            self.pace = min(self.max, self.pace * 2); self.stats["err_" + code.decode(errors="replace")] += 1
            self.errs += 1
            if retry_after is not None:
                self.next_ok = max(self.next_ok, time.time() + min(900.0, retry_after))
                self.stats["retry_after"] += 1
            elif code in (b"429", b"503"):
                self.next_ok = max(self.next_ok, time.time() + 30 * 2 ** min(self.errs - 1, 4))
            return
        self.errs = 0

    def report(self):
        rt = sorted(self.rt) or [0.0]
        s = (f"pace {self.pace:.2f} s; answers n={len(self.rt)} mean {sum(rt) / len(rt):.2f} s median "
             f"{rt[len(rt) // 2]:.2f} s p95 {rt[int(len(rt) * 0.95)]:.2f} s; totals {dict(self.stats)}")
        self.rt = []
        return s


ADAPT = None


def _retry_after(hdr_file):
    try:
        v = None
        for line in open(hdr_file, errors="replace"):
            if line.lower().startswith("retry-after:"):
                v = line.split(":", 1)[1].strip()
        if not v:
            return None
        if v.isdigit():
            return float(v)
        import email.utils
        return max(0.0, email.utils.parsedate_to_datetime(v).timestamp() - time.time())
    except Exception:
        return None


def get(url, tries=4, max_time=300):
    ad = ADAPT
    hdr = None
    for k in range(tries):
        if ad:
            ad.wait()
        else:
            dt = PACE - (time.time() - _last[0])
            if dt > 0:
                time.sleep(dt)
        _last[0] = time.time()
        _nreq[0] += 1
        cmd = ["curl", "-sL", "--max-time", str(max_time), "-A", UA, "-w", "\n%{http_code}", url]
        if ad:
            hdr = os.path.join(tempfile.gettempdir(), f"portal_hdr{os.getpid()}")
            cmd[1:1] = ["-D", hdr]
        r = subprocess.run(cmd, capture_output=True)
        body, _, code = r.stdout.rpartition(b"\n")
        _code[0] = code.decode(errors="replace")
        if ad:
            ra = _retry_after(hdr) if code in (b"429", b"503") else None
            ad.done(time.time() - _last[0], code, ra)
        if r.returncode == 0 and code == b"200" and body:
            head = body[:5000].lower()
            html_page = head.lstrip()[:14] in (b"<!doctype html", ) or head.lstrip()[:5] == b"<html"
            if b"captcha" in head or (html_page and any(c in head for c in CHALLENGE)):
                raise Blocked(f"challenge page at {url}")
            return body
        if code == b"403" or (code == b"429" and not ad):
            raise Blocked(f"HTTP {code.decode()} at {url}")
        if code == b"404":
            return None
        if ad and code in (b"429", b"503") and k == tries - 1:
            raise Blocked(f"HTTP {code.decode()} on {tries} tries at {url} (backed off to {ad.pace:.1f} s)")
        if not ad:
            time.sleep(15 * 2 ** k)
        elif code not in (b"429", b"503"):
            time.sleep(15 * 2 ** k)     # network error / other 5xx: as before, on top of the pace increase
    return None


# ---------------------------------------------------------------- inventory
def first(rx, s, default=""):
    m = re.search(rx, s, re.S)
    return html.unescape(m.group(1).strip()) if m else default


def parse_records(xml):
    rows = []
    for r in xml.split("<record>")[1:]:
        if "text_newspaper" not in r:
            continue
        ark = first(r"<untl:meta qualifier=\"ark\">ark:/67531/([^<]+)<", r)
        date = first(r"<untl:date qualifier=\"creation\">([^<]+)<", r)
        phys = first(r"<untl:description qualifier=\"physical\">([^<]+)<", r)
        m = re.search(r"(\d+)\s*p(?:age|\.|\b)", phys)
        place = first(r"<untl:coverage qualifier=\"placeName\">([^<]+)<", r)
        parts = [p.strip() for p in place.split(" - ")]
        rows.append(dict(ark=ark, date=date, serial=first(r"<untl:title qualifier=\"serialtitle\">([^<]+)<", r),
                         lccn=first(r"<untl:identifier qualifier=\"LCCN\">([^<]+)<", r),
                         state=parts[1] if len(parts) > 1 else "", county=parts[2] if len(parts) > 2 else "",
                         town=parts[3] if len(parts) > 3 else "", pub_place=first(r"<untl:location>([^<]+)<", r),
                         pages=m.group(1) if m else "", language=first(r"<untl:language>([^<]+)<", r),
                         rights=first(r"<untl:rights qualifier=\"statement\">([^<]+)<", r),
                         access=first(r"<untl:rights qualifier=\"access\">([^<]+)<", r),
                         partner=first(r"<untl:institution>([^<]+)<", r)))
    return rows


FIELDS = ["ark", "date", "serial", "lccn", "state", "county", "town", "pub_place", "pages", "language", "rights",
          "access", "partner"]


def _inv_save(site, st, part):
    """Checkpoint the inventory on HF (portal/<site>/_inventory/), so any machine can resume it."""
    from huggingface_hub import HfApi, CommitOperationAdd
    pre = f"portal/{site}/_inventory/"
    ops = [CommitOperationAdd(pre + "partial.tsv.gz", gzip.compress(part.read_bytes())),
           CommitOperationAdd(pre + "state.json", json.dumps(st).encode())]
    for k in range(4):
        try:
            HfApi().create_commit(REPO, repo_type="dataset", operations=ops,
                                  commit_message=f"portal/{site}: inventory checkpoint ({st['rows']} issues)")
            return
        except Exception as e:
            log(site, f"inventory checkpoint failed ({e}); retry"); time.sleep(30 * 2 ** k)


def _inv_load(site, st_f, part):
    from huggingface_hub import hf_hub_download
    try:
        sp = hf_hub_download(REPO, f"portal/{site}/_inventory/state.json", repo_type="dataset", force_download=True)
        pp = hf_hub_download(REPO, f"portal/{site}/_inventory/partial.tsv.gz", repo_type="dataset", force_download=True)
    except Exception:
        return False
    part.write_bytes(gzip.decompress(Path(pp).read_bytes()))
    st_f.write_text(Path(sp).read_text())
    return True


def inventory(site, hours=0):
    """OAI harvest, resumable from the local state or the HF checkpoint. Returns True when complete."""
    base, oset = SITES[site]
    t_end = time.time() + hours * 3600 if hours else None
    w = ROOT / "work" / "portal" / site
    w.mkdir(parents=True, exist_ok=True)
    st_f, part = w / "oai_state.json", w / "inventory.partial.tsv"
    hf_st = None
    if not st_f.exists() or not part.exists():
        if _inv_load(site, st_f, part):
            log(site, "inventory resumed from the HF checkpoint")
    st = json.loads(st_f.read_text()) if st_f.exists() else {"token": None, "pages": 0, "rows": 0, "done": False}
    if st["done"]:
        log(site, "inventory already complete")
    else:
        if st["token"] is None and part.exists():
            part.unlink()
        if not part.exists():
            part.write_text("\t".join(FIELDS) + "\n")
        since = 0
        while True:
            if t_end and time.time() > t_end:
                _inv_save(site, st, part)
                log(site, f"inventory: time budget used at {st['rows']} issues; checkpoint on HF")
                return False
            url = (f"{base}/oai/?verb=ListRecords&resumptionToken={st['token']}" if st["token"] else
                   f"{base}/oai/?verb=ListRecords&metadataPrefix=untl&set={oset}")
            body = get(url, max_time=600)
            if body is None:
                _inv_save(site, st, part)
                raise SystemExit(f"OAI request failed: {url}")
            xml = body.decode("utf-8", "replace")
            rows = parse_records(xml)
            with open(part, "a") as f:
                for r in rows:
                    f.write("\t".join(r[k].replace("\t", " ").replace("\n", " ") for k in FIELDS) + "\n")
            tok = re.search(r"<resumptionToken[^>]*>([^<]*)<", xml)
            st["pages"] += 1; st["rows"] += len(rows)
            st["token"] = tok.group(1) if tok and tok.group(1) else None
            st["done"] = st["token"] is None
            st_f.write_text(json.dumps(st))
            since += 1
            if st["pages"] % 20 == 0 or st["done"]:
                log(site, f"inventory: {st['pages']} OAI pages, {st['rows']} newspaper issues")
            if since >= 50 or st["done"]:
                _inv_save(site, st, part); since = 0
            if st["done"]:
                break
    out = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(part, "rb") as f, gzip.open(out, "wb") as g:
        g.write(f.read())
    log(site, f"inventory written: {out}")
    return True


# ---------------------------------------------------------------- sample
def sample(site):
    inv = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    ca = set()
    with open(ROOT / "data" / "raw" / "ca_titles.csv") as f:
        for r in csv.DictReader(f):
            ca.add(r.get("lccn", "").strip())
    by = collections.defaultdict(list)     # (paper, yyyymm) -> issues
    with gzip.open(inv, "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            d = r["date"]
            if not re.match(r"\d{4}-\d\d-\d\d$", d) or not ("1850" <= d[:4] <= "1922") or r["access"] not in ("", "public"):
                continue
            paper = r["lccn"] or f"{r['serial']}|{r['town']}"
            by[(paper, d[:7])].append(r)
    picks = []
    years = collections.defaultdict(set)
    for (paper, ym), L in by.items():
        L.sort(key=lambda r: (r["date"], r["ark"]))
        years[(paper, ym[:4])].add(ym[5:])
        picks.append((paper, ym, L[0]))
    yearly = {}
    for (paper, y), ms in years.items():
        yearly[(paper, y)] = next((m for m in ("10", "04", "07", "01") if m in ms), min(ms))
    rows = []
    for paper, ym, r in picks:
        m = ym[5:]
        layer = 1 if yearly[(paper, ym[:4])] == m else 2 if m in ("01", "04", "07", "10") else 3
        rows.append(dict(r, paper=paper, layer=layer, in_ca=int(r["lccn"] in ca),
                         issue=f"P{site}_{r['ark']}_{r['date'].replace('-', '')}"))
    rows.sort(key=lambda r: (r["layer"], r["in_ca"], r["date"], r["paper"]))
    out = ROOT / "data" / "portal" / site / "sample.tsv.gz"
    cols = ["issue", "layer", "in_ca", "paper"] + FIELDS
    with gzip.open(out, "wt") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    c = collections.Counter((r["layer"], r["in_ca"]) for r in rows)
    log(site, f"sample: {len(rows)} issues; by (layer, in_ca): {dict(sorted(c.items()))}; "
              f"{len({r['paper'] for r in rows})} papers")


# ---------------------------------------------------------------- fetch
def words_to_alto(words, W, H):
    """Group word boxes into lines (same row, close gaps) and write a minimal ALTO for locate.lines()."""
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


def hf_done(site):
    from huggingface_hub import HfApi
    done = set()
    try:
        files = [f.path for f in HfApi().list_repo_tree(REPO, path_in_repo=f"portal/{site}/done", repo_type="dataset")
                 if f.path.endswith(".txt")]
    except Exception:
        files = []
    from huggingface_hub import hf_hub_download
    for f in files:
        p = hf_hub_download(REPO, f, repo_type="dataset")
        done |= set(Path(p).read_text().split())
    return done, len(files)


def fetch_plan(site, done, weekly_on=True):
    """[(tier, row)] still to fetch. With weekly_on (default): monthly rows of undecided town-decades, then open
    town-decades' monthly rows and weekly fill, then empty town-decades' monthly rows (scripts/portal/weekly.py,
    rebuilt from the results on HF). Without it: the monthly sample in claim order, as before."""
    with gzip.open(ROOT / "data" / "portal" / site / "sample.tsv.gz", "rt") as f:
        sample = list(csv.DictReader(f, delimiter="\t"))
    if not weekly_on:
        return [("M", r) for r in sample if r["issue"] not in done]
    import weekly
    results = weekly.load_results(site)
    status = weekly.screen(sample, results)
    with gzip.open(ROOT / "data" / "portal" / site / "inventory.tsv.gz", "rt") as f:
        inv = list(csv.DictReader(f, delimiter="\t"))
    rows = weekly.weekly_rows(site, inv, sample, results, status)
    p = weekly.plan(sample, rows, status, done | set(results))
    c = collections.Counter(s["status"] for s in status.values())
    log(site, f"plan: town-decades {dict(c)}; to fetch by tier {dict(collections.Counter(t for t, _ in p))} "
              f"(A screening, B open monthly, W weekly fill, C empty monthly); weekly rows with usual pages "
              f"{sum(1 for r in rows if r['usual_pages'])} of {len(rows)}")
    return p


def fetch(site, hours, shard_size, max_issues, weekly_on=True):
    import prelocate  # noqa  (read-only use of the project's region finder)
    base, _ = SITES[site]
    t_end = time.time() + hours * 3600 if hours else None
    done, n_shards = hf_done(site)
    w = ROOT / "work" / "portal" / site / "fetch"
    w.mkdir(parents=True, exist_ok=True)
    local_done = w / "issues.jsonl"      # issues processed but not yet shipped in a shard
    pending = [json.loads(l) for l in open(local_done)] if local_done.exists() else []
    done |= {p["issue"] for p in pending}
    todo = fetch_plan(site, done, weekly_on)
    log(site, f"fetch: {len(done)} issues done, {len(todo)} to go, {n_shards} shards on HF")
    if not todo:
        (w.parent / "ALL_DONE").touch()
    n, dead, stats = 0, 0, collections.Counter()
    for tier, r in todo:
        if (t_end and time.time() > t_end) or (max_issues and n >= max_issues):
            break
        n0 = _nreq[0]
        try:
            rec = fetch_issue(site, base, r, w, prelocate)
        except Blocked as e:
            log(site, f"STOPPED: {e}")
            ship(site, w, n_shards, final=True)
            sys.exit(75)
        if rec is None:
            dead = dead + 1 if _code[0] != "404" else 0       # a 404 is a missing item, not a dead host
            log(site, f"{r['issue']}: manifest missing (HTTP {_code[0]}), skipped ({dead} in a row)")
            if dead >= DEAD_AFTER:
                log(site, f"STOPPED: {dead} issues in a row without a manifest: host unreachable from this runner")
                ship(site, w, n_shards, final=True)
                sys.exit(75)
            continue
        dead = 0
        rec["manifest"]["requests"] = _nreq[0] - n0
        rec["manifest"]["tier"] = tier
        stats[tier + "_n"] += 1; stats[tier + "_req"] += _nreq[0] - n0
        with open(local_done, "a") as f:
            f.write(json.dumps(rec) + "\n")
        n += 1
        if n % 50 == 0:
            log(site, "requests per issue so far: " + ", ".join(
                f"{t} {stats[t + '_req'] / stats[t + '_n']:.2f} ({stats[t + '_n']})" for t in "ABWCM" if stats[t + "_n"]))
        if sum(1 for _ in open(local_done)) >= shard_size:
            n_shards = ship(site, w, n_shards)
    ship(site, w, n_shards, final=True)
    log(site, f"fetch: stopped after {n} issues this run; requests per issue: " + ", ".join(
        f"{t} {stats[t + '_req'] / stats[t + '_n']:.2f} ({stats[t + '_n']})" for t in "ABWCM" if stats[t + "_n"]))


def page_words(raw):
    words = []
    if raw:
        for a in json.loads(raw).get("resources", []):
            m = re.search(r"xywh=(\d+),(\d+),(\d+),(\d+)", a.get("on", ""))
            t = a.get("resource", {}).get("chars", "")
            if m and t:
                words.append([t] + [int(v) for v in m.groups()])
    return words


def fetch_issue(site, base, r, w, prelocate):
    """Manifest, then page OCR -> regions, then images of pages with a region (or of pages without OCR).
    With r["usual_pages"] (weekly fill rows): those pages' OCR first; if one shows a non-distant candidate region the
    other pages are skipped (recorded in "page_filter"), else every other page is read as usual."""
    ark = r["ark"]
    man = get(f"{base}/ark:/67531/{ark}/manifest/")
    if not man:
        return None
    canv = json.loads(man)["sequences"][0]["canvases"]
    n = len(canv)
    usual = [int(x) for x in (r.get("usual_pages") or "").split(",") if x.strip().isdigit() and 1 <= int(x) <= n]
    order = usual + [s for s in range(1, n + 1) if s not in usual]
    pages, regs, no_ocr, ocr_lines, skipped = {}, [], [], [], []
    for i, s in enumerate(order):
        if usual and i == len(usual) and any(not x.get("distant_hint") for x in regs):
            skipped = order[i:]
            break
        c = canv[s - 1]
        W, H = c.get("width") or 2000, c.get("height") or 3000
        svc = c["images"][0]["resource"]["service"]["@id"]
        words = page_words(get(f"{base}/ark:/67531/{ark}/m1/{s}/annotations/ocr/"))
        if not words:
            pages[s] = {"page_seq": s, "ocr": False, "note": "no OCR on portal", "iiif_base": svc}; no_ocr.append(s)
            continue
        ocr_lines.append({"issue": r["issue"], "page_seq": s, "width": W, "height": H, "words": words})
        tmp = w / "page.xml"
        tmp.write_text(words_to_alto(words, W, H))
        p = {"page_id": f"{r['issue']}_s{s:02d}", "page_seq": s, "lccn": r["lccn"]}
        try:
            pg, rs = prelocate.page_regions(str(tmp), p, langs=None)
        except Exception as e:
            pg, rs = {"page_seq": s, "ocr": True, "note": f"region finder failed: {e}"}, []
        pg["iiif_base"] = svc
        pages[s] = pg; regs += rs
    want = sorted({x["page_seq"] for x in regs}) or sorted(no_ocr)
    imgs = []
    (w / "images").mkdir(exist_ok=True)
    for s in want:
        svc = pages[s]["iiif_base"]
        src = f"{svc}/full/max/0/default.jpg"
        body = get(src)
        if not body:
            continue
        fn = f"{r['issue']}_s{s:02d}.jpg"
        (w / "images" / fn).write_bytes(body)
        c = canv[s - 1]
        imgs.append({"page_seq": s, "file": fn, "width": c.get("width"), "height": c.get("height"), "bytes": len(body),
                     "src_url": src, "src_bytes": len(body), "regions": [x["box"] for x in regs if x["page_seq"] == s]})
    reg = {"issue": r["issue"], "pages": [pages[s] for s in sorted(pages)], "regions": regs,
           "pages_without_ocr": sorted(no_ocr), "n_pages": n}
    if usual:
        reg["page_filter"] = {"usual_pages": usual, "skipped": sorted(skipped),
                              "rule": "usual pages first; the rest skipped only when a usual page has a non-distant "
                                      "candidate region (scripts/portal/weekly.py)"}
    return {"issue": r["issue"], "ocr": ocr_lines, "regions": reg,
            "manifest": {"issue": r["issue"], "rank": int(r["layer"]), "lccn": r["lccn"], "date": r["date"],
                         "edition": 1, "n_pages": n, "ark": ark, "serial": r["serial"], "town": r["town"],
                         "county": r["county"], "state": r["state"], "in_ca": int(r.get("in_ca") or 0),
                         "source": SITES[site][0], "note": "" if regs else "no candidate region",
                         "pages_skipped": sorted(skipped), "pages": imgs}}


_upload = [None]     # the shard upload running in the background (one at a time)


def ship(site, w, n_shards, final=False):
    """Pack the pending issues into shard n_shards and upload it in one HF commit, in a background thread, so fetching
    goes on meanwhile (a 200-issue shard took 2-4 minutes to upload, ~4% of a job, with the host idle). The previous
    upload is waited for first; final=True also waits for this one. Images go into the tar at once and are deleted."""
    import threading
    local_done = w / "issues.jsonl"
    if _upload[0] is not None:
        _upload[0].join()
        _upload[0] = None
    if not local_done.exists() or local_done.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(local_done)]
    from huggingface_hub import HfApi, CommitOperationAdd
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
    held = w / f"{shard}.issues.jsonl"          # kept until the upload succeeds
    local_done.rename(held)
    pre = f"portal/{site}/"
    ops = [CommitOperationAdd(pre + f"page_images/{shard}.tar", str(tp)),
           CommitOperationAdd(pre + f"page_images/{shard}.manifest.jsonl", man),
           CommitOperationAdd(pre + f"ocr/{shard}.jsonl.gz", ocr),
           CommitOperationAdd(pre + f"regions/{shard}.jsonl.gz", reg),
           CommitOperationAdd(pre + f"done/{shard}.txt", ids)]
    n_img = sum(len(r["manifest"]["pages"]) for r in recs)

    def up():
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
        log(site, f"shipped {shard}: {len(recs)} issues, {n_img} images, {nb / 1e6:.0f} MB")
    th = threading.Thread(target=up)
    th.start()
    _upload[0] = th
    if final:
        th.join(); _upload[0] = None
    return n_shards + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch"])
    ap.add_argument("--site", choices=list(SITES), required=True)
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=200)
    ap.add_argument("--max-issues", type=int, default=0)
    ap.add_argument("--no-weekly", action="store_true", help="fetch the monthly sample only, in claim order")
    a = ap.parse_args()
    if a.cmd == "inventory":
        try:
            sys.exit(0 if inventory(a.site, a.hours) else 3)
        except Blocked as e:
            log(a.site, f"inventory STOPPED: {e}")
            sys.exit(75)
    elif a.cmd == "sample":
        sample(a.site)
    else:
        fetch(a.site, a.hours, a.shard_size, a.max_issues, not a.no_weekly)


if __name__ == "__main__":
    main()
