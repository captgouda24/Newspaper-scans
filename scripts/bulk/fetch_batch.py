"""Download one Chronicling America NDNP batch (page images + ALTO OCR) and optionally push it to
Hugging Face in tar shards.

Source: every batch is a BagIt bag under
  https://tile.loc.gov/storage-services/service/ndnp/{awardee}/batch_{batch}/
(chroniclingamerica.loc.gov/data/batches/{batch}/ redirects there). manifest-md5.txt lists all
files: data/{lccn}/{reel}/{YYYYMMDDEE}/{seq}.jp2 | .xml (ALTO OCR) | .pdf. The documented limit for
/storage-services/ is 150 requests/min (https://www.loc.gov/apis/json-and-yaml/working-within-limits/);
default here is 100/min, 4 parallel connections.

Image formats
  jp2        : archival lossy JP2 as stored (~6 MB/page at ~6000x8000 px), bit-exact, md5-checked
  jpg:pct:50 : IIIF JPEG via tile.loc.gov/image-services/iiif (~2 MB/page; ~1/3 of jp2)
               (image-services limit is also 150/min)

Usage
  python -P scripts/bulk/fetch_batch.py BATCH OUTDIR [--lccn L ...] [--years 1870-1922]
         [--max-pages N] [--fmt jp2|jpg:pct:50] [--no-ocr] [--hf-repo captgouda24/newspaper-ads-data]
         [--shard-gb 2]
Writes OUTDIR/{lccn}/{issue}/{seq}.{jp2|jpg,xml} and OUTDIR/_timing.json. With --hf-repo, packs the
pages into tar shards of ~shard-gb GB and uploads them to {repo}/bulk/{batch}/shard-NNNNN.tar
(with a pages.csv index), deleting local shards after a successful upload.
"""
import argparse, hashlib, os, re, sys, time, json, tarfile, threading, csv, random
from concurrent.futures import ThreadPoolExecutor
import requests

TILE = "https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{f}"
IIIF = "https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{b}:{p}/full/{size}/0/default.jpg"
S = requests.Session(); S.headers["User-Agent"] = "research-newspaper-bulk/0.1"
lock = threading.Lock(); _last = [0.0]

def throttle(rpm):
    with lock:
        w = _last[0] + 60.0 / rpm - time.time()
        if w > 0: time.sleep(w)
        _last[0] = time.time()

def get(url, rpm):
    for k in range(10):
        throttle(rpm)
        try:
            r = S.get(url, timeout=(15, 300))
            if r.status_code == 404: return None
            if r.status_code == 429 or r.status_code >= 500: raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status(); return r.content
        except Exception as e:
            sl = (900 if "429" in str(e) else min(300, 5 * 2 ** k)) + random.random() * 5
            print(f"retry {url}: {e}; sleep {sl:.0f}", file=sys.stderr, flush=True); time.sleep(sl)
    raise RuntimeError("failed " + url)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batch"); ap.add_argument("outdir")
    ap.add_argument("--lccn", nargs="*"); ap.add_argument("--years", default="1850-1922")
    ap.add_argument("--max-pages", type=int); ap.add_argument("--fmt", default="jp2")
    ap.add_argument("--no-ocr", action="store_true"); ap.add_argument("--rpm", type=float, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--hf-repo"); ap.add_argument("--hf-prefix", default="bulk"); ap.add_argument("--shard-gb", type=float, default=2.0)
    a = ap.parse_args()
    b, aw = a.batch, a.batch.split("_")[0]
    y0, y1 = map(int, a.years.split("-"))
    os.makedirs(a.outdir, exist_ok=True)
    man = get(TILE.format(aw=aw, b=b, f="manifest-md5.txt"), a.rpm).decode()
    pages = {}
    for line in man.splitlines():
        md5, path = line.split(None, 1)
        m = re.match(r"data/([^/]+)/([^/]+)/(\d{10})/(\d{4})\.(jp2|xml)$", path)
        if not m: continue
        l, reel, iss, seq, ext = m.groups()
        if a.lccn and l not in a.lccn: continue
        if not (y0 <= int(iss[:4]) <= y1): continue
        pages.setdefault((l, reel, iss, seq), {})[ext] = (path, md5)
    keys = sorted(pages)[: a.max_pages] if a.max_pages else sorted(pages)
    print(f"{b}: {len(pages)} pages match, fetching {len(keys)}", file=sys.stderr)
    stats = {"bytes_img": 0, "bytes_ocr": 0, "n": 0, "t0": time.time()}

    def one(k):
        l, reel, iss, seq = k; d = os.path.join(a.outdir, l, iss); os.makedirs(d, exist_ok=True)
        f = pages[k]; out = []
        if a.fmt == "jp2" and "jp2" in f:
            path, md5 = f["jp2"]; dest = f"{d}/{seq}.jp2"
            if not os.path.exists(dest):
                c = get(TILE.format(aw=aw, b=b, f=path), a.rpm)
                assert hashlib.md5(c).hexdigest() == md5, f"md5 mismatch {path}"
                open(dest, "wb").write(c)
            out.append(("img", os.path.getsize(dest)))
        elif a.fmt.startswith("jpg:"):
            p = f"data/{l}/{reel}/{iss}/{seq}".replace("/", ":"); dest = f"{d}/{seq}.jpg"
            if not os.path.exists(dest):
                open(dest, "wb").write(get(IIIF.format(aw=aw, b=b, p=p, size=a.fmt[4:]), a.rpm))
            out.append(("img", os.path.getsize(dest)))
        if not a.no_ocr and "xml" in f:
            path, md5 = f["xml"]; dest = f"{d}/{seq}.xml"
            if not os.path.exists(dest):
                c = get(TILE.format(aw=aw, b=b, f=path), a.rpm)
                assert hashlib.md5(c).hexdigest() == md5, f"md5 mismatch {path}"
                open(dest, "wb").write(c)
            out.append(("ocr", os.path.getsize(dest)))
        with lock:
            for kind, n in out: stats["bytes_" + kind] += n
            stats["n"] += 1
        return k

    with ThreadPoolExecutor(a.workers) as ex: list(ex.map(one, keys))
    el = time.time() - stats["t0"]
    timing = {"batch": b, "fmt": a.fmt, "pages": stats["n"], "seconds": round(el, 1),
              "img_bytes_per_page": stats["bytes_img"] // max(1, stats["n"]),
              "ocr_bytes_per_page": stats["bytes_ocr"] // max(1, stats["n"]),
              "pages_per_hour": round(stats["n"] / el * 3600) if el else None}
    json.dump(timing, open(os.path.join(a.outdir, "_timing.json"), "w"), indent=1); print(timing)

    if a.hf_repo:
        from huggingface_hub import HfApi
        api = HfApi(token=os.environ.get("HF_TOKEN", "dummy"))  # proxy injects the real token
        api.create_repo(a.hf_repo, repo_type="dataset", private=True, exist_ok=True)
        lim = a.shard_gb * 1e9; shard, size, rows, tf = 0, 0, [], None
        def flush():
            nonlocal tf, shard
            if tf is None: return
            tf.close(); name = f"shard-{shard:05d}.tar"
            api.upload_file(path_or_fileobj=os.path.join(a.outdir, name), path_in_repo=f"{a.hf_prefix}/{b}/{name}",
                            repo_id=a.hf_repo, repo_type="dataset")
            os.remove(os.path.join(a.outdir, name)); tf = None; shard += 1
        for k in keys:
            l, reel, iss, seq = k
            for ext in ("jp2", "jpg", "xml"):
                p = os.path.join(a.outdir, l, iss, f"{seq}.{ext}")
                if not os.path.exists(p): continue
                if tf is None: tf = tarfile.open(os.path.join(a.outdir, f"shard-{shard:05d}.tar"), "w"); size = 0
                tf.add(p, arcname=f"{l}/{iss}/{seq}.{ext}"); size += os.path.getsize(p)
                rows.append((l, reel, iss, seq, ext, f"shard-{shard:05d}.tar"))
            if size >= lim: flush()
        flush()
        idx = os.path.join(a.outdir, "pages.csv")
        with open(idx, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["lccn", "reel", "issue", "seq", "ext", "shard"]); w.writerows(rows)
        api.upload_file(path_or_fileobj=idx, path_in_repo=f"{a.hf_prefix}/{b}/pages.csv", repo_id=a.hf_repo, repo_type="dataset")
        print(f"uploaded {shard} shard(s) to {a.hf_repo}/{a.hf_prefix}/{b}/")

if __name__ == "__main__":
    main()
