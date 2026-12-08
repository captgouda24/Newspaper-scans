#!/usr/bin/env python3
"""Transcription crops for one pre-1900 Dun Reference Book image (one printed page per image, scanned from the book).

scripts/dun/crops.py assumes a 1900-24 two-page microfilm spread. Pre-1900 LoC images are single pages with black
borders and torn edges, so here the column edges and the text box come from the LoC OCR word boxes (scaled to the IIIF image by its info.json) (the compact copy
written by fetch_alto_lines.py, via town_index.compact_geometry); no image request is needed to find them. Each column
is cut into 3 overlapping vertical segments and fetched at full resolution through scripts/loc_rate.py.

Output names follow crops.py, with every crop on side L, so read_images.py, build_rows.py and assign_towns.py work
unchanged: <outdir>/<vol>_<img>_L_c{1..n}_s{1..3}.jpg and <vol>_<img>_crops.json (full-resolution IIIF region each).

  python3 scripts/dun_near/crops_single.py VOL IMG OUTDIR --lines LINES_DIR [--ncol 5]
"""
import argparse, gzip, io, json, sys
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE)); sys.path.insert(0, str(HERE.parent / "dun_geo"))
import loc  # noqa: E402
import town_index as T  # noqa: E402


def text_box(d, edges):
    """Top and bottom of the listing: the 2nd and 98th percentile of word tops inside the columns, minus the running
    head (the first line band at the top of the page)."""
    import numpy as np
    H = d["H"]
    ys = [w[1] for ln in d["lines"] for w in ln[4] if w[4].strip() and edges[0] <= w[0] <= edges[-1]
          and H * 0.04 < w[1] < H * 0.98]
    ys = np.array(sorted(ys))
    top, bot = np.percentile(ys, 0.5), np.percentile(ys, 99.7)
    hs = [w[3] for ln in d["lines"] for w in ln[4] if w[4].strip()]
    lh = float(np.median(hs)) if hs else 20
    return max(0, int(top - 1.5 * lh)), min(H, int(bot + 2.5 * lh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vol"); ap.add_argument("img", type=int); ap.add_argument("outdir")
    ap.add_argument("--lines", required=True, help="fetch_alto_lines.py output dir")
    ap.add_argument("--ncol", type=int, default=None)
    a = ap.parse_args()
    out = Path(a.outdir); out.mkdir(parents=True, exist_ok=True)
    d = json.load(gzip.open(Path(a.lines) / a.vol / f"{a.img:04d}.json.gz", "rt"))
    geo = T.compact_geometry(d, a.ncol)
    if "L" not in geo:
        print(a.vol, a.img, "no columns found"); json.dump([], open(out / f"{a.vol}_{a.img:04d}_crops.json", "w")); return
    e = list(geo["L"]); n = len(e) - 1
    # the outer columns' narrow credit strips can be dropped as "too narrow" by compact_geometry: stretch the outer
    # edges to the furthest words on the page (ignoring the 0.5% most extreme, i.e. specks and border noise)
    import numpy as np
    xs = [(w[0], w[0] + w[2]) for ln in d["lines"] for w in ln[4] if w[4].strip() and d["H"] * .06 < w[1] < d["H"] * .97]
    if xs:
        e[0] = min(e[0], float(np.percentile([x[0] for x in xs], 0.5)))
        e[-1] = max(e[-1], float(np.percentile([x[1] for x in xs], 99.5)))
    top, bot = text_box(d, e)
    base = loc.IIIF.format(id=a.vol, img=a.img)
    # the LoC OCR is not in the IIIF image's pixels (pre-1900 ALTO is at 75% of full size): scale by info.json
    info = loc.get(base + "/info.json", out / f"{a.vol}_{a.img:04d}_info.json")
    if not info:
        sys.exit("info.json fetch failed")
    inf = json.load(open(info)); k = inf["width"] / d["W"]
    e = [x * k for x in e]; top, bot = int(top * k), int(bot * k); W, H = inf["width"], inf["height"]
    meta, sh = [], (bot - top) / 3
    for c in range(n):
        cw = e[c + 1] - e[c]
        x0, x1 = max(0, int(e[c] - 0.06 * cw)), min(W, int(e[c + 1] + 0.06 * cw))
        for s in range(3):
            y0, y1 = max(0, int(top + s * sh - 0.04 * sh)), min(H, int(top + (s + 1) * sh + 0.04 * sh))
            name = f"{a.vol}_{a.img:04d}_L_c{c + 1}_s{s + 1}.jpg"
            u = f"{base}/{x0},{y0},{x1 - x0},{y1 - y0}/full/0/default.jpg"
            raw = out / (name + ".raw")
            if not (out / name).exists():
                if not loc.get(u, raw):
                    sys.exit(f"crop fetch failed: {u}")
                Image.open(raw).convert("L").save(out / name, quality=90); raw.unlink()
            meta.append(dict(file=name, side="L", column=c + 1, segment=s + 1, iiif_full_res=u))
    json.dump(meta, open(out / f"{a.vol}_{a.img:04d}_crops.json", "w"), indent=1)
    print(a.vol, a.img, f"{n} columns, {len(meta)} crops ->", out)


if __name__ == "__main__":
    main()
