"""Run the American Stories YOLOv8 layout model (ONNX, CPU) on page images; keep every detection.

python3 -I scripts/ads/recall/04_run_as_layout.py layout_model_new.onnx PAGES_DIR OUT_CSV [THREADS]

Model: layout_model_new.onnx (sha256 045b2e55...) from the American Stories model Dropbox
https://www.dropbox.com/sh/sfaf1nmuji9yhu6/AAAj1UGrPmCWFJUiTSP41ihpa (linked from
https://github.com/dell-research-harvard/AmericanStories README). Classes: 0 article, 1 author,
2 cartoon_or_advertisement, 3 headline, 4 image_caption, 5 masthead, 6 newspaper_header, 7 page_number, 8 photograph, 9 table.
Preprocessing and NMS follow AmericanStories src/run_img2txt_yolo_pipeline.py (letterbox to 1280x1280, pad 114,
RGB/255; yolov8 backend: conf 0.01, IoU 0.1, class-agnostic, max_det 2000).
Writes one row per detection: page_id, cls, label, score, x0,y0,x1,y1 (page fractions); prints CPU seconds per page.
"""
import csv, glob, os, sys, time
import numpy as np, onnxruntime as ort
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
NAMES = ['article', 'author', 'cartoon_or_advertisement', 'headline', 'image_caption', 'masthead',
         'newspaper_header', 'page_number', 'photograph', 'table']
S = 1280


def letterbox(img):
    w, h = img.size
    r = min(S / w, S / h)
    nw, nh = round(w * r), round(h * r)
    canvas = Image.new("RGB", (S, S), (114, 114, 114))
    dx, dy = (S - nw) / 2, (S - nh) / 2
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), (int(round(dx - 0.1)), int(round(dy - 0.1))))
    return canvas, r, int(round(dx - 0.1)), int(round(dy - 0.1))


def nms(boxes, scores, thr):
    order = scores.argsort()[::-1]; keep = []
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    while order.size:
        i = order[0]; keep.append(i)
        xx0 = np.maximum(boxes[i, 0], boxes[order[1:], 0]); yy0 = np.maximum(boxes[i, 1], boxes[order[1:], 1])
        xx1 = np.minimum(boxes[i, 2], boxes[order[1:], 2]); yy1 = np.minimum(boxes[i, 3], boxes[order[1:], 3])
        inter = np.clip(xx1 - xx0, 0, None) * np.clip(yy1 - yy0, 0, None)
        iou = inter / (area[i] + area[order[1:]] - inter + 1e-9)
        order = order[1:][iou <= thr]
    return keep


def main():
    model, pages, out = sys.argv[1:4]
    th = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    so = ort.SessionOptions(); so.intra_op_num_threads = th
    sess = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
    rows, times = [], []
    for p in sorted(glob.glob(os.path.join(pages, "*.jpg"))):
        pid = os.path.basename(p)[:-4]
        img = Image.open(p).convert("RGB"); W, H = img.size
        lb, r, dx, dy = letterbox(img)
        x = np.asarray(lb, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        t0 = time.process_time(); w0 = time.time()
        y = sess.run(None, {"images": x})[0][0].T        # (33600, 14)
        t1 = time.process_time() - t0; wall = time.time() - w0
        cls_scores = y[:, 4:]; cls = cls_scores.argmax(1); conf = cls_scores.max(1)
        m = conf > 0.01
        b = y[m, :4]; conf, cls = conf[m], cls[m]
        xyxy = np.stack([b[:, 0] - b[:, 2] / 2, b[:, 1] - b[:, 3] / 2, b[:, 0] + b[:, 2] / 2, b[:, 1] + b[:, 3] / 2], 1)
        keep = nms(xyxy, conf, 0.1)[:2000]
        for k in keep:
            x0, y0, x1, y1 = xyxy[k]
            fx = lambda v: float(np.clip((v - dx) / r / W, 0, 1)); fy = lambda v: float(np.clip((v - dy) / r / H, 0, 1))
            rows.append(dict(page_id=pid, cls=int(cls[k]), label=NAMES[cls[k]], score=round(float(conf[k]), 4),
                             x0=round(fx(x0), 4), y0=round(fy(y0), 4), x1=round(fx(x1), 4), y1=round(fy(y1), 4)))
        times.append((t1, wall))
        print(pid, f"cpu {t1:.1f}s wall {wall:.1f}s", sum(1 for r_ in rows if r_['page_id'] == pid and r_['cls'] == 2), "ad dets", flush=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    ct = np.array(times)
    print(f"pages {len(ct)}; mean CPU-s/page (inference only) {ct[:,0].mean():.2f}; mean wall {ct[:,1].mean():.2f} with {th} threads")


main()
