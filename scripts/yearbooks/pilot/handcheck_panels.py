#!/usr/bin/env python3
"""Stage 7: draw a random sample of faces from faces.csv and render review panels (4 per image) for hand-checking.

Each panel: the page region around the face (face outlined red, the caption region the pipeline linked in blue),
or the whole page for name_block layouts / faces without a linked caption; the header gives the final name.
Writes data/yearbooks/pilot/handcheck_sample.csv (the sample, seed 20261213) and $YB_PILOT_CACHE/handcheck/pNNN.jpg.
Usage: handcheck_panels.py [n=200]
"""
import csv, json, random, sys, zipfile
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA
from structure import leaf_names, load
from units import font

n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
faces = list(csv.DictReader(open(DATA / "faces.csv")))
rng = random.Random(20261213)
sample = rng.sample(faces, min(n, len(faces)))
sample.sort(key=lambda r: (r["yearbook_id"], int(r["page_leaf"]), int(r["face_number"])))
for k, r in enumerate(sample):
    r["check_id"] = k
units = {}
od = CACHE / "handcheck"; od.mkdir(exist_ok=True)
zips = {}
panels = []
F = font(22)
for r in sample:
    b = r["yearbook_id"]
    if b not in units:
        units[b] = {u["unit_id"]: u for u in json.loads((CACHE / "units" / b / "units.json").read_text())["units"]}
        zips[b] = zipfile.ZipFile(next((CACHE / "books" / b).glob("*_jp2.zip")))
    u = units[b][r["unit_id"]]
    z = zips[b]
    im, W, H = load(z, leaf_names(z)[u["leaf"]])
    s = im.size[0] / W
    fb = u["face_bbox"]; fw, fh = fb[2] - fb[0], fb[3] - fb[1]
    if u["layout"] == "name_block" or not u["caption_box"] or r["name_source"] == "page_read":
        box = [0, 0, W, H]
    else:
        cb = u["caption_box"]
        box = [min(fb[0] - 2.5 * fw, cb[0] - fw), min(fb[1] - 2 * fh, cb[1] - fh), max(fb[2] + 2.5 * fw, cb[2] + fw),
               max(fb[3] + 2.5 * fh, cb[3] + fh)]
        box = [max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])]
    d = ImageDraw.Draw(im)
    d.rectangle([v * s for v in fb], outline=(230, 0, 0), width=6)
    if u["caption_box"]:
        d.rectangle([v * s for v in u["caption_box"]], outline=(0, 80, 230), width=4)
    p = im.crop([round(v * s) for v in box])
    p.thumbnail((760, 860))
    canvas = Image.new("RGB", (770, 930), "white")
    dc = ImageDraw.Draw(canvas)
    dc.text((4, 2), f"#{r['check_id']} {b[:28]} L{u['leaf']} F{u['face_number']} [{u['layout']}]", fill="black", font=F)
    dc.text((4, 30), f"NAME: {r['student_name']}  ({r['name_source']}, {r['match_confidence']})"[:70], fill=(200, 0, 0), font=F)
    canvas.paste(p, (4, 62))
    panels.append(canvas)
for i in range(0, len(panels), 4):
    sheet = Image.new("RGB", (1540, 1860), (200, 200, 200))
    for j, p in enumerate(panels[i:i + 4]):
        sheet.paste(p, ((j % 2) * 770, (j // 2) * 930))
    sheet.save(od / f"p{i // 4:03d}.jpg", quality=82)
keys = ["check_id", "yearbook_id", "unit_id", "page_leaf", "face_number", "layout_type", "pipeline_link",
        "unit_read_match", "name_source", "match_confidence", "student_name", "unit_read_name", "page_read_name"]
with open(DATA / "handcheck_sample.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(sample)
print(len(sample), "faces,", (len(panels) + 3) // 4, "sheets in", od)
