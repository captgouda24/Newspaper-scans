"""Market page images staged on Hugging Face (scripts/markets/bulk_images.py), used instead of live LoC requests.

bulk_images.py writes market_local/page_images/<shard>.tar + <shard>.manifest.jsonl, one shard per LoC batch and group
(<batch>; <batch>.fallback for fall-back issues; <batch>.fill4 / <batch>.fill5 for the focus states' weekly fill,
scope_order.py --weekly layers 4 / 5): the issue's market pages as JPEGs at 75% of full linear size (SCALE).

  page_image(page) -> PIL image of the staged page (a params page: lccn, pub_date, edition, page_seq, batch), or None

None whenever the page is not staged (only market pages are), the shard is not (yet) on this machine, or Hugging Face
cannot be reached: the caller then fetches the page from LoC as before. The manifests (small) are looked up per batch,
waited for at most TIMEOUT seconds (Hugging Face downloads need host us.aws.cdn.hf.co, which some machines block;
pattern of feeder.py _bulk_download), and looked up again after RETRY (shards keep being added; a failed lookup keeps
what was found before). The tar (0.1-2.5 GB) then
downloads in a background thread into the Hugging Face cache; until it is complete pages come from LoC. Pages are read
straight out of the tar (an index of member offsets per shard), nothing is extracted. MARKET_STAGED_IMAGES=0 turns it off.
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
_TAR = {}               # shard -> {"path": tar path, "index": {file: (offset, size)}} once downloaded; {} while downloading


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
            for m in map(json.loads, open(f, encoding="utf-8")):
                for p in m["pages"]:
                    pages[(m["lccn"], m["date"], int(m.get("edition") or 1), int(p["page_seq"]))] = (shard, p["file"])
        box["pages"] = pages or None
    t = threading.Thread(target=get, daemon=True)
    t.start(); t.join(TIMEOUT)
    if t.is_alive():
        print(f"staged images for {batch}: no answer from Hugging Face after {TIMEOUT:.0f} s (blocked host?); "
              f"pages come from LoC for {RETRY // 60} min", file=sys.stderr)
    return box.get("pages")


def _fetch_tar(shard):
    """Download the shard's tar (background thread) and index its members."""
    try:
        t0 = time.time()
        path = _dl(shard + ".tar")
        loc_rate.stat("hf_tar", shard=shard, s=round(time.time() - t0, 1), mb=round(os.path.getsize(path) / 1e6, 1))
        with tarfile.open(path) as t:
            index = {m.name: (m.offset_data, m.size) for m in t.getmembers() if m.isfile()}
        _TAR[shard] = {"path": path, "index": index}
    except Exception as e:
        print(f"staged images: {shard}.tar not available ({e}); pages come from LoC", file=sys.stderr)
        _TAR.pop(shard, None)       # tried again at the next batch lookup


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
        if shard not in _TAR:
            _TAR[shard] = {}
            threading.Thread(target=_fetch_tar, args=(shard,), daemon=True).start()
        tar = _TAR[shard]
    if name not in (tar.get("index") or {}):
        loc_rate.stat("staged", hit=False, why="tar downloading")
        return None
    off, size = tar["index"][name]
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with open(tar["path"], "rb") as f:
            f.seek(off)
            im = Image.open(io.BytesIO(f.read(size)))
            im.load()
        loc_rate.stat("staged", hit=True)
        return im
    except Exception:
        return None

