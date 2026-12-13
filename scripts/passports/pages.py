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
