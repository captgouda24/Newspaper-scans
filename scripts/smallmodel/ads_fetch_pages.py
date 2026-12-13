#!/usr/bin/env python3
"""Fetch whole page images (native resolution, one JPEG each) for a list of ads_page page ids.
Usage: python3 -I scripts/smallmodel/ads_fetch_pages.py <queue-state dir> <out dir> <page_id> [<page_id> ...]
The image is found from the batch manifest on tile.loc.gov (batch and reel are in tasks/params), not from www.loc.gov.
Writes <out>/<page_id>.jpg."""
import glob, json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ads"))
import fetch_page_tiles as F   # noqa: E402
Q, out, ids = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
out.mkdir(parents=True, exist_ok=True); (out / "_manifests").mkdir(exist_ok=True)
meta = {}
for pf in glob.glob(str(Q / "tasks/params/AP_*.json")):
    try: d = json.load(open(pf))
    except Exception: continue
    for p in d.get("pages", []): meta[p["page_id"]] = p
_man = {}
for pid in ids:
    p = meta.get(pid); path = out / f"{pid}.jpg"
    if path.exists(): print(pid, "have"); continue
    if not p: print("NO PARAMS", pid, flush=True); continue
    if not p.get("batch"):                      # older params carry an iiif_base instead: take batch and reel from it
        m = re.search(r"batch_([a-z0-9_]+):data:[^:]+:([^:]+):", p.get("iiif_base") or "")
        if not m: print("NO BATCH", pid, flush=True); continue
        p["batch"], p["reel"] = m.group(1), m.group(2)
    b = p["batch"]; aw = b.split("_")[0]
    if b not in _man:
        mp = out / "_manifests" / f"{b}.txt"
        if not mp.exists():
            x = F.get(f"https://tile.loc.gov/storage-services/service/ndnp/{aw}/batch_{b}/manifest-md5.txt")
            if x is None: print("NO MANIFEST", pid, flush=True); continue
            mp.write_bytes(x)
        _man[b] = mp.read_text(errors="replace")
    de = p["pub_date"].replace("-", "") + f"{int(p.get('edition') or 1):02d}"
    seqs = sorted(set(re.findall(rf"data/{p['lccn']}/{p['reel']}/{de}/(\d+)\.jp2", _man[b]))); k = int(p["page_seq"])
    if k > len(seqs): print("NO PAGE", pid, flush=True); continue
    svc = f"https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{b}:data:{p['lccn']}:{p['reel']}:{de}:{seqs[k - 1]}"
    x = F.get(svc + "/full/pct:100/0/default.jpg")
    if x is None: print("FETCH FAILED", pid, flush=True); continue
    path.write_bytes(x); print(pid, len(x) // 1024, "KB", flush=True)
