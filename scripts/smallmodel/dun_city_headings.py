#!/usr/bin/env python3
"""Find full-width city headings ("COUNCIL BLUFFS, POTTAWATTAMIE CO., IOWA.") on Dun spreads.
Usage: dun_city_headings.py <loc_id> <first image> <last image> <out.json> --model glm-ocr [--url http://127.0.0.1:8101/v1]
       [--pct 16] [--cache DIR] [--api-key K] [--jp2-dir DIR] [--workers 16] [--jobs 4]
--jp2-dir: a folder with the spreads' archive files (<loc_id>_<img 4 digits>.jp2, as kept by dun_crops_local.py
--keep-jp2). The overview and the strips are then cut from that file here, with no request to the image server.
A crop shows only a piece of such a heading, so the crop reader cannot name the city. Two steps per spread:
1. the spread is fetched at about 16% scale, where body text is too small to read, and a local OCR pass (rapidocr, CPU)
   returns the boxes of the large type: running heads and city headings;
2. for each such box, a full-width strip of that page at 50% scale is fetched and read by the released GLM-OCR model;
   a strip that reads as "NAME, COUNTY CO., STATE" is a city heading.
Writes {"<image 4 digits>_<L|R>": [{"city": "NAME", "y_px": <height on the page, full-resolution pixels>}, ...]} for
dun_towns.py / dun_pipeline.py --city-headings. Needs: pillow, rapidocr, an OpenAI-compatible endpoint serving GLM-OCR."""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"): os.environ.setdefault(_v, "4")   # many-core hosts: see nd_worker.cpu_threads
import argparse, base64, io, json, re, tempfile, time, urllib.request
from pathlib import Path
from PIL import Image
from rapidocr import RapidOCR
ap = argparse.ArgumentParser(); ap.add_argument("loc_id"); ap.add_argument("first", type=int); ap.add_argument("last", type=int); ap.add_argument("out")
ap.add_argument("--model", required=True); ap.add_argument("--url", default="http://127.0.0.1:8101/v1"); ap.add_argument("--pct", type=float, default=16); ap.add_argument("--cache"); ap.add_argument("--api-key"); ap.add_argument("--jp2-dir"); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--jobs", type=int, default=4)
a = ap.parse_args()
CITY = re.compile(r"^([A-Z][A-Z .'-]{2,}?),\s*([A-Z][A-Z .']+?)\s+CO(?:UNTY)?\.?,?\s+([A-Z][A-Za-z. ]{2,12}?)\.?\s*$")   # all capitals, the whole line
BASE = f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{a.loc_id}:"
HDR = {"Content-Type": "application/json"}
if a.api_key: HDR["Authorization"] = "Bearer " + a.api_key
def get(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "newspaper-scans-dun/0.1"}), timeout=120).read()
        except Exception:
            time.sleep(3 * (k + 1))
    return None
def cached(name, url):
    f = Path(a.cache) / name if a.cache else None
    if f and f.exists() and f.stat().st_size: return f.read_bytes()
    b = get(url)
    if b and f: f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
    return b
def read(jpg):
    body = dict(model=a.model, temperature=0, max_tokens=300, messages=[{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}}, {"type": "text", "text": "Text Recognition:"}]}])
    r = json.load(urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), HDR), timeout=600))
    return r["choices"][0]["message"]["content"] or ""
def jpg_bytes(im):
    b = io.BytesIO(); im.save(b, "JPEG", quality=90); return b.getvalue()
from concurrent.futures import ThreadPoolExecutor
import threading
_tl = threading.local()
def engine():
    if not hasattr(_tl, "eng"): _tl.eng = RapidOCR(params={"Det.limit_side_len": 2560, "Det.limit_type": "max", "Global.log_level": "error",
        # one engine per job: without a cap each of its three networks starts a thread per core (1,028 threads on a
        # 128-core rented host, which hit the host's limit on processes and hung)
        "EngineConfig.onnxruntime.intra_op_num_threads": max(1, min(4, (os.cpu_count() or 4) // max(1, a.jobs))),
        "EngineConfig.onnxruntime.inter_op_num_threads": 1})
    return _tl.eng
def spread_strips(img):
    """The candidate strips of one spread: (page key, y_px, jpeg bytes)."""
    strips = []
    jp2 = Path(a.jp2_dir) / f"{a.loc_id}_{img:04d}.jp2" if a.jp2_dir else None; full = None
    if jp2 and jp2.exists():
        full = Image.open(jp2).convert("L"); sc = a.pct / 100
        im = full.resize((round(full.width * sc), round(full.height * sc)), Image.LANCZOS).convert("RGB"); W, H = im.size
    else:
        b = cached(f"{a.loc_id}_{img:04d}_p{a.pct:g}.jpg", f"{BASE}{img:04d}/full/pct:{a.pct:g}/0/default.jpg")
        if not b: print(f"{img}: overview not fetched"); return strips
        im = Image.open(io.BytesIO(b)).convert("RGB"); W, H = im.size; sc = a.pct / 100
    for side, x0, x1 in (("L", 0, W // 2), ("R", W // 2, W)):
        with tempfile.TemporaryDirectory() as td:           # a named temporary file cannot be reopened on Windows
            tp = str(Path(td) / "side.jpg"); im.crop((x0, 0, x1, H)).save(tp); o = engine()(tp)
        boxes = []
        for bx, tx in zip(o.boxes if o.boxes is not None else [], o.txts or []):
            ys = [p[1] for p in bx]; xs = [p[0] for p in bx]
            boxes.append((sum(ys) / len(ys), max(ys) - min(ys), min(xs), max(xs), len(re.sub(r"[^A-Za-z]", "", tx))))
        # A letter-spaced heading ("SALEM,  ESSEX  CO.,  MASS.", 1920) comes back as one box per word, each too narrow
        # to count on its own: boxes on one text line are judged together.
        boxes.sort(); lines = []
        for b in boxes:
            if lines and abs(b[0] - lines[-1][0][0]) < 0.6 * max(b[1], lines[-1][0][1]): lines[-1].append(b)
            else: lines.append([b])
        cands = [(sum(b[0] for b in l) / len(l), max(b[1] for b in l)) for l in lines
                 if sum(b[4] for b in l) >= 4 and max(b[3] for b in l) - min(b[2] for b in l) > 0.08 * (x1 - x0)]
        cands.sort(); merged = []
        for y, h in cands:                                  # one strip per text line
            if merged and y - merged[-1][0] < 1.5 * max(h, merged[-1][1]): continue
            merged.append((y, h))
        for y, h in merged:
            y_px = int(y / sc); hh = int(max(3.0 * h / sc, 140))
            region = f"{int(x0 / sc)},{max(0, y_px - hh // 2)},{int((x1 - x0) / sc)},{hh}"
            if full is not None:
                rx, ry, rw, rh = [int(v) for v in region.split(",")]; st = full.crop((rx, ry, min(full.width, rx + rw), min(full.height, ry + rh)))
                sb = jpg_bytes(st.resize((max(1, st.width // 2), max(1, st.height // 2)), Image.LANCZOS))
            else: sb = cached(f"{a.loc_id}_{img:04d}_{side}_strip{y_px}.jpg", f"{BASE}{img:04d}/{region}/pct:50/0/default.jpg")
            if sb: strips.append((f"{img:04d}_{side}", y_px, sb))
    return strips
out = {}
with ThreadPoolExecutor(a.jobs) as ex: strips = [x for part in ex.map(spread_strips, range(a.first, a.last + 1)) for x in part]
def read_strip(s):
    try: return read(s[2])
    except Exception as e: return ""
with ThreadPoolExecutor(a.workers) as ex: texts = list(ex.map(read_strip, strips))
for (key, y_px, _), text in zip(strips, texts):
    for l in text.splitlines():
        m = CITY.match(l.strip().lstrip("# "))
        if m: out.setdefault(key, []).append(dict(city=m.group(1).strip(), y_px=y_px, text=l.strip())); print(f"{key}: {l.strip()}  y_px={y_px}"); break
json.dump(out, open(a.out, "w"), indent=1); print(sum(len(v) for v in out.values()), "city headings")
