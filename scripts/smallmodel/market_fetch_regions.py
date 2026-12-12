#!/usr/bin/env python3
"""Fetch the image of every pre-located region of finished market_local issues (the reference set for the small-model test).
Usage: python3 -I scripts/smallmodel/market_fetch_regions.py <queue-state results/market_local dir> <out dir> --index <index_markets_local.tsv.gz> [--pad-y 0.05] [--pad-x 0.008] [--max-px 2000]
Page images are resolved from each batch's manifest-md5.txt on tile.loc.gov (cached in <out>/_manifests/), not from
www.loc.gov, which answered 403 (Cloudflare challenge) to scripted requests on 2026-12-07.
For each <issue>/regions.json region it writes <out>/<issue>/r<k>.jpg (no tick marks; padded, since reports often run past
the region's edge) and <out>/<issue>/regions.json with the padded boxes. One request a second to the Library of Congress."""
import json, os, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ads"))
import fetch_page_tiles as F   # noqa: E402
args = [a for a in sys.argv[1:] if not a.startswith("--")]
def opt(k, d): return float(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
res, out = Path(args[0]), Path(args[1]); pad_y, pad_x = opt("--pad-y", 0.05), opt("--pad-x", 0.008)
F.MAX_PX = int(opt("--max-px", F.MAX_PX))   # long side of a saved clipping (the page tools cap it at 2000 for viewing)
out.mkdir(parents=True, exist_ok=True); n = fail = 0
import gzip, csv
IDX = {}
with gzip.open(sys.argv[sys.argv.index("--index") + 1], "rt") as fh:
    for r in csv.DictReader(fh, delimiter="\t"): IDX[(r["lccn"], r["date"], r["edition"])] = r
(out / "_manifests").mkdir(exist_ok=True); _man = {}
def issue_pages(lccn, date, ed):
    """IIIF services of the issue's pages, in page order, from the batch manifest."""
    r = IDX.get((lccn, date, str(ed)))
    if not r: return None
    b = r["batch"]; aw = b.split("_")[0]
    if b not in _man:
        mp = out / "_manifests" / f"{b}.txt"
        if not mp.exists():
            x = F.get(f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/manifest-md5.txt")
            if x is None: return None
            mp.write_bytes(x)
        _man[b] = mp.read_text(errors="replace")
    pre = f"data/{lccn}/{r['reel']}/{r['dateed']}/"
    seqs = sorted(set(re.findall(re.escape(pre) + r"(\d+)\.jp2", _man[b])))
    return [f"https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{b}:data:{lccn}:{r['reel']}:{r['dateed']}:{q}" for q in seqs]
for d in sorted(res.iterdir()):
    rp = d / "regions.json"
    if not rp.exists(): continue
    R = json.load(open(rp)); regs = R.get("regions") or []
    if not regs: continue
    name = re.sub(r"^\d+_(?=ML_)", "", d.name)        # issue folders may carry an order prefix ("017_ML_...")
    od = out / name; od.mkdir(exist_ok=True); meta = []
    for k, r in enumerate(regs, 1):
        m = re.fullmatch(r"([a-z0-9]+)_(\d{4})(\d\d)(\d\d)_e(\d+)_s(\d+)", r["page_id"])
        lccn, date, ed, seq = m.group(1), f"{m.group(2)}-{m.group(3)}-{m.group(4)}", int(m.group(5)), int(m.group(6))
        x0, y0, x1, y1 = r["box"]; box = [max(0, x0 - pad_x), max(0, y0 - pad_y), min(1, x1 + pad_x), min(1, y1 + pad_y)]
        path = od / f"r{k}.jpg"; e = dict(file=path.name, page_id=r["page_id"], page_seq=r["page_seq"], box=[round(v, 4) for v in box],
                                          region_box=r["box"], distant_hint=r.get("distant_hint"), ocr_hint=r.get("ocr_hint"))
        if not path.exists():
            pages = issue_pages(lccn, date, ed); base = pages[seq - 1] if pages and seq <= len(pages) else None
            svc, dims, _ = F.resolve_service(base) if base else (None, None, "")
            sc = F.fetch_region(svc, dims, box, str(path), label=False) if svc else None
            if sc is None: fail += 1; e["failed"] = "page not resolved" if not base else "fetch failed"; print("FAILED", name, k, e["failed"], flush=True)
            else: e["scale"] = sc; e["service"] = svc
        meta.append(e); n += 1
    json.dump(dict(issue=name, regions=meta), open(od / "regions.json", "w"), indent=1)
    print(name, len(regs), flush=True)
print(n, "regions,", fail, "failed")
