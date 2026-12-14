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
those kept pages. Ids: title "adv<pub_id>" (Advantage publication id), "unl<lccn>" (UNL), "tx<lccn>" / "ok<lccn>" (UNT's
Portal to Texas History / Gateway to Oklahoma History; a paper without an LCCN: "tx" / "ok" + "x" + 10 hex digits of
the SHA-1 of "<serial title>|<town>", the paper key of unt_scrape.py's sample) -- namespaced so they never collide with
a CA task; issue ML_<title>_<YYYYMMDD>e<ed>, page <title>_<YYYYMMDD>_e<ed>_s<NN> (as queue.py builds).
Images: Advantage pages are 1-bit JBIG2 PDFs (300 ppi) -> lossless 1-bit PNG at native size (pdftoppm -mono; ~2x the
PDF, a grey JPEG would be 5-10x); UNL pages are already JPEGs (IIIF pct:75) and UNT pages (tx, ok) JPEGs (IIIF full/max,
~2000 px wide), copied as they are.

Georgia (site ga: scripts/portal/open_scrape.py on main, HF portal/ga/; Georgia Historic Newspapers' IIIF images
with our own tesseract OCR; sampled from 1830) is handled exactly like tx/ok below and goes into the same queue source
(markets_portal_unt); its titles' title and language come from data/portal/open_titles.tsv. Sites ma (Digital
Commonwealth: screen only, no page images) and nj (DigiFind-It: images in the private dataset) are NOT stageable
(NOT_STAGEABLE); see notes/portal_open.md.

Texas and Oklahoma (sites tx, ok: scripts/portal/unt_scrape.py on claude/nebraska-sources, HF portal/<site>/) go into a
queue source of their own, markets_portal_unt (index_markets_portal_unt.tsv.gz, titles/portal_unt_titles.json), placed
by queue.py merge_after right after Chronicling America's rows of UNT_AFTER_STATES (the CA source's focus states), i.e.
after the focus states and before every other state; the Nebraska portal source (adv, unl) is unchanged. On top of the
selection above, a UNT issue is queued only if
  - its paper is not on Chronicling America (LCCN in data/raw/ca_titles.csv, or the scrape's in_ca flag): CA's own
    source reads those (title level, as unt_scrape.py's sample marks them);
  - its town is not an excluded market city (data/market_cities.csv exclude=1: Fort Worth, Galveston), as for CA;
  - a weekly-fill row (index layers 4-5, unt_scrape.py's weekly layer) only in an open paper-decade, i.e. one with a
    strong region in a monthly issue (layers 1-3) of the same paper: the queue's dead-decades rule (monthly only until
    the decade shows a local market; queue.py DEAD_DECADE_MONTHLY_ONLY), with the strict screen of notes/portal_unt.md
    standing in for a read local report, since the portal source has no paper-decade screen of its own.
Florida and South Carolina (sites fl, sc: scripts/portal/state_scrape.py, HF portal/<site>/, same shard format) join
this source under the same rules (CA papers left out, by LCCN or the scrape's in_ca flag -- Florida's titles have no
LCCNs, so in_ca is a title + town match against CA's Florida titles; Charleston is an excluded market city); their
titles come from data/portal/fl_titles.tsv / sc_titles.tsv (state_scrape.py inventory). The period's lower bound is
UNT_YEAR_MIN for all four sites (the scrapes sample from 1830 for fl / sc).
Their titles' town, county and coordinates come from the scrape (town, county, state of the paper's issues) and the GNIS
gazetteer of that state; title and language from data/portal/unt_titles.tsv (`unt-titles`, from the samples).

  python3 -I scripts/portal/reading_stage.py count [--strong]                 # issues that would become tasks
  python3 -I scripts/portal/reading_stage.py stage [--sites adv unl] [--limit-adv 20 --limit-unl 10] [--strong]
                                                   [--upload] [--force]       # build (and upload) the staged shards
  python3 -I scripts/portal/reading_stage.py queue-files --out DIR            # source + index + titles from what is
                                                                                staged on HF (copy into queue-state)
  python3 -I scripts/portal/reading_stage.py dryrun [--n 3]                    # tasks + a feeder's preparation of
                                                                                staged issues, in a scratch folder
  python3 -I scripts/portal/reading_stage.py plan --sites tx ok [--cache DIR]  # what queue-files would queue from
                                                                                the source shards (by state, decade,
                                                                                layer); writes nothing
  python3 -I scripts/portal/reading_stage.py unt-titles [--sample-dir D]       # data/portal/unt_titles.tsv from
                                                                                data/portal/{tx,ok}/sample.tsv.gz

Order of the portal index: state (Nebraska, Iowa, others), then the Nebraska gap-fill issues (index column gapfill:
scripts/portal/adv_gapfill.py's units for county-years without a local price, by priority, layer, date; owner
2026-12-14), then layer (1 one issue per paper-year, 2 quarterly, 3 monthly, 4-5 weekly fill: the scrape's own claim
order), then date. queue.py puts the whole portal source right after CA's Nebraska rows (merge_after,
"after" in markets_portal.json). Needs: huggingface_hub, Pillow, pdftoppm (poppler) for Advantage pages.
"""
import argparse, collections, csv, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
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
    "tx": ("portal/tx/regions/", ".jsonl.gz", "portal/tx/page_images/", ".manifest.jsonl", ".tar", "texashistory.unt.edu"),
    "ok": ("portal/ok/regions/", ".jsonl.gz", "portal/ok/page_images/", ".manifest.jsonl", ".tar", "gateway.okhistory.org"),
    "fl": ("portal/fl/regions/", ".jsonl.gz", "portal/fl/page_images/", ".manifest.jsonl", ".tar", "ufdc.ufl.edu"),
    "sc": ("portal/sc/regions/", ".jsonl.gz", "portal/sc/page_images/", ".manifest.jsonl", ".tar",
           "historicnewspapers.sc.edu"),
    # Georgia Historic Newspapers (scripts/portal/open_scrape.py; images from its IIIF server, OCR ours)
    "ga": ("portal/ga/regions/", ".jsonl.gz", "portal/ga/page_images/", ".manifest.jsonl", ".tar",
           "gahistoricnewspapers.galileo.usg.edu"),
}
# Fetched by scripts/portal/open_scrape.py but NOT stageable (notes/portal_open.md): never staged, never queued.
NOT_STAGEABLE = {
    "ma": "Digital Commonwealth: full-size page images are only on iiif.digitalcommonwealth.org, whose robots.txt "
          "disallows everything; the ma shards are a screen (search-within hits), with no page images",
    "nj": "DigiFind-It: pages carry \"Copyright Digifind-IT\" and no reuse terms; its images are kept in the private "
          "dataset (captgouda24/newspaper-scans-data), which volunteers cannot read, until that is resolved",
}
# UNT's two portals: their own queue source (markets_portal_unt), after CA's focus states (see the docstring)
# Florida (UF Digital Collections' Florida Digital Newspaper Library) and South Carolina (Historic Newspapers of South
# Carolina): scripts/portal/state_scrape.py, the same shard format and per-paper rules, so they join the UNT source;
# so does Georgia (Georgia Historic Newspapers: scripts/portal/open_scrape.py)
UNT_SITES = ("tx", "ok", "fl", "sc", "ga")
UNT_STATE = {"tx": "Texas", "ok": "Oklahoma", "fl": "Florida", "sc": "South Carolina", "ga": "Georgia"}
UNT_SAMPLE_SITES = ("tx", "ok")        # `unt-titles` (from unt_scrape.py's samples); fl / sc: STATE_TITLES; ga: OPEN_TITLES
UNT_SOURCE = "markets_portal_unt"
UNT_AFTER_STATES = ["Nebraska", "Kansas", "Iowa", "Ohio", "Michigan"]   # queue-state markets_local.json focus.states
WEEKLY_LAYERS = ("4", "5")             # unt_scrape.py / weekly.py weekly fill (queue.py WEEK_FILL_LAYERS)
UNT_TITLES = ROOT / "data" / "portal" / "unt_titles.tsv"
# Advantage Archives outside Nebraska and Iowa (adv_scrape.py: every state's older-platform hosts): their own queue
# source, placed like the UNT one (after CA's focus states). Nebraska's and Iowa's Advantage issues are in
# markets_portal (right after CA's Nebraska rows): Nebraska's portal rows first, then Iowa's (PORTAL_STATE_RANK)
ADV_SOURCE = "markets_portal_adv"
ADV_SAMPLE = ROOT / "data" / "portal" / "adv" / "sample.tsv.gz"      # adv_gapfill.py: column gapfill
ADV_TITLES = ROOT / "data" / "portal" / "adv" / "titles_all.tsv"     # adv_inventory.py build: town, county, lat, lon
PORTAL_STATES = ("Nebraska", "Iowa")       # the states of markets_portal, in this order (owner, 2026-12-13)
PORTAL_STATE_RANK = {s: i for i, s in enumerate(PORTAL_STATES)}
STATE_TITLES = [ROOT / "data" / "portal" / f"{s}_titles.tsv" for s in ("fl", "sc")]   # state_scrape.py inventory
OPEN_TITLES = ROOT / "data" / "portal" / "open_titles.tsv"     # ga (open_scrape.py titles), same columns
CA_TITLES = ROOT / "data" / "raw" / "ca_titles.csv"
LANGS = {"eng": "English", "ger": "German", "spa": "Spanish", "cze": "Czech", "ita": "Italian", "swe": "Swedish",
         "fre": "French", "pol": "Polish", "nor": "Norwegian", "dan": "Danish", "chi": "Chinese", "heb": "Hebrew"}
STATE_ABBR = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
              "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
              "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
              "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
              "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
              "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
              "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
              "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
              "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
              "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"}
INDEX_COLS = ["date", "lccn", "edition", "n_pages", "batch", "reel", "dateed", "era", "screen", "month_rank", "layer",
              "pages", "page_src", "site", "strong", "gapfill"]
# gapfill: the priority (1 first) of a Nebraska gap-fill unit's issue (scripts/portal/adv_gapfill.py: a few
# title-months for a county-year without a local price; sample.tsv.gz column gapfill), else empty. queue_rows puts these
# issues first within their state, before every other layer (owner, 2026-12-14: gap-fill issues are read first)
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


def unt_title_id(site, lccn, serial="", town=""):
    """A UNT paper's title id: site + LCCN, else site + "x" + a hash of unt_scrape.py's paper key "<serial>|<town>"."""
    l = re.sub(r"[^a-z0-9]", "", (lccn or "").lower())
    if l:
        return site + l
    return site + "x" + hashlib.sha1(f"{serial or ''}|{town or ''}".encode("utf-8")).hexdigest()[:10]


def title_id(site, man):
    if site in UNT_SITES:
        return unt_title_id(site, man.get("lccn"), man.get("serial"), man.get("town"))
    return f"adv{man['pub_id']}" if site == "adv" else f"unl{man['lccn']}"


_CA = {}


def ca_lccns():
    """The LCCNs of Chronicling America's titles (data/raw/ca_titles.csv), lower case; None without the file (the
    temporary code copy of scripts/portal/stage_new.sh: then only the scrape's in_ca flag counts)."""
    if "s" not in _CA:
        _CA["s"] = None
        if CA_TITLES.exists():
            with open(CA_TITLES, encoding="utf-8") as fh:
                _CA["s"] = frozenset(r["lccn"].strip().lower() for r in csv.DictReader(fh) if r.get("lccn", "").strip())
    return _CA["s"]


def on_ca(site, lccn, in_ca=0):
    """True for a UNT paper that Chronicling America has (its LCCN in ca_titles.csv, or the scrape's in_ca flag): the
    CA source reads it, so it is never queued from the portal too. Advantage / UNL: never (their own rules)."""
    if site not in UNT_SITES:
        return False
    if int(in_ca or 0):
        return True
    ca = ca_lccns()
    return bool(ca and (lccn or "").strip().lower() in ca)


def select(site, recs, mans, strong_only=False, skip_ca=True):
    """[(issue meta, regions record)] of the issues to queue, from one source shard (regions + image manifest).
    skip_ca: without the issues of UNT papers Chronicling America has (on_ca)."""
    out = []
    for iss, man in mans.items():
        rec = recs.get(iss)
        kept = {p["page_seq"] for p in man.get("pages") or []}
        if not rec or not kept or (skip_ca and on_ca(site, man.get("lccn"), man.get("in_ca"))):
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
              "town": town, "state": state or UNT_STATE.get(site, "Nebraska"), "source_issue": man["issue"],
              "source_shard": shard, "pages": kept,
              "page_urls": {str(p["page_seq"]): p.get("src_url", "") for p in man["pages"]}}
    if site == "adv":           # every state now (adv_scrape.py): the paper's county and CA name-match flag
        portal.update(county=man.get("county") or "", in_ca=int(man.get("in_ca") or 0),
                      gapfill=gapfill_of(site, man["issue"], man.get("gapfill")))
    if site in UNT_SITES:       # the paper's LCCN (CA check), county (gazetteer) and UNT's item ark (credit line)
        portal.update(lccn=man.get("lccn") or "", county=man.get("county") or "", ark=man.get("ark") or "", item_url=man.get("item_url") or "",
                      in_ca=int(man.get("in_ca") or 0))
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
    limits = {k: getattr(a, f"limit_{k}", None) for k in SITES}
    for site in a.sites:
        if site in NOT_STAGEABLE:       # (argparse already refuses them; kept for callers that build `a` themselves)
            log(f"{site}: not stageable: {NOT_STAGEABLE[site]}")
            continue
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


_GAZ = {}


def gazetteer(state="NE"):
    """{gkey(name): [GNIS rows]} of one state's places (two-letter code; Nebraska by default). The file is read once."""
    if not _GAZ:
        with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                _GAZ.setdefault(r["state"], collections.defaultdict(list))[gkey(r["name"])].append(r)
    return _GAZ.get(state) or collections.defaultdict(list)


def unt_place(town, county="", state=""):
    """(town, gazetteer row or {}) of a UNT paper: the scrape's town (a trailing "(...)" dropped) in the GNIS gazetteer
    of the paper's state, a place in the scrape's county first ("Fannin County"). A town the gazetteer lacks (small
    places that are gone: La Kemp, Texmo) is put at the mean of its county's gazetteer places (row "approx": "county"),
    near enough for the place check's 50 miles; no county either: {}."""
    t = re.sub(r"\s*\(.*\)\s*$", "", town or "").strip()
    ab = STATE_ABBR.get((state or "").strip())
    c = gazetteer(ab).get(gkey(t), []) if t and ab else []
    cn = re.sub(r"\s+(county|parish)$", "", (county or "").strip(), flags=re.I).lower()
    c = sorted(c, key=lambda g: (g.get("county") or "").lower() != cn)
    if c:
        return c[0]["name"], c[0]
    inc = [g for rs in (gazetteer(ab).values() if ab and cn else ()) for g in rs if (g.get("county") or "").lower() == cn]
    if not inc:
        return t, {}
    lat = sum(float(g["lat"]) for g in inc) / len(inc)
    lon = sum(float(g["lon"]) for g in inc) / len(inc)
    return t, {"name": t, "state": ab, "county": inc[0]["county"], "lat": f"{lat:.6f}", "lon": f"{lon:.6f}",
               "approx": "county"}


_UNT = {}


def unt_titles():
    """{title id: row} of data/portal/unt_titles.tsv (title, town, county, state, language of each UNT paper in the
    tx / ok samples; `unt-titles`). Empty without the file."""
    if "t" not in _UNT:
        _UNT["t"] = {}
        if UNT_TITLES.exists():
            with open(UNT_TITLES, encoding="utf-8") as fh:
                _UNT["t"] = {r["title_id"]: r for r in csv.DictReader(fh, delimiter="\t")}
        for f in STATE_TITLES + [OPEN_TITLES]:
            if f.exists():
                with open(f, encoding="utf-8") as fh:
                    _UNT["t"].update({r["title_id"]: r for r in csv.DictReader(fh, delimiter="\t")})
    return _UNT["t"]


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
# Advantage host prefixes that name the town once these words are dropped (kimballpublicne -> kimball; and the paper's
# state's two-letter code or name at the end: manchesteria -> manchester, maynardiowa -> maynard)
HOST_NOISE = re.compile(r"(county|public|publiclibrary|library|memorial|lied|pl|historicalsociety|heritagesociety)$|^lied")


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
    state = v.get("state") or "Nebraska"
    not_town = TITLE_NOT_TOWN | set(state.lower().split())
    for n in range(min(3, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            ws = words[i:i + n]
            if all(w.lower().strip(".") in not_town for w in ws):
                continue
            c = gz.get(gkey(" ".join(ws)), [])
            if c:
                return c[0]["name"], c[0]
    h = (v.get("host") or "").split(".")[0]
    suf = (STATE_ABBR.get(state, "").lower(), re.sub(r"[^a-z]", "", state.lower()))
    while True:
        h2 = HOST_NOISE.sub("", h)
        for x in suf:
            if x and h2.endswith(x) and len(h2) > len(x) + 2:
                h2 = h2[:-len(x)]
        if h2 == h:
            break
        h = h2
    c = gz.get(gkey(h), []) if h else []
    return (c[0]["name"], c[0]) if c else ("", {})


_GAP = {}


def gapfill_units():
    """{unit: gap-fill priority} of data/portal/adv/sample.tsv.gz (adv_gapfill.py); empty without the file (the
    temporary code copy of scripts/portal/stage_new.sh: then only the manifest's own gapfill field counts)."""
    if "u" not in _GAP:
        _GAP["u"] = {}
        if ADV_SAMPLE.exists():
            with gzip.open(ADV_SAMPLE, "rt", encoding="utf-8") as fh:
                for r in csv.DictReader(fh, delimiter="\t"):
                    if (r.get("gapfill") or "").strip():
                        _GAP["u"][r["unit"]] = r["gapfill"].strip()
    return _GAP["u"]


def gapfill_of(site, source_issue, own=""):
    """The gap-fill priority ("1".."3") of an Advantage issue, or "": the scrape manifest's gapfill field (adv_scrape.py
    since 2026-12-14), else the sample row of its unit (source issue "<unit>_<YYYYMMDD>")."""
    if site != "adv":
        return ""
    if str(own or "").strip():
        return str(own).strip()
    return gapfill_units().get((source_issue or "").rsplit("_", 1)[0], "")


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
                     "strong": "1" if st else "0",
                     "gapfill": gapfill_of(p["site"], p.get("source_issue"), p.get("gapfill"))})
        t = titles.setdefault(tid, {"title": p["source_title"], "city": p["town"], "state": p["state"],
                                    "site": p["site"], "host": p["host"], "source_title": p["source_title"],
                                    "source_title_id": p["source_title_id"], "dates": [],
                                    "places": collections.Counter()})
        t["dates"].append(m["date"])
        t["places"][(p["town"], p.get("county", ""), p["state"])] += 1
    srank = {tid: PORTAL_STATE_RANK.get(t["state"], len(PORTAL_STATES)) for tid, t in titles.items()}
    # Nebraska, Iowa, others; within a state gap-fill issues first (priority, layer, date), then by layer and date
    rows.sort(key=lambda r: (srank[r["lccn"]], int(r["gapfill"] or 9), int(r["layer"]), r["date"], r["lccn"]))
    return rows, titles


_MC = {}


def market_city(state, town):
    """True for a town that data/market_cities.csv excludes (exclude=1: Fort Worth, Galveston...; published price
    series cover it), matched on (state, town) as scripts/markets/build_local_index.py does for CA ("St." = "Saint")."""
    if "s" not in _MC:
        _MC["s"] = frozenset()
        f = ROOT / "data" / "market_cities.csv"
        if f.exists():
            with open(f, encoding="utf-8") as fh:
                _MC["s"] = frozenset((r["state"], r["city"].strip().lower()) for r in csv.DictReader(fh)
                                     if r.get("exclude") == "1")
    t = re.sub(r"^st\.? ", "saint ", re.sub(r"\s*\(.*\)\s*$", "", town or "").strip().lower())
    return (state, t) in _MC["s"]


def _study_years():
    """(MARKET_YEAR_MIN, MARKET_YEAR_MAX) of scripts/markets/years.py, loaded by path (this script runs with -I)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("market_years", ROOT / "scripts" / "markets" / "years.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.MARKET_YEAR_MIN, m.MARKET_YEAR_MAX


# the study's years (scripts/markets/years.py; 1870-1922 until 2026-12-13, then no lower bound: "We need a before
# period"). The portals also serve 1850s-60s issues (now inside) and post-1922 ones (still left out).
UNT_YEAR_MIN, UNT_YEAR_MAX = _study_years()


def adv_other(x):
    """True for a staged Advantage issue outside Nebraska and Iowa (its own source, markets_portal_adv)."""
    p = x[2]["portal"]
    return p["site"] == "adv" and (p.get("state") or "Nebraska") not in PORTAL_STATES


_ADVT = {}


def adv_titles():
    """{pub_id: row} of data/portal/adv/titles_all.tsv (adv_inventory.py build: the paper's town, county, state and
    GNIS coordinates); empty without the file (stage_new.sh's code copy)."""
    if "t" not in _ADVT:
        _ADVT["t"] = {}
        if ADV_TITLES.exists():
            with open(ADV_TITLES, encoding="utf-8") as fh:
                for r in csv.DictReader(fh, delimiter="\t"):
                    _ADVT["t"][(r["host"], r["pub_id"])] = r
    return _ADVT["t"]


def adv_title(v):
    """The inventory row of an Advantage title (by host and pub id: pub ids repeat across hosts), or {}."""
    return adv_titles().get((v.get("host") or "", v.get("source_title_id") or "")) or {}


def unt_queue(staged, years=(UNT_YEAR_MIN, UNT_YEAR_MAX)):
    """The UNT (tx, ok) part of the queue from staged manifest lines [(batch, line, regions record)]: (index rows,
    titles, {"on_ca", "market_city", "dead_decade_weekly": issues} left out). Leaves out the issues of papers
    Chronicling America has (on_ca: CA's source reads them), of papers in an excluded market city (market_city, the
    CA source's exclusion), issues outside `years` (None: none; Advantage outside Nebraska keeps 1830-1869, the
    railroad study's before-periods), and the weekly-fill rows (layers 4-5) of a paper-decade with no strong region in a monthly
    issue (layers 1-3) of the same paper (dead decades: monthly only; see the docstring)."""
    keep, n_ca, n_mc, n_yr = [], 0, 0, 0
    for x in staged:
        p = x[2]["portal"]
        if years and not (years[0] <= int(x[1]["date"][:4]) <= years[1]):
            n_yr += 1
        elif on_ca(p["site"], p.get("lccn"), p.get("in_ca")):
            n_ca += 1
        elif market_city(p.get("state", ""), p.get("town", "")):
            n_mc += 1
        else:
            keep.append(x)
    rows, _ = queue_rows(keep)
    open_eras = {r["era"] for r in rows if r["layer"] not in WEEKLY_LAYERS and r["strong"] == "1"}
    held = {(r["lccn"], r["dateed"]) for r in rows if r["layer"] in WEEKLY_LAYERS and r["era"] not in open_eras}
    keep = [x for x in keep if (x[1]["lccn"], x[1]["date"].replace("-", "") + f"{int(x[1]['edition']):02d}")
            not in held]
    rows, titles = queue_rows(keep)
    return rows, titles, {"on_ca": n_ca, "market_city": n_mc, "out_of_period": n_yr, "dead_decade_weekly": len(held)}


def title_rows(titles, town_of, gz=None):
    """data/portal/reading_titles.csv rows (ca_titles.csv columns) of queued titles; town_of: {id: (town, GNIS row)}."""
    ut, trows = unt_titles(), []
    for k, v in sorted(titles.items()):
        town, g = town_of[k]
        ds = sorted(v["dates"])
        lang = "Czech" if k in CZECH else "English"
        if v["site"] == "adv":
            al = (adv_title(v).get("language") or "").split(";")[0]
            lang = al.capitalize() if al and al != "english" else lang
        county = (g.get("county") or "").lower()
        title = v["title"]
        if v["site"] in UNT_SITES:
            u = ut.get(k) or {}
            lang = LANGS.get(u.get("language", ""), u.get("language") or "English")
            title = u.get("title") or title
            if not county:
                place = v["places"].most_common(1)[0][0] if v.get("places") else ("", "", "")
                county = re.sub(r"\s+(county|parish)$", "", place[1], flags=re.I).lower()
        trows.append({"lccn": k, "title": title, "state": v["state"], "city": town.lower(),
                      "county": county, "lat": g.get("lat", ""), "lon": g.get("lon", ""),
                      "language": lang, "first_issue": ds[0], "last_issue": ds[-1],
                      "issue_count": len(ds), "site": v["site"], "host": v["host"],
                      "source_title_id": v["source_title_id"], "source_title": v["source_title"]})
    return trows


def place_titles(titles):
    """{id: (town, GNIS row)} of the titles, and their "city" (the PAPER line's place) and "state" set from it: Advantage /
    UNL papers by paper_town (in the paper's state's gazetteer), UNT papers by unt_place (their most frequent town,
    county and state); an Advantage paper of the inventory (data/portal/adv/titles_all.tsv, with coordinates) takes its
    town, county and coordinates from there."""
    gz, town_of = None, {}
    for k, v in titles.items():
        if v["site"] in UNT_SITES:
            (town, county, state), _ = v["places"].most_common(1)[0]
            v["state"] = state or UNT_STATE[v["site"]]
            town_of[k] = unt_place(town, county, v["state"])
        elif v["site"] == "adv" and adv_title(v).get("lat") and adv_title(v).get("town"):
            # the inventory's town (page file names) and GNIS place; a row without a town (placed by its host or the
            # county mean only, e.g. Hooper Sentinel on the Scribner host) falls to paper_town (title words first)
            t = adv_title(v)
            v["state"] = t.get("state") or v["state"]
            town_of[k] = (t["town"], {"name": t["town"], "county": t["county"], "lat": t["lat"], "lon": t["lon"]})
        else:
            st = STATE_ABBR.get(v.get("state") or "Nebraska", "NE")
            town_of[k] = paper_town(v, gazetteer(st))
        v["city"] = town_of[k][0]       # also the PAPER line's place (queue.materialize reads "city")
    return town_of


def write_index(path, rows):
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        fh.write("\t".join(INDEX_COLS) + "\n")
        for r in rows:
            fh.write("\t".join(r[c] for c in INDEX_COLS) + "\n")


def title_json(titles):
    return {k: {x: v[x] for x in ("title", "city", "state", "site", "host", "source_title", "source_title_id")}
            for k, v in titles.items()}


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
    unt = [x for x in staged if x[2]["portal"]["site"] in UNT_SITES]
    advo = [x for x in staged if adv_other(x)]
    rows, titles = queue_rows([x for x in staged if x[2]["portal"]["site"] not in UNT_SITES and not adv_other(x)])
    write_index(out / "index_markets_portal.tsv.gz", rows)
    town_of = place_titles(titles)
    (out / "titles" / "portal_titles.json").write_text(json.dumps(title_json(titles), ensure_ascii=False, indent=0))
    src = {"type": "market_local", "portal": True,
           "description": "Local market prices from newspaper sites outside Chronicling America (Nebraska: Advantage "
                          "Archives' county sites, UNL Nebraska Newspapers titles not on CA; Iowa: Advantage "
                          "Archives' county and town sites): issues whose page OCR "
                          "(the site's own) shows a local market region, the pages with that region only, images "
                          "staged on Hugging Face (scripts/portal/reading_stage.py). Read right after Chronicling "
                          "America's Nebraska rows (owner, 2026-12-12): Nebraska's portal issues first, then "
                          "Iowa's (2026-12-13).",
           "index": "tasks/sources/index_markets_portal.tsv.gz", "titles": "tasks/sources/titles/portal_titles.json",
           "id_prefix": "ML", "pages_per_task": 0, "est_minutes_per_page": 1, "priority": -1, "status": "ready",
           "replicate_every": 20, "instructions_version": "v1", "screen": False,
           "after": {"source": "markets_local", "states": ["Nebraska"]},
           "n_tasks": len(rows), "n_issues": len(rows), "n_pages": sum(len(r["pages"].split(",")) for r in rows),
           "n_papers": len(titles), "sites": dict(collections.Counter(r["site"] for r in rows))}
    (out / "markets_portal.json").write_text(json.dumps(src, indent=1, ensure_ascii=False) + "\n")
    trows = title_rows(titles, town_of)
    summary = {"tasks": len(rows), "papers": len(titles), "sites": src["sites"],
               "strong": sum(r["strong"] == "1" for r in rows)}
    # the UNT portals (tx, ok): their own source, written once any of their shards is staged
    if unt:
        urows, utitles, left = unt_queue(unt)
        write_index(out / f"index_{UNT_SOURCE}.tsv.gz", urows)
        utown = place_titles(utitles)
        (out / "titles" / "portal_unt_titles.json").write_text(json.dumps(title_json(utitles), ensure_ascii=False,
                                                                          indent=0))
        usrc = {"type": "market_local", "portal": True,
                "description": "Local market prices from UNT's state newspaper portals (The Portal to Texas History, "
                               "The Gateway to Oklahoma History) and other open state portals (UF's Florida "
                               "Digital Newspaper Library, Historic Newspapers of South Carolina, Georgia Historic "
                               "Newspapers); papers not on Chronicling America: issues whose "
                               "page OCR (the portal's own; ours for Georgia) shows a local market region, the pages with that region "
                               "only, images staged on Hugging Face (scripts/portal/reading_stage.py). Read right "
                               "after Chronicling America's rows of the focus states (" + ", ".join(UNT_AFTER_STATES)
                               + "), before every other state. Weekly fill only in paper-decades whose monthly issues "
                               "show a strong local region (dead decades: monthly only).",
                "index": f"tasks/sources/index_{UNT_SOURCE}.tsv.gz",
                "titles": "tasks/sources/titles/portal_unt_titles.json",
                "id_prefix": "ML", "pages_per_task": 0, "est_minutes_per_page": 1, "priority": -1, "status": "ready",
                "replicate_every": 20, "instructions_version": "v1", "screen": False,
                "after": {"source": "markets_local", "states": list(UNT_AFTER_STATES)},
                "n_tasks": len(urows), "n_issues": len(urows),
                "n_pages": sum(len(r["pages"].split(",")) for r in urows), "n_papers": len(utitles),
                "sites": dict(collections.Counter(r["site"] for r in urows)), "left_out": left}
        (out / f"{UNT_SOURCE}.json").write_text(json.dumps(usrc, indent=1, ensure_ascii=False) + "\n")
        trows += title_rows(utitles, utown)
        summary["unt"] = {"tasks": len(urows), "papers": len(utitles), "sites": usrc["sites"],
                          "strong": sum(r["strong"] == "1" for r in urows), "left_out": left}
    # Advantage Archives outside Nebraska and Iowa: their own source, written once any of their issues is staged
    if advo:
        arows, atitles, left = unt_queue(advo)
        write_index(out / f"index_{ADV_SOURCE}.tsv.gz", arows)
        atown = place_titles(atitles)
        (out / "titles" / "portal_adv_titles.json").write_text(json.dumps(title_json(atitles), ensure_ascii=False,
                                                                          indent=0))
        states = collections.Counter(atitles[r["lccn"]]["state"] for r in arows)
        asrc = {"type": "market_local", "portal": True,
                "description": "Local market prices from Advantage Archives' county and town sites outside Nebraska "
                               "and Iowa "
                               "(older platform, *.advantage-preservation.com; scripts/portal/adv_scrape.py): issues "
                               "whose page OCR (the site's own) shows a local market region, the pages with that "
                               "region only, images staged on Hugging Face (scripts/portal/reading_stage.py). Read "
                               "right after Chronicling America's rows of the focus states (" +
                               ", ".join(UNT_AFTER_STATES) + "), before every other state. Weekly fill only in "
                               "paper-decades whose monthly issues show a strong local region; the study's years "
                               "(scripts/markets/years.py).",
                "index": f"tasks/sources/index_{ADV_SOURCE}.tsv.gz",
                "titles": "tasks/sources/titles/portal_adv_titles.json",
                "id_prefix": "ML", "pages_per_task": 0, "est_minutes_per_page": 1, "priority": -1, "status": "ready",
                "replicate_every": 20, "instructions_version": "v1", "screen": False,
                "after": {"source": "markets_local", "states": list(UNT_AFTER_STATES)},
                "n_tasks": len(arows), "n_issues": len(arows),
                "n_pages": sum(len(r["pages"].split(",")) for r in arows), "n_papers": len(atitles),
                "sites": dict(collections.Counter(r["site"] for r in arows)), "states": dict(states),
                "left_out": left}
        (out / f"{ADV_SOURCE}.json").write_text(json.dumps(asrc, indent=1, ensure_ascii=False) + "\n")
        trows += title_rows(atitles, atown)
        summary["adv_other_states"] = {"tasks": len(arows), "papers": len(atitles), "states": dict(states),
                                       "strong": sum(r["strong"] == "1" for r in arows), "left_out": left}
    # data/portal/reading_titles.csv (main): ca_titles.csv columns, for market_place_lookup / ocr_quality
    trows.sort(key=lambda r: r["lccn"])
    tp = Path(a.titles_csv) if a.titles_csv else out / "reading_titles.csv"
    with open(tp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, TITLE_COLS)
        w.writeheader()
        w.writerows(trows)
    summary["no_coordinates"] = [r["lccn"] + " " + r["city"] for r in trows if not r["lat"]]
    summary["regions_written"] = len(added)
    print(json.dumps(summary, ensure_ascii=False))
    if added:
        log(f"{len(added)} portal regions file(s) written to {rdir}: commit them to main (data only) together with "
            f"the queue files, e.g. git add data/markets/bulk_regions/portal && git commit && git push origin main")


def cmd_plan(a):
    """What queue-files would put in the queue from the source shards on HF (not yet staged), for --sites (tx ok):
    the same selection (select), ids (convert), CA and dead-decade rules (unt_queue) and towns (place_titles).
    Prints counts by site, state, decade and layer. Writes nothing (the source files go to --cache)."""
    cache = Path(a.cache or tempfile.mkdtemp(prefix="portal_plan_"))
    staged, n = [], collections.Counter()
    for site in a.sites:
        for sh in source_shards(site):
            recs, mans = load_shard(site, sh, cache)
            n[site, "issues fetched"] += len(mans)
            for man, rec in select(site, recs, mans, a.strong, skip_ca=False):
                n[site, "with a local candidate"] += 1
                mline, brec, _ = convert(site, man, rec, sh, None)
                staged.append((f"portal/{site}-{sh}", mline, brec))
    unt = [x for x in staged if x[2]["portal"]["site"] in UNT_SITES]
    rows, titles, left = (unt_queue(unt) if unt else ([], {}, {}))
    advo = [x for x in staged if adv_other(x)]
    if advo:
        ar, at, al = unt_queue(advo)
        rows += ar; titles.update(at); left = {k: left.get(k, 0) + v for k, v in al.items()}
    rows_n, titles_n = queue_rows([x for x in staged if x[2]["portal"]["site"] not in UNT_SITES
                                   and not adv_other(x)])
    rows += rows_n
    titles.update(titles_n)
    town_of = place_titles(titles)
    for site in a.sites:
        print(site, {k[1]: v for k, v in n.items() if k[0] == site})
    if left:
        print("left out (UNT):", left)
    st = lambda r: titles[r["lccn"]]["state"]
    for name, key in (("site", lambda r: r["site"]), ("state", st),
                      ("decade", lambda r: r["date"][:3] + "0s"), ("layer", lambda r: r["layer"]),
                      ("site x layer", lambda r: f"{r['site']} L{r['layer']}"),
                      ("site x decade", lambda r: f"{r['site']} {r['date'][:3]}0s")):
        c = collections.Counter(key(r) for r in rows)
        print(f"by {name}:", dict(sorted(c.items())))
    print(json.dumps({"tasks": len(rows), "pages": sum(len(r["pages"].split(",")) for r in rows),
                      "strong": sum(r["strong"] == "1" for r in rows), "papers": len(titles),
                      "papers_without_coordinates": sorted(k for k, (_, g) in town_of.items() if not g)}))
    if not a.cache:
        shutil.rmtree(cache, ignore_errors=True)


def cmd_unt_titles(a):
    """data/portal/unt_titles.tsv: one row per UNT paper of the tx / ok samples (unt_scrape.py sample, on branch
    claude/nebraska-sources): title id, LCCN, the most frequent title, town, county, state and language of its issues."""
    cols = ["title_id", "site", "lccn", "title", "town", "county", "state", "language", "issues", "in_ca"]
    out = []
    for site in UNT_SAMPLE_SITES:
        f = Path(a.sample_dir) / site / "sample.tsv.gz"
        by = collections.defaultdict(list)
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                by[unt_title_id(site, r["lccn"], r["serial"], r["town"])].append(r)
        for tid, L in sorted(by.items()):
            mc = lambda k: (collections.Counter(r[k] for r in L if r[k]).most_common(1) or [("", 0)])[0][0]
            out.append({"title_id": tid, "site": site, "lccn": L[0]["lccn"], "title": mc("serial"), "town": mc("town"),
                        "county": mc("county"), "state": mc("state"), "language": mc("language"), "issues": len(L),
                        "in_ca": max(int(r["in_ca"] or 0) for r in L)})
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"{a.out}: {len(out)} papers ({dict(collections.Counter(r['site'] for r in out))})")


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
    srcs = {k: v for k, v in q.load_sources() if k in ("markets_portal", UNT_SOURCE, ADV_SOURCE)}
    by_site = collections.defaultdict(list)
    for name, src in srcs.items():
        for c in q.source_candidates(src, set(), set(), 10 ** 6):
            by_site[c[1]["site"]].append((name, src, c))
    pick = [c for s in sorted(by_site) for c in by_site[s][:a.n]]
    first = None
    for name, src, c in pick:
        q.materialize(name, src, c)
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
    s.add_argument("--limit-tx", type=int)
    s.add_argument("--limit-ok", type=int)
    s.add_argument("--limit-fl", type=int)
    s.add_argument("--limit-sc", type=int)
    s.add_argument("--limit-ga", type=int)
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
    p = sub.add_parser("plan")
    p.add_argument("--sites", nargs="*", default=list(UNT_SITES), choices=list(SITES))
    p.add_argument("--strong", action="store_true", help="only issues with a strong region")
    p.add_argument("--cache", help="keep the downloaded source files here")
    u = sub.add_parser("unt-titles")
    u.add_argument("--sample-dir", default=str(ROOT / "data" / "portal"), help="holds tx/ and ok/sample.tsv.gz")
    u.add_argument("--out", default=str(UNT_TITLES))
    a = ap.parse_args()
    {"count": cmd_count, "stage": cmd_stage, "queue-files": cmd_queue_files, "dryrun": cmd_dryrun, "plan": cmd_plan,
     "unt-titles": cmd_unt_titles}[a.cmd](a)


if __name__ == "__main__":
    main()
