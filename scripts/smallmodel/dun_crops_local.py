#!/usr/bin/env python3
"""The same crops as scripts/dun/crops.py, from ONE download per spread instead of 31.
Usage: dun_crops_local.py <loc_id e.g. jan1910v167p1> <image number> <outdir> [--keep-jp2 DIR] [--from-jp2 FILE]
       dun_crops_local.py --tasks tasks.tsv <out root> [--jobs 4]      (lines: loc_id <tab> image; crops go to <out root>/<loc_id>_<img4>/)

crops.py asks the Library of Congress image server for the spread at half size and then for each of the 30 crops, 2 to 12
seconds apiece. This script fetches the spread's archive file once (a static JPEG 2000 file, about 4 MB, under a second),
decodes it here, finds the two pages and their columns with the same rules as crops.py, and cuts the crops locally at full
resolution. File names and <id>_<img>_crops.json are the same as crops.py's (the json keeps the image-server address of
each crop, so anything that needs it still works). crops.py is the project's fixed script and is not changed; the layout
rules below are copied from it and must be kept in step with it.
Needs Pillow with JPEG 2000 support and numpy. Only tile.loc.gov is contacted."""
import os
import io, json, sys, time, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
UA = {"User-Agent": "dun-crops/0.1"}


def _get(u, deadline):
    """The whole body, or an error if it has not arrived within `deadline` seconds (the server sometimes stalls mid-file)."""
    t0 = time.time(); buf = bytearray()
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
        n = int(r.headers.get("Content-Length") or 0)
        while True:
            chunk = r.read(1 << 16)
            if not chunk: break
            buf += chunk
            if time.time() - t0 > deadline: raise TimeoutError("download stalled")
    if n and len(buf) < n: raise IOError("short read")
    return bytes(buf)


def fetch_jp2(ident, img, tries=3):
    """The spread's archive file; if that keeps failing, the same spread at full size from the image server (a JPEG)."""
    u = f"https://tile.loc.gov/storage-services/service/stb/stbdandb/{ident}/{img:04d}.jp2"
    alt = f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{ident}:{img:04d}/full/full/0/default.jpg"
    err = None
    for url, deadline, n in ((u, 40, tries), (alt, 180, tries)):
        for a in range(n):
            try: return _get(url, deadline)
            except Exception as e: err = e; time.sleep(2 * (a + 1))
    raise err


def _medfilt(p, k=9):
    pad = np.pad(p, k // 2, mode="edge"); return np.median(np.lib.stride_tricks.sliding_window_view(pad, k), axis=1)


def fit_columns(ink, top, bot, left, right):
    """Column boundaries from the page itself: for each of the three segments, the six x positions (in the coordinates
    of `ink`) that bound the five columns, or None when no convincing fit exists (the caller then divides the text box
    into five equal parts, as crops.py does). The text box is often too wide (a shadow at the page edge, a sliver of the
    facing page), and five equal parts then drift into the neighbouring columns: about one disagreement in eight in the
    1905 and 1910 run came from a strip that had lost its ratings that way. A comb of six lines with one spacing is
    slid over each segment's ink profile; a good position has little ink on the lines (the gutters), text between
    them, and dense ink just right of each line (firm names start flush left)."""
    cw0 = (right - left) / 5; sh = (bot - top) / 3; profs = []
    for s in range(3):
        p = _medfilt(ink[int(top + s * sh):int(top + (s + 1) * sh)].mean(0), 9)          # drops a thin printed rule
        profs.append(np.concatenate([[0], np.cumsum(p)]))
    def mean(c, a, b):
        a = min(max(0, int(a)), len(c) - 1); b = min(max(a, int(b)), len(c) - 1); return (c[b] - c[a]) / max(1, b - a)
    def score(c, o, d):
        return (sum(mean(c, o + k * d + 8, o + (k + 1) * d - 8) for k in range(5)) - 3 * sum(mean(c, o + k * d - 5, o + k * d + 5) for k in range(6))
                + 1.5 * sum(mean(c, o + k * d + 6, o + k * d + 45) for k in range(5)))
    best = None
    for d in np.arange(0.72 * cw0, 1.06 * cw0, 1.0):
        tot = 0; offs = []
        for c in profs:
            os_ = np.arange(left - 0.15 * cw0, right - 5 * d + 0.15 * cw0 + 1, 2.0)
            if not len(os_): tot = None; break
            sc = [score(c, o, d) for o in os_]; j = int(np.argmax(sc)); tot += sc[j]; offs.append(os_[j])
        if tot is not None and (best is None or tot > best[0]): best = (tot, d, offs)
    if best is None: return None
    _, d, offs = best; out = []
    for c, o in zip(profs, offs):
        cols = [mean(c, o + k * d + 8, o + (k + 1) * d - 8) for k in range(5)]; gut = [mean(c, o + k * d - 5, o + k * d + 5) for k in range(1, 5)]
        if min(cols) < 0.35 * np.median(cols) or max(gut) > 0.8 * np.median(cols): return None    # a column with no text, or lines on text
        out.append([o + k * d for k in range(6)])
    if max(abs(a - b) for a, b in zip(out[0], out[2])) > 0.12 * d: return None                    # more skew than a page has
    return out


def make_crops(ident, img, out, jp2_bytes=None, keep=None, quiet=False):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    data = jp2_bytes or fetch_jp2(ident, img)
    if keep: Path(keep).mkdir(parents=True, exist_ok=True); (Path(keep) / f"{ident}_{img:04d}.jp2").write_bytes(data)
    full = Image.open(io.BytesIO(data)).convert("L")
    im = full.resize((full.width // 2, full.height // 2), Image.BOX)        # crops.py works on the spread at 50%
    base = f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{ident}:{img:04d}"
    a = np.asarray(im).astype(float); H, W = a.shape
    _mid = a[int(H * .15):int(H * .85), int(W * .05):int(W * .95)]
    _paper = np.percentile(_mid, 50); _dark = np.percentile(_mid, 2)
    INK = _paper - 0.45 * (_paper - _dark)
    ink = (a < INK)
    def span(mask_1d, thr):
        idx = np.where(mask_1d > thr)[0]; return (int(idx[0]), int(idx[-1])) if len(idx) else None
    meta = []
    for side, (x0, x1) in (("L", (0, W // 2)), ("R", (W // 2, W))):
        blur = np.asarray(im.crop((x0, 0, x1, H)).filter(ImageFilter.BoxBlur(40))).astype(float)
        paper = blur > 0.6 * _paper
        pr = span(paper.mean(1), 0.5); pc = span(paper.mean(0), 0.5)
        if not pr or not pc: continue
        sub = ink[:, x0:x1].copy(); sub[~paper] = False
        m = 30; sub[:pr[0] + m] = False; sub[pr[1] - m:] = False; sub[:, :pc[0] + m] = False; sub[:, pc[1] - m:] = False
        rows = np.convolve(sub.mean(1), np.ones(25) / 25, "same"); cols = np.convolve(sub.mean(0), np.ones(25) / 25, "same")
        ys = span(rows, 0.04)
        # The ink of each pixel column is counted over the text rows only: on a state's last page the listing fills a
        # fifth of the page, and over the whole height no column reached the threshold, so the page got no crops (the
        # end of New York in January 1913, image 545 R; found 2026-12-12).
        if ys: cols = np.convolve(sub[ys[0]:ys[1] + 1].mean(0), np.ones(25) / 25, "same")
        on = cols > 0.04; runs = []; st = None
        for x, v in enumerate(list(on) + [False]):
            if v and st is None: st = x
            if not v and st is not None: runs.append((st, x - 1)); st = None
        merged = []
        for r in runs:
            if merged and r[0] - merged[-1][1] < 70: merged[-1] = (merged[-1][0], r[1])
            else: merged.append(r)
        runs = [r for r in merged if r[1] - r[0] >= 80]
        xs = (runs[0][0], runs[-1][1]) if runs else None
        if not ys or not xs: continue
        top, bot = ys; left, right = xs[0] + x0, xs[1] + x0
        if not quiet: print(side, "text box (50% px):", left, top, right, bot, "ink<", int(INK))
        # A listing shorter than 8% of the page height is not cut (until 2026-12-12: 40%, which dropped the last page of
        # New York and the page of Hawaii in January 1920, images 131 L of part 2 and 198 L of part 1).
        if (right - left) < 0.25 * W or (bot - top) < 0.08 * H: continue
        cw = (right - left) / 5; sh = (bot - top) / 3
        fit = None if os.environ.get("DUN_EQUAL_COLUMNS") else fit_columns(sub, top, bot, xs[0], xs[1])
        if not quiet: print(side, "columns:", "fitted to the gutters, width %d" % round(fit[1][1] - fit[1][0]) if fit else "five equal parts")
        for c in range(5):
            for s in range(3):
                if fit: cw_ = fit[s][1] - fit[s][0]; cx0 = int(x0 + fit[s][c] - 0.06 * cw_); cx1 = int(x0 + fit[s][c + 1] + 0.06 * cw_)
                else: cx0 = int(left + c * cw - 0.06 * cw); cx1 = int(left + (c + 1) * cw + 0.06 * cw)
                sy0 = int(top + s * sh - 0.04 * sh); sy1 = int(top + (s + 1) * sh + 0.04 * sh)
                cx0c, cx1c, sy0c, sy1c = max(cx0, 0), min(cx1, W), max(sy0, 0), min(sy1, H)
                name = f"{ident}_{img:04d}_{side}_c{c+1}_s{s+1}.jpg"
                full.crop((2 * cx0c, 2 * sy0c, 2 * cx1c, 2 * sy1c)).save(out / name, quality=90)
                meta.append(dict(file=name, side=side, column=c + 1, segment=s + 1, cut="fitted" if fit else "equal",
                                 box=[2 * cx0c, 2 * sy0c, 2 * (cx1c - cx0c), 2 * (sy1c - sy0c)],
                                 iiif_full_res=f"{base}/{2*cx0c},{2*sy0c},{2*(cx1c-cx0c)},{2*(sy1c-sy0c)}/full/0/default.jpg"))
    json.dump(meta, open(out / f"{ident}_{img:04d}_crops.json", "w"), indent=1)
    if not quiet: print(len(meta), "crops ->", out)
    return len(meta)


if __name__ == "__main__":
    A = sys.argv[1:]
    def opt(name):
        if name in A: i = A.index(name); v = A[i + 1]; del A[i:i + 2]; return v
    keep, src, tasks, jobs = opt("--keep-jp2"), opt("--from-jp2"), opt("--tasks"), int(opt("--jobs") or 4)
    if tasks:
        from concurrent.futures import ThreadPoolExecutor
        root = Path(A[0]); todo = [l.split() for l in open(tasks) if l.strip()]
        def one(t):
            ident, img = t[0], int(t[1]); d = root / f"{ident}_{img:04d}"
            if (d / f"{ident}_{img:04d}_crops.json").exists(): return 0
            try: return make_crops(ident, img, d, keep=keep, quiet=True)
            except Exception as e: print("FAILED", ident, img, repr(e)[:120], flush=True); return 0
        t0 = time.time()
        with ThreadPoolExecutor(jobs) as ex: n = sum(ex.map(one, todo))
        print(f"{len(todo)} spreads, {n} crops, {time.time() - t0:.0f} s")
    elif len(A) == 3: make_crops(A[0], int(A[1]), A[2], jp2_bytes=Path(src).read_bytes() if src else None, keep=keep)
    else: sys.exit(__doc__)
