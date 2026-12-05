"""Classic-CV building footprints from a Sanborn sheet image (or crop).
Colour classes follow the sheet key (check it per edition): yellow=frame, pink/red=brick, blue=stone,
gray=iron, brown=adobe (pre-~1910 keys) or fireproof (later keys), green="specials" (pre-~1910 keys).
Black ink (walls, lot lines, text) separates buildings.
Usage: python3 scripts/sanborn/10_segment.py IMAGE PX_PER_FT OUTDIR [--x0 X --y0 Y]
  X0/Y0 = offset of the crop within the full sheet (so polygons are in full-sheet pixel coords).
Writes OUTDIR/footprints.json (id, material, area_sqft, bbox, polygon) and OUTDIR/annotated.jpg (ids drawn)."""
import sys, json, argparse, cv2, numpy as np
ap = argparse.ArgumentParser(); ap.add_argument("image"); ap.add_argument("ppf", type=float); ap.add_argument("out")
ap.add_argument("--x0", type=int, default=0); ap.add_argument("--y0", type=int, default=0)
ap.add_argument("--min_sqft", type=float, default=12.0)
ap.add_argument("--absorb_gray", type=int, default=1, help="grow frame/brick fills into adjacent grey (iron-clad borders)")
a = ap.parse_args()
import os; os.makedirs(a.out, exist_ok=True)
im = cv2.imread(a.image); hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
H, S, V = [hsv[..., i].astype(int) for i in range(3)]
# paper colour is estimated per image (aged paper is warmer/greyer); classes are relative to it
paper_v = np.percentile(V, 90); paper_s = np.median(S[V > paper_v - 15])
mx = im.max(axis=2).astype(int)
ink = mx < 0.66 * paper_v           # black linework: all channels dark (fills keep one bright channel)
ink = cv2.dilate(ink.astype(np.uint8), np.ones((2, 2), np.uint8)).astype(bool)
classes = {
    "brick": ((H >= 160) | (H <= 8)) & (S > paper_s + 18) & ~ink,
    "frame": (H >= 14) & (H <= 34) & (S > paper_s + 30) & ~ink,
    "special_or_green": (H >= 45) & (H <= 95) & (S > paper_s + 15) & ~ink,
    "stone": (H >= 96) & (H <= 130) & (S > paper_s + 20) & ~ink,
    "brown": (H >= 6) & (H <= 16) & (S > paper_s + 60) & (V < 0.8 * paper_v) & ~ink,
    "iron": (S < paper_s + 10) & (V > 0.62 * paper_v) & (V < 0.84 * paper_v),
}
k3 = np.ones((3, 3), np.uint8); k5 = np.ones((5, 5), np.uint8)
feats = []; ppf2 = a.ppf ** 2
gray = (S < paper_s + 12) & (V > 0.55 * paper_v) & (V < 0.88 * paper_v) & ~ink
for mat, m in classes.items():
    m = m.astype(np.uint8)
    if a.absorb_gray and mat in ("frame", "brick"):
        # iron/tin-clad buildings are drawn as a coloured fill inside a grey border (~2-4 ft wide)
        near = cv2.dilate(m, np.ones((int(5 * a.ppf), int(5 * a.ppf)), np.uint8)).astype(bool)
        m = (m.astype(bool) | (gray & near)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k3)          # drop speckle
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k3)         # bridge pinholes only; thin party walls must survive
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # party-wall split: inside each filled component, a column (row) that is mostly ink over
    # >= 55% of the component's extent is a wall line; cut the component there and re-trace
    cut = np.zeros_like(m)
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if w * h < 400: continue
        fill = np.zeros((h, w), np.uint8); cv2.drawContours(fill, [c - [x, y]], -1, 1, -1)
        sub = ink[y:y + h, x:x + w].astype(np.uint8)
        # walls are 2-4 px and slightly skewed: look for ink anywhere in a 7-px window
        win_c = cv2.dilate(sub, np.ones((1, 7), np.uint8)) & (fill > 0)
        win_r = cv2.dilate(sub, np.ones((7, 1), np.uint8)) & (fill > 0)
        # a solid wall is continuous; dashed partitions/text are not: require ink in >= 75% of rows
        cov_c = cv2.dilate(sub, np.ones((1, 3), np.uint8)).astype(bool).sum(0) * 0 + win_c.sum(0) / np.maximum(fill.sum(0), 1)
        cov_r = win_r.sum(1) / np.maximum(fill.sum(1), 1)
        ext_c = fill.sum(0) / h; ext_r = fill.sum(1) / w
        for i in range(3, w - 3):
            if cov_c[i] > 0.75 and ext_c[i] > 0.5 and cov_c[i] >= cov_c[i-1] and cov_c[i] >= cov_c[i+1]:
                cut[y:y + h, x + i - 1:x + i + 2] = 1
        for j in range(3, h - 3):
            if cov_r[j] > 0.75 and ext_r[j] > 0.5 and cov_r[j] >= cov_r[j-1] and cov_r[j] >= cov_r[j+1]:
                cut[y + j - 1:y + j + 2, x:x + w] = 1
        fill_full = np.zeros_like(m); cv2.drawContours(fill_full, [c], -1, 1, -1)
        m = np.where(fill_full > 0, 1, m).astype(np.uint8)   # fill holes (text) before cutting
    m[cut > 0] = 0
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in cnts:
        area_px = cv2.contourArea(c)
        # contour of the fill sits inside the wall line; add half a wall (~2 px) all round
        perim = cv2.arcLength(c, True); area_px_adj = area_px + perim * 2.0
        if area_px_adj / ppf2 < a.min_sqft: continue
        bx, by, bw, bh = cv2.boundingRect(c)
        if min(bw, bh) < 4 * a.ppf or area_px / (bw * bh) < 0.35: continue   # wall slivers / text fragments
        if mat == "iron":   # grey is easily confused with shadows/stains: require a compact, filled shape
            x, y, w, h = cv2.boundingRect(c)
            if area_px / (w * h) < 0.6 or min(w, h) < 3 * a.ppf: continue
        poly = cv2.approxPolyDP(c, 2.5, True)[:, 0, :]
        x, y, w, h = cv2.boundingRect(c)
        feats.append(dict(material=mat, area_sqft=round(area_px_adj / ppf2, 1),
            bbox=[int(x + a.x0), int(y + a.y0), int(w), int(h)],
            polygon=[[int(px + a.x0), int(py + a.y0)] for px, py in poly], cx=x + w / 2, cy=y + h / 2))
feats.sort(key=lambda f: (round(f["cy"] / 150), f["cx"]))
vis = im.copy()
col = {"brick": (60, 60, 220), "frame": (0, 160, 230), "special_or_green": (40, 160, 40), "stone": (200, 80, 0), "brown": (20, 70, 140), "iron": (90, 90, 90)}
for i, f in enumerate(feats, 1):
    f["fid"] = i
    pts = np.array([[p[0] - a.x0, p[1] - a.y0] for p in f["polygon"]], np.int32)
    cv2.polylines(vis, [pts], True, col[f["material"]], 3)
    cx, cy = int(f.pop("cx")), int(f.pop("cy"))
    cv2.putText(vis, str(i), (cx - 14, cy + 10), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 6)
    cv2.putText(vis, str(i), (cx - 14, cy + 10), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 180), 2)
cv2.imwrite(os.path.join(a.out, "annotated.jpg"), vis, [cv2.IMWRITE_JPEG_QUALITY, 85])
json.dump(dict(image=a.image, px_per_ft=a.ppf, offset=[a.x0, a.y0], paper_v=float(paper_v), footprints=feats),
          open(os.path.join(a.out, "footprints.json"), "w"), indent=1)
from collections import Counter
print(len(feats), Counter(f["material"] for f in feats))
