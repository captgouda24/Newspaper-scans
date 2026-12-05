"""Georeference a scanned map by matching OCR'd place labels to a gazetteer (no manual control points).
Steps: (1) OCR words -> 1-3 word label candidates; (2) exact normalized-name match to GNIS;
(3) RANSAC affine pixel->Albers(EPSG:5070) over label centres (tolerance tol_km);
(4) snap each inlier's predicted GNIS position to the nearest detected town-circle symbol; (5) refit
(2nd-order polynomial if >= 30 points, else affine) and report leave-one-out error.
Usage: python scripts/maps/05_georef.py <image> <ocr_words.csv> <gazetteer.csv> <out_prefix> [tol_km=8]
Writes <out_prefix>_gcps.csv and <out_prefix>_transform.json."""
import sys, json, itertools, numpy as np, pandas as pd, cv2
from pyproj import Transformer
sys.path.insert(0, "scripts/maps"); from geo import norm
img, ocrf, gazf, out = sys.argv[1:5]; tol = float(sys.argv[5]) * 1000 if len(sys.argv) > 5 else 8000
rng = np.random.default_rng(0); import os; SNAP = float(os.environ.get("SNAP_PX", 60)); P2 = int(os.environ.get("HOUGH_P2", 14))
fwd = Transformer.from_crs(4326, 5070, always_xy=True); inv = Transformer.from_crs(5070, 4326, always_xy=True)
G = pd.read_csv(gazf); G["key"] = G.name.map(norm); G["x"], G["y"] = fwd.transform(G.lon.values, G.lat.values)
gk = G.groupby("key").indices
W = pd.read_csv(ocrf, dtype={"text": str}); W = W[W.text.notna() & (W.conf > 30)]
W = W.sort_values(["line_id", "word_num"])
labs = []
for lid, g in W.groupby("line_id"):
    r = g.to_dict("records")
    for i in range(len(r)):
        for n in (1, 2, 3):
            if i + n > len(r): break
            ws = r[i:i + n]; txt = " ".join(w["text"] for w in ws); k = norm(txt)
            if len(k) < 5 or k not in gk: continue
            labs.append(dict(text=txt, key=k, px=(min(w["x0"] for w in ws) + max(w["x1"] for w in ws)) / 2,
                             py=(min(w["y0"] for w in ws) + max(w["y1"] for w in ws)) / 2,
                             h=np.mean([w["y1"] - w["y0"] for w in ws]), conf=np.mean([w["conf"] for w in ws])))
L = pd.DataFrame(labs).drop_duplicates(["key", "px", "py"])
# merge duplicate detections of the same label from overlapping tiles
L["cell"] = (L.px // 40).astype(int).astype(str) + "_" + (L.py // 40).astype(int).astype(str)
L = L.sort_values("conf", ascending=False).drop_duplicates(["key", "cell"]).reset_index(drop=True)
print(len(L), "labels matching gazetteer names")
pairs = [(li, gi) for li, k in enumerate(L.key) for gi in gk[k]]
P = np.array([[L.px[li], L.py[li]] for li, gi in pairs]); Q = np.array([[G.x[gi], G.y[gi]] for li, gi in pairs])
pl = np.array([li for li, gi in pairs]); ncand = pd.Series(pl).map(pd.Series(pl).value_counts()).values
def fit_aff(p, q):
    A = np.c_[p, np.ones(len(p))]; return np.linalg.lstsq(A, q, rcond=None)[0]
def apply_aff(M, p): return np.c_[p, np.ones(len(p))] @ M
def score(M):
    res = np.linalg.norm(apply_aff(M, P) - Q, axis=1)
    best = pd.DataFrame({"l": pl, "r": res}).groupby("l").r.min()
    return (best < tol).sum(), res
pool = np.where(ncand <= 3)[0]; best = (0, None)
for _ in range(20000):
    s = rng.choice(pool, 3, replace=False)
    if len(set(pl[s])) < 3: continue
    M = fit_aff(P[s], Q[s]); n, _ = score(M)
    if n > best[0]: best = (n, M)
M = best[1]
for _ in range(3):  # refine on inliers (best candidate per label)
    n, res = score(M); d = pd.DataFrame({"i": range(len(pl)), "l": pl, "r": res}).sort_values("r").drop_duplicates("l")
    inl = d[d.r < tol].i.values; M = fit_aff(P[inl], Q[inl])
print("RANSAC inliers:", len(inl), "of", L.shape[0], "labels")
# town-circle detection
im = cv2.imread(img, cv2.IMREAD_GRAYSCALE)
circ = cv2.HoughCircles(cv2.medianBlur(im, 3), cv2.HOUGH_GRADIENT, dp=1, minDist=8, param1=120, param2=P2, minRadius=4, maxRadius=11)
C = circ[0][:, :2] if circ is not None else np.zeros((0, 2)); print(len(C), "circle symbols detected")
Minv = fit_aff(Q[inl], P[inl])
rows = []
for i in inl:
    li, gi = pairs[i]; pred = apply_aff(Minv, Q[[i]])[0]
    dc = np.linalg.norm(C - pred, axis=1) if len(C) else np.array([np.inf])
    j = dc.argmin(); snapped = dc[j] < SNAP
    px, py = (C[j] if snapped else (L.px[li], L.py[li]))
    rows.append(dict(name=G.name[gi], label_text=L.text[li], gnis_id=G.gnis_id[gi], lon=G.lon[gi], lat=G.lat[gi],
                     x=G.x[gi], y=G.y[gi], label_px=L.px[li], label_py=L.py[li], px=float(px), py=float(py), snapped=bool(snapped)))
R = pd.DataFrame(rows)
def design(p, order):
    x, y = p[:, 0] / 1000, p[:, 1] / 1000
    return np.c_[np.ones(len(x)), x, y] if order == 1 else np.c_[np.ones(len(x)), x, y, x * x, x * y, y * y]
def loo(R, order):
    p = R[["px", "py"]].values; q = R[["x", "y"]].values; e = []
    for k in range(len(R)):
        m = np.ones(len(R), bool); m[k] = False
        B = np.linalg.lstsq(design(p[m], order), q[m], rcond=None)[0]
        e.append(np.linalg.norm(design(p[[k]], order) @ B - q[k]))
    return np.array(e)
for it in range(3):  # drop gross outliers after snapping
    order = 2 if len(R) >= 30 else 1; e = loo(R, order); R["loo_err_m"] = e
    thr = max(3 * np.median(e), 2500); R = R[R.loo_err_m < thr].reset_index(drop=True)
order = 2 if len(R) >= 30 else 1; R["loo_err_m"] = loo(R, order)
B = np.linalg.lstsq(design(R[["px", "py"]].values, order), R[["x", "y"]].values, rcond=None)[0]
Bi = np.linalg.lstsq(design(R[["x", "y"]].values, order), R[["px", "py"]].values, rcond=None)[0]
R.to_csv(out + "_gcps.csv", index=False)
json.dump(dict(crs="EPSG:5070", order=order, px_scale=1000, pix2xy=B.tolist(), xy2pix=Bi.tolist(), n_gcps=len(R),
               loo_median_m=float(np.median(R.loo_err_m)), loo_p90_m=float(np.quantile(R.loo_err_m, .9)),
               snapped_share=float(R.snapped.mean()), image=img), open(out + "_transform.json", "w"), indent=1)
print(f"{len(R)} GCPs, order {order}, LOO median {np.median(R.loo_err_m):.0f} m, p90 {np.quantile(R.loo_err_m,.9):.0f} m, snapped {R.snapped.mean():.0%}")
