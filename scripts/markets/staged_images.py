"""Market page images staged on Hugging Face (scripts/markets/bulk_images.py), used instead of live LoC requests.

bulk_images.py writes market_local/page_images/<shard>.tar + <shard>.manifest.jsonl, one shard per LoC batch and group
(<batch>; <batch>.fallback for fall-back issues; <batch>.fill4 / <batch>.fill5 for the focus states' weekly fill,
scope_order.py --weekly layers 4 / 5): the issue's market pages as JPEGs at 75% of full linear size (SCALE).

  page_image(page) -> PIL image of the staged page (a params page: lccn, pub_date, edition, page_seq, batch), or None

None whenever the page is not staged (only market pages are), the shard is not (yet) on this machine, or Hugging Face
cannot be reached: the caller then fetches the page from LoC as before. The manifests (small) are looked up per batch,
waited for at most TIMEOUT seconds (Hugging Face downloads need host us.aws.cdn.hf.co, which some machines block;
pattern of feeder.py _bulk_download), and looked up again after RETRY (shards keep being added; a failed lookup keeps
what was found before).
Pages are read with one HTTP range request each out of the shard's tar on Hugging Face (2026-12-10): the member
offsets follow from the manifest (pack() in bulk_images.py writes manifest.jsonl, then the pages in manifest order,
each page's "bytes" given), and the tar header in front of each page is checked against its name and size. Before,
the whole tar (0.1-2.5 GB) was downloaded for the first page wanted: a profiling run downloaded 5.9 GB in 4 minutes
for 2 pages, and the disk guard stopped claims. A tar already in the Hugging Face cache is read locally. The last
pages read are kept in memory (the screen and the zooms of a page read it once). MARKET_STAGED_IMAGES=0 turns it off.
"""
import io, json, os, sys, tarfile, threading, time
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # appended: scripts/queue.py must not shadow Python's queue
import loc_rate  # noqa: E402  only its stat() (preparation profiling, off unless LOC_RATE_STATS is set)

REPO = "captgouda24/newspaper-ads-data"
PREFIX = "market_local/page_images/"
SCALE = 0.75            # bulk_images.py --scale: staged JPEG size / LoC full size
TIMEOUT = float(os.environ.get("MARKET_STAGED_TIMEOUT", "20"))     # seconds to wait for a batch's manifests
SHARDS = ("", ".fallback", ".fill4", ".fill5")   # a batch's shard names: <batch><suffix> (bulk_images.py)
RETRY = 1800            # seconds before a batch with no manifest is looked up again (bulk_images.py keeps adding shards)
ON = os.environ.get("MARKET_STAGED_IMAGES", "1") != "0"
_LOCK = threading.Lock()
_LOCKS = {}             # batch -> lock: threads wait only for their own batch
_BATCH = {}             # batch -> (time looked up, {(lccn, date, edition, page_seq): (shard, file)} or None)
_SHARD = {}             # shard -> {"man": manifest bytes length, "pages": [(file, bytes)] in tar order, "H": header size}
_MEM = {}               # file -> JPEG bytes of the pages read last (at most MEM_PAGES)
MEM_PAGES = int(os.environ.get("MARKET_STAGED_MEM_PAGES", "24"))
# full-size pages decoded at once by this process (haiku_screen.native_page, prefetch_zooms._native): ~40 MB each
# (a colour page of 10,000 x 14,000 px is 420 MB as RGB: decoded straight to grayscale, gray(), it is 140 MB)
DECODE = threading.Semaphore(int(os.environ.get("MARKET_NATIVE_DECODES", "4")))


def gray(im):
    """A full-size page as a grayscale image. A JPEG is decoded straight to its luma channel (draft "L", no scaling)
    instead of to RGB and then converted: a third of the memory, the same pixels within rounding (the 2026-12-10
    profiling feeder reached 11 GB RSS decoding several large colour pages at once, and was killed)."""
    if im.mode != "L":
        try:
            im.draft("L", im.size)
        except Exception:
            pass
    return im.convert("L")
RANGE_TIMEOUT = float(os.environ.get("MARKET_STAGED_RANGE_TIMEOUT", "60"))


def _dl(name):
    from huggingface_hub import hf_hub_download
    return hf_hub_download(REPO, PREFIX + name, repo_type="dataset")


def _manifests(batch):
    """{(lccn, date, edition, page_seq): (shard, file)} for the batch's shards, or None (no shard, or no answer)."""
    box = {}

    def get():
        pages = {}
        for shard in (batch + sfx for sfx in SHARDS):
            try:
                f = _dl(shard + ".manifest.jsonl")
            except Exception:
                continue        # no such shard (or no access): the other may still exist
            raw = open(f, "rb").read()
            order = []
            for m in map(json.loads, raw.decode("utf-8").splitlines()):
                for p in m["pages"]:
                    pages[(m["lccn"], m["date"], int(m.get("edition") or 1), int(p["page_seq"]))] = (shard, p["file"])
                    order.append((p["file"], p.get("bytes")))
            _SHARD[shard] = {"man": len(raw), "pages": order, "H": None}
        box["pages"] = pages or None
    t = threading.Thread(target=get, daemon=True)
    t.start(); t.join(TIMEOUT)
    if t.is_alive():
        print(f"staged images for {batch}: no answer from Hugging Face after {TIMEOUT:.0f} s (blocked host?); "
              f"pages come from LoC for {RETRY // 60} min", file=sys.stderr)
    return box.get("pages")


def _cached_tar(shard):
    """The shard's tar if it is already in the local Hugging Face cache (never downloads it), else None."""
    try:
        from huggingface_hub import try_to_load_from_cache
        p = try_to_load_from_cache(REPO, PREFIX + shard + ".tar", repo_type="dataset")
        return p if isinstance(p, str) and os.path.exists(p) else None
    except Exception:
        return None


def _range(shard, start, n):
    """n bytes of the shard's tar from offset start: from a cached tar, else one HTTP range request to Hugging Face."""
    path = _cached_tar(shard)
    if path:
        with open(path, "rb") as f:
            f.seek(start)
            return f.read(n)
    from huggingface_hub import hf_hub_url, get_session
    t0 = time.time()
    r = get_session().get(hf_hub_url(REPO, PREFIX + shard + ".tar", repo_type="dataset"),
                          headers={"Range": f"bytes={start}-{start + n - 1}"}, follow_redirects=True,
                          timeout=RANGE_TIMEOUT)
    loc_rate.stat("hf_range", shard=shard, kb=round(n / 1024), s=round(time.time() - t0, 2), code=r.status_code)
    if r.status_code != 206 or len(r.content) != n:
        raise OSError(f"range request answered {r.status_code} with {len(r.content)} bytes")
    return r.content


def _header_ok(h, name, size):
    """True if h is the ustar header of member `name` with `size` bytes."""
    try:
        return h[:100].split(b"\0")[0].decode() == name and int(h[124:136].split(b"\0")[0].strip() or b"0", 8) == size
    except Exception:
        return False


def _member(shard, name):
    """(offset of the member's data, size) in the shard's tar, from the manifest; None if the manifest lacks sizes."""
    sh = _SHARD.get(shard)
    if not sh or sh.get("bad") or any(b is None for _, b in sh["pages"]):
        return None
    H = sh["H"] or 1536         # Python's default (PAX) tar: a 1024-byte pax header + the 512-byte ustar header
    off = H + -(-sh["man"] // 512) * 512
    for f, b in sh["pages"]:
        off += H
        if f == name:
            return off, b
        off += -(-b // 512) * 512
    return None


def _read_page(shard, name):
    """The page's JPEG bytes out of the shard's tar (checked against its tar header), or None."""
    if name in _MEM:
        return _MEM[name]
    data = None
    m = _member(shard, name)
    if m:
        for H in ([_SHARD[shard]["H"]] if _SHARD[shard]["H"] else [1536, 512]):
            _SHARD[shard]["H"] = H
            off, size = _member(shard, name)
            blk = _range(shard, off - 512, size + 512)
            if _header_ok(blk[:512], name, size):
                data = blk[512:]
                break
            _SHARD[shard]["H"] = None        # another layout: try the next
        if data is None:
            _SHARD[shard]["bad"] = True      # neither layout: this shard's pages come from LoC
    else:
        path = _cached_tar(shard)       # a manifest without page sizes: only a tar already here is read
        if path:
            with tarfile.open(path) as t:
                f = t.extractfile(name)
                data = f.read() if f else None
    if data is not None:
        with _LOCK:
            _MEM[name] = data
            while len(_MEM) > MEM_PAGES:
                _MEM.pop(next(iter(_MEM)))
    return data


def page_image(page):
    """The staged JPEG of a params page as a PIL image (SCALE of LoC full size), or None (then fetch from LoC)."""
    batch = page.get("batch")
    if not ON or not batch:
        return None
    with _LOCK:
        lock = _LOCKS.setdefault(batch, threading.Lock())
    with lock:
        at, pages = _BATCH.get(batch, (0, None))
        if time.time() - at > RETRY:    # looked up again even when found: a batch's fill shards come later
            pages = _manifests(batch) or pages
            _BATCH[batch] = (time.time(), pages)
        hit = (pages or {}).get((page["lccn"], page["pub_date"], int(page.get("edition") or 1), int(page["page_seq"])))
        if not hit:
            loc_rate.stat("staged", hit=False, why="not staged" if pages else "no manifest")
            return None
        shard, name = hit
    try:
        data = _read_page(shard, name)
        if data is None:
            loc_rate.stat("staged", hit=False, why="not readable")
            return None
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.mode == "1":      # a bilevel page (portal: Advantage's 1-bit scans, PNG): grayscale, so crops and
            im = im.convert("L")    # downscales are smoothed (Pillow resizes mode "1" by nearest neighbour only)
        loc_rate.stat("staged", hit=True)
        return im
    except Exception as e:
        loc_rate.stat("staged", hit=False, why=f"{type(e).__name__}"[:40])
        return None
