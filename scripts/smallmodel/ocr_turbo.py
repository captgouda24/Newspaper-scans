#!/usr/bin/env python3
"""OCR images with a TurboOCR server (aiptimizer/TurboOCR, PP-OCR models on TensorRT) and write plain text, one printed
line per text line. Usage: ocr_turbo.py <images dir> <out dir> --url http://host:port [--glob '*.jpg'] [--workers 8]
TurboOCR returns text boxes; boxes on the same printed line (overlapping vertically) are joined left to right, with
" ... " where there is a wide gap (the dot leaders are often not returned as text). Writes <out>/<name>.txt,
<out>/<name>.json (raw boxes) and <out>/_timing.json."""
import argparse, json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--url", required=True)
ap.add_argument("--glob", default="*.jpg"); ap.add_argument("--workers", type=int, default=8)
a = ap.parse_args(); src, out = Path(a.src), Path(a.out); out.mkdir(parents=True, exist_ok=True)
def lines_of(res):
    B = []
    for r in res:
        q = r["bounding_box"]; xs = [p[0] for p in q]; ys = [p[1] for p in q]
        B.append(dict(t=r["text"], x0=min(xs), x1=max(xs), y0=min(ys), y1=max(ys), c=r.get("confidence", 0)))
    B.sort(key=lambda b: (b["y0"] + b["y1"]) / 2); L = []
    for b in B:
        cy = (b["y0"] + b["y1"]) / 2
        if L and abs(cy - L[-1]["cy"]) < 0.55 * (b["y1"] - b["y0"]): L[-1]["b"].append(b); L[-1]["cy"] = sum((x["y0"] + x["y1"]) / 2 for x in L[-1]["b"]) / len(L[-1]["b"])
        else: L.append(dict(cy=cy, b=[b]))
    txt = []
    for l in L:
        bs = sorted(l["b"], key=lambda b: b["x0"]); s = bs[0]["t"]
        for p, q in zip(bs, bs[1:]):
            h = q["y1"] - q["y0"]; s += (" ... " if q["x0"] - p["x1"] > 1.2 * h else " ") + q["t"]
        txt.append(s)
    return "\n".join(txt)
def one(f):
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/ocr/raw", f.read_bytes(), {"Content-Type": "image/jpeg"}), timeout=300))
    res = r.get("results", [])
    (out / (f.stem + ".json")).write_text(json.dumps(res, ensure_ascii=False)); (out / (f.stem + ".txt")).write_text(lines_of(res), encoding="utf-8")
    return f.name, dict(sec=round(time.time() - t, 3), boxes=len(res))
files = sorted(src.glob(a.glob)); t0 = time.time(); T = {}
with ThreadPoolExecutor(a.workers) as ex:
    for n, t in ex.map(one, files): T[n] = t
wall = time.time() - t0; s = dict(images=len(T), wall_sec=round(wall, 1), images_per_sec=round(len(T) / wall, 2) if wall else None)
json.dump(dict(summary=s, files=T), open(out / "_timing.json", "w"), indent=1); print(json.dumps(s))
