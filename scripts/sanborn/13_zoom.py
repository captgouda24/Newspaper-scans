"""Zoomed crop of the ORIGINAL (unannotated) image for reading small labels.
Usage: python3 scripts/sanborn/13_zoom.py IMAGE x0 y0 x1 y1 OUT.jpg [--scale 3]   (coords in IMAGE pixels)"""
import sys, argparse
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
ap = argparse.ArgumentParser(); ap.add_argument("img"); [ap.add_argument(k, type=int) for k in ("x0", "y0", "x1", "y1")]; ap.add_argument("out"); ap.add_argument("--scale", type=float, default=3)
a = ap.parse_args(); c = Image.open(a.img).crop((a.x0, a.y0, a.x1, a.y1)); c.resize((int(c.width * a.scale), int(c.height * a.scale))).save(a.out, quality=90)
