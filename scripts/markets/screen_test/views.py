"""Low-resolution views of a page for screening tests: the page stitched from its native-resolution tiles (as fetched
by scripts/ads/fetch_page_tiles.py) at a reduced width, cut into a 2x2 grid of overlapping quarter-page views.

  python3 -I scripts/markets/screen_test/views.py PAGES_DIR [--width 2300] [--overlap 0.06]
     -> PAGES_DIR/<page_id>/q_r<R>c<C>.jpg (4 views, each about 1200 x 1650 px) and stitched_<width>.png (grayscale,
        reused by tess_screen.py)

The overview.jpg already in each page folder is the fifth view. Image cost for a model is about (w*h)/750 tokens,
capped near 1,600 per image, so 5 views are about 8,000 tokens a page, against about 21,000 for overview + 12 tiles.
"""
import argparse, json, os, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def stitch(page_dir, width):
    tj = json.load(open(os.path.join(page_dir, "tiles.json")))
    W, H = tj["native_size"]
    s = width / W
    page = Image.new("L", (width, int(H * s)), 255)
    for t in tj["tiles"]:
        x0, y0, x1, y1 = t["box"]
        im = Image.open(os.path.join(page_dir, t["file"])).convert("L")
        w, h = max(1, int((x1 - x0) * W * s)), max(1, int((y1 - y0) * H * s))
        page.paste(im.resize((w, h), Image.LANCZOS), (int(x0 * W * s), int(y0 * H * s)))
    return page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages"); ap.add_argument("--width", type=int, default=2300); ap.add_argument("--overlap", type=float, default=0.06)
    a = ap.parse_args()
    n = 0
    for pid in sorted(os.listdir(a.pages)):
        d = os.path.join(a.pages, pid)
        if not os.path.isfile(os.path.join(d, "tiles.json")):
            continue
        st = os.path.join(d, f"stitched_{a.width}.png")
        page = Image.open(st) if os.path.exists(st) else stitch(d, a.width)
        if not os.path.exists(st):
            page.save(st, optimize=True)
        W, H = page.size
        for r in range(2):
            for c in range(2):
                x0 = max(0, int((c * 0.5 - a.overlap) * W)); x1 = min(W, int(((c + 1) * 0.5 + a.overlap) * W))
                y0 = max(0, int((r * 0.5 - a.overlap) * H)); y1 = min(H, int(((r + 1) * 0.5 + a.overlap) * H))
                page.crop((x0, y0, x1, y1)).save(os.path.join(d, f"q_r{r + 1}c{c + 1}.jpg"), quality=88)
        n += 1
    print(f"{a.pages}: views for {n} pages")


if __name__ == "__main__":
    main()
