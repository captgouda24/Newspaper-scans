"""Build the long-format freight table for the Georgia Railroad Commission
Standard Tariff (classes 1-6, A-H) from the hand transcriptions, run checks,
and write hand-check crops.

Inputs (committed): data/freight/ga_1908_standard_tariff_wide.txt (primary),
                    data/freight/ga_1903_standard_tariff_wide.txt (second key, other scan)
Page images are fetched from archive.org IIIF into a scratch dir (not committed).
Outputs: data/freight/ga_standard_tariff_1908_long.csv
         data/freight/ga_class_map_1908.csv (written by hand, not by this script)
         output/freight/handcheck/*.png, output/freight/handcheck/sample.csv
Usage: python3 -I scripts/freight/build_ga_standard_tariff.py [SCRATCH_DIR]
"""
import csv, os, random, sys, urllib.request
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCR = sys.argv[1] if len(sys.argv) > 1 else '/tmp/ga_tariff_imgs'
os.makedirs(SCR, exist_ok=True)
COLS = ['1', '2', '3', '4', '5', '6', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']
SRC = {
    1908: dict(ia='reportrailroadc01georgoog', leaf=332, page='324',
               title='Thirty-sixth Report of the Railroad Commission of Georgia (1908)'),
    1903: dict(ia='reportrailroadc01unkngoog', leaf=46, page='40',
               title='Thirty-first Report of the Railroad Commission of Georgia, year ended Oct 15, 1903'),
}
# table geometry on the 1908 IIIF full-size image (3617x5325): vertical rules
RULES = [400, 684, 902, 1120, 1338, 1558, 1776, 1995, 2147, 2299, 2447, 2601, 2751, 2904, 3121, 3295]
Y0, Y1 = 950, 4850

def read_wide(p):
    out = []
    for line in open(p):
        if line.startswith('#') or not line.strip():
            continue
        v = line.split()
        out.append((int(v[0]), [float(t) for t in v[1:]]))
    return out

def img(year):
    s = SRC[year]
    f = os.path.join(SCR, f"{s['ia']}_{s['leaf']}.jpg")
    if not os.path.exists(f):
        url = f"https://iiif.archive.org/iiif/{s['ia']}%24{s['leaf']}/full/full/0/default.jpg"
        urllib.request.urlretrieve(url, f)
    return Image.open(f).convert('L')

def frac(v):
    i = int(v); r = v - i
    return (str(i) if i else '') + {0: '', 0.25: '¼', 0.5: '½', 0.75: '¾'}[r] if r or i else '0'

a = read_wide(os.path.join(ROOT, 'data/freight/ga_1908_standard_tariff_wide.txt'))
b = read_wide(os.path.join(ROOT, 'data/freight/ga_1903_standard_tariff_wide.txt'))
assert [m for m, _ in a] == [m for m, _ in b]
diffs = [(m, COLS[c], va[c], vb[c]) for (m, va), (_, vb) in zip(a, b) for c in range(14) if va[c] != vb[c]]
print('double-key differences (1908 vs 1903 scan):', diffs)
# monotonicity in distance
nonmono = [(a[i][0], COLS[c], a[i - 1][1][c], a[i][1][c]) for i in range(1, len(a)) for c in range(14) if a[i][1][c] < a[i - 1][1][c]]
print('non-monotone cells:', nonmono)

FLAGS = {(450, 'H'): ('56', 'Printed bold figure reads 58 in the 1908 scan; the 1903 printing of the same table reads 56 and the column is otherwise non-decreasing (440=56, 460=56). Rate set to 56; rate_printed keeps 58.')}
rows = []
prev = 0
for m, vals in a:
    for c, v in enumerate(vals):
        col = COLS[c]
        flag, note, rate = '', '', v
        if (m, col) in FLAGS:
            rate = float(FLAGS[(m, col)][0]); flag = 'print_ambiguous'; note = FLAGS[(m, col)][1]
        rows.append(dict(
            table_id='GA_RRC_STD_TARIFF_CLASSES_1908', state='GA', issuer='Railroad Commission of Georgia',
            tariff_name='Standard Tariff (Standard Freight Tariff - Classes)', basis='distance',
            origin='', destination='', distance_lo_mi=prev, distance_hi_mi=m,
            class_code=col, commodity='', cl_lcl='per classification',
            unit='cents_per_bbl' if col == 'F' else 'cents_per_100lb',
            rate=rate, rate_printed=v, effective_from='', effective_to='',
            in_force_evidence='identical table printed in 31st (1903) and 36th (1908) reports',
            scope='intrastate maximum; railroad freight-tariff classes A-D add percentages on some letter/number classes (not on C, D, F, J, P)',
            source_title=SRC[1908]['title'],
            source_url=f"https://archive.org/details/{SRC[1908]['ia']}/page/n{SRC[1908]['leaf']}/mode/1up",
            printed_page=SRC[1908]['page'], leaf=SRC[1908]['leaf'],
            transcription='vision_hand', second_key='reportrailroadc01unkngoog n46 (1903 printing)',
            verify_status='double_keyed_agree' if not flag else 'double_keyed_disagree_resolved',
            flag=flag, note=note))
    prev = m
out = os.path.join(ROOT, 'data/freight/ga_standard_tariff_1908_long.csv')
with open(out, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print('wrote', out, len(rows), 'rows')

# ---- hand-check crops ----
hc = os.path.join(ROOT, 'output/freight/handcheck'); os.makedirs(hc, exist_ok=True)
im = img(1908)
try:
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf', 56)
except OSError:
    font = ImageFont.load_default()
# row centres: horizontal projection of distance column
import numpy as np
arr = np.array(im)
prof = (arr[Y0:Y1, RULES[0] + 10:RULES[1] - 10] < 128).mean(axis=1) > 0.01
bands, st = [], None
for i, on in enumerate(prof):
    if on and st is None: st = i
    if not on and st is not None:
        if i - st > 15: bands.append((Y0 + st, Y0 + i))
        st = None
assert len(bands) == len(a), len(bands)
header = im.crop((RULES[0], 600, RULES[-1], 900))
def strip(i):
    ya, yb = bands[i]
    s = im.crop((RULES[0], ya - 12, RULES[-1], yb + 12))
    lab = Image.new('L', (s.width, 90), 255); d = ImageDraw.Draw(lab)
    m, vals = a[i]
    d.text((10, 15), str(m), font=font, fill=0)
    for c, v in enumerate(vals):
        x = (RULES[c + 1] + RULES[c + 2]) / 2 - RULES[0]
        d.text((x - 40, 15), frac(v), font=font, fill=90)
    out = Image.new('L', (s.width, s.height + lab.height + 8), 255)
    out.paste(s, (0, 0)); out.paste(lab, (0, s.height + 8))
    return out
random.seed(1908)
sample = sorted(random.sample(range(len(a)), 12))
parts = [header] + [strip(i) for i in sample]
H = sum(p.height for p in parts) + 10 * len(parts)
sheet = Image.new('L', (header.width, H), 255); y = 0
for p in parts:
    sheet.paste(p, (0, y)); y += p.height + 10
sheet.save(os.path.join(hc, 'ga1908_sample_rows.png'))
# full class D (grain) column with transcription beside it
col = COLS.index('D')
x0, x1 = RULES[col + 1], RULES[col + 2]
dcol = im.crop((RULES[0], Y0 - 350, x1, Y1))
dcol = dcol.crop((0, 0, dcol.width, dcol.height))
side = Image.new('L', (420, dcol.height), 255); d = ImageDraw.Draw(side)
for i, (ya, yb) in enumerate(bands):
    d.text((20, (ya + yb) / 2 - (Y0 - 350) - 30), f"{a[i][0]}: {frac(a[i][1][col])}", font=font, fill=0)
both = Image.new('L', (dcol.width + side.width, dcol.height), 255)
both.paste(dcol, (0, 0)); both.paste(side, (dcol.width, 0))
both.save(os.path.join(hc, 'ga1908_classD_grain_column.png'))
# flagged cell
ya, yb = bands[[m for m, _ in a].index(440)][0], bands[[m for m, _ in a].index(460)][1]
im.crop((RULES[0], ya - 10, RULES[-1], yb + 10)).save(os.path.join(hc, 'ga1908_flag_H450.png'))
img(1903).crop((int(130 * 3.517), int(1300 * 3.517), int(935 * 3.517), int(1350 * 3.517))).save(os.path.join(hc, 'ga1903_rows440_460.png'))
with open(os.path.join(hc, 'sample.csv'), 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['miles'] + COLS + ['reviewer_ok(y/n)', 'reviewer_note'])
    for i in sample:
        w.writerow([a[i][0]] + [frac(v) for v in a[i][1]] + ['', ''])
print('hand-check rows:', [a[i][0] for i in sample])
