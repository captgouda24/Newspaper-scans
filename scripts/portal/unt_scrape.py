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
import argparse, collections, csv, gzip, html, io, json, os, re, subprocess, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
UA = "newspaper-scans-research (historical farm-price study; github.com/captgouda24/Newspaper-scans)"
SITES = {"tx": ("https://texashistory.unt.edu", "collection:TDNP"),
         "ok": ("https://gateway.okhistory.org", "collection:ODNP")}
PACE = 3.2          # seconds between requests to one host (robots: Crawl-delay 3, Request-rate 1/3)
_last = [0.0]


class Blocked(Exception):
    pass


def log(site, msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    d = ROOT / "work" / "portal" / site
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "log.txt", "a") as f:
        f.write(line + "\n")


def get(url, tries=4, max_time=300):
    for k in range(tries):
        dt = PACE - (time.time() - _last[0])
        if dt > 0:
            time.sleep(dt)
        _last[0] = time.time()
        r = subprocess.run(["curl", "-sL", "--max-time", str(max_time), "-A", UA, "-w", "\n%{http_code}", url],
                           capture_output=True)
        body, _, code = r.stdout.rpartition(b"\n")
        if r.returncode == 0 and code == b"200" and body:
            if b"challenge-platform" in body[:5000] or b"captcha" in body[:5000].lower():
                raise Blocked(f"challenge page at {url}")
            return body
        if code in (b"403", b"429"):
            raise Blocked(f"HTTP {code.decode()} at {url}")
        if code == b"404":
            return None
        time.sleep(15 * 2 ** k)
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


def inventory(site):
    base, oset = SITES[site]
    w = ROOT / "work" / "portal" / site
    w.mkdir(parents=True, exist_ok=True)
    st_f, part = w / "oai_state.json", w / "inventory.partial.tsv"
    st = json.loads(st_f.read_text()) if st_f.exists() else {"token": None, "pages": 0, "rows": 0, "done": False}
    if st["done"]:
        log(site, "inventory already complete")
    else:
        if st["token"] is None and part.exists():
            part.unlink()
        if not part.exists():
            part.write_text("\t".join(FIELDS) + "\n")
        while True:
            url = (f"{base}/oai/?verb=ListRecords&resumptionToken={st['token']}" if st["token"] else
                   f"{base}/oai/?verb=ListRecords&metadataPrefix=untl&set={oset}")
            body = get(url, max_time=600)
            if body is None:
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
            if st["pages"] % 20 == 0 or st["done"]:
                log(site, f"inventory: {st['pages']} OAI pages, {st['rows']} newspaper issues")
            if st["done"]:
                break
    out = ROOT / "data" / "portal" / site / "inventory.tsv.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(part, "rb") as f, gzip.open(out, "wb") as g:
        g.write(f.read())
    log(site, f"inventory written: {out}")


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


BLOCK_HOURS = 3.0    # after a refusal (403/429/challenge) every run skips the site this long, then tries again


def block_until(site):
    """Unix time until which the site is backed off (HF portal/<site>/block.json), or 0."""
    from huggingface_hub import hf_hub_download
    try:
        p = hf_hub_download(REPO, f"portal/{site}/block.json", repo_type="dataset", force_download=True)
        return float(json.loads(Path(p).read_text()).get("until", 0))
    except Exception:
        return 0.0


def set_block(site, reason):
    """Record a refusal: back off BLOCK_HOURS (doubling while refusals continue, at most 24 h)."""
    from huggingface_hub import HfApi, hf_hub_download
    prev = {}
    try:
        prev = json.loads(Path(hf_hub_download(REPO, f"portal/{site}/block.json", repo_type="dataset",
                                               force_download=True)).read_text())
    except Exception:
        pass
    streak = prev.get("streak", 0) + 1 if prev.get("until", 0) > time.time() - 6 * 3600 else 1
    hours = min(24.0, BLOCK_HOURS * 2 ** (streak - 1))
    rec = {"until": time.time() + hours * 3600, "until_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + hours * 3600)),
           "reason": reason, "streak": streak, "at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())}
    try:
        HfApi().upload_file(path_or_fileobj=json.dumps(rec).encode(), path_in_repo=f"portal/{site}/block.json",
                            repo_id=REPO, repo_type="dataset", commit_message=f"portal/{site}: backing off {hours:g} h")
    except Exception as e:
        print(f"could not record the block: {e}", flush=True)
    return hours


def clear_block(site):
    """After a run that fetched without refusal, reset the streak (keeps the file, until=0)."""
    from huggingface_hub import HfApi
    try:
        HfApi().upload_file(path_or_fileobj=json.dumps({"until": 0, "streak": 0}).encode(),
                            path_in_repo=f"portal/{site}/block.json", repo_id=REPO, repo_type="dataset",
                            commit_message=f"portal/{site}: no block")
    except Exception:
        pass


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


def fetch(site, hours, shard_size, max_issues):
    import prelocate  # noqa  (read-only use of the project's region finder)
    base, _ = SITES[site]
    t_end = time.time() + hours * 3600 if hours else None
    bu = block_until(site)
    if bu > time.time():
        log(site, f"backing off after a refusal until {time.strftime('%Y-%m-%d %H:%M', time.gmtime(bu))} UTC; not fetching")
        return
    blocked_before = bu > 0
    done, n_shards = hf_done(site)
    w = ROOT / "work" / "portal" / site / "fetch"
    w.mkdir(parents=True, exist_ok=True)
    local_done = w / "issues.jsonl"      # issues processed but not yet shipped in a shard
    pending = [json.loads(l) for l in open(local_done)] if local_done.exists() else []
    done |= {p["issue"] for p in pending}
    with gzip.open(ROOT / "data" / "portal" / site / "sample.tsv.gz", "rt") as f:
        todo = [r for r in csv.DictReader(f, delimiter="\t") if r["issue"] not in done]
    log(site, f"fetch: {len(done)} issues done, {len(todo)} to go, {n_shards} shards on HF")
    n = 0
    for r in todo:
        if (t_end and time.time() > t_end) or (max_issues and n >= max_issues):
            break
        try:
            rec = fetch_issue(site, base, r, w, prelocate)
        except Blocked as e:
            h = set_block(site, str(e))
            log(site, f"STOPPED: {e}; backing off {h:g} h")
            ship(site, w, n_shards, final=True)
            sys.exit(75)
        if rec is None:
            log(site, f"{r['issue']}: manifest missing, skipped")
            continue
        with open(local_done, "a") as f:
            f.write(json.dumps(rec) + "\n")
        n += 1
        if sum(1 for _ in open(local_done)) >= shard_size:
            n_shards = ship(site, w, n_shards)
    ship(site, w, n_shards, final=True)
    if blocked_before and n:
        clear_block(site)
    log(site, f"fetch: stopped after {n} issues this run")


def fetch_issue(site, base, r, w, prelocate):
    ark = r["ark"]
    man = get(f"{base}/ark:/67531/{ark}/manifest/")
    if not man:
        return None
    canv = json.loads(man)["sequences"][0]["canvases"]
    pages, regs, no_ocr, ocr_lines = [], [], [], []
    for s, c in enumerate(canv, 1):
        W, H = c.get("width") or 2000, c.get("height") or 3000
        svc = c["images"][0]["resource"]["service"]["@id"]
        raw = get(f"{base}/ark:/67531/{ark}/m1/{s}/annotations/ocr/")
        words = []
        if raw:
            for a in json.loads(raw).get("resources", []):
                m = re.search(r"xywh=(\d+),(\d+),(\d+),(\d+)", a.get("on", ""))
                t = a.get("resource", {}).get("chars", "")
                if m and t:
                    words.append([t] + [int(v) for v in m.groups()])
        if not words:
            pages.append({"page_seq": s, "ocr": False, "note": "no OCR on portal", "iiif_base": svc}); no_ocr.append(s)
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
        pages.append(pg); regs += rs
    want = sorted({x["page_seq"] for x in regs}) or no_ocr
    imgs = []
    (w / "images").mkdir(exist_ok=True)
    for s in want:
        svc = pages[s - 1]["iiif_base"]
        src = f"{svc}/full/max/0/default.jpg"
        body = get(src)
        if not body:
            continue
        fn = f"{r['issue']}_s{s:02d}.jpg"
        (w / "images" / fn).write_bytes(body)
        c = canv[s - 1]
        imgs.append({"page_seq": s, "file": fn, "width": c.get("width"), "height": c.get("height"), "bytes": len(body),
                     "src_url": src, "src_bytes": len(body), "regions": [x["box"] for x in regs if x["page_seq"] == s]})
    return {"issue": r["issue"], "ocr": ocr_lines,
            "regions": {"issue": r["issue"], "pages": pages, "regions": regs, "pages_without_ocr": no_ocr},
            "manifest": {"issue": r["issue"], "rank": int(r["layer"]), "lccn": r["lccn"], "date": r["date"],
                         "edition": 1, "n_pages": len(canv), "ark": ark, "serial": r["serial"], "town": r["town"],
                         "county": r["county"], "state": r["state"], "in_ca": int(r["in_ca"]),
                         "source": SITES[site][0], "note": "" if regs else "no candidate region", "pages": imgs}}


def ship(site, w, n_shards, final=False):
    """Pack the pending issues into shard n_shards and upload it in one HF commit; then clear local files."""
    local_done = w / "issues.jsonl"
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
    pre = f"portal/{site}/"
    ops = [CommitOperationAdd(pre + f"page_images/{shard}.tar", str(tp)),
           CommitOperationAdd(pre + f"page_images/{shard}.manifest.jsonl", man),
           CommitOperationAdd(pre + f"ocr/{shard}.jsonl.gz", ocr),
           CommitOperationAdd(pre + f"regions/{shard}.jsonl.gz", reg),
           CommitOperationAdd(pre + f"done/{shard}.txt", ids)]
    for k in range(5):
        try:
            HfApi().create_commit(REPO, repo_type="dataset", operations=ops,
                                  commit_message=f"portal/{site}: shard {shard} ({len(recs)} issues)")
            break
        except Exception as e:
            log(site, f"upload of {shard} failed ({e}); retry")
            time.sleep(60 * 2 ** k)
    else:
        log(site, f"upload of {shard} failed 5 times; keeping local files")
        return n_shards
    nb = tp.stat().st_size
    for r in recs:
        for p in r["manifest"]["pages"]:
            (w / "images" / p["file"]).unlink(missing_ok=True)
    tp.unlink(); local_done.unlink()
    log(site, f"shipped {shard}: {len(recs)} issues, {sum(len(r['manifest']['pages']) for r in recs)} images, "
              f"{nb / 1e6:.0f} MB")
    return n_shards + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch"])
    ap.add_argument("--site", choices=list(SITES), required=True)
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=200)
    ap.add_argument("--max-issues", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "inventory":
        inventory(a.site)
    elif a.cmd == "sample":
        sample(a.site)
    else:
        fetch(a.site, a.hours, a.shard_size, a.max_issues)


if __name__ == "__main__":
    main()
