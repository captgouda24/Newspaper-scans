#!/usr/bin/env python3
"""Second reader for Dun rating codes: a small image classifier, trained on our own transcriptions, reads the
capital and credit code of every firm line and lists the lines where it disagrees with the worker.

Run it after build_rows.py, from the repo root:
    python3 scripts/dun/rating_check.py <W>
<W> is the task folder: crop transcriptions <W>/*_c?_s?.txt and their crops <W>/crops/*.jpg.
It writes <W>/rating_check.txt and prints one summary line. Each listed line is a likely misreading: send it to a
fix worker exactly like a HARD ERROR (crop file, line, both readings). The worker decides from the image; never change
a rating just because the reader says so.

Needs numpy, pillow, pytesseract and the tesseract binary (apt-get install -y tesseract-ocr). No GPU, no torch.
Model: data/dun/rating_reader.npz (trained by scripts/dun/rating_train.py; see notes/efficiency.md §28).
Lines the reader can't place on the image are counted as "not checked"; they are not errors.
"""
import argparse, difflib, glob, os, re, sys
os.environ.setdefault('OMP_THREAD_LIMIT', '1')  # tesseract's own threads thrash badly when several run at once (13 min vs 1.6 s per crop)
import numpy as np
from PIL import Image, ImageOps

CAPS = ['', 'AA', 'A+', 'A', 'B+', 'B', 'C+', 'C', 'D+', 'D', 'E', 'F', 'G', 'H', 'J', 'K', 'L', 'M']
CREDS = ['', 'A1', '1', '1½', '2', '2½', '3', '3½', '4']
HH, WW = 24, 160
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------- line finding (shared with rating_train.py) ----------
def rule_x(g):
    """x of the column rule at the right of a crop, or the crop width if there is none. A rule is a column whose dark
    pixels form a long unbroken vertical run; digits in the credit column only make runs about one glyph high."""
    H, W = g.shape; lo = int(W * .86); dark = g[:, lo:] < 110; best, bx = 0, None
    for x in range(dark.shape[1]):
        col = dark[:, x]; run = m = 0
        for v in col:
            run = run + 1 if v else 0; m = max(m, run)
        if m > best: best, bx = m, lo + x
    return bx if bx is not None and best >= max(60, H * .15) else W


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def read_txt(t):
    F = []
    for n, l in enumerate(open(t, encoding='utf-8'), 1):
        p = l.rstrip('\n').split('|')
        if p[0] == 'F' and len(p) >= 6: F.append(dict(line=n, firm=p[2], cap=p[4].strip(), cred=p[5].strip()))
    return F


def line_strips(img_path, F):
    """Find each firm line of F on the crop; return {index in F: rating-strip image}."""
    import pytesseract
    im = ImageOps.grayscale(Image.open(img_path)); g = np.asarray(im); H, W = g.shape; rx = rule_x(g)
    ink = (g < 130); prof = ink[:, int(W * .05):int(W * .9)].mean(axis=1); on = prof > .03
    bands = []; st = None
    for y, v in enumerate(list(on) + [False]):
        if v and st is None: st = y
        if not v and st is not None:
            if y - st >= 8: bands.append([st, y])
            st = None
    if not bands: return {}
    med = float(np.median([b[1] - b[0] for b in bands])); sb = []
    for y0, y1 in bands:
        k = max(1, int(round((y1 - y0) / med)))
        for q in range(k): sb.append([y0 + (y1 - y0) * q // k, y0 + (y1 - y0) * (q + 1) // k])
    d = pytesseract.image_to_data(im, config='--psm 6', output_type=pytesseract.Output.DICT); L = {}
    for i, w in enumerate(d['text']):
        if w.strip():
            L.setdefault((d['block_num'][i], d['par_num'][i], d['line_num'][i]), []).append((d['left'][i], d['top'][i], d['top'][i] + d['height'][i], w))
    tl = [(min(x[1] for x in v), max(x[2] for x in v), ' '.join(x[3] for x in sorted(v))) for v in L.values()]
    lines = []
    for y0, y1 in sb:
        best = max(tl, key=lambda z: min(y1, z[1]) - max(y0, z[0]), default=None)
        lines.append((y0, y1, best[2] if best and min(y1, best[1]) - max(y0, best[0]) > (y1 - y0) * .4 else ''))
    a = [norm(f['firm'])[:30] for f in F]; b = [norm(re.sub(r'^\W*\w?\s', '', z[2])) for z in lines]
    n, m = len(a), len(b); S = np.zeros((n + 1, m + 1)); bt = {}
    # compare each firm name with the same number of letters at the start of the OCR line (the rest is trade and dots)
    sim = [[difflib.SequenceMatcher(None, a[i], b[j][:len(a[i])]).ratio() for j in range(m)] for i in range(n)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            S[i, j], bt[i, j] = max((S[i - 1, j - 1] + (sim[i - 1][j - 1] if sim[i - 1][j - 1] > .5 else -1), 'd'), (S[i - 1, j], 'u'), (S[i, j - 1], 'l'))
    i, j, pairs = n, m, {}
    while i > 0 and j > 0:
        mv = bt[i, j]
        if mv == 'd':
            if sim[i - 1][j - 1] >= .75: pairs[i - 1] = j - 1   # only lines placed with confidence are checked
            i, j = i - 1, j - 1
        elif mv == 'u': i -= 1
        else: j -= 1
    taken = set(pairs.values()); zx0 = int(W * .80); out = {}
    def ink(jj):
        y0, y1, _ = lines[jj]; z = g[y0:y1, zx0:max(zx0 + 1, rx - 3)]
        return float((z < 120).mean()) if z.size else 0.
    for fi, jj in pairs.items():
        # a wrapped entry prints its rating at the end of its last line: if this line has no rating ink and the next
        # line belongs to no other firm, take the rating from the next line
        k = jj
        while ink(k) < .03 and k + 1 < len(lines) and (k + 1) not in taken and ink(k + 1) >= .03 and k - jj < 2:
            k += 1
        y0, y1, _ = lines[k]
        out[fi] = im.crop((int(W * .78), max(0, y0 - 2), rx - 3, min(H, y1 + 2)))
    return out


def prep(strip):
    w, h = strip.size; im = strip.resize((max(8, int(w * HH / h)), HH))
    a = np.full((HH, WW), 255, np.uint8); x = np.asarray(im)[:, -WW:]; a[:, WW - x.shape[1]:] = x
    return (255 - a.astype(np.float32)) / 255.


# ---------- numpy inference for the CNN in rating_train.py ----------
def _conv(x, w, b):
    xp = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
    win = np.lib.stride_tricks.sliding_window_view(xp, (3, 3), axis=(2, 3))  # N,C,H,W,3,3
    return np.einsum('nchwij,ocij->nohw', win, w, optimize=True) + b[None, :, None, None]


def _pool(x):
    N, C, H, W = x.shape; return x[:, :, :H // 2 * 2, :W // 2 * 2].reshape(N, C, H // 2, 2, W // 2, 2).max(axis=(3, 5))


def forward(P, X):
    h = X[:, None]
    for k in ('c0', 'c1', 'c2'):
        h = _pool(np.maximum(_conv(h, P[k + '.w'], P[k + '.b']), 0))
    h = h.reshape(len(h), -1)
    h = np.maximum(h @ P['fc.w'].T + P['fc.b'], 0)
    za = h @ P['a.w'].T + P['a.b']; zb = h @ P['b.w'].T + P['b.b']
    sm = lambda z: (lambda e: e / e.sum(1, keepdims=True))(np.exp(z - z.max(1, keepdims=True)))
    return sm(za), sm(zb)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('W'); ap.add_argument('--model', default=os.path.join(R, 'data/dun/rating_reader.npz'))
    ap.add_argument('--min-conf', type=float, default=None, help='list a disagreement only if the reader is at least this sure (default: from the model file)')
    a = ap.parse_args()
    P = dict(np.load(a.model)); th = a.min_conf if a.min_conf is not None else float(P.get('min_conf', .9))
    txts = sorted(glob.glob(os.path.join(a.W, '*_c?_s?.txt'))); rep = []; checked = total = 0
    for t in txts:
        base = os.path.basename(t)[:-4]; img = os.path.join(a.W, 'crops', base + '.jpg')
        F = read_txt(t); total += len(F)
        if not F or not os.path.exists(img): continue
        S = line_strips(img, F)
        if not S: continue
        idx = sorted(S); pa, pb = forward(P, np.stack([prep(S[i]) for i in idx]))
        for k, i in enumerate(idx):
            checked += 1; f = F[i]; cap, cred = CAPS[pa[k].argmax()], CREDS[pb[k].argmax()]; conf = float(pa[k].max() * pb[k].max())
            if (cap, cred) != (f['cap'], f['cred']) and conf >= th:
                rep.append(f"{base}.txt:{f['line']}: {f['firm']} | worker: {f['cap']} {f['cred']} | reader: {cap} {cred} (sure {conf:.2f})")
    head = f"rating check: {total} firm lines, {checked} checked by the reader, {total - checked} not checked, {len(rep)} disagreements (reader sure >= {th})"
    open(os.path.join(a.W, 'rating_check.txt'), 'w', encoding='utf-8').write(head + '\n' + '\n'.join(rep) + ('\n' if rep else ''))
    print(head)
    for r in rep[:20]: print('  ' + r)
    if len(rep) > 20: print(f'  ... {len(rep) - 20} more in rating_check.txt')


if __name__ == '__main__':
    main()
