"""Stage the market pages of the local-market monthly sample (and of the focus states' weekly fill) as JPEGs on Hugging
Face, one shard per LoC batch and group.
Resumable and unattended: run it for hours, days or weeks on any machine (laptop, cluster, GitHub Actions).

  python3 -I scripts/markets/bulk_images.py                         # every batch, rank-0 issues, until done
  python3 -I scripts/markets/bulk_images.py --hours 5.5              # stop cleanly before 5.5 hours (CI jobs)
  python3 -I scripts/markets/bulk_images.py --batches khi_douglas_ver01 --ranks 0 1 2
  python3 -I scripts/markets/bulk_images.py --max-batches 3 --workers 12
  python3 -I scripts/markets/bulk_images.py --batches khi_douglas_ver01 --ranks 4 --issues open_ids.txt   # weekly fill

What it does, per batch (batches with the most sample issues first):
 1. Picks the batch's sample issues from the market_local index (queue-state:tasks/sources/index_markets_local.tsv.gz,
    see data/MANIFEST.md). Rank 0 = the paper-month's sample issue (month_rank 0, or a paper-decade screen issue: the
    288,419-issue scope of month_sample.py). Ranks 1-2 = fall-backs (--ranks 0 1 2); a fall-back is taken only if the
    month's earlier issues in this batch have no market page (--all-fallbacks takes them all). Ranks 4 and 5 = the
    weekly-fill issues of index layer 4 (twice a month) and layer 5 (the other weeks), scripts/markets/scope_order.py
    --weekly (focus states only); with --issues FILE (one issue id per line) only those fill issues are taken
    (scripts/markets/loc_prep.py passes the ones the queue will still hand out: unread, in open paper-decades).
 2. Finds each issue's market page(s) in market_local/bulk_regions/<batch>.jsonl.gz on HF (pages with at least one
    candidate region; if an issue has none but has pages without OCR, those pages). If that file is missing it runs
    bulk_prelocate.process() first (downloads the batch's bulk OCR, uploads bulk_regions).
 3. Maps page sequence -> jp2 file from the batch's BagIt manifest (one request per batch; the issue METS only when
    file names are not 0001..000N), downloads the jp2 from tile.loc.gov/storage-services (all requests paced
    machine-wide by scripts/loc_rate.py; backoff on 429 / CAPTCHA), and converts it to a JPEG at 75% of full linear
    size (--scale), quality 85 (--quality).
 4. Packs the JPEGs into market_local/page_images/<shard>.tar and writes market_local/page_images/<shard>.manifest.jsonl
    (also inside the tar as manifest.jsonl), in one HF commit; then deletes the local files.
    <shard> is <batch> for rank 0, <batch>.fallback for ranks 1-2, <batch>.fill4 / <batch>.fill5 for the weekly
    fill (rank 4 / 5; a fall-back that scope_order moved to a fill layer can be in both its .fallback and its .fill
    shard). staged_images.py reads all four. Manifest: one line per selected issue:
      {"issue", "rank", "lccn", "date", "edition", "n_pages", "note",
       "pages": [{"page_seq", "file", "width", "height", "bytes", "src_url", "src_bytes", "regions": [[x0,y0,x1,y1]...]}]}
    Box coordinates are fractions of the page, so they apply to the JPEG as they do to the jp2.
Resume: shards already on HF are skipped. A partial batch keeps its JPEGs and a done-list in work/bulk/images/<shard>/,
so a restart continues where it stopped; when it stops on --hours or a signal, the partial work is also uploaded to
market_local/page_images/_partial/<shard>.tar, so another machine (the next CI job) picks it up. Log:
work/bulk/images_log.txt.

Needs: Python 3.9+, requests, Pillow with OpenJPEG (JPEG 2000), huggingface_hub; a Hugging Face token with write
access to the dataset (HF_TOKEN or `huggingface-cli login`); git for the default index source (falls back to GitHub
raw); curl only for batches that still need bulk_prelocate. When every shard is done (or given up after
--max-failures failed runs), it writes the line "nothing left to do" to the log and exits 0; a --hours stop exits 0. With LOC_BLOCK_EXIT=1 (CI
runners), a second 429/CAPTCHA within the hour stops the run (partial work uploaded) with exit 75 instead of waiting.
"""
import argparse, collections, csv, faulthandler, gzip, io, json, os, re, shutil, signal, subprocess, sys, tarfile, threading, time
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, FIRST_COMPLETED, wait as fwait
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))   # for loc_rate; appended so scripts/queue.py cannot shadow the stdlib
import loc_rate  # noqa: E402

ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
PREFIX = "market_local/page_images/"
PARTIAL = PREFIX + "_partial/"
TILE = "https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{f}"
CA = "https://chroniclingamerica.loc.gov/data/batches/{b}/{f}"
INDEX_GIT = "origin/queue-state:tasks/sources/index_markets_local.tsv.gz"
INDEX_RAW = "https://raw.githubusercontent.com/captgouda24/Newspaper-scans/queue-state/tasks/sources/index_markets_local.tsv.gz"
UA = "newspaper-scans-research (market page images, paced to LoC limits; github.com/captgouda24/Newspaper-scans)"
WORK = ROOT / "work" / "bulk"
IMG = WORK / "images"
MAX_GET_S = 300          # longest one transfer may take (a 15 MB jp2 at 50 KB/s)
STOP = threading.Event()
BLOCKED = threading.Event()   # set with LOC_BLOCK_EXIT=1 when LoC keeps refusing us: stop, upload partial work, exit 75
_loglock = threading.Lock()
# Stall watchdog (2026-12-12). Three of the four loc_prep images jobs before 2026-12-12 hung right after "start:" of a
# shard (iahi_feebas_ver01.fill5 5 h, mimtptc_chelsea_ver01.fill4 3 h, tu_dottie_ver01 1.6 h) until GitHub killed the
# job at its timeout; tu_dottie_ver01 then staged in 70 s on another machine, so the hang is transient (a stalled
# connection or call without a timeout). A process that has made no progress (no log line, no LoC answer, no page)
# for BULK_STALL_MIN minutes (default 30; 0 = off) writes every thread's stack to the log and exits with code 70,
# keeping its pages in work/bulk/images/<shard>/: the caller (loc_prep.py, run_downloader.sh) moves on or restarts.
# Known long quiet phases (a LoC back-off pause, an upload, a bulk OCR download) extend the allowance first.
STALL_S = float(os.environ.get("BULK_STALL_MIN", "30")) * 60
STALL_EXIT = 70
_beat = [time.time(), 0.0]    # last progress, end of the current allowed quiet phase


def alive():
    _beat[0] = time.time()


def quiet_for(seconds):
    """Allow a quiet phase of up to `seconds` (plus STALL_S) from now."""
    _beat[1] = max(_beat[1], time.time() + seconds)


def stalled(now=None):
    now = time.time() if now is None else now
    return STALL_S > 0 and now - max(_beat[0], _beat[1]) > STALL_S


def _watchdog():
    while True:
        time.sleep(min(30.0, max(1.0, STALL_S / 10)))
        if stalled():
            log(f"STALLED: no progress for {STALL_S / 60:.0f} min; stacks of every thread follow, then exit "
                f"{STALL_EXIT} (pages kept in {IMG})")
            try:
                with _loglock, open(WORK / "images_log.txt", "a") as f:
                    faulthandler.dump_traceback(file=f, all_threads=True)
                faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
            finally:
                os._exit(STALL_EXIT)


def start_watchdog():
    if STALL_S > 0:
        alive()
        threading.Thread(target=_watchdog, name="stall-watchdog", daemon=True).start()
    try:     # `kill -USR1 <pid>` prints every thread's stack (diagnosis of a slow run on a server)
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    except (AttributeError, ValueError, OSError):
        pass


def log(msg):
    alive()
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    with _loglock:
        print(line, flush=True)
        with open(WORK / "images_log.txt", "a") as f:
            f.write(line + "\n")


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


# ---------------------------------------------------------------- LoC requests (all through loc_rate)
_tls = threading.local()
_fails = collections.deque(maxlen=20)


def session():
    import requests
    if not hasattr(_tls, "s"):
        _tls.s = requests.Session()
        _tls.s.headers["User-Agent"] = UA
    return _tls.s


def get(url, binary=True, tries=6):
    """GET one LoC URL; None on 404. Waits for a machine-wide slot before every attempt."""
    for k in range(tries):
        if STOP.is_set() and k:
            return None
        loc_rate.wait(url)
        try:
            r = session().get(url, timeout=(30, 90), stream=True)
            alive()
            ctype = r.headers.get("content-type", "")
            if r.status_code == 404:
                return None
            if r.status_code == 429 or (r.status_code in (200, 403) and binary and "text/html" in ctype):
                n = sum(1 for t in _fails if time.time() - t < 3600)
                _fails.append(time.time())
                if os.environ.get("LOC_BLOCK_EXIT") == "1" and n >= 1:   # CI runners: leave rather than wait for hours
                    log(f"HTTP {r.status_code} ({ctype[:20]}) from {url[:90]} again within the hour: LoC appears to "
                        f"block this machine; stopping (LOC_BLOCK_EXIT=1)")
                    loc_rate.backoff(url, 3600)
                    BLOCKED.set(); STOP.set()
                    return None
                pause = min(3600, 120 * 2 ** n)      # 2 min, doubling while blocks repeat within the hour
                quiet_for(pause + 60)
                log(f"HTTP {r.status_code} ({ctype[:20]}) from {url[:90]}: machine-wide pause {pause} s")
                loc_rate.backoff(url, pause)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}")
            buf, t0 = bytearray(), time.time()
            for chunk in r.iter_content(1 << 16):     # a stalled or trickling transfer is abandoned after MAX_GET_S
                buf += chunk
                alive()
                if time.time() - t0 > MAX_GET_S:
                    r.close()
                    raise RuntimeError(f"transfer took over {MAX_GET_S} s")
            cl = r.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) != len(buf) and "gzip" not in r.headers.get("content-encoding", ""):
                raise RuntimeError(f"truncated: {len(buf)} of {cl} bytes")
            return bytes(buf) if binary else buf.decode(r.encoding or "utf-8", "replace")
        except Exception as e:
            if k == tries - 1:
                log(f"giving up on {url}: {e}")
                return None
            time.sleep(min(300, 5 * 2 ** k))
    return None


# ---------------------------------------------------------------- inputs
def load_index(path):
    """Rows of the market_local index with month_rank (local file, else git branch queue-state, else GitHub raw)."""
    if path:
        return gzip.open(path, "rt")
    cache = WORK / "index_markets_local.tsv.gz"
    if not cache.exists() or time.time() - cache.stat().st_mtime > 86400:
        data = None
        try:
            subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "queue-state"], timeout=600,
                           capture_output=True)
            data = subprocess.run(["git", "-C", str(ROOT), "show", INDEX_GIT], capture_output=True, timeout=600,
                                  check=True).stdout
        except Exception as e:
            log(f"index from git failed ({e}); downloading {INDEX_RAW}")
            import requests
            data = requests.get(INDEX_RAW, timeout=600, headers={"User-Agent": UA}).content
        cache.write_bytes(data)
    return gzip.open(cache, "rt")


FILL = {"4": 4, "5": 5}     # index column "layer" (scope_order.py --weekly) -> rank of the weekly-fill shards


def read_index(index, ranks):
    """(sample, fill): sample = batch -> {issue id: row with 'rank'} (rank 0 = month_rank 0 or screen issue, 1-2 =
    fall-backs); fill = rank (4 or 5) -> batch -> {issue id: row with 'rank' 4/5} for the index's weekly-fill layers.
    A row is in both when scope_order moved a fall-back to a fill layer (copies: each keeps its own rank)."""
    sample, fill = collections.defaultdict(dict), {4: collections.defaultdict(dict), 5: collections.defaultdict(dict)}
    for r in csv.DictReader(load_index(index), delimiter="\t"):
        tid = f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
        fr = FILL.get(r.get("layer") or "")
        if fr in ranks:
            fill[fr][r["batch"]][tid] = dict(r, rank=fr)
        mr = r.get("month_rank", "")
        rank = 0 if (mr == "0" or r.get("screen") == "1") else (int(mr) if mr in ("1", "2") else None)
        if rank is None or rank not in ranks:
            continue
        sample[r["batch"]][tid] = dict(r, rank=rank)
    return sample, fill


def sample_by_batch(index, ranks):
    """batch -> {issue id: row with 'rank'}; rank 0 = month_rank 0 or screen issue, 1-2 = fall-backs."""
    return read_index(index, ranks)[0]


def hf_files(prefix):
    return {f for f in retry(lambda: hf().list_repo_files(REPO, repo_type="dataset"), "listing HF")
            if f.startswith(prefix)}


def regions_for(batch, index):
    """{issue: bulk_regions line}, from HF; runs bulk_prelocate on the batch first if it has none."""
    from huggingface_hub import hf_hub_download
    name = f"market_local/bulk_regions/{batch}.jsonl.gz"
    if name not in hf_files("market_local/bulk_regions/"):
        log(f"{batch}: no bulk_regions on HF; running bulk_prelocate on it (downloads the batch's bulk OCR)")
        import bulk_prelocate
        bulk_prelocate.WORK.mkdir(parents=True, exist_ok=True)
        issues = {}
        for r in csv.DictReader(load_index(index), delimiter="\t"):   # every issue of the batch, as it expects
            if r["batch"] == batch:
                issues[f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"] = r
        quiet_for(4 * 3600)       # one bulk OCR download (up to a few GB) and its parsing, without log lines
        if not bulk_prelocate.process(batch, issues):
            return None
    p = retry(lambda: hf_hub_download(REPO, name, repo_type="dataset", local_dir=str(WORK / "regions")),
              f"{batch}: bulk_regions download", tries=4)
    rows = {}
    with gzip.open(p, "rt") as f:
        for line in f:
            d = json.loads(line)
            rows[d["issue"]] = d
    os.unlink(p)
    return rows


def choose(issues, regions, all_fallbacks, no_ocr_pages, emit):
    """[(issue, row, {seq: [boxes]}, note)] for the issues whose rank is in emit, in rank order. issues holds every
    sample issue of the batch, so a fall-back is dropped when an earlier issue of its month has a market page."""
    picked, has_market = [], collections.defaultdict(bool)
    for tid, r in sorted(issues.items(), key=lambda kv: (kv[1]["rank"], kv[0])):
        key = (r["lccn"], r["dateed"][:6])
        if r["rank"] in (1, 2) and not all_fallbacks:
            if has_market[key]:      # an earlier issue of the month in this batch has a market page
                continue
        d = regions.get(tid)
        pages, note = {}, ""
        if d is None:
            note = "issue not in bulk_regions"
        else:
            for g in d.get("regions", []):
                pages.setdefault(int(g["page_seq"]), []).append(g["box"])
            if not pages and no_ocr_pages and d.get("pages_without_ocr"):
                pages = {int(s): [] for s in d["pages_without_ocr"]}
                note = "no market region found; pages without OCR included"
            elif not pages:
                note = "no market region found"
        if pages:
            has_market[key] = True
        if r["rank"] in emit:
            picked.append((tid, r, pages, note))
    return picked


# ---------------------------------------------------------------- page -> jp2 file
def batch_files(batch):
    """{issue dir 'data/lccn/reel/dateed': sorted jp2 names} from the bag manifest (md5, else sha1/sha256/sha512)."""
    aw = batch.split("_")[0]
    for mf in ("manifest-md5.txt", "manifest-sha1.txt", "manifest-sha256.txt", "manifest-sha512.txt"):
        txt = get(TILE.format(aw=aw, b=batch, f=mf), binary=False) or get(CA.format(b=batch, f=mf), binary=False)
        files = collections.defaultdict(list)
        for line in (txt or "").splitlines():
            m = re.search(r"(data/[^/\s]+/[^/\s]+/\d{10})/([^/\s]+\.jp2)\s*$", line)
            if m:
                files[m.group(1)].append(m.group(2))
        if files:
            return {k: sorted(v) for k, v in files.items()}
    return {}


def mets_order(url):
    """Page jp2 names in sequence order from an issue METS file (order of np:page divs), or None."""
    x = get(url, binary=False)
    if not x:
        return None
    try:
        root = ET.fromstring(x.encode() if isinstance(x, str) else x)
    except ET.ParseError:
        return None
    ns = {"m": "http://www.loc.gov/METS/", "x": "http://www.w3.org/1999/xlink"}
    href = {}
    for f in root.iter("{http://www.loc.gov/METS/}file"):
        loc = f.find("m:FLocat", ns)
        if loc is not None:
            href[f.get("ID")] = re.sub(r"^(\./)+", "", loc.get("{http://www.w3.org/1999/xlink}href", "").strip())
    order = []
    for div in root.iter("{http://www.loc.gov/METS/}div"):
        if (div.get("TYPE") or "").endswith("page"):
            jp = [href.get(p.get("FILEID"), "") for p in div.findall("m:fptr", ns)]
            jp = [h for h in jp if h.lower().endswith(".jp2")]
            order.append(jp[0] if jp else None)
    return order or None


def page_urls(batch, row, seqs, files):
    """{seq: tile.loc.gov jp2 URL} for one issue."""
    aw = batch.split("_")[0]
    d = f"data/{row['lccn']}/{row['reel']}/{row['dateed']}"
    have = files.get(d, [])
    n = int(row["n_pages"])
    if have == [f"{k:04d}.jp2" for k in range(1, len(have) + 1)] and have:
        names = {s: f"{s:04d}.jp2" for s in seqs}
    else:
        order = mets_order(TILE.format(aw=aw, b=batch, f=f"{d}/{row['dateed']}.xml"))
        if order:
            names = {s: order[s - 1] for s in seqs if s <= len(order) and order[s - 1]}
        elif len(have) == n:
            names = {s: have[s - 1] for s in seqs}
        else:
            names = {s: f"{s:04d}.jp2" for s in seqs}
    return {s: TILE.format(aw=aw, b=batch, f=f"{d}/{name}") for s, name in names.items()}


# ---------------------------------------------------------------- one page
def _quiet():
    """Converter processes leave SIGINT/SIGTERM to the main process, which finishes the pages in flight."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)


def convert(jp2, out, scale, quality):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(io.BytesIO(jp2))
    im.load()
    if im.mode not in ("L", "RGB"):
        im = im.convert("L" if im.mode in ("1", "I;16", "I", "F", "LA") else "RGB")
    w, h = max(1, round(im.width * scale)), max(1, round(im.height * scale))
    im = im.resize((w, h), Image.LANCZOS)
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "JPEG", quality=quality, optimize=True)
    os.replace(tmp, out)
    return w, h


# ---------------------------------------------------------------- one shard
def pack(d, tar_path, manifest_lines):
    man = "".join(json.dumps(m) + "\n" for m in manifest_lines).encode()
    (d / "manifest.jsonl").write_bytes(man)
    with tarfile.open(tar_path, "w") as t:
        t.add(d / "manifest.jsonl", arcname="manifest.jsonl")
        for m in manifest_lines:
            for p in m["pages"]:
                t.add(d / "pages" / p["file"], arcname=p["file"])
    return man


def upload(ops, msg):
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete
    for o in ops:   # this script only ever writes or deletes under market_local/page_images/
        assert o[1].startswith(PREFIX), o
    built = [CommitOperationAdd(path_in_repo=o[1], path_or_fileobj=o[2]) if o[0] == "add"
             else CommitOperationDelete(path_in_repo=o[1]) for o in ops]
    quiet_for(3600)               # a tar of up to a few GB, uploaded in one commit
    retry(lambda: hf().create_commit(REPO, built, commit_message=msg, repo_type="dataset"), f"commit '{msg}'")
    alive()


def restore_partial(shard, d):
    """Fetch market_local/page_images/_partial/<shard>.tar (left by a run that stopped) into d."""
    from huggingface_hub import hf_hub_download
    p = retry(lambda: hf_hub_download(REPO, PARTIAL + shard + ".tar", repo_type="dataset",
                                      local_dir=str(WORK / "partial_dl")), f"{shard}: partial download", tries=3)
    (d / "pages").mkdir(parents=True, exist_ok=True)
    with tarfile.open(p) as t:
        for m in t:
            name = os.path.basename(m.name)
            if not m.isfile() or name != m.name:
                continue
            dest = d / ("done.jsonl" if name == "done.jsonl" else "pages/" + name)
            dest.write_bytes(t.extractfile(m).read())
    os.unlink(p)
    log(f"{shard}: resumed from the partial upload on HF")


def do_shard(batch, shard, issues, emit, a, deadline, partial_on_hf):
    d = IMG / shard
    (d / "pages").mkdir(parents=True, exist_ok=True)
    if not (d / "done.jsonl").exists() and partial_on_hf and PARTIAL + shard + ".tar" in partial_on_hf:
        restore_partial(shard, d)
    done = {}
    if (d / "done.jsonl").exists():
        for line in open(d / "done.jsonl"):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if (d / "pages" / m["file"]).exists():
                done[(m["issue"], m["page_seq"])] = m
    regions = regions_for(batch, a.index)
    if regions is None:
        log(f"{batch}: no market regions available; skipped")
        return "failed"
    picked = choose(issues, regions, a.all_fallbacks, not a.skip_no_ocr_pages, emit)
    todo_pages = [(tid, s) for tid, r, pages, _ in picked for s in sorted(pages) if (tid, s) not in done]
    files = batch_files(batch) if todo_pages else {}
    t0 = time.time()
    stats = {"n": 0, "src": 0, "jpg": 0, "fail": 0}
    lock = threading.Lock()
    df = open(d / "done.jsonl", "a")

    def one(tid, r, s, url):
        if STOP.is_set():
            return
        b = get(url)
        if b is None:
            with lock:
                stats["fail"] += 1
            return
        fn = f"{r['lccn']}_{r['dateed'][:8]}_e{int(r['edition'])}_s{s:02d}.jpg"
        try:
            w, h = conv.submit(convert, b, d / "pages" / fn, a.scale, a.quality).result()
        except Exception as e:
            log(f"{tid} seq {s}: cannot convert {url} ({e})")
            with lock:
                stats["fail"] += 1
            return
        alive()
        m = {"issue": tid, "page_seq": s, "file": fn, "width": w, "height": h,
             "bytes": (d / "pages" / fn).stat().st_size, "src_url": url, "src_bytes": len(b)}
        with lock:
            done[(tid, s)] = m
            df.write(json.dumps(m) + "\n"); df.flush()
            stats["n"] += 1; stats["src"] += len(b); stats["jpg"] += m["bytes"]

    stopped = False
    # JPEG 2000 decoding holds the GIL: convert in worker processes, one per core
    with ProcessPoolExecutor(a.convert_procs or max(1, (os.cpu_count() or 2) // 4), initializer=_quiet) as conv, ThreadPoolExecutor(a.workers) as ex:
        futs = set()
        for tid, r, pages, _ in picked:
            need = [s for s in sorted(pages) if (tid, s) not in done]
            if not need:
                continue
            if STOP.is_set() or time.time() > deadline:
                stopped = True
                break
            for s, url in page_urls(batch, r, need, files).items():
                while len(futs) >= 2 * a.workers:
                    _, futs = fwait(futs, return_when=FIRST_COMPLETED)
                futs.add(ex.submit(one, tid, r, s, url))
        fwait(futs)
    df.close()
    stopped = stopped or STOP.is_set()
    el = time.time() - t0
    if stats["n"]:
        log(f"{shard}: {stats['n']} pages in {el:.0f} s ({3600 * stats['n'] / max(el, 1):.0f}/h), "
            f"jp2 {stats['src'] / stats['n'] / 1e6:.2f} MB -> jpg {stats['jpg'] / stats['n'] / 1e6:.2f} MB a page, "
            f"{stats['fail']} failed")
    if stopped:
        if partial_on_hf is not None and done:
            tp = WORK / f"{shard}.partial.tar"
            with tarfile.open(tp, "w") as t:
                t.add(d / "done.jsonl", arcname="done.jsonl")
                for m in done.values():
                    t.add(d / "pages" / m["file"], arcname=m["file"])
            upload([("add", PARTIAL + shard + ".tar", str(tp))], f"page_images partial: {shard}")
            tp.unlink()
            log(f"{shard}: stopped with {len(done)} pages; partial uploaded to {PARTIAL}{shard}.tar")
        else:
            log(f"{shard}: stopped with {len(done)} pages kept in {d}")
        return "stopped"

    lines, n_missing = [], 0
    for tid, r, pages, note in picked:
        pl = []
        for s in sorted(pages):
            m = done.get((tid, s))
            if m is None:
                n_missing += 1
                continue
            pl.append({k: m[k] for k in ("page_seq", "file", "width", "height", "bytes", "src_url", "src_bytes")}
                      | {"regions": pages[s]})
        miss = [s for s in sorted(pages) if (tid, s) not in done]
        if miss:
            note = (note + "; " if note else "") + f"download failed for seq {miss}"
        lines.append({"issue": tid, "rank": r["rank"], "lccn": r["lccn"], "date": r["date"],
                      "edition": int(r["edition"]), "n_pages": int(r["n_pages"]), "note": note, "pages": pl})
    if n_missing > max(5, 0.05 * sum(len(p) for _, _, p, _ in picked)):
        log(f"{shard}: {n_missing} pages failed; not uploading, kept in {d} for the next run")
        return "failed"
    from huggingface_hub import HfApi
    try:
        exists = HfApi().file_exists(REPO, PREFIX + shard + ".tar", repo_type="dataset")
    except Exception:
        exists = False
    if exists:     # another machine uploaded this shard while we worked: never overwrite it
        log(f"{shard}: already on HF (uploaded elsewhere meanwhile); not overwriting it")
        shutil.rmtree(d)
        return "done"
    tp = WORK / f"{shard}.tar"
    man = pack(d, tp, lines)
    mp = WORK / f"{shard}.manifest.jsonl"
    mp.write_bytes(man)
    ops = [("add", PREFIX + shard + ".tar", str(tp)), ("add", PREFIX + shard + ".manifest.jsonl", str(mp))]
    if partial_on_hf and PARTIAL + shard + ".tar" in partial_on_hf:
        ops.append(("del", PARTIAL + shard + ".tar"))
    size = tp.stat().st_size
    upload(ops, f"page_images: {shard}")
    npg = sum(len(m["pages"]) for m in lines)
    log(f"{shard}: uploaded {len(lines)} issues, {npg} pages, {size / 1e6:.0f} MB "
        f"({size / max(npg, 1) / 1e6:.2f} MB a page); {n_missing} pages missing")
    tp.unlink(); mp.unlink()
    shutil.rmtree(d)
    return "done"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batches", nargs="*", help="only these batches (in this order)")
    ap.add_argument("--max-batches", type=int, help="stop after this many shards uploaded")
    ap.add_argument("--hours", type=float, help="stop cleanly before this many hours (uploads partial work)")
    ap.add_argument("--reserve-min", type=float, default=20,
                    help="minutes kept in hand under --hours for the last pages, packing and upload (default 20)")
    ap.add_argument("--ranks", nargs="*", type=int, default=[0], choices=[0, 1, 2, 4, 5],
                    help="month ranks to include (default 0; all rank-0 shards are done before any fall-back shard); "
                         "4 / 5: the weekly-fill layers 4 / 5 (shards <batch>.fill4 / .fill5, after the others)")
    ap.add_argument("--issues", help="file with one issue id per line: the weekly-fill shards (ranks 4, 5) take only "
                                     "these issues (loc_prep.py: the fill issues the queue will still hand out)")
    ap.add_argument("--all-fallbacks", action="store_true", help="take ranks 1-2 even where the month has a market page")
    ap.add_argument("--skip-no-ocr-pages", action="store_true",
                    help="do not download pages without OCR when an issue has no market region")
    ap.add_argument("--workers", type=int, default=12, help="concurrent downloads (pace is set by loc_rate)")
    ap.add_argument("--convert-procs", type=int, default=0, help="processes converting jp2 to JPEG (default: a quarter of the cores, so a reading run on the same machine is not starved)")
    ap.add_argument("--scale", type=float, default=0.75)
    ap.add_argument("--quality", type=int, default=85)
    ap.add_argument("--index", help="market_local index (.tsv.gz); default: branch queue-state, else GitHub raw")
    ap.add_argument("--max-failures", type=int, default=3,
                    help="give up on a shard after this many failed runs (counted in work/bulk/images_failed.json)")
    ap.add_argument("--no-partial-upload", action="store_true", help="keep partial batches only locally")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    deadline = t_start + a.hours * 3600 - a.reserve_min * 60 if a.hours else float("inf")
    start_watchdog()

    def on_signal(sig, frame):
        log(f"signal {sig}: finishing pages in flight, then stopping")
        STOP.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    want, fill = read_index(a.index, {0, 1, 2} | ({4, 5} & set(a.ranks)))
    if a.issues:
        keep = set(Path(a.issues).read_text().split())
        fill = {k: {b: {t: r for t, r in v.items() if t in keep} for b, v in fb.items()} for k, fb in fill.items()}
    on_hf = hf_files(PREFIX)
    partial = None if a.no_partial_upload else {f for f in on_hf if f.startswith(PARTIAL)}
    n0 = collections.Counter({b: sum(1 for r in v.values() if r["rank"] == 0) for b, v in want.items()})
    order = a.batches or sorted(set(want) | {b for fb in fill.values() for b in fb}, key=lambda b: (-n0[b], b))
    jobs = []
    for group, shard_of in ((0, lambda b: b), (1, lambda b: b + ".fallback")):
        if group == 0 and 0 not in a.ranks or group == 1 and not ({1, 2} & set(a.ranks)):
            continue
        for b in order:
            emit = {0} if group == 0 else {1, 2} & set(a.ranks)
            n = sum(1 for r in want.get(b, {}).values() if r["rank"] in emit)
            if n and PREFIX + shard_of(b) + ".tar" not in on_hf:
                jobs.append((b, shard_of(b), emit, n, want[b]))
    for fr in (4, 5):                       # weekly fill, after the monthly sample's shards
        if fr not in a.ranks:
            continue
        for b in order:
            issues = fill[fr].get(b) or {}
            if issues and PREFIX + f"{b}.fill{fr}.tar" not in on_hf:
                jobs.append((b, f"{b}.fill{fr}", {fr}, len(issues), issues))
    fails_f = WORK / "images_failed.json"      # shard -> runs that failed it; given up after --max-failures
    fails = json.loads(fails_f.read_text()) if fails_f.exists() else {}
    given_up = [j for j in jobs if fails.get(j[1], 0) >= a.max_failures]
    jobs = [j for j in jobs if fails.get(j[1], 0) < a.max_failures]
    log(f"start: ranks {a.ranks}; {len(jobs)} shards to do, {sum(j[3] for j in jobs):,} issues; "
        f"{sum(1 for f in on_hf if f.endswith('.tar') and not f.startswith(PARTIAL))} shards already on HF; "
        f"{len(given_up)} given up after {a.max_failures} failed runs (see {fails_f.name})")
    uploaded, left = 0, len(jobs)
    for b, shard, emit, _, issues in jobs:
        if STOP.is_set() or time.time() > deadline:
            break
        if a.max_batches and uploaded >= a.max_batches:
            break
        try:
            res = do_shard(b, shard, issues, emit, a, deadline, partial)
        except Exception as e:
            log(f"{shard}: error {type(e).__name__}: {e}; moving on")
            res = "failed"
        if res == "done":
            uploaded += 1
            left -= 1
        elif res == "failed":
            fails[shard] = fails.get(shard, 0) + 1
            fails_f.write_text(json.dumps(fails, indent=1))
            if fails[shard] >= a.max_failures:
                left -= 1
                log(f"{shard}: failed {fails[shard]} times; giving up on it (delete {fails_f} to retry)")
        elif res == "stopped":
            break
    log(f"end: {uploaded} shards uploaded in {(time.time() - t_start) / 3600:.2f} h; {left} shards left")
    if left == 0 and not a.batches:
        print("nothing left to do", flush=True)
        with open(WORK / "images_log.txt", "a") as f:     # exact line, no timestamp: service loops look for it
            f.write("nothing left to do\n")
    if BLOCKED.is_set():
        sys.exit(75)

if __name__ == "__main__":
    try:
        os.nice(19)   # background job: the reading run's queue commands are CPU-bound and must not starve (2026-12-08)
    except (AttributeError, OSError):
        pass
    main()
