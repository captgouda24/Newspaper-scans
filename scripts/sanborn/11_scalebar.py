"""Measure a Sanborn 'Scale of Feet' bar. Give a crop box around the bar (sheet pixels).
Usage: python3 scripts/sanborn/11_scalebar.py IMAGE x0 y0 x1 y1
Prints the x positions where the bar's fill alternates along its middle rows and the median segment length in px.
The reader maps segments to feet using the printed labels (often 10-ft subdivisions left of 0, then 50-ft segments)."""
import sys, cv2, numpy as np
im = cv2.imread(sys.argv[1], 0); x0, y0, x1, y1 = map(int, sys.argv[2:6]); c = im[y0:y1, x0:x1]
dark = c < 130; rows = np.where(dark.mean(1) > 0.5)[0]
if len(rows) == 0: sys.exit("no bar found in box")
best = None
for r in range(rows.min(), rows.max() + 1):
    ch = np.where(np.diff(dark[r].astype(int)) != 0)[0]
    seg = np.diff(ch); score = (seg >= 15).sum() - 0.2 * (seg < 15).sum()   # long clean runs, few text specks
    if best is None or score > best[2]: best = (r, ch, score)
r, ch, _ = best; keep = [ch[0]] + [b for a_, b in zip(ch[:-1], ch[1:]) if b - a_ >= 15]
ch = np.array(keep); seg = np.diff(ch)
print("row", r + y0, "transitions (sheet x):", list(ch + x0)); print("segment px:", list(seg))
big = seg[seg > np.median(seg) * 1.5]
print("median small segment px %.1f; median large segment px %s" % (np.median(seg), np.median(big) if len(big) else "n/a"))
