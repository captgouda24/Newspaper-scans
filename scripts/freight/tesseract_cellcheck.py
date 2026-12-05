"""Independent machine read of a ruled distance-tariff page, used to check a
hand/vision transcription. Finds vertical rules and text rows, OCRs each cell
with Tesseract (digits only), and compares the integer part with the
transcription. Fractions (1/4, 1/2, 3/4) are not checked by this script; they
are checked by eye against a second scan.

Usage: python3 -I scripts/freight/tesseract_cellcheck.py IMAGE WIDE_TXT OUT_CSV Y0 Y1 X_RULES
  Y0,Y1: pixel range of the table body; X_RULES: comma-separated x of the
  vertical rules from the left edge of the distance column to the right edge.
Requires: tesseract binary, Pillow, numpy.
"""
import sys, csv, subprocess, tempfile, os, math
import numpy as np
from PIL import Image

img, wide, out, Y0, Y1, xr = sys.argv[1:7]
Y0, Y1 = int(Y0), int(Y1)
rules = [int(v) for v in xr.split(',')]
im = Image.open(img).convert('L')
a = np.array(im)
trans = []
for line in open(wide):
    if line.startswith('#') or not line.strip():
        continue
    v = line.split()
    trans.append((int(v[0]), [float(t) for t in v[1:]]))
# text rows from horizontal projection of the distance column
d = a[Y0:Y1, rules[0] + 10:rules[1] - 10] < 128
prof = d.mean(axis=1)
on = prof > 0.01
bands, start = [], None
for i, f in enumerate(on):
    if f and start is None:
        start = i
    if not f and start is not None:
        if i - start > 15:
            bands.append((Y0 + start, Y0 + i))
        start = None
if start is not None:
    bands.append((Y0 + start, Y1))
print('rows found', len(bands), 'expected', len(trans))
assert len(bands) == len(trans), 'row detection failed'

def prep(cell):
    # upscale, binarize, pad: Tesseract does poorly on small bold digits
    c = cell.resize((cell.width * 3, cell.height * 3), Image.LANCZOS)
    c = c.point(lambda v: 255 if v > 150 else 0)
    out = Image.new('L', (c.width + 60, c.height + 60), 255)
    out.paste(c, (30, 30))
    return out

def ocr(cell):
    cell = prep(cell)
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        cell.save(f.name)
        r = subprocess.run(['tesseract', f.name, '-', '--psm', '7', '-c',
                            'tessedit_char_whitelist=0123456789'],
                           capture_output=True, text=True)
        os.unlink(f.name)
    return r.stdout.strip()

rows, n, agree = [], 0, 0
for (m, vals), (ya, yb) in zip(trans, bands):
    for c, v in enumerate(vals):
        xa, xb = rules[c + 1] + 8, rules[c + 2] - 8
        cell = im.crop((xa, ya - 6, xb, yb + 6))
        # drop the right part of the cell where fraction glyphs sit, only for
        # integer comparison when the value has a fraction
        frac = v != math.floor(v)
        txt = ocr(cell)
        ip = str(int(math.floor(v)))
        ok = txt == ip or (frac and txt.startswith(ip) and len(txt) <= len(ip) + 2)
        n += 1; agree += ok
        rows.append(dict(miles=m, col=c, hand=v, tesseract=txt, match=int(ok)))
with open(out, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(f'cells {n}; integer-part match {agree} ({agree/n:.1%})')
