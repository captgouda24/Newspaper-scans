#!/usr/bin/env python3
"""Cut each Dun crop into K shorter, overlapping pieces before reading, and join the pieces' text afterwards.
Usage: dun_split.py split <crops dir> <pieces dir> [K=2]     -> <pieces dir>/<crop>__0.jpg, <crop>__1.jpg, ...
       dun_split.py join  <pieces raw dir> <raw dir>         -> <raw dir>/<crop>.txt and <crop>.conf.json

Why: on a machine with slow memory the reader's speed depends on how much page it holds in mind per request. Two half
crops read about 1.5 times faster than one whole crop (README, "Speed on blazar").

split: each piece ends in a blank gap between two printed lines, and each later piece starts about eight printed lines
above the end of the one before it (OVERLAP of the crop height). The overlap matters for towns: a reader marks the start
of a city block reliably in the body of a piece but not in its first two or three lines, so every part of the crop has to
be in the body of some piece.
join: the firm lines at the top of a later piece are matched by name with the last firm lines of the text so far, and
everything in the later piece up to the last matched line is dropped (the earlier piece's reading of the shared lines is
kept, with its town lines). If nothing matches, the pieces are simply put end to end and the unnamed town line at the
top of the later piece (T|?|||||cont) is dropped. A "no listings" piece is kept only when every piece says so."""
import difflib, json, re, sys
from pathlib import Path

PIECE = re.compile(r"^(.*_c\d_s\d)__(\d+)$")
OVERLAP = 0.11          # share of the crop height that two neighbouring pieces have in common
LOOK = 18               # firm lines at the end of one piece / start of the next that are compared when joining


def _profile(im):
    import numpy as np
    g = 255 - np.asarray(im.convert("L"), dtype=np.float32)
    return np.convolve(g.mean(1), np.ones(3) / 3, mode="same")          # mean ink per row


def _gap_near(prof, c, win):
    """The row nearest c (within win) that lies in a blank gap between printed lines; else the lightest row there."""
    import numpy as np
    H = len(prof); lo, mid = float(np.percentile(prof, 5)), float(np.median(prof)); thr = lo + 0.3 * (mid - lo)
    w0, w1 = max(1, c - win), min(H - 1, c + win); best = None; y = w0
    while y < w1:
        if prof[y] < thr:
            y0 = y
            while y < w1 and prof[y] < thr: y += 1
            m = (y0 + y) // 2
            if best is None or abs(m - c) < abs(best - c): best = m
        else: y += 1
    return best if best is not None else w0 + int(np.argmin(prof[w0:w1]))


def piece_ranges(im, k):
    """[(top, bottom)] for k pieces: piece i ends in a gap near the even split point, piece i+1 starts OVERLAP above it."""
    prof = _profile(im); H = im.height; win = int(H * 0.05); out = []; top = 0
    for i in range(1, k + 1):
        bot = H if i == k else _gap_near(prof, H * i // k, win)
        out.append((top, bot))
        if i < k: top = _gap_near(prof, max(0, bot - int(H * OVERLAP)), win // 2)
    return out


def split_dir(crops, dst, k=2, glob="*_c?_s?.jpg"):
    from PIL import Image
    crops, dst = Path(crops), Path(dst); dst.mkdir(parents=True, exist_ok=True); n = 0
    for f in sorted(crops.rglob(glob)):
        if not re.search(r"_c\d_s\d$", f.stem): continue
        im = Image.open(f).convert("RGB")
        for i, (a, b) in enumerate(piece_ranges(im, k)): im.crop((0, a, im.width, b)).save(dst / f"{f.stem}__{i}.jpg", quality=93)
        n += 1
    return n


def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _lines(f):
    cf = f.with_suffix(".conf.json"); C = json.load(open(cf)) if cf.exists() else []
    return [(l.rstrip(), C[i] if i < len(C) else None) for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")) if l.strip()]


def _name(l): return norm((l.split("|") + [""] * 3)[2])


def join_two(P0, P1, stats=None):
    """Text so far (P0) + the next piece (P1), both lists of (line, conf). Drops from P1 what P0 already holds."""
    f0 = [i for i, (l, _) in enumerate(P0) if l.startswith("F|")][-LOOK:]; f1 = [i for i, (l, _) in enumerate(P1) if l.startswith("F|")][:LOOK]
    n0 = [_name(P0[i][0]) for i in f0]; n1 = [_name(P1[i][0]) for i in f1]
    blocks = [b for b in difflib.SequenceMatcher(None, n0, n1, autojunk=False).get_matching_blocks() if b.size]
    # the shared lines are the end of P0 and the start of P1; a line or two may be missing from either reading
    best = None
    for b in blocks:
        tail0 = len(n0) - (b.a + b.size)                # firm lines P0 still has after this block
        if tail0 <= 3 and (best is None or b.b + b.size > best): best = b.b + b.size
    if best:
        if stats is not None: stats["joined_on_overlap"] += 1
        return P0 + P1[f1[best - 1] + 1:]
    if stats is not None: stats["joined_end_to_end"] += 1
    if P0 and P1 and P1[0][0].startswith("T|?|") and P1[0][0].endswith("|cont"): P1 = P1[1:]
    return P0 + P1


def join_dir(src, dst):
    import collections
    src, dst = Path(src), Path(dst); dst.mkdir(parents=True, exist_ok=True); groups = {}; stats = collections.Counter()
    for f in src.rglob("*__*.txt"):
        m = PIECE.match(f.stem)
        if m: groups.setdefault(m.group(1), []).append((int(m.group(2)), f))
    nol = lambda L: bool(L) and not any(l.startswith("F|") for l, _ in L) and any("no listing" in l.lower() for l, _ in L)
    for name, parts in sorted(groups.items()):
        pieces = [_lines(f) for _, f in sorted(parts)]; out = []
        if all(nol(L) or not L for L in pieces): out = next((L for L in pieces if L), [])
        else:
            for L in pieces:
                if nol(L) or not L: continue
                out = join_two(out, L, stats) if out else L
        (dst / f"{name}.txt").write_text("\n".join(l for l, _ in out) + ("\n" if out else ""), encoding="utf-8")
        (dst / f"{name}.conf.json").write_text(json.dumps([c for _, c in out]))
    stats["crops"] = len(groups)
    return dict(stats)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "split": print(split_dir(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 2), "crops cut")
    elif len(sys.argv) == 4 and sys.argv[1] == "join": print(json.dumps(join_dir(sys.argv[2], sys.argv[3])))
    else: sys.exit(__doc__)
