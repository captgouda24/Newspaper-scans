"""Measure bytes per page by file type on a random sample of CA batches (HEAD requests only).

For N random batches (seed 1): bag-info.txt (Payload-Oxum = total bytes of the batch payload),
manifest-md5.txt, then HEAD 2 random pages' .jp2/.xml/.pdf. Writes output/bulk/size_sample.csv.
Usage: python -P scripts/bulk/sample_sizes.py [N=40]   (~6 requests/batch at <=30 req/min)
"""
import sys, os, re, random, time, csv
import requests
TILE = "https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{f}"
S = requests.Session(); S.headers["User-Agent"] = "research-newspaper-bulk/0.1"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
def req(method, url):
    for k in range(6):
        time.sleep(2.0)
        try:
            r = S.request(method, url, timeout=60)
            if r.status_code in (429,) or r.status_code >= 500: raise RuntimeError(r.status_code)
            return r
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(30 * (k + 1))
bl = [x.strip() for x in open("data/raw/ca_batches.txt") if x.strip()]
random.seed(1); sample = random.sample(bl, N)
os.makedirs("output/bulk", exist_ok=True)
w = csv.writer(open("output/bulk/size_sample.csv", "w", newline=""))
w.writerow(["batch", "oxum_bytes", "manifest_jp2", "page", "year", "jp2", "xml", "pdf"])
for b in sample:
    aw = b.split("_")[0]
    bi = req("GET", TILE.format(aw=aw, b=b, f="bag-info.txt"))
    m = re.search(r"Payload-Oxum:\s*(\d+)\.", bi.text if bi is not None and bi.ok else "")
    man = req("GET", TILE.format(aw=aw, b=b, f="manifest-md5.txt"))
    if man is None or not man.ok: continue
    man.encoding = "utf-8"
    jp2 = [l.split(None, 1)[1] for l in man.text.splitlines() if l.endswith(".jp2")]
    for p in random.sample(jp2, min(2, len(jp2))):
        base = p[:-4]; sz = {}
        for ext in ("jp2", "xml", "pdf"):
            h = req("HEAD", TILE.format(aw=aw, b=b, f=f"{base}.{ext}"))
            sz[ext] = int(h.headers.get("content-length", 0)) if h is not None and h.ok else ""
        w.writerow([b, m.group(1) if m else "", len(jp2), base, base.split("/")[3][:4], sz["jp2"], sz["xml"], sz["pdf"]])
    print(b, file=sys.stderr, flush=True)
