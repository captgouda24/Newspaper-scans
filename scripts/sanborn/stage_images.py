"""Stage Library of Congress Sanborn map sheets as JPEGs on Hugging Face, one tar shard per atlas (LoC item), in claim
order. Resumable, idempotent, unattended; built for one GitHub Actions job at a time (.github/workflows/sanborn_images.yml)
and runnable anywhere.

  python3 -I scripts/sanborn/stage_images.py --hours 5                  # focus states, until the time budget
  python3 -I scripts/sanborn/stage_images.py --states Kansas --max-items 2
  python3 -I scripts/sanborn/stage_images.py --status status.json       # read-only: items left, as JSON
  python3 -I scripts/sanborn/stage_images.py --dry-run --max-items 5    # plan only: what it would stage next

Order: the manifests data/sanborn/manifest/manifest_<state>.csv.gz (scripts/sanborn/build_manifest.py) in their
"order" column: Kansas, Nebraska, Iowa, Ohio, Michigan (--states), and within a state the towns whose newspapers are in
the market-price reading first (most market_local issues first), then the other towns, editions oldest first.

Per item (one atlas edition):
 1. the item record, https://www.loc.gov/item/<item>/?fo=json&at=item,resources (one JSON API request): the exact jp2
    master, IIIF service, width and height of every sheet in LoC's sequence. If www.loc.gov refuses (Cloudflare page,
    429, 5xx after retries) the manifest's derived ids are used (id_source "derived"; a wrong one is a 404, noted).
 2. each sheet's JPEG 2000 master from tile.loc.gov/storage-services, converted to a JPEG at --scale (0.5 of full linear
    size: ~3225x3825 px, ~1.5 MB) and --quality 85. Small labels ("Gro", "D", "1/2", wall heights) stay legible at 0.5;
    LoC's own quarter-size bulk JPEGs blur them (notes/sanborn_staging.md).
 3. images/<state slug>/<item>.tar on the HF dataset captgouda24/sanborn-maps, holding <item>/<sheet:04d>.jpg and
    <item>/index.jsonl (one JSON line per sheet, fields INDEX_KEYS). The same commit rewrites the state's sheet-level
    offset index index/staged/<state slug>.parquet (STAGED_COLS: the index.jsonl fields plus the tar's path, the byte
    offset of each JPEG's data inside the tar, its sha256), so a reader fetches one sheet with one HTTP Range request
    against https://huggingface.co/datasets/captgouda24/sanborn-maps/resolve/main/<tar>. The parquet is read from HF,
    merged (rows of the items being added replace any older ones) and written back; one job at a time writes it.
    Several shards go up in one commit (every --commit-min minutes or --pending-gb of pending tars), never more than
    that on local disk.
Idempotent: a shard already on HF is skipped and never overwritten (checked again right before each commit). An item
that fails (more than 5% of its sheets) leaves images/<state>/<item>.failed.json with a count; after 3 it is
given up. A run that stops (time budget, signal, LoC block, yield) first finishes or drops the item in progress, then
uploads the finished shards; nothing partial is uploaded, so the next run simply redoes that item.

Pace and sharing with the newspaper prep (owner's budget, 2026-12-11; LoC publishes 150 storage requests a minute):
 - high mode, 120 jp2 requests a minute: only while loc_prep is stopped, i.e. the repository variable LOC_PREP_CHAIN
   is '0' (env LOC_PREP_CHAIN, set by the workflow from vars) AND the GitHub API shows no loc_prep run queued or in
   progress. With ilin_images (15 a minute) that is 135 of 150.
 - low mode, 15 a minute: otherwise, and whenever that cannot be checked (not on GitHub Actions, API error). With
   loc_prep's images job (up to 120) and ilin_images (15) that is 150.
 The mode is re-checked every minute in high mode (the variable through the API every 5 minutes where the job's token
 may read it, else its value at job start) and every 5 minutes in low mode; a loc_prep run that starts or queues drops
 the pace to 15 at once (requests already waiting for a slot take a new, slower one). --per-min can only lower the rate.
 Item records (JSON API, published limit 20): 15 a minute in high mode, 6 in low mode, switched together with the
 image pace (--json-per-min can only lower it), fetched one item ahead. Every request also goes through
 scripts/loc_rate.py (machine-wide pacing: storage at most 120 a minute). One job on one runner, never more.
On GitHub Actions it also yields (--yield-to loc_prep.yml): every 5 minutes it asks the GitHub API whether a loc_prep
job is waiting for a runner, and if so it stops after the current item, so it never holds a runner loc_prep needs; and
it backs off while loc_prep's LoC block marker (block.json on loc-prep-claims) is set.
A 429 / CAPTCHA from LoC: machine-wide pause; a second within the hour stops the run (exit 75).
Speed: conversion decodes the jp2 at half resolution directly (convert(), reduce), about 1.5 s of CPU a sheet instead
of 3.8 s, in a process pool with one process per CPU (4 on a GitHub runner: about 150 sheets a minute), so the pace,
not the CPU, is the limit. Small atlases are limited by the item-record pace instead (15 atlases a minute in high mode).

Needs: Python 3.9+, requests, Pillow with OpenJPEG, huggingface_hub, a Hugging Face write token (HF_TOKEN).
"""
import argparse, csv, gzip, io, json, os, re, shutil, signal, sys, tarfile, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))           # loc_rate (appended: scripts/queue.py must not shadow the stdlib queue)
import loc_rate  # noqa: E402

ROOT = HERE.parents[1]
REPO = "captgouda24/sanborn-maps"
PREFIX = "images/"                          # images/<state slug>/<item>.tar (+ .failed.json / .rights.json markers)
INDEX_PREFIX = "index/staged/"              # index/staged/<state slug>.parquet: sheet-level offset index
RESOLVE = f"https://huggingface.co/datasets/{REPO}/resolve/main/"
MANIFESTS = ROOT / "data" / "sanborn" / "manifest"
FOCUS = ["Kansas", "Nebraska", "Iowa", "Ohio", "Michigan"]
WORK = Path(os.environ.get("SANBORN_WORK", str(ROOT / "work" / "sanborn" / "stage")))
UA = "newspaper-scans-research (Sanborn map sheets, paced to LoC limits; github.com/captgouda24/Newspaper-scans)"
ITEM_JSON = "https://www.loc.gov/item/{}/?fo=json&at=item,resources"
INDEX_KEYS = ["item", "sheet", "file", "width", "height", "bytes", "src_width", "src_height", "src_bytes", "jp2_url",
              "iiif_service", "id_source", "state", "county", "city", "date", "title", "note"]
# the staged offset index: INDEX_KEYS plus where the sheet's JPEG bytes sit in its tar (offset = first data byte,
# size = bytes) and the JPEG's sha256; one row per sheet in index.jsonl (failed sheets: tar/offset/size/sha256 empty)
STAGED_COLS = ["tar", "offset", "size", "sha256"] + INDEX_KEYS
MAX_FAILS = 3
STOP = threading.Event()
BLOCKED = threading.Event()
_loglock = threading.Lock()


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    with _loglock:
        print(line, flush=True)
        WORK.mkdir(parents=True, exist_ok=True)
        with open(WORK / "log.txt", "a") as f:
            f.write(line + "\n")


def slug(state):
    return re.sub(r"[^a-z0-9]+", "_", state.lower()).strip("_")


def shard_paths(state, item):
    """(tar, the state's staged offset index, failed marker, rights marker) paths in the HF dataset."""
    b = f"{PREFIX}{slug(state)}/{item}"
    return b + ".tar", f"{INDEX_PREFIX}{slug(state)}.parquet", b + ".failed.json", b + ".rights.json"


# ---------------------------------------------------------------- tar offsets and the staged index
def tar_members(tar):
    """{member name: (offset of its first data byte in the tar, size)} for the regular files of a tar (path or file
    object). Bytes offset .. offset+size-1 of the tar are exactly the member's content (ustar/pax/gnu alike: tarfile's
    offset_data is after any extended headers)."""
    with tarfile.open(fileobj=tar if hasattr(tar, "read") else None, name=None if hasattr(tar, "read") else tar,
                      mode="r:") as t:
        return {m.name: (m.offset_data, m.size) for m in t.getmembers() if m.isfile()}


def staged_rows(tar, tar_in_repo):
    """Staged-index rows (dicts, STAGED_COLS) of one shard: its <item>/index.jsonl lines plus each JPEG's tar path,
    data offset, size and sha256, all read from the tar itself (the one place the truth is)."""
    import hashlib
    rows = []
    with open(tar, "rb") as f:
        mem = tar_members(f)
        idx = next(n for n in mem if n.endswith("/index.jsonl"))
        f.seek(mem[idx][0])
        lines = [json.loads(l) for l in f.read(mem[idx][1]).decode().splitlines() if l.strip()]
        for l in lines:
            r = {k: l.get(k) for k in INDEX_KEYS}
            fn = l.get("file")
            if fn and fn in mem:
                off, size = mem[fn]
                f.seek(off)
                r.update(tar=tar_in_repo, offset=off, size=size, sha256=hashlib.sha256(f.read(size)).hexdigest())
            else:
                r.update(tar=None, offset=None, size=None, sha256=None)
            rows.append({k: r.get(k) for k in STAGED_COLS})
    return rows


_INT = {"offset", "size", "sheet", "width", "height", "bytes", "src_width", "src_height", "src_bytes"}


def rows_to_parquet(rows):
    """Parquet bytes of staged-index rows, sorted by (item, sheet), fixed schema (ints nullable)."""
    import pyarrow as pa, pyarrow.parquet as pq
    rows = sorted(rows, key=lambda r: (str(r["item"]), int(r["sheet"] or 0)))
    schema = pa.schema([(c, pa.int64() if c in _INT else pa.string()) for c in STAGED_COLS])
    cols = {c: [(int(r[c]) if c in _INT and r.get(c) not in (None, "") else
                 (None if r.get(c) in (None, "") and c in _INT else (None if r.get(c) is None else str(r[c]))))
                for r in rows] for c in STAGED_COLS}
    b = io.BytesIO()
    pq.write_table(pa.table(cols, schema=schema), b, compression="zstd")
    return b.getvalue()


def parquet_rows(data):
    """Rows (dicts) of a staged-index parquet (bytes or path)."""
    import pyarrow.parquet as pq
    return pq.read_table(io.BytesIO(data) if isinstance(data, bytes) else data).to_pylist()


def merge_index(old_rows, new_rows):
    """old rows with those of any item in new_rows replaced by new_rows (append-safe, idempotent)."""
    items = {r["item"] for r in new_rows}
    return [r for r in old_rows if r["item"] not in items] + list(new_rows)


def sheet_file(item, sheet):
    return f"{item}/{int(sheet):04d}.jpg"


# ---------------------------------------------------------------- plan
def load_items(states, manifests=MANIFESTS):
    """[item dict] in claim order: {"item", "state", "county", "city", "date", "title", "order", "sheets": [manifest
    rows in sheet order]}; states in the given order, items by the manifest's order column."""
    out = []
    for st in states:
        p = Path(manifests) / f"manifest_{slug(st)}.csv.gz"
        if not p.exists():
            log(f"{st}: no manifest {p.name}; skipped")
            continue
        items = {}
        with gzip.open(p, "rt", newline="") as f:
            for r in csv.DictReader(f):
                it = items.get(r["item_id"])
                if it is None:
                    it = items[r["item_id"]] = {"item": r["item_id"], "state": r["state"], "county": r["county"],
                                                "city": r["city"], "date": r["date"], "title": r["title"],
                                                "order": int(r["order"]), "sheets": []}
                it["order"] = min(it["order"], int(r["order"]))
                it["sheets"].append(r)
        for it in items.values():
            it["sheets"].sort(key=lambda r: int(r["sheet"]))
        out += sorted(items.values(), key=lambda it: it["order"])
    return out


def plan(items, on_hf, fails=None, max_fails=MAX_FAILS):
    """Items still to stage: no tar and no rights marker on HF, fewer than max_fails failures recorded."""
    fails = fails or {}
    return [it for it in items if shard_paths(it["state"], it["item"])[0] not in on_hf
            and shard_paths(it["state"], it["item"])[3] not in on_hf and fails.get(it["item"], 0) < max_fails]


def rights_ok(d):
    """(True, text) when an item record says the item is public domain and not access-restricted (LoC's statement for
    the online Sanborn collection: "...is in the public domain and is free to use and reuse."), else (False, text)."""
    it = d.get("item") or {}
    text = " ".join(it.get("rights") or []) if isinstance(it.get("rights"), list) else str(it.get("rights") or "")
    text = re.sub(r"<[^>]+>", " ", text)
    restricted = it.get("access_restricted") or d.get("access_restricted")
    return (not restricted and "public domain" in text.lower()), " ".join(text.split())[:300]


def year_of(it):
    y = str(it.get("date") or "")[:4]
    return int(y) if y.isdigit() else None


# ---------------------------------------------------------------- item record (loc.gov JSON API)
def parse_item_json(d):
    """[{"sheet", "jp2_url", "iiif_service", "width", "height", "src_bytes"}] in LoC's sequence from an item record
    (?fo=json&at=item,resources): one entry per file group of each resource, from its image/jp2 file."""
    out = []
    for res in d.get("resources") or []:
        for group in res.get("files") or []:
            jp2 = next((f for f in group if f.get("mimetype") == "image/jp2"), None)
            if not jp2:
                continue
            info = jp2.get("info") or ""
            svc = info[:-len("/info.json")] if info.endswith("/info.json") else ""
            if not svc:
                m = re.search(r"/iiif/(service:[^/]+)/", " ".join(f.get("url", "") for f in group))
                svc = "https://tile.loc.gov/image-services/iiif/" + m.group(1) if m else ""
            out.append({"sheet": len(out) + 1, "jp2_url": jp2.get("url"), "iiif_service": svc,
                        "width": jp2.get("width"), "height": jp2.get("height"), "src_bytes": jp2.get("size")})
    return out


def sheets_for(it, record):
    """The sheets to stage: from the item record when it has them (exact ids), else the manifest's derived ids."""
    if record:
        return [dict(s, id_source="item_json") for s in record]
    return [{"sheet": int(r["sheet"]), "jp2_url": r["jp2_url"], "iiif_service": r["iiif_service"],
             "width": None, "height": None, "src_bytes": None, "id_source": r["id_source"] or "derived"}
            for r in it["sheets"] if r["jp2_url"]]


# ---------------------------------------------------------------- LoC requests
class Pace:
    """At most n requests a minute from this process (on top of loc_rate's machine-wide pacing). set_rate changes n at
    once: a lower rate also applies to requests already waiting for a slot (they take a new one), and the next
    request comes no sooner than one new gap after the last one granted."""

    def __init__(self, per_min):
        self.gap, self.next, self.lock = 60.0 / per_min, 0.0, threading.Lock()
        self.gen, self.last = 0, 0.0

    @property
    def per_min(self):
        return 60.0 / self.gap

    def set_rate(self, per_min):
        with self.lock:
            gap = 60.0 / per_min
            if gap == self.gap:
                return
            if gap > self.gap:                       # slower: slots handed out at the old rate are void
                self.gen += 1
                self.next = self.last + gap
            self.gap = gap

    def wait(self):
        while True:
            with self.lock:
                gen, now = self.gen, time.time()
                slot = max(now, self.next)
                self.next = slot + self.gap
            if slot > now:
                time.sleep(slot - now)
            with self.lock:
                if gen == self.gen:
                    self.last = max(self.last, slot)
                    return


_tls = threading.local()
_blocks = []


def session():
    import requests
    if not hasattr(_tls, "s"):
        _tls.s = requests.Session()
        _tls.s.headers["User-Agent"] = UA
    return _tls.s


def get(url, pace, binary=True, tries=5):
    """GET one LoC URL: bytes (or text), None on 404 or failure. Paced by pace and loc_rate."""
    for k in range(tries):
        if STOP.is_set():
            return None
        pace.wait()
        loc_rate.wait(url)
        try:
            r = session().get(url, timeout=(30, 180))
            ctype = r.headers.get("content-type", "")
            if r.status_code == 404:
                return None
            if r.status_code == 429 or (r.status_code in (200, 403) and binary and "text/html" in ctype):
                n = sum(1 for t in _blocks if time.time() - t < 3600)
                _blocks.append(time.time())
                if n >= 1:
                    log(f"HTTP {r.status_code} from {url[:90]} again within the hour: LOC BLOCKED; stopping")
                    loc_rate.backoff(url, 3600)
                    BLOCKED.set(); STOP.set()
                    return None
                log(f"HTTP {r.status_code} from {url[:90]}: pausing 120 s")
                loc_rate.backoff(url, 120)
                time.sleep(120)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}")
            cl = r.headers.get("content-length")
            if binary and cl and cl.isdigit() and int(cl) != len(r.content):
                raise RuntimeError(f"truncated: {len(r.content)} of {cl}")
            return r.content if binary else r.text
        except Exception as e:
            if k == tries - 1:
                log(f"giving up on {url[:120]}: {e}")
                return None
            time.sleep(min(120, 5 * 2 ** k))
    return None


class Records:
    """Item records from the JSON API ({"sheets", "rights_ok", "rights"} or None); after 3 refusals in a row
    (Cloudflare page, 429, 403) the run stops asking and uses derived ids."""

    def __init__(self, per_min):
        self.pace, self.refused, self.off = Pace(per_min), 0, False

    def fetch(self, item):
        if self.off:
            return None
        url = ITEM_JSON.format(item)
        for k in range(3):
            self.pace.wait()
            loc_rate.wait(url)
            try:
                r = session().get(url, timeout=(30, 120))
            except Exception as e:
                log(f"{item}: item record failed ({e})")
                time.sleep(10)
                continue
            if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
                self.refused = 0
                try:
                    d = r.json()
                except ValueError:
                    return None
                ok, text = rights_ok(d)
                return {"sheets": parse_item_json(d), "rights_ok": ok, "rights": text}
            if r.status_code in (403, 429) or "text/html" in r.headers.get("content-type", ""):
                self.refused += 1
                loc_rate.backoff(url, 120)
                log(f"{item}: item record refused (HTTP {r.status_code}); derived ids for this item")
                if self.refused >= 3:
                    log("www.loc.gov refused 3 times in a row: derived ids for the rest of this run")
                    self.off = True
                return None
            time.sleep(15 * (k + 1))      # 5xx: LoC's item pages answer 503 now and then
        return None


class Prefetch:
    """Item records fetched one item ahead on a background thread, so the JSON API's pace (at most 6 a minute) runs
    alongside the previous atlas's downloads instead of adding to them. Same request count and pace as Records."""

    def __init__(self, records):
        self.records, self.ex, self.fut = records, ThreadPoolExecutor(1), {}

    def ahead(self, item):
        if item not in self.fut:
            self.fut[item] = self.ex.submit(self.records.fetch, item)

    def fetch(self, item):
        self.ahead(item)
        return self.fut.pop(item).result()

    def close(self):
        self.ex.shutdown(wait=False, cancel_futures=True)


# ---------------------------------------------------------------- convert
def _quiet():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


def target_size(sw, sh, scale):
    """Stored size of a sw x sh sheet at scale (6450 x 7650 at 0.5 -> 3225 x 3825)."""
    return max(1, round(sw * scale)), max(1, round(sh * scale))


def reduce_level(scale, most=5):
    """The JPEG 2000 resolution level to decode at: the largest r with 2**-r >= scale (0.5 -> 1, 0.3 -> 1, 0.25 -> 2,
    1 -> 0), so the decoder never gives fewer pixels than the target and the rest is a small resize (or none)."""
    r = 0
    while r < most and scale > 0 and 2.0 ** -(r + 1) >= scale - 1e-9:
        r += 1
    return r


def convert(jp2, out, scale, quality, reduce=True):
    """jp2 bytes -> JPEG file at scale; returns (width, height, src_width, src_height).
    With reduce (default) OpenJPEG decodes the 2**-r resolution level of the wavelet pyramid directly (Pillow's
    Jpeg2KImageFile.reduce) instead of the full 6450 px sheet: at scale 0.5 that is the stored size itself (ceil(w/2),
    a one-pixel resize only where round() and ceil() differ on odd sizes), at about a third of the CPU time
    (notes/sanborn_staging.md). If the codestream cannot be decoded that way it falls back to the full decode."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(io.BytesIO(jp2))
    sw, sh = im.size                     # full size, before any reduced decode
    w, h = target_size(sw, sh, scale)
    r = reduce_level(scale) if reduce and im.format == "JPEG2000" else 0
    if r:
        try:
            im.reduce = r
            im.load()
        except Exception:
            im = Image.open(io.BytesIO(jp2))
            im.load()
    else:
        im.load()
    if im.mode not in ("L", "RGB"):
        im = im.convert("L" if im.mode in ("1", "I;16", "I", "F", "LA") else "RGB")
    if (w, h) != im.size:
        im = im.resize((w, h), Image.LANCZOS)
    tmp = Path(str(out) + ".tmp")
    im.save(tmp, "JPEG", quality=quality, optimize=True)
    os.replace(tmp, out)
    return w, h, sw, sh


# ---------------------------------------------------------------- one item
def stage_item(it, records, pace, conv, a):
    """Download and convert one item's sheets into WORK/<item>/ and pack <item>.tar; returns (status, tar path,
    index bytes, n sheets). status: "done", "failed", "stopped", "rights" (the item record does not say public
    domain: never staged) or "deferred" (no item record for an edition after 1930: left for a later run)."""
    d = WORK / it["item"]
    if d.exists():
        shutil.rmtree(d)
    (d / it["item"]).mkdir(parents=True)
    got = records.fetch(it["item"])
    if got and not got["rights_ok"]:
        log(f"{it['item']}: item record does not say public domain ({got['rights'][:120]!r}); not staged")
        shutil.rmtree(d)
        return "rights", None, got["rights"].encode(), 0
    y = year_of(it)
    if not got and (y is None or y > 1930):
        # no item record to confirm the rights of a post-1930 edition: leave it for a run that gets one
        log(f"{it['item']}: no item record and edition {it['date']!r} is after 1930; deferred")
        shutil.rmtree(d)
        return "deferred", None, None, 0
    rec = got["sheets"] if got else None
    sheets = sheets_for(it, rec)
    if rec and len(rec) != len(it["sheets"]):
        log(f"{it['item']}: item record has {len(rec)} sheets, bulk manifest {len(it['sheets'])}")
    lines, lock = {}, threading.Lock()

    def one(s):
        if STOP.is_set():
            return
        b = get(s["jp2_url"], pace)
        base = {"item": it["item"], "sheet": s["sheet"], "jp2_url": s["jp2_url"], "iiif_service": s["iiif_service"],
                "id_source": s["id_source"], "state": it["state"], "county": it["county"], "city": it["city"],
                "date": it["date"], "title": it["title"]}
        if b is None:
            with lock:
                lines[s["sheet"]] = dict(base, file=None, note="download failed")
            return
        fn = sheet_file(it["item"], s["sheet"])
        try:
            w, h, sw, sh = conv.submit(convert, b, d / fn, a.scale, a.quality).result()
        except Exception as e:
            log(f"{it['item']} sheet {s['sheet']}: cannot convert ({e})")
            with lock:
                lines[s["sheet"]] = dict(base, file=None, note=f"convert failed: {str(e)[:80]}")
            return
        with lock:
            lines[s["sheet"]] = dict(base, file=fn, width=w, height=h, bytes=(d / fn).stat().st_size,
                                     src_width=sw, src_height=sh, src_bytes=len(b), note="")

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, sheets))
    if STOP.is_set() and len(lines) < len(sheets):
        shutil.rmtree(d)
        return "stopped", None, None, 0
    ok = [l for l in lines.values() if l.get("file")]
    if not sheets or len(sheets) - len(ok) > 0.05 * len(sheets):
        log(f"{it['item']}: {len(sheets) - len(ok)} of {len(sheets)} sheets failed")
        shutil.rmtree(d)
        return "failed", None, None, 0
    idx = "".join(json.dumps({k: lines[s][k] if k in lines[s] else None for k in INDEX_KEYS}) + "\n"
                  for s in sorted(lines)).encode()
    (d / it["item"] / "index.jsonl").write_bytes(idx)
    tp = WORK / f"{it['item']}.tar"
    with tarfile.open(tp, "w", format=tarfile.PAX_FORMAT) as t:
        t.add(d / it["item"] / "index.jsonl", arcname=f"{it['item']}/index.jsonl")
        for l in sorted(ok, key=lambda l: l["sheet"]):
            t.add(d / l["file"], arcname=l["file"])
    shutil.rmtree(d)
    return "done", tp, idx, len(ok)


# ---------------------------------------------------------------- HF
def hf():
    from huggingface_hub import HfApi
    return HfApi()


def retry(fn, what, tries=6):
    for k in range(tries):
        try:
            return fn()
        except Exception as e:
            if k == tries - 1:
                raise
            log(f"{what} failed ({str(e)[:200]}); retry in {30 * 2 ** k} s")
            time.sleep(30 * 2 ** k)


def hf_files():
    return {f for f in retry(lambda: hf().list_repo_files(REPO, repo_type="dataset"), "listing HF")
            if f.startswith((PREFIX, INDEX_PREFIX))}


def read_index(path, on_hf):
    """Rows of the staged index parquet at path in the HF dataset ([] when it is not there yet)."""
    if path not in on_hf:
        return []
    from huggingface_hub import hf_hub_download
    p = retry(lambda: hf_hub_download(REPO, path, repo_type="dataset", local_dir=str(WORK / "dl"),
                                      force_download=True), f"reading {path}")
    rows = parquet_rows(Path(p).read_bytes())
    Path(p).unlink(missing_ok=True)
    return rows


def read_fails(on_hf):
    """{item: failures} from the .failed.json markers listed in on_hf (downloads only those)."""
    from huggingface_hub import hf_hub_download
    out = {}
    for f in sorted(x for x in on_hf if x.endswith(".failed.json")):
        try:
            p = hf_hub_download(REPO, f, repo_type="dataset", local_dir=str(WORK / "dl"))
            d = json.loads(Path(p).read_text())
            out[d["item"]] = int(d.get("fails", 1))
        except Exception as e:
            log(f"cannot read {f}: {e}")
    return out


def commit(ops, msg):
    """ops: [("add", path_in_repo, local path or bytes)]; only ever under images/ or index/staged/ of REPO."""
    from huggingface_hub import CommitOperationAdd
    assert REPO == "captgouda24/sanborn-maps", REPO
    for o in ops:
        assert (o[0] == "add" and o[1].startswith((PREFIX, INDEX_PREFIX)) and ".." not in o[1].split("/")
                and "census_manufactures" not in o[1]), o
    built = [CommitOperationAdd(path_in_repo=o[1], path_or_fileobj=o[2]) for o in ops]
    retry(lambda: hf().create_commit(REPO, built, commit_message=msg, repo_type="dataset"), f"commit '{msg}'")


class Uploader:
    """Collects finished shards and commits them together, skipping any that appeared on HF meanwhile."""

    def __init__(self, a, dry=False):
        self.a, self.pending, self.last, self.dry, self.n = a, [], time.time(), dry, 0

    def add(self, it, tp, idx):
        tar, ix = shard_paths(it["state"], it["item"])[:2]
        self.pending.append((it, tar, ix, tp, staged_rows(tp, tar)))

    def due(self):
        size = sum(Path(p[3]).stat().st_size for p in self.pending)
        return self.pending and (size > self.a.pending_gb * 1e9 or time.time() - self.last > self.a.commit_min * 60)

    def flush(self):
        if not self.pending:
            return 0
        now = hf_files()
        ops, done, new = [], [], {}
        for it, tar, ix, tp, rows in self.pending:
            if tar in now:
                log(f"{it['item']}: already on HF (staged elsewhere meanwhile); not overwriting")
            else:
                ops.append(("add", tar, str(tp)))
                new.setdefault(ix, []).extend(rows)
                done.append(it["item"])
        for ix, rows in sorted(new.items()):       # the offset index goes up in the same commit as its tars
            ops.append(("add", ix, rows_to_parquet(merge_index(read_index(ix, now), rows))))
        if ops and not self.dry:
            commit(ops, f"sanborn images: {len(done)} atlases ({done[0]}{' ...' if len(done) > 1 else ''})")
        for p in self.pending:
            Path(p[3]).unlink(missing_ok=True)
        log(f"committed {len(done)} shards: {', '.join(done)}")
        self.pending, self.last = [], time.time()
        self.n += len(done)
        return len(done)


# ---------------------------------------------------------------- sharing with loc_prep (GitHub Actions)
def loc_prep_waiting(repo=None, token=None, workflow="loc_prep.yml", api=None):
    """True when a loc_prep job is waiting for a runner (queued run, or queued job other than its keepalive)."""
    repo, token = repo or os.environ.get("GITHUB_REPOSITORY"), token or os.environ.get("GH_TOKEN")
    if not repo or not token:
        return False
    api = api or _gh_api
    try:
        runs = api(f"repos/{repo}/actions/workflows/{workflow}/runs?per_page=20", token).get("workflow_runs", [])
        for r in runs:
            if r.get("status") == "queued":
                return True
            if r.get("status") == "in_progress":
                jobs = api(f"repos/{repo}/actions/runs/{r['id']}/jobs?per_page=100", token).get("jobs", [])
                if any(j.get("status") == "queued" and j.get("name") != "dispatch the next run" for j in jobs):
                    return True
    except Exception as e:
        log(f"cannot check loc_prep ({e}); carrying on")
    return False


def loc_block_left(repo=None, token=None, api=None):
    """Seconds left on loc_prep's LoC block marker (block.json on branch loc-prep-claims), or 0."""
    repo, token = repo or os.environ.get("GITHUB_REPOSITORY"), token or os.environ.get("GH_TOKEN")
    if not repo or not token:
        return 0
    api = api or _gh_api
    try:
        import base64
        d = api(f"repos/{repo}/contents/block.json?ref=loc-prep-claims", token)
        if not d or "content" not in d:
            return 0
        return max(0, json.loads(base64.b64decode(d["content"])).get("until", 0) - time.time())
    except Exception:
        return 0


# LoC storage budget (owner's decision, 2026-12-11): LoC publishes 150 storage requests a minute. loc_prep's images job
# takes up to 120, ilin_images 15. While loc_prep runs Sanborn keeps 15 (120 + 15 + 15 = 150); once the owner has
# stopped loc_prep (repository variable LOC_PREP_CHAIN = 0 and no loc_prep run queued or running) Sanborn may take
# loc_prep's 120 (120 + ilin 15 = 135). Anything uncertain (API error, not on GitHub Actions) is low.
LOW_PER_MIN, HIGH_PER_MIN = 15.0, 120.0
# item records (www.loc.gov JSON API, published limit 20 a minute): 6 a minute in low mode, 15 in high mode (owner's
# approval, 2026-12-11), never more than 15; they switch together with the image pace
LOW_JSON_PER_MIN, HIGH_JSON_PER_MIN = 6.0, 15.0


def budget_limit(chain_var, prep_active):
    """("high", 120) only when LOC_PREP_CHAIN is '0' and loc_prep is known to have no run queued or running
    (prep_active is False, not None = unknown); else ("low", 15)."""
    if str(chain_var if chain_var is not None else "").strip() == "0" and prep_active is False:
        return "high", HIGH_PER_MIN
    return "low", LOW_PER_MIN


def json_rate(requested, mode):
    """Item-record requests a minute in a mode: 15 in high, 6 in low, lowered (never raised) by --json-per-min."""
    lim = HIGH_JSON_PER_MIN if mode == "high" else LOW_JSON_PER_MIN
    return max(0.5, min(float(requested or lim), lim))


def effective_rate(requested, chain_var, prep_active):
    """(mode, jp2 requests a minute): the mode's limit, lowered by --per-min / the workflow input, never raised."""
    mode, lim = budget_limit(chain_var, prep_active)
    return mode, max(1.0, min(float(requested or lim), lim))


def loc_prep_active(repo=None, token=None, workflow="loc_prep.yml", api=None):
    """True when any loc_prep run is queued, waiting or in progress; False when none is; None when unknown (no
    GitHub credentials, API error)."""
    repo, token = repo or os.environ.get("GITHUB_REPOSITORY"), token or os.environ.get("GH_TOKEN")
    if not repo or not token:
        return None
    api = api or _gh_api
    try:
        d = api(f"repos/{repo}/actions/workflows/{workflow}/runs?per_page=30", token)
        if not isinstance(d, dict) or "workflow_runs" not in d:
            return None
        return any(r.get("status") != "completed" for r in d["workflow_runs"])
    except Exception as e:
        log(f"cannot check loc_prep runs ({str(e)[:120]}); treating as running")
        return None


def chain_var_now(start, repo=None, token=None, api=None, name="LOC_PREP_CHAIN"):
    """The repository variable's current value through the API where the job's token may read it; otherwise the value
    the job started with (vars are fixed at job start; a loc_prep restart is caught by loc_prep_active anyway)."""
    repo, token = repo or os.environ.get("GITHUB_REPOSITORY"), token or os.environ.get("GH_TOKEN")
    if not repo or not token:
        return start
    api = api or _gh_api
    try:
        d = api(f"repos/{repo}/actions/variables/{name}", token)
        if isinstance(d, dict) and "value" in d:
            return d["value"]
    except Exception:
        pass
    return start


class Budget:
    """Keeps the pace at the budget: decides the mode at start and re-checks on a background thread, every minute
    in high mode (so a loc_prep run that starts or queues drops Sanborn to 15 a minute within about a minute, before
    its images job is past setup) and every 5 minutes in low mode."""

    def __init__(self, pace, requested, chain_start, workflow="loc_prep.yml", api=None, every_high=60, every_low=300,
                 var_every=300, json_pace=None, json_requested=None):
        self.json_pace, self.json_requested = json_pace, json_requested
        self.pace, self.requested, self.chain, self.workflow, self.api = pace, requested, chain_start, workflow, api
        self.every_high, self.every_low, self.var_every = every_high, every_low, var_every
        self.chain_start, self.mode, self.var_at = chain_start, None, 0.0
        self.done = threading.Event()
        self.thread = None

    def decide(self):
        if time.time() - self.var_at >= self.var_every:
            self.var_at = time.time()
            self.chain = chain_var_now(self.chain_start, api=self.api)
        active = loc_prep_active(workflow=self.workflow, api=self.api) if self.chain == "0" else None
        mode, rate = effective_rate(self.requested, self.chain, active)
        jr = json_rate(self.json_requested, mode)
        if mode != self.mode or rate != self.pace.per_min:
            log(f"budget: {mode} mode, {rate:g} jp2 and {jr:g} item-record requests a minute "
                f"(LOC_PREP_CHAIN={self.chain!r}, loc_prep "
                f"{'running or queued' if active else 'stopped' if active is False else 'unknown/not checked'})")
        self.mode = mode
        if mode == "low" and self.json_pace:
            self.json_pace.set_rate(jr)               # drop both at once (JSON first: it is the tighter limit)
        self.pace.set_rate(rate)
        if self.json_pace:
            self.json_pace.set_rate(jr)
        return mode, rate

    def start(self):
        self.decide()

        def loop():
            while not self.done.wait(self.every_high if self.mode == "high" else self.every_low):
                try:
                    self.decide()
                except Exception as e:                # never leave the pace high on an error
                    if self.json_pace:
                        self.json_pace.set_rate(json_rate(self.json_requested, "low"))
                    self.pace.set_rate(min(self.requested or LOW_PER_MIN, LOW_PER_MIN))
                    self.mode = "low"
                    log(f"budget check failed ({e}); low mode")
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.done.set()


def _gh_api(path, token):
    import requests
    r = requests.get("https://api.github.com/" + path, timeout=30,
                     headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="*", default=FOCUS, help="states in claim order (default: the five focus states)")
    ap.add_argument("--hours", type=float, help="stop before this many hours (finished shards are uploaded)")
    ap.add_argument("--reserve-min", type=float, default=15, help="minutes kept for the last item and upload")
    ap.add_argument("--max-items", type=int, help="stop after this many items")
    ap.add_argument("--per-min", type=float, default=HIGH_PER_MIN,
                    help="cap on jp2 requests a minute (default 120); the rate is min(this, the budget mode's limit: "
                         "120 only while loc_prep is stopped, else 15; see the docstring)")
    ap.add_argument("--json-per-min", type=float,
                    help="cap on item-record requests a minute; the rate is min(this, 15 in high mode / 6 in low mode)")
    ap.add_argument("--workers", type=int, help="concurrent downloads (default 2 x CPUs + 4; the pace sets the rate)")
    ap.add_argument("--convert-procs", type=int, help="conversion processes (default: one per CPU)")
    ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--quality", type=int, default=85)
    ap.add_argument("--commit-min", type=float, default=15, help="commit pending shards at least this often")
    ap.add_argument("--pending-gb", type=float, default=4.0,
                    help="commit when pending tars exceed this (4 GB: at 120 a minute the 15-minute clock still rules, "
                         "so a faster run does not commit more often)")
    ap.add_argument("--yield-to", default="loc_prep.yml", help="GitHub workflow to give runners to ('' = never yield)")
    ap.add_argument("--prep-workflow", default="loc_prep.yml",
                    help="the newspaper prep workflow whose runs decide the budget mode")
    ap.add_argument("--status", help="read-only: write {\"items_left\", \"sheets_left\", ...} as JSON to FILE")
    ap.add_argument("--dry-run", action="store_true", help="plan and print the next items; no downloads")
    ap.add_argument("--manifests", default=str(MANIFESTS))
    ap.add_argument("--no-item-records", action="store_true",
                    help="do not ask www.loc.gov for item records (where it refuses this machine); derived ids only")
    a = ap.parse_args(argv)
    cpus = os.cpu_count() or 2
    a.convert_procs = a.convert_procs or cpus
    a.workers = a.workers or 2 * cpus + 4
    WORK.mkdir(parents=True, exist_ok=True)
    items = load_items(a.states, a.manifests)
    on_hf = hf_files()
    fails = read_fails(on_hf)
    todo = plan(items, on_hf, fails)
    n_on = sum(1 for it in items if shard_paths(it["state"], it["item"])[0] in on_hf)
    log(f"start: {len(items)} items ({sum(len(i['sheets']) for i in items):,} sheets) in {a.states}; {n_on} staged, "
        f"{len(todo)} to do ({sum(len(i['sheets']) for i in todo):,} sheets); "
        f"{sum(1 for v in fails.values() if v >= MAX_FAILS)} given up")
    if a.status:
        st = {"items_left": len(todo), "sheets_left": sum(len(i["sheets"]) for i in todo), "items_staged": n_on,
              "items": len(items), "block_left_s": round(loc_block_left())}
        Path(a.status).write_text(json.dumps(st) + "\n")
        print(json.dumps(st))
        return 0
    if a.dry_run:
        for it in todo[:a.max_items or 10]:
            log(f"would stage {it['state']} / {it['city']} {it['date']} {it['item']}: {len(it['sheets'])} sheets -> "
                f"{shard_paths(it['state'], it['item'])[0]}")
        return 0

    def on_signal(sig, frame):
        log(f"signal {sig}: finishing, then uploading finished shards")
        STOP.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    t0 = time.time()
    deadline = t0 + a.hours * 3600 - a.reserve_min * 60 if a.hours else float("inf")
    pace, records, up = Pace(LOW_PER_MIN), Records(LOW_JSON_PER_MIN), Uploader(a)
    records.off = a.no_item_records
    budget = Budget(pace, a.per_min, os.environ.get("LOC_PREP_CHAIN"), workflow=a.prep_workflow,
                    json_pace=records.pace, json_requested=a.json_per_min).start()
    ahead = Prefetch(records)
    log(f"{a.convert_procs} conversion processes, {a.workers} download threads")
    n_items = n_sheets = 0
    last_check, why = 0.0, "no work left"
    sec_sheet = 0.0                                             # measured seconds a sheet (download + convert)
    with ProcessPoolExecutor(a.convert_procs, initializer=_quiet) as conv:
        for i, it in enumerate(todo):
            if time.time() - last_check > 300:
                last_check = time.time()
                if a.yield_to and loc_prep_waiting(workflow=a.yield_to):
                    why = "yield: a loc_prep job is waiting for a runner"
                    break
                left = loc_block_left()
                if left:
                    why = f"loc_prep's LoC block marker is set for {left / 60:.0f} more minutes"
                    break
            need = len(it["sheets"]) * max(60 / pace.per_min, sec_sheet) + 120     # time this item should take, s
            if STOP.is_set() or time.time() + need > deadline:
                why = "stopped" if STOP.is_set() else "time budget"
                break
            if a.max_items and n_items >= a.max_items:
                why = "--max-items"
                break
            ts = time.time()
            if i + 1 < len(todo) and not (a.max_items and n_items + 1 >= a.max_items):
                ahead.ahead(todo[i + 1]["item"])                  # its record comes while this item downloads
            try:
                status, tp, idx, n = stage_item(it, ahead, pace, conv, a)
            except Exception as e:
                log(f"{it['item']}: error {type(e).__name__}: {e}")
                status, tp, idx, n = "failed", None, None, 0
            if status == "done":
                up.add(it, tp, idx)
                n_items += 1
                n_sheets += n
                sec_sheet = (time.time() - ts) / max(n, 1)
                log(f"{it['state']} / {it['city']} {it['date']} {it['item']}: {n} sheets in {time.time() - ts:.0f} s "
                    f"({tp.stat().st_size / max(n, 1) / 1e6:.2f} MB a sheet); run total {n_sheets} sheets, "
                    f"{3600 * n_sheets / max(time.time() - t0, 1):.0f}/h, {60 * n_sheets / max(time.time() - t0, 1):.1f}"
                    f"/min; budget {budget.mode} {pace.per_min:g}/min")
            elif status == "rights":
                commit([("add", shard_paths(it["state"], it["item"])[3],
                         json.dumps({"item": it["item"], "rights": idx.decode(), "unix": int(time.time())}).encode())],
                       f"sanborn images: {it['item']} not staged (rights)")
            elif status == "deferred":
                pass
            elif status == "failed":
                k = fails.get(it["item"], 0) + 1
                fails[it["item"]] = k
                commit([("add", shard_paths(it["state"], it["item"])[2],
                         json.dumps({"item": it["item"], "fails": k, "unix": int(time.time())}).encode())],
                       f"sanborn images: {it['item']} failed ({k})")
            else:
                why = "stopped"
                break
            if up.due():
                up.flush()
    budget.stop()
    ahead.close()
    up.flush()
    el = time.time() - t0
    log(f"end ({why}): {n_items} items, {n_sheets} sheets in {el / 3600:.2f} h ({3600 * n_sheets / max(el, 1):.0f} "
        f"sheets/h); {len(todo) - n_items} items left")
    if why == "no work left" and n_items == len(todo) and not records.off:
        log("nothing left to do")
    return 75 if BLOCKED.is_set() else 0


if __name__ == "__main__":
    try:
        os.nice(19)
    except (AttributeError, OSError):
        pass
    sys.exit(main())
