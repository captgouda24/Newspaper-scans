"""Are two printings of an ad pixel-identical (same plate), or did something change (e.g. a price)?

python3 -I scripts/embeddings/rerun_image_diff.py PAIRS.csv JUDGMENTS.csv IMGDIR OUT.csv
PAIRS.csv: hand_check_pairs.csv (pair, url, earlier_url). Fetches both crops at up to 1400 px, binarizes them,
scales the later crop to the earlier one's size, aligns by phase correlation, and counts ink pixels in either
image that have no ink within 3 px in the other. Reports the overall difference share and the densest 40x40 window
of differences (a changed word or price is a dense local cluster; ink and scan noise is spread thin).
"""
import csv, io, os, re, sys, time, urllib.request
import numpy as np
from PIL import Image, ImageFilter

UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}


def get(u, path):
    if not os.path.exists(path):
        u = re.sub(r"/pct:50/0/default\.jpg$", "/!1400,1400/0/default.jpg", u)
        for k in range(3):
            try:
                b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
                open(path, "wb").write(b); time.sleep(0.6); break
            except Exception:
                time.sleep(4)
    return Image.open(path).convert("L")


def ink(im):
    a = np.asarray(im, dtype=np.float32)
    t = a.mean() - 0.6 * a.std()          # simple global threshold for dark print
    return a < min(t, 140)


def shift(a, b):
    F = np.fft.fft2(a.astype(float)) * np.conj(np.fft.fft2(b.astype(float)))
    r = np.fft.ifft2(F / (np.abs(F) + 1e-9)).real
    dy, dx = np.unravel_index(np.argmax(r), r.shape)
    h, w = a.shape
    return (dy if dy <= h // 2 else dy - h), (dx if dx <= w // 2 else dx - w)


def main():
    pairs, judg, imgdir, out = sys.argv[1:5]
    os.makedirs(imgdir, exist_ok=True)
    J = {}
    for r in csv.DictReader(open(judg)):
        J[int(str(r["pair"]).lstrip("P"))] = r
    rows = []
    for p in csv.DictReader(open(pairs)):
        n = int(p["pair"])
        A = get(p["earlier_url"], os.path.join(imgdir, f"P{n:02d}_a.jpg"))
        B = get(p["url"], os.path.join(imgdir, f"P{n:02d}_b.jpg"))
        import cv2
        a8, b8 = np.asarray(A), np.asarray(B)
        orb = cv2.ORB_create(5000)
        ka, da_ = orb.detectAndCompute(a8, None)
        kb, db_ = orb.detectAndCompute(b8, None)
        M = None
        if da_ is not None and db_ is not None and len(ka) > 20 and len(kb) > 20:
            mt = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(db_, da_)
            if len(mt) >= 12:
                src = np.float32([kb[m.queryIdx].pt for m in mt]); dst = np.float32([ka[m.trainIdx].pt for m in mt])
                M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3)
        if M is None:
            M = np.float32([[A.width / B.width, 0, 0], [0, A.height / B.height, 0]])
        bw = cv2.warpAffine(b8, M, (A.width, A.height), borderValue=255)
        valid = cv2.warpAffine(np.full(b8.shape, 255, np.uint8), M, (A.width, A.height), borderValue=0) > 0
        a, b = ink(A), ink(Image.fromarray(bw))
        a &= valid; b &= valid
        da = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
        db = np.asarray(Image.fromarray((b * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0
        diff = (a & ~db) | (b & ~da)
        m = 12  # ignore the outer margin (crop edges differ between detector boxes)
        diff[:m, :] = diff[-m:, :] = False; diff[:, :m] = diff[:, -m:] = False
        inkn = max(1, a.sum() + b.sum())
        # densest 40x40 window via integral image
        S = np.pad(diff.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        k = 40
        win = S[k:, k:] - S[:-k, k:] - S[k:, :-k] + S[:-k, :-k]
        j = J.get(n, {})
        rows.append({"pair": n, "content": j.get("content", ""), "same_ad": j.get("same_ad", ""),
                     "diff_share": round(diff.sum() / inkn, 4), "max_window_diff": int(win.max()) if win.size else 0,
                     "note": j.get("note", "")[:80]})
    rows.sort(key=lambda r: r["max_window_diff"])
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(f"P{r['pair']:02d} {r['content']:15s} diff_share {r['diff_share']:.3f} max_window {r['max_window_diff']:5d}  {r['note'][:60]}")


if __name__ == "__main__":
    main()
