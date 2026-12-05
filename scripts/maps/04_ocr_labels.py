"""OCR map labels with Tesseract (sparse text mode) on overlapping tiles.
Usage: python scripts/maps/04_ocr_labels.py <image.jpg> <out_words.csv> [tile=2000] [overlap=250]
Output: one row per word: text, conf, x0,y0,x1,y1 (full-image px), tile id."""
import sys, os, subprocess, tempfile, io
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from PIL import Image, ImageOps
Image.MAX_IMAGE_PIXELS = None
img, out = sys.argv[1], sys.argv[2]
T = int(sys.argv[3]) if len(sys.argv) > 3 else 2000; O = int(sys.argv[4]) if len(sys.argv) > 4 else 250
im = ImageOps.grayscale(Image.open(img)); W, H = im.size; tmp = tempfile.mkdtemp()
jobs = [(x, y) for y in range(0, H, T - O) for x in range(0, W, T - O)]
def run(xy):
    x, y = xy; fn = f"{tmp}/{x}_{y}.png"
    im.crop((x, y, min(W, x + T), min(H, y + T))).save(fn)
    r = subprocess.run(["tesseract", fn, "-", "--psm", "11", "tsv"], capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    d = pd.read_csv(io.StringIO(r.stdout), sep="\t", quoting=3, dtype={"text": str})
    d = d[(d.conf > 0) & d.text.notna()].copy(); d["text"] = d.text.str.strip(); d = d[d.text != ""]
    d["x0"] = d.left + x; d["y0"] = d.top + y; d["x1"] = d.x0 + d.width; d["y1"] = d.y0 + d.height
    d["tile"] = f"{x}_{y}"; d["line_id"] = d.tile + ":" + d.block_num.astype(str) + "." + d.par_num.astype(str) + "." + d.line_num.astype(str)
    return d[["text", "conf", "x0", "y0", "x1", "y1", "tile", "line_id", "word_num"]]
with ThreadPoolExecutor(os.cpu_count()) as ex: res = list(ex.map(run, jobs))
d = pd.concat(res); d.to_csv(out, index=False); print(len(jobs), "tiles,", len(d), "words")
