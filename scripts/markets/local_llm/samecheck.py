"""Is this week's market report the same print as last week's? Image comparison, no model (CPU, OpenCV).

A paper that reprints its market list from standing type prints the same glyphs, even when the block moves to
another column. Per pair of reports (earlier A, later B, same paper): fetch both blocks from LoC at the same scale,
binarize, cut A into text lines, find each line in B (normalized cross-correlation, small scale range), and at the
best match look for a digit-sized window where the ink differs. A line is "same" if it is found and has no such
window. Report verdict: share of A's lines that are the same.

  python3 scripts/markets/local_llm/samecheck.py fetch PAIRS.json QUEUE_WORKTREE      (images, cached)
  python3 scripts/markets/local_llm/samecheck.py score PAIRS.json [--out OUT.json]

PAIRS.json: [{"a", "b", "page_a", "box_a", "page_b", "box_b", "share_unchanged" (from the transcriptions)}, ...].
Needs numpy, opencv-python-headless, Pillow.
"""
import argparse, concurrent.futures as cf, importlib.util, json, os, sys
import numpy as np, cv2

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
WORK = os.path.join(ROOT, "work", "local_llm", "samecheck" + os.environ.get("SAMECHECK_TAG", ""))
SCALE = int(os.environ.get("SAMECHECK_SCALE", "100"))   # percent of LoC native page size; 50 left digits ~11 px tall: too small to tell 5 from 4
PAD = 0.01


def _fpt():
    spec = importlib.util.spec_from_file_location("fpt", os.path.join(ROOT, "scripts", "ads", "fetch_page_tiles.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def crop_path(tid, page, box):
    return os.path.join(WORK, f"{tid}_p{page}_{'_'.join(f'{v:.3f}' for v in box)}.png")


def fetch_one(F, qs, tid, page, box):
    out = crop_path(tid, page, box)
    if os.path.exists(out):
        return out
    prm = json.load(open(os.path.join(qs, "tasks", "params", f"{tid}.json")))
    pg = next(p for p in prm["pages"] if p["page_seq"] == page)
    d = os.path.join(WORK, "_lookup"); os.makedirs(d, exist_ok=True)
    base, _ = F.page_service(pg, d)
    if not base:
        return None
    x0, y0, x1, y1 = max(0, box[0] - PAD), max(0, box[1] - PAD), min(1, box[2] + PAD), min(1, box[3] + PAD)
    url = f"{base}/pct:{100*x0:.2f},{100*y0:.2f},{100*(x1-x0):.2f},{100*(y1-y0):.2f}/pct:{SCALE}/0/gray.jpg"
    b = F.get(url, tries=4)
    if not b:
        return None
    im = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return None
    cv2.imwrite(out, im)
    return out


def binarize(g):
    g = cv2.GaussianBlur(g, (3, 3), 0)
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b  # ink = 255


def lines(b, min_h=6, max_h=80):
    """Text lines of a binarized block: runs of rows whose ink exceeds a small share of the row maximum."""
    prof = (b > 0).sum(1)
    on = prof > max(2, 0.04 * prof.max())
    out, i, n = [], 0, len(on)
    while i < n:
        if on[i]:
            j = i
            while j < n and (on[j] or (j + 2 < n and on[j + 1:j + 3].any())):
                j += 1
            if min_h <= j - i <= max_h:
                cols = np.where((b[i:j] > 0).sum(0) > 0)[0]
                if len(cols) > 20:
                    out.append((i, j, cols[0], cols[-1] + 1))
            i = j
        i += 1
    return out


def norm_img(g):
    """Ink map independent of paper tone and ink weight: background flattened, inverted, blurred, scaled 0-1."""
    g = g.astype(np.float32)
    bg = cv2.medianBlur(g.astype(np.uint8), 31).astype(np.float32)
    ink = np.clip(bg - g, 0, None)
    ink = cv2.GaussianBlur(ink, (0, 0), 1.6)
    return ink / (np.percentile(ink, 99.5) + 1e-6)


def _ncc(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else 0.0


def register(A, B):
    """Similarity transform (scale, rotation, shift) mapping B onto A from SIFT matches + RANSAC.
    Returns (M 2x3 for warpAffine with WARP_INVERSE_MAP, inliers, matches) or (None, 0, n)."""
    sift = cv2.SIFT_create(nfeatures=4000)
    ka, da = sift.detectAndCompute(A, None)
    kb, db = sift.detectAndCompute(B, None)
    if da is None or db is None or len(ka) < 10 or len(kb) < 10:
        return None, 0, 0
    m = cv2.BFMatcher(cv2.NORM_L2).knnMatch(da, db, k=2)
    good = [x[0] for x in m if len(x) == 2 and x[0].distance < 0.75 * x[1].distance]
    if len(good) < 12:
        return None, 0, len(good)
    pa = np.float32([ka[g.queryIdx].pt for g in good]); pb = np.float32([kb[g.trainIdx].pt for g in good])
    M, inl = cv2.estimateAffine2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=3.0, maxIters=10000)
    if M is None:
        return None, 0, len(good)
    return M, int(inl.sum()), len(good)


def words(nA, th):
    """Word boxes in A's ink map: ink components merged horizontally (gap < 0.6 text height) and vertically within
    a line. Dot leaders and specks are dropped (low ink, small height)."""
    ink = (nA > 0.35).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(2, int(0.3 * th)), 1))
    merged = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, k)
    n, lab, st, _ = cv2.connectedComponentsWithStats(merged)
    out = []
    for q in range(1, n):
        x, y, w, h, a = st[q]
        if h < 0.6 * th or h > 2.5 * th or w < 0.6 * th or w > 12 * h:     # specks, tall blots, rules
            continue
        dens = ink[y:y + h, x:x + w].mean()
        if dens < 0.12:                      # dot leaders, rules
            continue
        out.append((int(x), int(y), int(w), int(h)))
    return out


def compare(pa, pb, pad_frac=0.06):
    """Word-level comparison of report A (earlier) with report B (later). Returns dict with registered, inliers,
    words (A's word boxes with their match score in B), n_words, n_low (words that do not match), verdict data."""
    A, B = cv2.imread(pa, 0), cv2.imread(pb, 0)
    if A is None or B is None:
        return None
    M, inl, ngood = register(A, B)
    if M is None or inl < 15:
        return {"registered": False, "inliers": inl, "matches": ngood}
    h, w = A.shape
    Wb = cv2.warpAffine(B, M, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP, borderValue=255)
    valid = cv2.warpAffine(np.full(B.shape, 255, np.uint8), M, (w, h), flags=cv2.INTER_NEAREST + cv2.WARP_INVERSE_MAP) > 0
    nA, nW = norm_img(A), norm_img(Wb)
    n0, _, st0, _ = cv2.connectedComponentsWithStats((nA > 0.35).astype(np.uint8))
    hs0 = st0[1:, cv2.CC_STAT_HEIGHT] if n0 > 1 else np.array([10])
    th = float(np.median(hs0[(hs0 > 4) & (hs0 < 60)])) if ((hs0 > 4) & (hs0 < 60)).any() else 10.0
    mx, my = int(pad_frac * w), int(pad_frac * 0.5 * h)      # the crop's padding beyond the reader's report box
    S = max(6, int(0.4 * th))                                # local search, px (scales with the type)
    res = []
    for (x, y, ww, hh) in words(nA, th):
        if x < mx or x + ww > w - mx or y < my or y + hh > h - my:
            continue
        if not valid[max(0, y - S):y + hh + S, max(0, x - S):x + ww + S].all():
            continue
        t = nA[y:y + hh, x:x + ww]
        reg = nW[max(0, y - S):y + hh + S, max(0, x - S):x + ww + S]
        if reg.shape[0] < t.shape[0] or reg.shape[1] < t.shape[1] or t.std() < 1e-3:
            continue
        r = cv2.matchTemplate(reg.astype(np.float32), t.astype(np.float32), cv2.TM_CCOEFF_NORMED)
        _, best, _, loc = cv2.minMaxLoc(r)
        u = reg[loc[1]:loc[1] + hh, loc[0]:loc[0] + ww]
        # per-digit check: a window about one figure wide, each allowed 1 px of play
        win = max(4, int(0.55 * th)); subs = []
        for c in range(0, max(1, ww - win + 1), max(2, win // 2)):
            ta = t[:, c:c + win]
            if ta.mean() < 0.08:
                continue
            bs = -1.0
            for ox in (-1, 0, 1):
                if 0 <= c + ox and c + ox + ta.shape[1] <= u.shape[1]:
                    bs = max(bs, _ncc(ta, u[:, c + ox:c + ox + ta.shape[1]]))
            subs.append(bs)
        res.append({"x": x, "y": y, "w": ww, "h": hh, "score": round(float(best), 3),
                    "digit_min": round(min(subs), 3) if subs else round(float(best), 3)})
    return {"registered": True, "inliers": inl, "matches": ngood, "scale": round(float(np.hypot(M[0, 0], M[1, 0])), 3),
            "text_height": th, "words": res, "n_words": len(res)}


def classify(r, low=0.6, digit_low=0.2, allow=2):
    """Report verdict from the word comparison.
    A word is FLAGGED if its best match in the later print is weak (score < low) or one figure-sized window inside it
    does not match (digit_min < digit_low); thresholds set on prints verified by eye as identical (99.5% of their
    words pass). Flagged words outside the report's own column (the x-range of the well-matched words: neighbouring
    columns at the crop edge) do not count. 'reprinted' if at most `allow` flagged words remain (a changed date line),
    else 'changed'; None if the blocks could not be registered."""
    if not r or not r.get("registered") or not r.get("n_words"):
        return None, None
    good = [w for w in r["words"] if w["score"] >= 0.8]
    if len(good) < 5:
        return "changed", len(r["words"])          # nothing lines up: a different print (type reset or moved away)
    xs = np.array([w["x"] for w in good]); xe = np.array([w["x"] + w["w"] for w in good])
    lo, hi = np.percentile(xs, 3) - r["text_height"], np.percentile(xe, 97) + r["text_height"]
    flagged = [w for w in r["words"] if (w["score"] < low or w["digit_min"] < digit_low) and lo <= w["x"] + w["w"] / 2 <= hi]
    r["flagged"] = flagged
    return ("reprinted" if len(flagged) <= allow else "changed"), len(flagged)


def verdict(r):
    return classify(r)[0]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("pairs"); ap.add_argument("qs", nargs="?")
    ap.add_argument("--out"); ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    P = json.load(open(a.pairs))
    os.makedirs(WORK, exist_ok=True)
    if a.cmd == "fetch":
        F = _fpt()
        jobs = {(p["a"], p["page_a"], tuple(p["box_a"])) for p in P} | {(p["b"], p["page_b"], tuple(p["box_b"])) for p in P}
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            for j, r in zip(jobs, ex.map(lambda j: fetch_one(F, a.qs, j[0], j[1], list(j[2])), jobs)):
                print(j[0], j[1], "ok" if r else "FAILED", flush=True)
        return
    out = []
    for p in P:
        pa, pb = crop_path(p["a"], p["page_a"], p["box_a"]), crop_path(p["b"], p["page_b"], p["box_b"])
        if not (os.path.exists(pa) and os.path.exists(pb)):
            continue
        res = compare(pa, pb)
        if res is None:
            continue
        out.append({**p, "image": res, "verdict": verdict(res)})
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)
    for o in sorted(out, key=lambda o: o["share_unchanged"]):
        r = o["image"]
        print(f"{o['gap']:3d}d transcribed-unchanged {o['share_unchanged']:.2f}  image: {o['verdict']}  "
              f"low words {r.get('n_low')}/{r.get('n_words')} inliers {r.get('inliers')} scale {r.get('scale')}  {o['a']} -> {o['b']}")


if __name__ == "__main__":
    main()
