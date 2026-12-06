"""T2: Tesseract as a second reader of Dun rating columns.
python3 -I dun_ocr_ratings.py CROPS_DIR MODEL_TXT_DIR [MODEL_TXT_DIR2 ...]
For each crop: crop the rating strip (right of the name/trade text, left of the column rule), OCR it line by line,
normalise to 'CAP CRED' strings, align with the model's F lines (difflib) and count agreement.
Prints per-dir totals; writes nothing else."""
import sys, glob, os, re, difflib
from PIL import Image, ImageOps
import numpy as np, pytesseract

def strip_box(im):
    g = np.asarray(ImageOps.grayscale(im), dtype=float)
    H, W = g.shape
    dark = (g < 110).mean(axis=0)
    # column rule: a narrow, very dark vertical run in the right 12%
    lo = int(W * 0.88)
    rule = lo + int(np.argmax(dark[lo:])) if dark[lo:].max() > 0.35 else W
    return int(W * 0.80), rule - 4

def norm_cred(t):
    t = t.replace('l', '1').replace('I', '1')
    m = re.match(r'^([1-4])(.*)$', t)
    if not m: return None
    d, rest = m.groups()
    return d + ('½' if rest else '')

def ocr_lines(path):
    im = Image.open(path)
    x0, x1 = strip_box(im)
    if os.environ.get('FULL'): x0 = 0
    s = im.crop((x0, 0, x1, im.height)).resize(((x1 - x0) * 2, im.height * 2), Image.LANCZOS)
    s = ImageOps.grayscale(s)
    d = pytesseract.image_to_data(s, config='--psm 6', output_type=pytesseract.Output.DICT)
    lines = {}
    for i, w in enumerate(d['text']):
        w = w.strip()
        if not w: continue
        lines.setdefault((d['block_num'][i], d['par_num'][i], d['line_num'][i]), []).append((d['left'][i], w))
    out = []
    for k in sorted(lines, key=lambda k: min(d['top'][i] for i in range(len(d['text'])) if (d['block_num'][i], d['par_num'][i], d['line_num'][i]) == k)):
        toks = [w for _, w in sorted(lines[k])]
        if os.environ.get('FULL'): toks = toks[-3:]
        cap = cred = ''
        for t in toks:
            t2 = t.replace('0', 'C').replace('8', 'B') if not cap and re.match(r'^[A-M08][+]?$', t) else t
            if not cap and re.match(r'^(AA|[A-HJ-M][+]?)$', t2): cap = t2; continue
            c = norm_cred(t)
            if c and not cred: cred = c
        if cap or cred: out.append(f'{cap} {cred}'.strip())
    return out

def model_lines(txt):
    out = []
    for l in open(txt):
        p = l.rstrip('\n').split('|')
        if p[0] == 'F' and len(p) >= 6 and (p[4] or p[5]):
            out.append(f'{p[4]} {p[5]}'.strip())
    return out

crops = sys.argv[1]
for md in sys.argv[2:]:
    tot = agree = 0; dis = []
    for txt in sorted(glob.glob(os.path.join(md, '*.txt'))):
        img = os.path.join(crops, os.path.basename(txt)[:-4] + '.jpg')
        if not os.path.exists(img): continue
        m = model_lines(txt); o = ocr_lines(img)
        sm = difflib.SequenceMatcher(None, m, o, autojunk=False)
        ok = sum(b.size for b in sm.get_matching_blocks())
        tot += len(m); agree += ok
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != 'equal': dis.append((os.path.basename(txt), m[i1:i2], o[j1:j2]))
    print(f'{md}: model rating lines {tot}, OCR agrees {agree} ({agree/max(tot,1):.1%}), flagged {tot-agree}')
    for x in dis[:400]: print('  ', x)
