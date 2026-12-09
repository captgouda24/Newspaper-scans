"""Scrape the monthly sample of Nebraska papers on Advantage Archives' older platform (*.advantage-preservation.com) to
Hugging Face. The owner confirmed (2026-12-09) these sites may be scraped; robots.txt there names only Twitterbot.

  python3 -I scripts/portal/adv_scrape.py inventory              # title list per host -> data/portal/adv/titles.tsv
  python3 -I scripts/portal/adv_scrape.py sample                 # -> data/portal/adv/sample.tsv.gz (claim order)
  python3 -I scripts/portal/adv_scrape.py fetch [--hours H] [--shard-size 100]

All hosts are treated as one server: one request at a time, PACE seconds apart, project User-Agent; stop on 403/429.

How the platform serves pages (tested 2026-12-09):
  browse a month:  /search?t=<pubID>&i=t&bdd=<decade>&by=<year>&bm=<month>&bcn=<result page>   (10 page hits a page,
                   each a link /viewer/?...&fn=<title>_usa_nebraska_<town>_<yyyymmdd>_<lang>_<page>&...)
  one page:        the viewer page's iframe names PubdateId=<n>; /viewer/GetPdfFile?<n> = that page as a PDF
                   (1-bit JBIG2 300 ppi + OCR text layer). PubdateIds of one issue's pages are consecutive; we read
                   the ids of the first and last page and fall back to one viewer request per page if they are not.
Sample: titles with >= 100 pages and >= 50 pages a year; one issue per title per month, years 1850-1922, the month's first issue. Claim order: layer 1 one issue per
title-year (October, else April, July, January), 2 quarterly, 3 other months; within a layer, title-years whose town
has no Chronicling America issue that year (output/analysis_panel/nebraska/gap_town_years.csv) first.
Per issue: every page's PDF -> pdftotext -bbox-layout -> minimal ALTO -> scripts/markets/prelocate.page_regions;
keep the PDFs of pages with a candidate region (else all pages when the issue has no text layer).
HF (captgouda24/newspaper-ads-data): portal/adv/pages/<shard>.tar (manifest.jsonl + PDFs), portal/adv/ocr/<shard>.jsonl.gz
(words with boxes, every page), portal/adv/regions/<shard>.jsonl.gz, portal/adv/done/<shard>.txt (sample units done,
including empty months). Unit id: Padv_<host>_<pubID>_<YYYYMM>.
"""
import argparse, collections, csv, gzip, html, io, json, os, re, subprocess, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, HERE)
import unt_scrape as U  # noqa: E402  (get(), pacing, Blocked)

ROOT = Path(HERE).parents[1]
REPO = U.REPO
NEB = ROOT / "output" / "analysis_panel" / "nebraska"
D = ROOT / "data" / "portal" / "adv"
W = ROOT / "work" / "portal" / "adv"
U.PACE = 3.0
GAP = 0.2       # max gap (x line height) between fragments of one letter-spaced word


def log(msg):
    U.log("adv", msg)


def hosts():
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


def sample():
    neb = {}
    with open(NEB / "nebraska_digitized_newspapers.csv") as f:
        for r in csv.DictReader(f):
            neb.setdefault((r["host"], norm(r["title"])), r["town"])
    gap = set()
    with open(NEB / "gap_town_years.csv") as f:
        for r in csv.DictReader(f):
            gap.add((r["town"], int(r["year"])))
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


def fetch_unit(u, prelocate):
    mi = month_issue(u)
    if mi is None:
        return {"unit": u["unit"], "empty": True}
    date, pages = mi
    ids = {}
    p0, plast = pages[0], pages[-1]
    i0 = pubdate_id(p0[1])
    il = pubdate_id(plast[1]) if len(pages) > 1 else i0
    if i0 is not None and il is not None and il - i0 == plast[0] - p0[0]:
        ids = {p: i0 + (p - p0[0]) for p, _ in pages}
    else:
        for p, url in pages:
            ids[p] = pubdate_id(url)
    issue = f"{u['unit']}_{date}"
    (W / "pdf").mkdir(parents=True, exist_ok=True)
    pgs, regs, no_text, ocr, keep = [], [], [], [], []
    for p, url in pages:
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
    return {"unit": u["unit"], "issue": issue, "ocr": ocr,
            "regions": {"issue": issue, "pages": pgs, "regions": regs, "pages_without_ocr": no_text},
            "manifest": {"issue": issue, "unit": u["unit"], "rank": int(u["layer"]), "host": u["host"],
                         "pub_id": u["pub_id"], "title": u["title"], "town": u["town"], "state": "Nebraska",
                         "date": f"{date[:4]}-{date[4:6]}-{date[6:]}", "n_pages": len(pages), "gap": int(u["gap"]),
                         "source": f"https://{u['host']}", "note": "" if regs else "no candidate region",
                         "pages": files}}


def ship(n_shards):
    pend = W / "units.jsonl"
    if not pend.exists() or pend.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(pend)]
    full = [r for r in recs if not r.get("empty")]
    from huggingface_hub import HfApi, CommitOperationAdd
    shard = f"{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}"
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
    pre = "portal/adv/"
    ops = [CommitOperationAdd(pre + f"pages/{shard}.tar", str(tp)),
           CommitOperationAdd(pre + f"pages/{shard}.manifest.jsonl", man),
           CommitOperationAdd(pre + f"ocr/{shard}.jsonl.gz", ocr),
           CommitOperationAdd(pre + f"regions/{shard}.jsonl.gz", reg),
           CommitOperationAdd(pre + f"done/{shard}.txt", ids)]
    for k in range(5):
        try:
            HfApi().create_commit(REPO, repo_type="dataset", operations=ops,
                                  commit_message=f"portal/adv: shard {shard} ({len(full)} issues, {len(recs)} units)")
            break
        except Exception as e:
            log(f"upload of {shard} failed ({e}); retry"); time.sleep(60 * 2 ** k)
    else:
        log(f"upload of {shard} failed 5 times; keeping local files"); return n_shards
    nb = tp.stat().st_size
    for r in full:
        for p in r["manifest"]["pages"]:
            (W / "pdf" / p["file"]).unlink(missing_ok=True)
    tp.unlink(); pend.unlink()
    log(f"shipped {shard}: {len(recs)} units, {len(full)} issues, {nb / 1e6:.0f} MB")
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


def fetch(hours, shard_size, max_units):
    import prelocate  # noqa
    W.mkdir(parents=True, exist_ok=True)
    t_end = time.time() + hours * 3600 if hours else None
    done, n_shards = hf_done()
    pend = W / "units.jsonl"
    if pend.exists():
        for l in open(pend):
            r = json.loads(l); done[r["unit"]] = "empty" if r.get("empty") else r["issue"]
    with gzip.open(D / "sample.tsv.gz", "rt") as f:
        units = list(csv.DictReader(f, delimiter="\t"))
    by_year = collections.defaultdict(list)
    for v in units:
        by_year[f"Padv_{v['host'].split('.')[0]}_{v['pub_id']}_{v['year']}"].append(v)
    empty_years = set()
    # a title-year already has its yearly issue if any of its units produced an issue
    have_year = {u.rsplit("_", 1)[0] + "_" + u.rsplit("_", 1)[1][:4] for u, w in done.items() if w != "empty"}
    log(f"fetch: {len(done)} units done, {len(units) - len(done)} to go, {n_shards} shards on HF")
    if all(u["unit"] in done for u in units):
        (W / "ALL_DONE").touch()
    n = 0
    for u in units:
        if u["unit"] in done:
            continue
        if (t_end and time.time() > t_end) or (max_units and n >= max_units):
            break
        key = f"Padv_{u['host'].split('.')[0]}_{u['pub_id']}_{u['year']}"
        try:
            rec = fetch_unit(u, prelocate)
        except U.Blocked as e:
            log(f"STOPPED: {e}"); ship(n_shards); sys.exit(75)
        recs = [rec]
        if rec.get("empty") and key not in empty_years:
            if year_count(u) == 0:        # the whole title-year is missing: mark its other months too
                empty_years.add(key)
        if rec.get("empty") and key in empty_years:
            recs += [{"unit": v["unit"], "empty": True, "note": "year empty"} for v in by_year.get(key, [])
                     if v["unit"] not in done and v["unit"] != u["unit"]]
        with open(pend, "a") as f:
            for r2 in recs:
                f.write(json.dumps(r2) + "\n")
                done[r2["unit"]] = "empty" if r2.get("empty") else r2["issue"]
        if not rec.get("empty"):
            have_year.add(key)
        n += 1
        if sum(1 for _ in open(pend)) >= shard_size:
            n_shards = ship(n_shards)
    ship(n_shards)
    log(f"fetch: stopped after {n} units this run")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "sample", "fetch"])
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=100)
    ap.add_argument("--max-units", type=int, default=0)
    a = ap.parse_args()
    {"inventory": inventory, "sample": sample}.get(a.cmd, lambda: fetch(a.hours, a.shard_size, a.max_units))()


if __name__ == "__main__":
    main()
