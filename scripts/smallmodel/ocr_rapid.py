#!/usr/bin/env python3
"""OCR crops with RapidOCR (PP-OCR weights via onnxruntime, CPU). Writes <out>/<stem>.json: [{text, conf, box:[x0,y0,x1,y1]}].
Usage: ocr_rapid.py <crops_dir> <out_dir> [glob]"""
import json, sys, time
from pathlib import Path
from rapidocr import RapidOCR
src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
pat = sys.argv[3] if len(sys.argv) > 3 else "*.jpg"
eng = RapidOCR(params={"Det.limit_side_len": 2560, "Det.limit_type": "max", "Global.max_side_len": 4000, "Global.log_level": "error"})
for f in sorted(src.glob(pat)):
    t = time.time(); r = eng(str(f)); rows = []
    if r.boxes is not None:
        for b, tx, sc in zip(r.boxes, r.txts, r.scores):
            xs = [p[0] for p in b]; ys = [p[1] for p in b]
            rows.append(dict(text=tx, conf=round(float(sc), 4), box=[float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]))
    json.dump(rows, open(out / (f.stem + ".json"), "w"), ensure_ascii=False)
    print(f.name, len(rows), round(time.time() - t, 1), "s", flush=True)
