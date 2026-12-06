"""Issue- and page-level inventory of ALL of Chronicling America from the NDNP batch manifests.

Why this route (chosen 2026-12-05 for the 1850-1922 survey):
  * The old per-title JSON (chroniclingamerica.loc.gov/lccn/{lccn}/issues.json, batches.json)
    is gone since CA moved into loc.gov (404, redirects to www.loc.gov/chroniclingamerica/...).
  * The loc.gov search facet route (scripts/02_fetch_coverage.py) costs >=1 request per
    title-decade at <=15 req/min and is often answered with a Cloudflare 429 challenge.
  * Each NDNP batch is a BagIt bag whose manifest-md5.txt lists every file:
        data/{lccn}/{reel}/{YYYYMMDDEE}/{seq}.jp2
    so ONE request per batch (3,111 batches) yields every issue (lccn, date, edition) and its
    page count for the whole collection. The files are served from
    tile.loc.gov/storage-services (documented limit 150 req/min); we use RATE_PM=40 by default.

Output (resumable): data/raw/_ckpt/batch_manifests/{batch}.tsv.gz with columns
    lccn, reel, issue (YYYYMMDDEE), n_pages
plus data/raw/_ckpt/batch_manifests/_bag_info.jsonl (Bag-Size, Payload-Oxum per batch) when
run with `baginfo`.

Usage:
  python scripts/02b_fetch_batch_manifests.py list          # batch list -> data/raw/ca_batches.txt
  python scripts/02b_fetch_batch_manifests.py manifests     # fetch all manifests (resumes)
  python scripts/02b_fetch_batch_manifests.py fixup         # re-read batches whose md5 manifest lacks jp2s
  python scripts/02b_fetch_batch_manifests.py baginfo [N]   # bag-info for all (or N sampled) batches
"""
import sys, os, re, time, gzip, json, random, collections
import requests

LIST_URL = "https://chroniclingamerica.loc.gov/data/batches/"
TILE = "https://tile.loc.gov/storage-services/service/ndnp/{st}/batch_{b}/{f}"
CK = "data/raw/_ckpt/batch_manifests"; os.makedirs(CK, exist_ok=True)
RATE_PM = float(os.environ.get("RATE_PM", "40"))
S = requests.Session(); S.headers["User-Agent"] = "research-coverage-survey/0.2"
_last = [0.0]
import threading
from concurrent.futures import ThreadPoolExecutor
_lock = threading.Lock()

def throttle():
    with _lock:
        w = _last[0] + 60.0 / RATE_PM - time.time()
        if w > 0: time.sleep(w)
        _last[0] = time.time()

def get(url, stream=False):
    for k in range(12):
        throttle()
        try:
            r = S.get(url, timeout=(15, 120), allow_redirects=True)
            if r.status_code == 404: return None
            r.encoding = "utf-8"
            if r.status_code == 429 or r.status_code >= 500 or "Just a moment" in r.text[:500]:
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status(); return r.text
        except Exception as e:
            sl = (600 if "429" in str(e) else min(300, 5 * 2 ** k)) + random.random() * 5
            print(f"retry {url}: {e}; sleep {sl:.0f}", file=sys.stderr, flush=True); time.sleep(sl)
    raise RuntimeError("failed " + url)

def batch_list():
    p = "data/raw/ca_batches.txt"
    if os.path.exists(p):
        return [x.strip() for x in open(p) if x.strip()]
    html = get(LIST_URL)
    names = re.findall(r'href="([a-z]+_[a-z0-9]+_ver(\d+))/"', html)
    best = {}
    for n, v in names:  # keep only the highest version of each batch
        base = n.rsplit("_ver", 1)[0]
        if base not in best or int(v) > int(best[base].rsplit("_ver", 1)[1]): best[base] = n
    out = sorted(best.values())
    open(p, "w").write("\n".join(out) + "\n")
    print(f"{len(names)} listed, {len(out)} after keeping highest version", file=sys.stderr)
    return out

PAT = re.compile(r"data/([^/]+)/([^/]+)/(\d{10})/[^/]+\.jp2$")

def manifests():
    bl = batch_list(); todo = [b for b in bl if not os.path.exists(f"{CK}/{b}.tsv.gz")]
    print(f"{len(bl)-len(todo)} done, {len(todo)} todo", file=sys.stderr, flush=True)
    t0 = time.time(); cnt_done = [0]
    def one(b):
        st = b.split("_")[0]
        txt = get(TILE.format(st=st, b=b, f="manifest-md5.txt"))
        if txt is None:  # fall back to the redirecting CA URL
            txt = get(f"{LIST_URL}{b}/manifest-md5.txt")
        cnt = collections.Counter()
        for line in (txt or "").splitlines():
            m = PAT.search(line)
            if m: cnt[m.groups()] += 1
        with gzip.open(f"{CK}/{b}.tsv.gz.tmp", "wt") as fh:
            for (l, reel, iss), n in sorted(cnt.items()): fh.write(f"{l}\t{reel}\t{iss}\t{n}\n")
        os.replace(f"{CK}/{b}.tsv.gz.tmp", f"{CK}/{b}.tsv.gz")
        with _lock: cnt_done[0] += 1; i = cnt_done[0]
        if i % 50 == 0:
            el = time.time() - t0
            print(f"{i}/{len(todo)} {el/60:.1f} min, eta {(len(todo)-i)*el/i/60:.0f} min", file=sys.stderr, flush=True)
    with ThreadPoolExecutor(int(os.environ.get("WORKERS", "3"))) as ex: list(ex.map(one, todo))

def fixup():
    """Some bags list only XML files in manifest-md5.txt (494 empty, a few partial); for every batch whose
    jp2 count is below 95% of page_count in data/raw/ca_ocr_batches.json (or zero), re-read the jp2 list
    from manifest-sha1.txt (else -sha256, -sha512) and keep whichever manifest lists more pages."""
    oc = {x["batch"]: x.get("page_count") or 0 for x in json.load(open("data/raw/ca_ocr_batches.json"))}
    todo = []
    for b in batch_list():
        f = f"{CK}/{b}.tsv.gz"
        n = sum(int(r.split("\t")[3]) for r in gzip.open(f, "rt").read().splitlines()) if os.path.exists(f) else 0
        if n == 0 or n < 0.95 * oc.get(b, 0): todo.append((b, n))
    print(f"{len(todo)} batches to re-read from manifest-sha1.txt", file=sys.stderr, flush=True)
    def one(bn):
        b, n = bn
        for mf in ("manifest-sha1.txt", "manifest-sha256.txt", "manifest-sha512.txt"):
            txt = get(TILE.format(st=b.split("_")[0], b=b, f=mf)) or ""
            cnt = collections.Counter()
            for line in txt.splitlines():
                m = PAT.search(line)
                if m: cnt[m.groups()] += 1
            if cnt: break
        if sum(cnt.values()) > n:
            with gzip.open(f"{CK}/{b}.tsv.gz.tmp", "wt") as fh:
                for (l, reel, iss), k in sorted(cnt.items()): fh.write(f"{l}\t{reel}\t{iss}\t{k}\n")
            os.replace(f"{CK}/{b}.tsv.gz.tmp", f"{CK}/{b}.tsv.gz")
        print(b, n, sum(cnt.values()), file=sys.stderr, flush=True)
    with ThreadPoolExecutor(int(os.environ.get("WORKERS", "3"))) as ex: list(ex.map(one, todo))

def baginfo(n=None):
    bl = batch_list(); p = f"{CK}/_bag_info.jsonl"
    done = {json.loads(x)["batch"] for x in open(p)} if os.path.exists(p) else set()
    todo = [b for b in bl if b not in done]
    if n: random.seed(1); todo = random.sample(todo, min(int(n), len(todo)))
    with open(p, "a") as fh:
        for b in todo:
            txt = get(TILE.format(st=b.split("_")[0], b=b, f="bag-info.txt")) or ""
            d = dict(re.findall(r"^([\w-]+):\s*(.*)$", txt, re.M))
            fh.write(json.dumps({"batch": b, "bag_size": d.get("Bag-Size"), "oxum": d.get("Payload-Oxum")}) + "\n"); fh.flush()

if __name__ == "__main__":
    {"list": batch_list, "manifests": manifests, "fixup": fixup, "baginfo": baginfo}[sys.argv[1]](*sys.argv[2:])
