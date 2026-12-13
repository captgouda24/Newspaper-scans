#!/usr/bin/env python3
"""Fetch finished ads_page pages as plain overlapping tiles at native resolution, for OCR tests.
Usage: python3 -I scripts/smallmodel/ads_fetch_tiles.py <queue-state dir> <out dir> [--max-pages 30] [--min-priced 5] [--cols 3] [--rows 4]
Pages are those of results/ads_page with at least --min-priced priced items. The page image is found from the batch
manifest on tile.loc.gov (batch and reel are in tasks/params), not from www.loc.gov. Writes <out>/<page_id>/t_r<R>c<C>.jpg
and <out>/pages.json. About one request a second."""
import glob, json, os, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ads"))
import fetch_page_tiles as F   # noqa: E402
args = [a for a in sys.argv[1:] if not a.startswith("--")]
def opt(k, d): return int(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
Q, out = Path(args[0]), Path(args[1]); out.mkdir(parents=True, exist_ok=True); (out / "_manifests").mkdir(exist_ok=True)
MAXP, MINP, NC, NR = opt("--max-pages", 30), opt("--min-priced", 5), opt("--cols", 3), opt("--rows", 4)
F.MAX_PX = 2600
meta = {}
for pf in glob.glob(str(Q / "tasks/params/AP_*.json")):
    for p in json.load(open(pf)).get("pages", []): meta[p["page_id"]] = p
cand = []
for pj in sorted(glob.glob(str(Q / "results/ads_page/*/*/page.json"))):
    d = json.load(open(pj, encoding="utf-8", errors="replace"))
    if d.get("fetch_failed") or d["page_id"] not in meta: continue
    n = 0
    for a in glob.glob(os.path.dirname(pj) + "/a*.json"):
        try: ad = json.load(open(a, encoding="utf-8", errors="replace"))
        except Exception: continue
        n += sum(1 for it in ad.get("items") or [] if it.get("priced") and it.get("price_text"))
    if n >= MINP: cand.append((d["page_id"], os.path.dirname(pj), n))
# spread over papers and years: take every k-th
cand.sort(); step = max(1, len(cand) // MAXP); pick = cand[::step][:MAXP]
_man = {}
def service(p):
    b = p["batch"]; aw = b.split("_")[0]
    if b not in _man:
        mp = out / "_manifests" / f"{b}.txt"
        if not mp.exists():
            x = F.get(f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/manifest-md5.txt")
            if x is None: return None
            mp.write_bytes(x)
        _man[b] = mp.read_text(errors="replace")
    de = p["pub_date"].replace("-", "") + f"{int(p.get('edition') or 1):02d}"
    seqs = sorted(set(re.findall(rf"data/{p['lccn']}/{p['reel']}/{de}/(\d+)\.jp2", _man[b])))
    k = int(p["page_seq"])
    return f"https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{b}:data:{p['lccn']}:{p['reel']}:{de}:{seqs[k - 1]}" if k <= len(seqs) else None
done = []
for pid, rdir, n in pick:
    p = meta[pid]; od = out / pid; od.mkdir(exist_ok=True)
    base = service(p); svc, dims, _ = F.resolve_service(base) if base else (None, None, "")
    if not svc: print("FAILED", pid, flush=True); continue
    xs, _ = F.spans(NC); ys, _ = F.spans(NR); ok = True
    for r, (y0, y1) in enumerate(ys, 1):
        for c, (x0, x1) in enumerate(xs, 1):
            path = od / f"t_r{r}c{c}.jpg"
            if not path.exists() and F.fetch_region(svc, dims, (x0, y0, x1, y1), str(path), label=False) is None: ok = False
    done.append(dict(page_id=pid, results_dir=rdir, priced_items=n, native_size=list(dims), ok=ok)); print(pid, n, dims, ok, flush=True)
    json.dump(done, open(out / "pages.json", "w"), indent=1)
print(len(done), "pages")
