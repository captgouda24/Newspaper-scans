"""Classical change detection for post-benchmark railroad lines (scales nationally; no vision model).
1. Project Atack lines (InOpBy <= base year) onto a georeferenced atlas sheet (transform from 05_georef.py).
2. Build a dark-ink mask (railroads are printed black), drop small components (text, symbols).
3. Candidate ADDED lines: long ink components lying farther than BUF px from every projected Atack line.
4. Candidate REMOVED lines: Atack segments with little ink along them (share of sampled points with ink nearby).
Writes GeoJSON-like CSVs of candidates with lon/lat, for vision verification of small crops only.
Usage: python scripts/maps/19_rail_change_detect.py <image> <transform.json> <atack.gpkg> <base_year> <out_prefix> [x0,y0,x1,y1]"""
import sys, json, numpy as np, pandas as pd, geopandas as gpd, cv2
sys.path.insert(0, "scripts/maps"); from georef_apply import Georef
img, tf, atk, Y, out = sys.argv[1:6]; Y = int(Y)
win = [int(v) for v in sys.argv[6].split(",")] if len(sys.argv) > 6 else None
BUF, MINLEN = 14, 120   # px (~0.5 km at 1:540k scans), min component extent in px
im = cv2.imread(img); H, W = im.shape[:2]
x0, y0, x1, y1 = win if win else (0, 0, W, H)
im = im[y0:y1, x0:x1]; g = Georef(tf)
hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV); gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
ink = ((gray < 95) & (hsv[:, :, 1] < 110)).astype(np.uint8)          # dark, unsaturated = black print
n, lab, st, _ = cv2.connectedComponentsWithStats(ink, 8)
keep = np.zeros(n, bool); ext = np.maximum(st[:, 2], st[:, 3]); keep[(ext >= 25)] = True; keep[0] = False
ink = keep[lab].astype(np.uint8)
A = gpd.read_file(atk); A = A[A.InOpBy <= Y].to_crs(4326)
atk_mask = np.zeros(ink.shape, np.uint8); segs = []
for i, geom in enumerate(A.geometry):
    for part in getattr(geom, "geoms", [geom]):
        lon, lat = np.array(part.coords).T
        px, py = g.ll2pix(lon, lat); pts = np.c_[px - x0, py - y0].astype(np.int32)
        if (pts[:, 0].max() < 0) or (pts[:, 1].max() < 0) or (pts[:, 0].min() > ink.shape[1]) or (pts[:, 1].min() > ink.shape[0]): continue
        cv2.polylines(atk_mask, [pts], False, 1, 2); segs.append((i, pts))
near_atk = cv2.dilate(atk_mask, np.ones((2 * BUF + 1, 2 * BUF + 1), np.uint8))
# candidate additions: ink not near Atack, long, line-like
cand = (ink & (1 - near_atk)).astype(np.uint8)
cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
n, lab, st, cen = cv2.connectedComponentsWithStats(cand, 8); rows = []
for k in range(1, n):
    w, h, area = st[k, 2], st[k, 3], st[k, 4]; e = max(w, h)
    if e < MINLEN or area / (w * h) > 0.25: continue                    # long and thin only
    cx, cy = cen[k]; lon, lat = g.pix2ll([cx + x0], [cy + y0])
    rows.append(dict(kind="added_candidate", px=int(cx + x0), py=int(cy + y0), bbox=f"{st[k,0]+x0},{st[k,1]+y0},{st[k,0]+w+x0},{st[k,1]+h+y0}",
                     extent_px=int(e), lon=round(float(lon[0]), 5), lat=round(float(lat[0]), 5)))
# candidate removals: Atack segment with low ink support
inkd = cv2.dilate(ink, np.ones((2 * 6 + 1, 2 * 6 + 1), np.uint8))
for i, pts in segs:
    inside = (pts[:, 0] >= 0) & (pts[:, 1] >= 0) & (pts[:, 0] < ink.shape[1]) & (pts[:, 1] < ink.shape[0])
    p = pts[inside]
    if len(p) < 2: continue
    L = np.hypot(*np.diff(p, axis=0).T).sum()
    if L < MINLEN: continue
    t = np.linspace(0, 1, max(10, int(L / 10)))
    cum = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; cum /= cum[-1]
    sx = np.interp(t, cum, p[:, 0]).astype(int); sy = np.interp(t, cum, p[:, 1]).astype(int)
    sup = inkd[sy, sx].mean()
    if sup < 0.5:
        lon, lat = g.pix2ll([sx[len(sx) // 2] + x0], [sy[len(sy) // 2] + y0])
        rows.append(dict(kind="removed_candidate", px=int(sx[len(sx) // 2] + x0), py=int(sy[len(sy) // 2] + y0), atack_row=int(i),
                         ink_support=round(float(sup), 2), extent_px=int(L), lon=round(float(lon[0]), 5), lat=round(float(lat[0]), 5)))
R = pd.DataFrame(rows); R.to_csv(out + "_candidates.csv", index=False)
cov = (ink & near_atk).sum() / max(1, ink.sum())
json.dump(dict(image=img, base_year=Y, window=[x0, y0, x1, y1], ink_px=int(ink.sum()), share_ink_near_atack=round(float(cov), 3),
               added_candidates=int((R.kind == "added_candidate").sum()) if len(R) else 0,
               removed_candidates=int((R.kind == "removed_candidate").sum()) if len(R) else 0), open(out + "_summary.json", "w"), indent=1)
print(open(out + "_summary.json").read())
