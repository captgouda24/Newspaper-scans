"""Shared image helpers for the M1490 pilot: gutter detection and half-page crops."""
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def gutter_x(im):
    """x of the binding gutter of a two-page spread (full-res coords).

    The gutter shows as a near-continuous vertical dark line; pick the column (40-64% of width, at 2000 px
    working width) with the largest share of dark pixels over the middle 70% of rows. Falls back to 52%."""
    w, h = im.size
    W = 2000
    s = W / w
    sm = np.asarray(im.convert("L").resize((W, max(1, int(h * s)))), dtype=np.uint8)
    hh = sm.shape[0]
    dark = (sm[int(hh * 0.15):int(hh * 0.85)] < 140).mean(axis=0)
    dark = np.maximum.reduce([dark, np.roll(dark, 1), np.roll(dark, -1)])
    lo, hi = int(W * 0.40), int(W * 0.64)
    x = lo + int(np.argmax(dark[lo:hi]))
    if dark[x] < 0.35:
        return int(w * 0.52)
    return int(x / s)


def halves(im, gx=None):
    gx = gutter_x(im) if gx is None else gx
    w, h = im.size
    return gx, im.crop((0, 0, gx, h)), im.crop((gx, 0, w, h))


def shrink(im, longside):
    im = im.copy()
    im.thumbnail((longside, longside), Image.LANCZOS)
    return im


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def detect_multiscale(jobs, im):
    """Run face detection jobs [(detector, (x0, y0, x1, y1), long_side), ...] on a greyscale PIL image and merge
    the boxes (NMS, IoU>0.3). Microfilm halftone noise makes RetinaFace miss some faces at one scale but not
    another (on a 1920 roll ~5% of photos were missed at a single 2048 px scale), so several crops/scales are tried.
    Returns list of (bbox in im coords, score)."""
    import cv2
    found = []
    for det, box, L in jobs:
        sub = im.crop(box)
        sm = sub.copy()
        sm.thumbnail((L, L))
        sc = sub.size[0] / sm.size[0]
        arr = cv2.cvtColor(np.asarray(sm.convert("RGB")), cv2.COLOR_RGB2BGR)
        for fc in det.get(arr):
            b = [box[0] + float(v) * sc if i % 2 == 0 else box[1] + float(v) * sc for i, v in enumerate(fc.bbox)]
            found.append((b, float(fc.det_score)))
    found.sort(key=lambda t: -t[1])
    keep = []
    for b, s in found:
        if all(iou(b, k[0]) <= 0.3 for k in keep):
            keep.append((b, s))
    return keep
