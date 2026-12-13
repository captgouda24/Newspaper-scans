"""Second face-detection pass for rolls processed with the original single-scale detector (rolls 1200, 330).

Runs RetinaFace (det_size 640) on each saved 1600 px half-page at 1024 and 800 px long side, maps boxes to
full-resolution frame coordinates, and adds faces that do not overlap an existing detection (IoU <= 0.3).
Crops come from the 1600 px page image (lower resolution than full-res crops) and are flagged rescued_lowres.
Appends to OUTDIR/faces.jsonl.  usage: python3 rescue_faces.py ROLL OUTDIR
"""
import json, os, sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pages import detect_multiscale, iou  # noqa: E402
from insightface.app import FaceAnalysis  # noqa: E402

roll, out = int(sys.argv[1]), sys.argv[2]
det = FaceAnalysis(name="buffalo_l", allowed_modules=["detection"], providers=["CPUExecutionProvider"])
det.prepare(ctx_id=-1, det_size=(640, 640), det_thresh=0.5)
hs = [json.loads(l) for l in open(os.path.join(out, "halves.jsonl"))]
fs = [json.loads(l) for l in open(os.path.join(out, "faces.jsonl"))]
have = {}
for f in fs:
    have.setdefault(f["frame"], []).append(f)
added = 0
with open(os.path.join(out, "faces.jsonl"), "a") as fh:
    for h in hs:
        if "side" not in h or (h.get("vlm") or {}).get("page_type") in ("blank", "target"):
            continue
        im = Image.open(os.path.join(out, "pages", h["page"])).convert("L")
        x0, y0, x1, y1 = h["box"]
        sc = (x1 - x0) / im.size[0]
        dets = detect_multiscale([(det, (0, 0) + im.size, 1024), (det, (0, 0) + im.size, 800)], im)
        n0 = max([f["face_idx"] for f in have.get(h["frame"], [])], default=-1) + 1
        for b, s in dets:
            full = [x0 + b[0] * sc, y0 + b[1] * sc, x0 + b[2] * sc, y0 + b[3] * sc]
            if any(iou(full, f["bbox"]) > 0.3 for f in have.get(h["frame"], [])):
                continue
            bw, bh = b[2] - b[0], b[3] - b[1]
            crop = im.crop((int(max(0, b[0] - .5 * bw)), int(max(0, b[1] - .6 * bh)), int(min(im.size[0], b[2] + .5 * bw)),
                            int(min(im.size[1], b[3] + .5 * bh))))
            name = f"M1490-{roll:04d}-{h['frame']:04d}_{h['side']}_f{n0}.jpg"
            crop.save(os.path.join(out, "faces", name), quality=90)
            rec = {"roll": roll, "frame": h["frame"], "side": h["side"], "face_idx": n0,
                   "bbox": [round(v) for v in full], "det_score": round(s, 4),
                   "face_px": round(max(full[2] - full[0], full[3] - full[1])), "crop": name, "rescued_lowres": True}
            n0 += 1
            have.setdefault(h["frame"], []).append(rec)
            fh.write(json.dumps(rec) + "\n")
            added += 1
print("rescued", added)
