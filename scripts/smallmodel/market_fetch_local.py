#!/usr/bin/env python3
"""Same clippings as market_fetch_regions.py, cut here from each page's archive file instead of asked from the image server.
Usage: python3 -I scripts/smallmodel/market_fetch_local.py <queue-state results/market_local dir or a folder of links to issues>
       <out dir> --index <index_markets_local.tsv.gz> [--pad-y 0.15] [--pad-x 0.01] [--max-px 4000] [--jobs 6]
The image server takes several seconds per clipping and stalls; a page's archive file (JPEG 2000, a few MB, a static
file on tile.loc.gov) comes in about a second. Writes <out>/<issue>/r<k>.jpg and <out>/<issue>/regions.json in the same
form as market_fetch_regions.py. An issue whose regions.json already exists in <out> is skipped."""
import csv, gzip, io, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
A = sys.argv[1:]
def opt(k, d, f=float):
    if k in A: i = A.index(k); v = A[i + 1]; del A[i:i + 2]; return f(v)
    return d
pad_y, pad_x, max_px, jobs, index = opt("--pad-y", 0.15), opt("--pad-x", 0.01), opt("--max-px", 4000, int), opt("--jobs", 6, int), opt("--index", None, str)
res, out = Path(A[0]), Path(A[1]); (out / "_manifests").mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "market-clippings/0.1"}
IDX = {}
with gzip.open(index, "rt") as fh:
    for r in csv.DictReader(fh, delimiter="\t"): IDX[(r["lccn"], r["date"], r["edition"])] = r
def get(u, deadline=60, tries=3):
    err = None
    for a in range(tries):
        try:
            t0 = time.time(); buf = bytearray()
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                n = int(r.headers.get("Content-Length") or 0)
                while True:
                    c = r.read(1 << 16)
                    if not c: break
                    buf += c
                    if time.time() - t0 > deadline: raise TimeoutError("stalled")
            if n and len(buf) < n: raise IOError("short read")
            return bytes(buf)
        except Exception as e: err = e; time.sleep(2 * (a + 1))
    raise err
_man = {}; _lock = __import__("threading").Lock()
def manifest(b, aw, fresh=False):
    """The batch's file list, fetched once (several threads may ask for the same batch at the same moment)."""
    with _lock:
        mp = out / "_manifests" / f"{b}.txt"
        if fresh or b not in _man:
            if fresh or not mp.exists():
                tmp = mp.with_suffix(".part"); tmp.write_bytes(get(f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/manifest-md5.txt", deadline=300)); tmp.replace(mp)
            _man[b] = mp.read_text(errors="replace")
        return _man[b]
def page_jp2(lccn, date, ed, seq):
    r = IDX.get((lccn, date, str(ed)))
    if not r: return None
    b = r["batch"]; aw = b.split("_")[0]; pre = f"data/{lccn}/{r['reel']}/{r['dateed']}/"
    for fresh in (False, True):                          # a manifest cut short on disk is fetched again once
        seqs = sorted(set(re.findall(re.escape(pre) + r"(\d+)\.jp2", manifest(b, aw, fresh))))
        if seq <= len(seqs): return f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{pre}{seqs[seq - 1]}.jp2"
        if not seqs: break
    # some batches' file lists name no page images: the issue's own description file lists them in page order
    try: x = get(f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{pre}{r['dateed']}.xml").decode("utf-8", "replace")
    except Exception: return None
    seqs = list(dict.fromkeys(re.findall(r'href="(?:\./)?(\d+)\.jp2"', x)))
    return f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/{pre}{seqs[seq - 1]}.jp2" if seq <= len(seqs) else None
def one(d):
    name = re.sub(r"^\d+_(?=ML_)", "", d.name); od = out / name
    if (od / "regions.json").exists(): return 0, 0
    try: regs = json.load(open(d / "regions.json")).get("regions") or []
    except Exception: return 0, 0
    if not regs: return 0, 0
    od.mkdir(exist_ok=True); meta = []; pages = {}; fail = 0
    for k, r in enumerate(regs, 1):
        m = re.fullmatch(r"([a-z0-9]+)_(\d{4})(\d\d)(\d\d)_e(\d+)_s(\d+)", r["page_id"])
        lccn, date, ed, seq = m.group(1), f"{m.group(2)}-{m.group(3)}-{m.group(4)}", int(m.group(5)), int(m.group(6))
        x0, y0, x1, y1 = r["box"]; box = [max(0, x0 - pad_x), max(0, y0 - pad_y), min(1, x1 + pad_x), min(1, y1 + pad_y)]
        e = dict(file=f"r{k}.jpg", page_id=r["page_id"], page_seq=r["page_seq"], box=[round(v, 4) for v in box], region_box=r["box"],
                 distant_hint=r.get("distant_hint"), ocr_hint=r.get("ocr_hint"))
        try:
            if seq not in pages:
                u = page_jp2(lccn, date, ed, seq)
                if not u: raise LookupError("page not resolved")
                pages[seq] = Image.open(io.BytesIO(get(u))).convert("L")
            im = pages[seq]; W, H = im.size
            c = im.crop((round(box[0] * W), round(box[1] * H), round(box[2] * W), round(box[3] * H))); s = min(1.0, max_px / max(c.size))
            if s < 1: c = c.resize((round(c.width * s), round(c.height * s)), Image.LANCZOS)
            c.save(od / e["file"], quality=90); e["scale"] = round(s, 4)
        except Exception as ex:
            fail += 1; e["failed"] = repr(ex)[:120]
        meta.append(e)
    json.dump(dict(issue=name, regions=meta), open(od / "regions.json", "w"), indent=1)
    return len(regs), fail
t0 = time.time(); dirs = sorted(x for x in res.iterdir() if (x / "regions.json").exists()); n = f = 0
with ThreadPoolExecutor(jobs) as ex:
    for i, (a, b) in enumerate(ex.map(one, dirs), 1):
        n += a; f += b
        if i % 50 == 0: print(f"{i}/{len(dirs)} issues, {n} clippings, {f} failed, {time.time() - t0:.0f} s", flush=True)
print(n, "clippings,", f, "failed,", round(time.time() - t0), "s")
