"""Process one downloaded M1490 roll, frame by frame, while the downloader is still running.

Per frame: find the binding gutter, split into left/right half-pages, save each half at <=1600 px (JPEG q85),
detect faces (InsightFace RetinaFace det_10g on a 2048 px copy), crop faces from the full-res frame with margin,
classify + extract each half with the VLM (thread pool), optionally run tesseract on halves of the first
TESS_FRAMES frames for the method comparison. Raw frames are kept (see DELETE_RAW).
Output: OUT/halves.jsonl, OUT/faces.jsonl, OUT/pages/*.jpg, OUT/faces/*.jpg, OUT/timing.jsonl
usage: nice -n 19 python3 process_roll.py ROLL NFRAMES RAWDIR OUTDIR [TESS_FRAMES] [--delete-raw]
"""
import json, os, subprocess, sys, time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pages import detect_multiscale, gutter_x, shrink  # noqa: E402
import vlm  # noqa: E402

roll, n, raw, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]
tess_frames = int(sys.argv[5]) if len(sys.argv) > 5 and not sys.argv[5].startswith("--") else 0
# Owner rule (2026-12-13): keep raw frames (they are tarred and uploaded to HF by pack_raw.py); delete only with
# --delete-raw.
DELETE_RAW = "--delete-raw" in sys.argv
for d in ("pages", "faces"):
    os.makedirs(os.path.join(out, d), exist_ok=True)

from insightface.app import FaceAnalysis  # noqa: E402
det = FaceAnalysis(name="buffalo_l", allowed_modules=["detection"], providers=["CPUExecutionProvider"])
det.prepare(ctx_id=-1, det_size=(1280, 1280), det_thresh=0.5)
det_small = FaceAnalysis(name="buffalo_l", allowed_modules=["detection"], providers=["CPUExecutionProvider"])
det_small.prepare(ctx_id=-1, det_size=(640, 640), det_thresh=0.5)

done = set()
hp = os.path.join(out, "halves.jsonl")
if os.path.exists(hp):
    for line in open(hp):
        d = json.loads(line)
        done.add(d["frame"])
hf = open(hp, "a")
ff = open(os.path.join(out, "faces.jsonl"), "a")
tf = open(os.path.join(out, "timing.jsonl"), "a")
pool = ThreadPoolExecutor(8)


def manifest_status():
    st = {}
    p = os.path.join(raw, "manifest.jsonl")
    if os.path.exists(p):
        for line in open(p):
            d = json.loads(line)
            st[d["frame"]] = d["status"]
    return st


def tesseract(im):
    im = shrink(im, 3000)
    p = os.path.join(out, "_tess.png")
    im.save(p)
    r = subprocess.run(["tesseract", p, "-", "--psm", "4"], capture_output=True, text=True, timeout=300)
    os.remove(p)
    return r.stdout


def blank(im):
    a = np.asarray(shrink(im, 400).convert("L"))
    h, w = a.shape
    a = a[int(h * .1):int(h * .9), int(w * .1):int(w * .9)]
    return float((a < 128).mean())


def flush(f, recs, futs, frecs, t0, t_det, t_local, path):
    """Write one frame's results once its VLM calls have returned (frames are written in order)."""
    for rec, fu in zip(recs, futs):
        if fu is not None:
            try:
                rec["vlm"], rec["usage"] = fu.result(timeout=300)
            except Exception as e:  # hung/streaming-forever call: record and move on (revlm.py retries errors)
                rec["vlm"], rec["usage"] = {"error": "timeout " + repr(e)[:100]}, {}
        hf.write(json.dumps(rec) + "\n")
    hf.flush()
    for r in frecs:
        ff.write(json.dumps(r) + "\n")
    ff.flush()
    tf.write(json.dumps({"frame": f, "det_s": round(t_det - t0, 2), "local_s": round(t_local - t0, 2), "total_s": round(time.time() - t0, 2), "n_faces": len(frecs)}) + "\n"); tf.flush()
    if DELETE_RAW:
        os.remove(path)


pending = deque()
for f in range(1, n + 1):
    if f in done:
        continue
    path = os.path.join(raw, f"M1490-{roll:04d}-{f:04d}.jpg")
    while True:
        st = manifest_status().get(f)
        if st is not None and st != "ok":
            break
        if st == "ok" and os.path.exists(path):
            break
        time.sleep(2)
    if not os.path.exists(path):
        while pending:
            flush(*pending.popleft())
        hf.write(json.dumps({"frame": f, "status": st}) + "\n"); hf.flush()
        continue
    t0 = time.time()
    im = Image.open(path)
    im.load()
    im = im.convert("L")
    W, H = im.size
    gx = gutter_x(im)
    spread = W > H * 1.05
    halves = [("L", (0, 0, gx, H)), ("R", (gx, 0, W, H))] if spread else [("F", (0, 0, W, H))]
    # faces: multi-scale over the whole frame and each half-page
    jobs = [(det, (0, 0, W, H), 2048), (det_small, (0, 0, W, H), 1024)]
    if spread:
        jobs += [(det_small, b, 1024) for _, b in halves]
    dets = detect_multiscale(jobs, im)
    t_det = time.time()
    frecs = []
    for i, (bb, score) in enumerate(sorted(dets, key=lambda t: (t[0][0], t[0][1]))):
        x1, y1, x2, y2 = bb
        bw, bh = x2 - x1, y2 - y1
        cx = (x1 + x2) / 2
        side = ("L" if cx < gx else "R") if spread else "F"
        crop = im.crop((int(max(0, x1 - .5 * bw)), int(max(0, y1 - .6 * bh)), int(min(W, x2 + .5 * bw)),
                        int(min(H, y2 + .5 * bh))))
        if max(crop.size) > 512:
            crop.thumbnail((512, 512), Image.LANCZOS)
        name = f"M1490-{roll:04d}-{f:04d}_{side}_f{i}.jpg"
        crop.save(os.path.join(out, "faces", name), quality=90)
        frecs.append({"roll": roll, "frame": f, "side": side, "face_idx": i,
                      "bbox": [round(x1), round(y1), round(x2), round(y2)], "det_score": round(score, 4),
                      "face_px": round(max(bw, bh)), "crop": name})
    # halves
    recs, futs = [], []
    for side, box in halves:
        h = im.crop(box)
        small = shrink(h, 1600)
        pname = f"M1490-{roll:04d}-{f:04d}_{side}.jpg"
        small.save(os.path.join(out, "pages", pname), quality=85)
        rec = {"roll": roll, "frame": f, "side": side, "box": list(box), "frame_size": [W, H], "gutter": gx,
               "ink": round(blank(h), 4), "page": pname}
        if rec["ink"] < 0.004:
            rec["vlm"] = {"page_type": "blank"}
            rec["usage"] = {}
            futs.append(None)
        else:
            futs.append(pool.submit(vlm.call, small))
        if f <= tess_frames and rec["ink"] >= 0.004:
            tt = time.time()
            rec["tess_text"] = tesseract(h)
            rec["tess_seconds"] = round(time.time() - tt, 2)
        recs.append(rec)
    pending.append((f, recs, futs, frecs, t0, t_det, time.time(), path))
    while pending and (len(pending) > 4 or all(fu is None or fu.done() for fu in pending[0][2])):
        flush(*pending.popleft())
while pending:
    flush(*pending.popleft())
print("DONE", roll, flush=True)
