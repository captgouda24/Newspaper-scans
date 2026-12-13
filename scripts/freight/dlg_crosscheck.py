"""Cross-check the Georgia Standard Tariff transcription against the Digital
Library of Georgia (DLG) OCR of a different physical copy of the same report.

DLG prints the 1-6/A-H half of the table as one tab-separated field per class
column (values in row order). We compare, per column, the DLG integer tokens
with the integer parts of the hand transcription, after aligning by position
(only columns where DLG yields exactly the right number of tokens are aligned;
others are reported as unaligned).

Usage: python3 -I scripts/freight/dlg_crosscheck.py DLG_FULLTEXT WIDE_TXT OUT_CSV
DLG text: https://dlg.usg.edu/record/dlg_ggpd_y-ga-bp800-b-pa1-b1908-h09/fulltext.text
"""
import csv, math, re, sys

dlg, wide, out = sys.argv[1:4]
lines = open(dlg, encoding='utf8', errors='ignore').read().split('\n')
i = next(k for k, l in enumerate(lines) if l.startswith('Dis tance\t1\t2\t3'))
fields = lines[i + 2].split('\t')
trans = [(int(l.split()[0]), [float(t) for t in l.split()[1:]])
         for l in open(wide) if l.strip() and not l.startswith('#')]
n = len(trans)
cols = ['1', '2', '3', '4', '5', '6', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']
# field 0 = distances; remaining non-empty fields = class columns
data = [f for f in fields[1:]]
# merge a field that was split (DLG sometimes inserts an extra tab)
merged = []
for f in data:
    toks = f.split()
    if merged and len(merged[-1]) + len(toks) <= n and len(merged[-1]) < n and len(toks) < n:
        merged[-1] += toks
    else:
        merged.append(toks)
rows, tot, agree = [], 0, 0
for c, toks in enumerate(merged[:14]):
    if len(toks) != n:
        print(f'column {cols[c]}: {len(toks)} tokens (expected {n}), not aligned')
        continue
    for r, tok in enumerate(toks):
        hand = trans[r][1][c]
        m = re.match(r'\d+', tok)
        ip = str(int(math.floor(hand)))
        # DLG renders fractions as a trailing glyph (i, J, f, 1, 4...): accept
        # an integer-part prefix match when the hand value has a fraction
        ok = bool(m) and (m.group(0) == ip or (hand != math.floor(hand) and m.group(0).startswith(ip)))
        tot += 1; agree += ok
        rows.append(dict(miles=trans[r][0], col=cols[c], hand=hand, dlg=tok, match=int(ok)))
with open(out, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['miles', 'col', 'hand', 'dlg', 'match']); w.writeheader(); w.writerows(rows)
print(f'aligned cells {tot}; integer-part agreement {agree} ({agree / max(tot, 1):.1%})')
for r in rows:
    if not r['match']:
        print('  disagree', r)
