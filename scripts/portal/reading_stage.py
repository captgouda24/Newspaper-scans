"""Stage portal (non-Chronicling America) newspaper issues for the market_local reading queue.

The portal scrapes (Advantage Archives' older Nebraska sites: scripts/portal/adv_scrape.py; UNL Nebraska Newspapers:
scripts/nebraska/unl_scrape.py, both on branch claude/nebraska-sources) keep, per issue, the portal's own OCR run
through the project's region finder (regions) and the images of the pages with a candidate market region. This script
turns those into what the CA reading pipeline already reads, so a volunteer's feeder prepares and reads a portal issue
exactly like a CA issue (same prompts, same issue.json), with no loc.gov request and no OCR of our own:

  market_local/bulk_regions/portal/<site>-<shard>.jsonl.gz      the issue's regions (bulk_prelocate.py schema), plus
                                                                 "portal": where it comes from
  market_local/page_images/portal/<site>-<shard>.tar           the market pages (bulk_images.py layout: manifest.jsonl
  market_local/page_images/portal/<site>-<shard>.manifest.jsonl  first, then the pages), read by staged_images.py
  (batch name "portal/<site>-<shard>": one staged shard per source shard on Hugging Face)
  data/markets/bulk_regions/portal/<site>-<shard>.jsonl.gz       a copy of the regions in the repo (main), as for CA
                                                                 batches: feeder.py reads it first, so volunteers need
                                                                 Hugging Face only for the page images. `stage` and
                                                                 `queue-files` write it; commit it to main (data only,
                                                                 no volunteer restart) when the queue files go live.
                                                                 (scripts/portal/stage_new.sh, run by the scrape jobs
                                                                 on claude/nebraska-sources, stages from a temporary
                                                                 copy of this script and commits nothing to main: new
                                                                 shards reach the queue, and the repo, only through
                                                                 `queue-files`.)

and the queue's source (tasks/sources/markets_portal.json + index_markets_portal.tsv.gz + titles/portal_titles.json on
queue-state) plus data/portal/reading_titles.csv (the papers' town, coordinates and language for the reader's PAPER
line, the market-place lookup and the screen; same columns as data/raw/ca_titles.csv).

Which issues: those with at least one non-distant candidate region on a page whose image the scrape kept (--strong:
only "strong" ones, a region naming >= 2 commodities with >= 4 digits, scripts/portal/weekly.py). The task holds only
those kept pages. Ids: title "adv<pub_id>" (Advantage publication id) or "unl<lccn>" (UNL; namespaced so they never
collide with a CA task), issue ML_<title>_<YYYYMMDD>e<ed>, page <title>_<YYYYMMDD>_e<ed>_s<NN> (as queue.py builds).
Images: Advantage pages are 1-bit JBIG2 PDFs (300 ppi) -> lossless 1-bit PNG at native size (pdftoppm -mono; ~2x the
PDF, a grey JPEG would be 5-10x); UNL pages are already JPEGs (IIIF pct:75) and are copied as they are.

  python3 -I scripts/portal/reading_stage.py count [--strong]                 # issues that would become tasks
  python3 -I scripts/portal/reading_stage.py stage [--sites adv unl] [--limit-adv 20 --limit-unl 10] [--strong]
                                                   [--upload] [--force]       # build (and upload) the staged shards
  python3 -I scripts/portal/reading_stage.py queue-files --out DIR            # source + index + titles from what is
                                                                                staged on HF (copy into queue-state)
  python3 -I scripts/portal/reading_stage.py dryrun [--n 3]                    # tasks + a feeder's preparation of
                                                                                staged issues, in a scratch folder

Order of the portal index: layer (1 one issue per paper-year, 2 quarterly, 3 monthly, 4-5 weekly fill: the scrape's
own claim order), then date. queue.py puts the whole portal source right after CA's Nebraska rows (merge_after,
"after" in markets_portal.json). Needs: huggingface_hub, Pillow, pdftoppm (poppler) for Advantage pages.
"""
import argparse, collections, csv, gzip, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "captgouda24/newspaper-ads-data"
STAGE_REGIONS = "market_local/bulk_regions/portal/"
STAGE_IMAGES = "market_local/page_images/portal/"
REPO_REGIONS = ROOT / "data" / "markets" / "bulk_regions" / "portal"     # the repo copy of STAGE_REGIONS (main)
SITES = {
    # site: (source regions folder, regions file suffix, manifest folder, manifest suffix, tar suffix, host label)
    "adv": ("portal/adv/regions/", ".jsonl.gz", "portal/adv/pages/", ".manifest.jsonl", ".tar",
            "advantage-preservation.com"),
    "unl": ("nebraska/unl/regions/", ".regions.jsonl.gz", "nebraska/unl/page_images/", ".manifest.jsonl.gz", ".tar",
            "nebnewspapers.unl.edu"),
}
INDEX_COLS = ["date", "lccn", "edition", "n_pages", "batch", "reel", "dateed", "era", "screen", "month_rank", "layer",
              "pages", "page_src", "site", "strong"]
TITLE_COLS = ["lccn", "title", "state", "city", "county", "lat", "lon", "language", "first_issue", "last_issue",
              "issue_count", "site", "host", "source_title_id", "source_title"]
COM = re.compile(r"\b(wheat|corn|oats|cotton|butter|eggs|hogs|cattle|potatoes|lard|flour|hay|chickens|hens|bacon|"
                 r"rye|barley|seed|hides|wool|steers|cows|apples|onions|beans|sugar|coffee|meal|bran|turkeys|ducks|"
                 r"geese|cream|milk|calves|sheep|mules|horses|pecans|peanuts|sorghum|kafir|maize|broom)\b", re.I)
CZECH = {"unlsn95069354", "unlsn96080292", "unlsn99067057"}     # Přítel lidu, Wilberské listy, Ozvěna západu


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- selection
def local_hit(r):
    """A candidate region that is not flagged as a distant (Omaha, Chicago...) quotation."""
    return not r.get("distant_hint")


def strong(r):
    """weekly.py's strong region: non-distant, hint names >= 2 commodities with >= 4 digits (or the Czech screen)."""
    if r.get("distant_hint"):
        return False
    if r.get("czech_screen"):
        return True
    h = r.get("ocr_hint", "")
    return len({m.group(1).lower() for m in COM.finditer(h)}) >= 2 and len(re.findall(r"\d", h)) >= 4


_UNL = {}


def unl_title(lccn):
    """(title, town, county, state) of a UNL title: data/portal/unl_titles.tsv (from the UNL sample on
    claude/nebraska-sources; the pilot's image manifests carry no title or town)."""
    if not _UNL:
        with open(ROOT / "data" / "portal" / "unl_titles.tsv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                _UNL[r["lccn"]] = (r["title"], r["town"], r["county"], r["state"])
    return _UNL.get(lccn, ("", "", "", "Nebraska"))


def title_id(site, man):
    return f"adv{man['pub_id']}" if site == "adv" else f"unl{man['lccn']}"


def select(site, recs, mans, strong_only=False):
    """[(issue meta, regions record)] of the issues to queue, from one source shard (regions + image manifest)."""
    out = []
    for iss, man in mans.items():
        rec = recs.get(iss)
        kept = {p["page_seq"] for p in man.get("pages") or []}
        if not rec or not kept:
            continue
        regs = [r for r in rec.get("regions") or [] if r["page_seq"] in kept]
        hits = [r for r in regs if local_hit(r)]
        if not hits or (strong_only and not any(strong(r) for r in hits)):
            continue
        out.append((man, rec))
    return out


def convert(site, man, rec, shard, src_files):
    """(staged manifest line, staged regions record, {new file name: source file name}) of one issue."""
    tid = title_id(site, man)
    date, ed = man["date"], int(man.get("edition") or 1)
    ymd = date.replace("-", "")
    new_iss = f"ML_{tid}_{ymd}e{ed}"
    pid = lambda k: f"{tid}_{ymd}_e{ed}_s{k:02d}"
    kept = sorted(p["page_seq"] for p in man["pages"])
    pages, files = [], {}
    for p in sorted(man["pages"], key=lambda p: p["page_seq"]):
        ext = ".png" if site == "adv" else os.path.splitext(p["file"])[1]
        nf = pid(p["page_seq"]) + ext
        files[nf] = p["file"]
        pages.append({"page_seq": p["page_seq"], "file": nf, "width": p.get("width"), "height": p.get("height"),
                      "bytes": None, "src_url": p.get("src_url", ""), "regions": p.get("regions") or []})
    mline = {"issue": new_iss, "rank": int(man.get("rank") or 0), "lccn": tid, "date": date, "edition": ed,
             "n_pages": int(man.get("n_pages") or 0), "note": man.get("note", ""), "source": site,
             "source_issue": man["issue"], "pages": pages}
    regs = []
    for r in rec.get("regions") or []:
        if r["page_seq"] in kept:
            regs.append({**r, "page_id": pid(r["page_seq"])})
    rp = []
    for p in rec.get("pages") or []:
        q = {k: v for k, v in p.items() if k != "iiif_base"}     # never a UNL/LoC address: images come from HF only
        if p.get("iiif_base"):
            q["src_iiif"] = p["iiif_base"]
        rp.append(q)
    src_title, town, state = man.get("title") or man.get("serial") or "", man.get("town", ""), man.get("state", "")
    if site == "unl":
        ut = unl_title(man["lccn"])
        src_title, town, state = src_title or ut[0], town or ut[1], state or ut[3]
    portal = {"site": site, "host": man.get("host") or SITES[site][5], "title_id": tid,
              "source_title_id": str(man.get("pub_id") or man.get("lccn") or ""), "source_title": src_title,
              "town": town, "state": state or "Nebraska", "source_issue": man["issue"],
              "source_shard": shard, "pages": kept,
              "page_urls": {str(p["page_seq"]): p.get("src_url", "") for p in man["pages"]}}
    brec = {"issue": new_iss, "pages": rp, "regions": regs,
            "pages_without_ocr": [k for k in rec.get("pages_without_ocr") or [] if k in kept], "portal": portal}
    return mline, brec, files


# ---------------------------------------------------------------- Hugging Face
def hf():
    from huggingface_hub import HfApi
    return HfApi()


def list_dir(path):
    try:
        return sorted(f.path for f in hf().list_repo_tree(REPO, path_in_repo=path.rstrip("/"), repo_type="dataset")
                      if hasattr(f, "size"))
    except Exception:
        return []


def dl(path, local_dir):
    from huggingface_hub import hf_hub_download
    for k in range(4):
        try:
            return hf_hub_download(REPO, path, repo_type="dataset", local_dir=str(local_dir))
        except Exception as e:
            if k == 3:
                raise
            log(f"download {path}: {e}; retrying")
            time.sleep(10 * (k + 1))


def read_jsonl(p):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def source_shards(site):
    """[shard] with both a regions file and an image manifest on HF."""
    rdir, rsuf, mdir, msuf, _, _ = SITES[site]
    rs = {Path(p).name[:-len(rsuf)] for p in list_dir(rdir) if p.endswith(rsuf)}
    ms = {Path(p).name[:-len(msuf)] for p in list_dir(mdir) if p.endswith(msuf)}
    return sorted(rs & ms)


def load_shard(site, shard, cache):
    rdir, rsuf, mdir, msuf, _, _ = SITES[site]
    recs = {r["issue"]: r for r in read_jsonl(dl(rdir + shard + rsuf, cache))}
    mans = {m["issue"]: m for m in read_jsonl(dl(mdir + shard + msuf, cache))}
    return recs, mans


# ---------------------------------------------------------------- images
def pdf_to_png(pdf_bytes, out_path):
    """A one-page Advantage PDF (1-bit JBIG2, 300 ppi) -> 1-bit PNG at 300 dpi. Returns (width, height)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with tempfile.TemporaryDirectory() as td:
        pdf = os.path.join(td, "p.pdf")
        open(pdf, "wb").write(pdf_bytes)
        subprocess.run(["pdftoppm", "-r", "300", "-mono", "-singlefile", pdf, os.path.join(td, "m")], check=True,
                       capture_output=True, timeout=300)
        im = Image.open(os.path.join(td, "m.pbm"))
        im.save(out_path, "PNG", optimize=True)
        return im.size


def jpeg_size(b):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    return Image.open(io.BytesIO(b)).size


def pack(tar_path, lines, page_dir):
    """bulk_images.pack's layout: manifest.jsonl first, then the pages in manifest order (staged_images reads a page
    with one range request from the offsets this implies)."""
    man = "".join(json.dumps(m) + "\n" for m in lines).encode()
    (page_dir / "manifest.jsonl").write_bytes(man)
    with tarfile.open(tar_path, "w") as t:      # exactly as bulk_images.pack (member headers staged_images expects)
        t.add(page_dir / "manifest.jsonl", arcname="manifest.jsonl")
        for m in lines:
            for p in m["pages"]:
                t.add(page_dir / p["file"], arcname=p["file"])
    return man


def stage_shard(site, shard, picked, work, cache):
    """Build the staged files of one source shard in `work`. Returns (manifest path, tar path, regions path, lines)."""
    _, _, mdir, _, tsuf, _ = SITES[site]
    tar = dl(mdir + shard + tsuf, cache)
    page_dir = work / "pages"
    shutil.rmtree(page_dir, ignore_errors=True)
    page_dir.mkdir(parents=True)
    lines, brecs = [], []
    with tarfile.open(tar) as t:
        for man, rec in picked:
            mline, brec, files = convert(site, man, rec, shard, None)
            for p in mline["pages"]:
                m = t.extractfile(files[p["file"]])
                if m is None:
                    raise FileNotFoundError(f"{shard}: {files[p['file']]} not in the tar")
                b = m.read()
                if site == "adv":
                    p["width"], p["height"] = pdf_to_png(b, page_dir / p["file"])
                else:
                    (page_dir / p["file"]).write_bytes(b)
                    if not p.get("width"):
                        p["width"], p["height"] = jpeg_size(b)
                p["bytes"] = (page_dir / p["file"]).stat().st_size
            lines.append(mline)
            brecs.append(brec)
    os.remove(tar)      # source tar: one at a time (disk)
    name = f"{site}-{shard}"
    tp, mp, rp = work / f"{name}.tar", work / f"{name}.manifest.jsonl", work / f"{name}.jsonl.gz"
    mp.write_bytes(pack(tp, lines, page_dir))
    with gzip.open(rp, "wt", encoding="utf-8") as fh:
        for b in brecs:
            fh.write(json.dumps(b) + "\n")
    shutil.rmtree(page_dir, ignore_errors=True)
    return mp, tp, rp, lines


def upload(name, mp, tp, rp):
    from huggingface_hub import CommitOperationAdd
    ops = [CommitOperationAdd(STAGE_IMAGES + name + ".tar", str(tp)),
           CommitOperationAdd(STAGE_IMAGES + name + ".manifest.jsonl", str(mp)),
           CommitOperationAdd(STAGE_REGIONS + name + ".jsonl.gz", str(rp))]
    for o in ops:
        assert o.path_in_repo.startswith((STAGE_IMAGES, STAGE_REGIONS)), o.path_in_repo   # only ever these folders
    for k in range(4):
        try:
            return hf().create_commit(REPO, ops, repo_type="dataset",
                                      commit_message=f"portal reading stage: {name} (scripts/portal/reading_stage.py)")
        except Exception as e:
            if k == 3:
                raise
            log(f"upload {name}: {e}; retrying")
            time.sleep(20 * (k + 1))


# ---------------------------------------------------------------- commands
def cmd_count(a):
    cache = Path(a.cache or tempfile.mkdtemp(prefix="portal_count_"))
    tot = collections.Counter()
    for site in a.sites:
        n = collections.Counter()
        titles = set()
        for sh in source_shards(site):
            recs, mans = load_shard(site, sh, cache)
            n["issues fetched"] += len(recs)
            n["issues with a page image"] += sum(1 for m in mans.values() if m.get("pages"))
            for man, rec in select(site, recs, mans):
                n["tasks"] += 1
                n["pages"] += len(man["pages"])
                titles.add(title_id(site, man))
                if any(strong(r) for r in rec["regions"] if r["page_seq"] in {p["page_seq"] for p in man["pages"]}):
                    n["tasks (strong)"] += 1
        n["titles"] = len(titles)
        print(site, dict(n))
        tot.update(n)
    print("all", dict(tot))
    if not a.cache:
        shutil.rmtree(cache, ignore_errors=True)


def cmd_stage(a):
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    cache = work / "src"
    done = set()
    if not a.force:
        done = {Path(p).name.removesuffix(".jsonl.gz") for p in list_dir(STAGE_REGIONS) if p.endswith(".jsonl.gz")}
    limits = {"adv": a.limit_adv, "unl": a.limit_unl}
    for site in a.sites:
        left = limits.get(site)
        shards = a.shards or source_shards(site)
        for sh in shards:
            if left is not None and left <= 0:
                break
            name = f"{site}-{sh}"
            if name in done:
                continue
            try:
                recs, mans = load_shard(site, sh, cache)
            except Exception as e:
                log(f"{name}: not loaded ({e})")
                continue
            picked = select(site, recs, mans, a.strong)
            if left is not None:
                picked = sorted(picked, key=lambda x: x[0]["date"])[:left]
                left -= len(picked)
            if not picked:
                log(f"{name}: nothing to stage")
                continue
            mp, tp, rp, lines = stage_shard(site, sh, picked, work, cache)
            log(f"{name}: {len(lines)} issues, {sum(len(m['pages']) for m in lines)} pages, "
                f"{tp.stat().st_size / 1e6:.1f} MB")
            if a.upload:
                upload(name, mp, tp, rp)
                if getattr(a, "repo_regions", None):      # the repo copy (commit it to main with the queue files)
                    Path(a.repo_regions).mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(rp, Path(a.repo_regions) / (name + ".jsonl.gz"))
                for f in (mp, tp, rp):
                    f.unlink()
                log(f"{name}: uploaded")
    shutil.rmtree(cache, ignore_errors=True)


def gazetteer():
    g = collections.defaultdict(list)
    with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["state"] == "NE":
                g[gkey(r["name"])].append(r)
    return g


def gkey(name):
    """gazetteer key of a place name: lower case, letters only, "St." = "Saint" (GNIS spells Saint Paul)"""
    name = re.sub(r"^\s*st\.?\s+", "saint ", name.lower())
    return re.sub(r"[^a-z]", "", name)


# words of newspaper titles that are also Nebraska place names but never name the paper's town (Western, Saline Co.:
# "The Western Nebraska Observer" is Kimball's)
TITLE_NOT_TOWN = {"western", "eastern", "northern", "southern", "central", "republican", "democrat", "union", "star",
                  "eagle", "news", "journal", "times", "call", "record", "banner", "observer", "herald", "enterprise",
                  "leader", "echo", "press", "weekly", "daily", "nebraska", "loyalist", "rustler", "phonograph", "the",
                  "independent", "advocate", "gazette", "tribune", "sun", "chief", "register", "reporter", "review"}
# Advantage host prefixes that name the town once these words are dropped (kimballpublicne -> kimball)
HOST_NOISE = re.compile(r"(county|public|library|memorial|lied|ne)$|^lied")


def paper_town(v, gz):
    """(town, gazetteer row or {}) of a portal paper. The scrape's town when it has one (St. Paul = GNIS Saint Paul);
    some Advantage titles come with an empty town ("The Scribner News ()"): then the longest run of title words that is
    a Nebraska place (The North Loup Loyalist -> North Loup), else the Advantage host's name (kimballpublicne ->
    Kimball)."""
    town = (v.get("city") or "").strip()
    if town:
        c = gz.get(gkey(town), [])
        return town, (c[0] if c else {})
    words = re.findall(r"[A-Za-z.]+", v.get("source_title") or v.get("title") or "")
    for n in range(min(3, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            ws = words[i:i + n]
            if all(w.lower().strip(".") in TITLE_NOT_TOWN for w in ws):
                continue
            c = gz.get(gkey(" ".join(ws)), [])
            if c:
                return c[0]["name"], c[0]
    h = (v.get("host") or "").split(".")[0]
    while True:
        h2 = HOST_NOISE.sub("", h)
        if h2 == h:
            break
        h = h2
    c = gz.get(gkey(h), []) if h else []
    return (c[0]["name"], c[0]) if c else ("", {})


def queue_rows(staged_lines):
    """Index rows (claim order) and titles from staged manifest lines [(batch, line)] and their regions records."""
    rows, titles = [], {}
    for batch, m, brec in staged_lines:
        tid, ed = m["lccn"], int(m["edition"])
        p = brec["portal"]
        pages = [x["page_seq"] for x in m["pages"]]
        kept = set(pages)
        st = any(strong(r) for r in brec["regions"] if r["page_seq"] in kept)
        rows.append({"date": m["date"], "lccn": tid, "edition": str(ed), "n_pages": str(m["n_pages"] or max(pages)),
                     "batch": batch, "reel": "", "dateed": m["date"].replace("-", "") + f"{ed:02d}",
                     "era": f"{tid}:{int(m['date'][:4]) // 10 * 10}", "screen": "0", "month_rank": "",
                     "layer": str(m.get("rank") or 9), "pages": ",".join(map(str, pages)),
                     "page_src": "|".join(x.get("src_url", "") for x in m["pages"]), "site": p["site"],
                     "strong": "1" if st else "0"})
        t = titles.setdefault(tid, {"title": p["source_title"], "city": p["town"], "state": p["state"],
                                    "site": p["site"], "host": p["host"], "source_title": p["source_title"],
                                    "source_title_id": p["source_title_id"], "dates": []})
        t["dates"].append(m["date"])
    rows.sort(key=lambda r: (int(r["layer"]), r["date"], r["lccn"]))
    return rows, titles


def cmd_queue_files(a):
    out = Path(a.out)
    (out / "titles").mkdir(parents=True, exist_ok=True)
    cache = Path(tempfile.mkdtemp(prefix="portal_q_"))
    names = [Path(p).name.removesuffix(".jsonl.gz") for p in list_dir(STAGE_REGIONS) if p.endswith(".jsonl.gz")]
    staged = []
    rdir, added = getattr(a, "regions_dir", None), []
    for nm in names:
        rf = dl(STAGE_REGIONS + nm + ".jsonl.gz", cache)
        brecs = {b["issue"]: b for b in read_jsonl(rf)}
        if rdir:        # every queued shard's regions in the repo too (data/markets/bulk_regions/portal/)
            dst = Path(rdir) / (nm + ".jsonl.gz")
            if not dst.exists() or dst.read_bytes() != Path(rf).read_bytes():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(rf, dst)
                added.append(nm)
        for m in read_jsonl(dl(STAGE_IMAGES + nm + ".manifest.jsonl", cache)):
            if m["issue"] in brecs:
                staged.append(("portal/" + nm, m, brecs[m["issue"]]))
    shutil.rmtree(cache, ignore_errors=True)
    rows, titles = queue_rows(staged)
    with gzip.open(out / "index_markets_portal.tsv.gz", "wt", encoding="utf-8") as fh:
        fh.write("\t".join(INDEX_COLS) + "\n")
        for r in rows:
            fh.write("\t".join(r[c] for c in INDEX_COLS) + "\n")
    gz = gazetteer()
    town_of = {k: paper_town(v, gz) for k, v in titles.items()}
    for k, v in titles.items():
        v["city"] = town_of[k][0]       # also the PAPER line's place (queue.materialize reads "city")
    qt = {k: {x: v[x] for x in ("title", "city", "state", "site", "host", "source_title", "source_title_id")}
          for k, v in titles.items()}
    (out / "titles" / "portal_titles.json").write_text(json.dumps(qt, ensure_ascii=False, indent=0))
    src = {"type": "market_local", "portal": True,
           "description": "Local market prices from newspaper sites outside Chronicling America (Nebraska: Advantage "
                          "Archives' county sites, UNL Nebraska Newspapers titles not on CA): issues whose page OCR "
                          "(the site's own) shows a local market region, the pages with that region only, images "
                          "staged on Hugging Face (scripts/portal/reading_stage.py). Read right after Chronicling "
                          "America's Nebraska rows (owner, 2026-12-12).",
           "index": "tasks/sources/index_markets_portal.tsv.gz", "titles": "tasks/sources/titles/portal_titles.json",
           "id_prefix": "ML", "pages_per_task": 0, "est_minutes_per_page": 1, "priority": -1, "status": "ready",
           "replicate_every": 20, "instructions_version": "v1", "screen": False,
           "after": {"source": "markets_local", "states": ["Nebraska"]},
           "n_tasks": len(rows), "n_issues": len(rows), "n_pages": sum(len(r["pages"].split(",")) for r in rows),
           "n_papers": len(titles), "sites": dict(collections.Counter(r["site"] for r in rows))}
    (out / "markets_portal.json").write_text(json.dumps(src, indent=1, ensure_ascii=False) + "\n")
    # data/portal/reading_titles.csv (main): ca_titles.csv columns, for market_place_lookup / ocr_quality
    trows = []
    for k, v in sorted(titles.items()):
        town, g = town_of[k]
        ds = sorted(v["dates"])
        trows.append({"lccn": k, "title": v["title"], "state": v["state"], "city": town.lower(),
                      "county": (g.get("county") or "").lower(), "lat": g.get("lat", ""), "lon": g.get("lon", ""),
                      "language": "Czech" if k in CZECH else "English", "first_issue": ds[0], "last_issue": ds[-1],
                      "issue_count": len(ds), "site": v["site"], "host": v["host"],
                      "source_title_id": v["source_title_id"], "source_title": v["source_title"]})
    tp = Path(a.titles_csv) if a.titles_csv else out / "reading_titles.csv"
    with open(tp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, TITLE_COLS)
        w.writeheader()
        w.writerows(trows)
    nog = [r["lccn"] + " " + r["city"] for r in trows if not r["lat"]]
    print(json.dumps({"tasks": len(rows), "papers": len(titles), "sites": src["sites"],
                      "strong": sum(r["strong"] == "1" for r in rows), "no_coordinates": nog,
                      "regions_written": len(added)}, ensure_ascii=False))
    if added:
        log(f"{len(added)} portal regions file(s) written to {rdir}: commit them to main (data only) together with "
            f"the queue files, e.g. git add data/markets/bulk_regions/portal && git commit && git push origin main")


def cmd_dryrun(a):
    """Build the portal source from what is staged on HF into a scratch queue folder (no queue-state change), make
    tasks of the first --n portal issues as a claim would (queue.py materialize), and prepare each as a volunteer's
    feeder does (feeder.pre_one's portal path: regions from HF, every page image readable, zooms cut from the staged
    images; the Haiku screen is skipped here) and fetch one extra zoom as a reader would (fetch_page_tiles.py --zoom).
    Prints one line per issue and the reader prompt of the first; images stay in --work for inspection."""
    work = Path(a.work)
    shutil.rmtree(work, ignore_errors=True)
    wt = work / "wt"
    (wt / "tasks" / "sources").mkdir(parents=True)
    (wt / "done").mkdir(); (wt / "claims").mkdir()
    cmd_queue_files(argparse.Namespace(out=str(wt / "tasks" / "sources"), titles_csv=str(work / "reading_titles.csv")))
    os.environ["QUEUE_WORKTREE"] = str(wt)
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_dry", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q); q.WT = wt
    import feeder, prefetch_zooms
    src = dict(q.load_sources())["markets_portal"]
    cands = q.source_candidates(src, set(), set(), 10 ** 6)
    by_site = collections.defaultdict(list)
    for c in cands:
        by_site[c[1]["site"]].append(c)
    pick = [c for s in sorted(by_site) for c in by_site[s][:a.n]]
    first = None
    for c in pick:
        q.materialize("markets_portal", src, c)
        tid = c[0]
        P = wt / "tasks" / "params" / f"{tid}.json"
        W = work / "issues" / tid
        (W / "out").mkdir(parents=True)
        prm = json.loads(P.read_text())
        t0 = time.time()
        rec = feeder.bulk_record(tid, prm["pages"][0]["batch"])
        why = feeder.portal_unready(prm, rec)
        if why:
            print(f"{tid}: NOT READY: {why}")
            continue
        json.dump({"issue": tid, "pages": rec["pages"], "regions": rec["regions"],
                   "pages_without_ocr": rec["pages_without_ocr"], "source": "bulk OCR", "portal": rec["portal"]},
                  open(W / "regions.json", "w"), indent=1)
        z = prefetch_zooms.prefetch(str(P), str(W))
        extra = "-"
        if z:
            b = z[0]["box"]
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/ads/fetch_page_tiles.py"), "--zoom",
                                z[0]["page_id"], str(b[0]), str(b[1]), str(b[2]), str(b[3]), str(P),
                                str(W / "pages")], capture_output=True, text=True)
            extra = r.stdout.strip().split()[0] if r.stdout.strip() else "FAILED " + r.stderr[-200:]
        print(f"{tid}: {prm['pages'][0]['paper']} ({prm['pages'][0]['place']}), pages {[p['page_seq'] for p in prm['pages']]}"
              f" of {prm['pages'][0]['issue_n_pages']}, regions {len(rec['regions'])}, zooms "
              f"{len(z) if z else 'FAILED'}, reader zoom {extra}, {time.time() - t0:.1f}s")
        if z and first is None:
            first = prefetch_zooms.reader_prompt(tid, str(P), str(W), z)
    if first:
        print("\n---- reader prompt of the first issue (images and the issue block; rules as for CA) ----")
        print(first[first.index("\nISSUE ML_") + 1:])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--sites", nargs="*", default=["adv", "unl"], choices=list(SITES))
    c.add_argument("--cache")
    s = sub.add_parser("stage")
    s.add_argument("--sites", nargs="*", default=["adv", "unl"], choices=list(SITES))
    s.add_argument("--shards", nargs="*", help="only these source shards")
    s.add_argument("--limit-adv", type=int)
    s.add_argument("--limit-unl", type=int)
    s.add_argument("--strong", action="store_true", help="only issues with a strong region")
    s.add_argument("--upload", action="store_true")
    s.add_argument("--force", action="store_true", help="also shards already staged")
    s.add_argument("--work", default=str(ROOT / "work" / "portal_stage"))
    s.add_argument("--repo-regions", default=str(REPO_REGIONS),
                   help="also copy each uploaded regions file here (the repo copy; '' for none)")
    q = sub.add_parser("queue-files")
    q.add_argument("--out", required=True)
    q.add_argument("--titles-csv", help="where to write reading_titles.csv (default: OUT/reading_titles.csv)")
    q.add_argument("--regions-dir", default=str(REPO_REGIONS),
                   help="write every queued shard's regions file here (default: the repo copy, data/markets/"
                        "bulk_regions/portal/; '' for none)")
    d = sub.add_parser("dryrun")
    d.add_argument("--n", type=int, default=3, help="issues per site")
    d.add_argument("--work", default=str(ROOT / "work" / "portal_dryrun"))
    a = ap.parse_args()
    {"count": cmd_count, "stage": cmd_stage, "queue-files": cmd_queue_files, "dryrun": cmd_dryrun}[a.cmd](a)


if __name__ == "__main__":
    main()
