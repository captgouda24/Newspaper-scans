"""Synthetic accuracy test of the Qwen4 pairwise repeat check (scripts/markets/repeat_check.py prompt).

For each report crop A of the 72 hand-picked consecutive-issue pairs:
  null  : A vs a re-scanned copy of A (slight rotation, scale, blur, gamma, noise). Truth: identical.
  swap  : A vs a copy of A in which two price-column words on different lines have been swapped, then re-scanned.
          Truth: changed (two figures moved).
Writes data/markets/local_llm_eval/repeat_synth.json and the test images to work/local_llm/synth/.
Run with the venv python (cv2): python synth_repeat.py [--limit N]
"""
import json, os, re, sys, io, base64, random, argparse
from concurrent.futures import ThreadPoolExecutor
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import chat, OPENROUTER
import samecheck as S

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
OUT = os.path.join(ROOT, "data/markets/local_llm_eval/repeat_synth.json")
IMG = os.path.join(ROOT, "work/local_llm/synth")
QS = "/tmp/claude-0/s/060958974089/scratchpad/qs"
ROWS = "/tmp/claude-0/s/060958974089/scratchpad/rows.json"
Q = ('Two printings of the same newspaper market report, one or two weeks apart: IMAGE A (earlier) and IMAGE B (later). '
     'Compare every price, figure by figure. Ignore the date line, the heading and anything outside the report. '
     'Reply with ONE JSON line: {"identical_prices": true|false, "changed": ["<item>: <A price> -> <B price>", ...]}')


def rescan(g, rng):
    h, w = g.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-0.6, 0.6), rng.uniform(0.97, 1.03))
    M[:, 2] += rng.uniform(-4, 4, 2)
    o = cv2.warpAffine(g, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=255)
    o = cv2.GaussianBlur(o, (0, 0), rng.uniform(0.4, 0.9))
    f = o.astype(np.float32) / 255
    f = f ** rng.uniform(0.8, 1.25) * rng.uniform(0.9, 1.0) + rng.uniform(0, 0.06)
    f += rng.normal(0, 0.02, f.shape)
    return np.clip(f * 255, 0, 255).astype(np.uint8)


PRICE = re.compile(r"\d")


def alto_words(tid, page, box):
    """LoC ALTO words (with digits) inside the crop, in crop pixel coordinates (crop = box padded by S.PAD)."""
    import ocr_text as O, prelocate
    prm = json.load(open(os.path.join(QS, "tasks", "params", f"{tid}.json")))
    pg = next(p for p in prm["pages"] if p["page_seq"] == page)
    fp = O.ALTO / f"{tid}_p{page}.xml"
    if not (fp.exists() and fp.stat().st_size):
        d = os.path.join(IMG, "_lookup"); os.makedirs(d, exist_ok=True)
        base, _ = S._fpt().page_service(pg, d)
        if not base:
            return None
        x = prelocate.fetch("https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/") + ".xml")
        if not x:
            return None
        O.ALTO.mkdir(parents=True, exist_ok=True); fp.write_bytes(x)
    x0, y0, x1, y1 = max(0, box[0] - S.PAD), max(0, box[1] - S.PAD), min(1, box[2] + S.PAD), min(1, box[3] + S.PAD)
    return [(w, (x0, y0, x1, y1)) for ln in O.parse_alto(fp) for w in ln["words"]
            if box[0] <= (w[0] + w[2]) / 2 <= box[2] and box[1] <= (w[1] + w[3]) / 2 <= box[3]]


def swap_alto(g, tid, page, box, rng):
    """Swap two OCR words that carry figures (prices), on different lines, of similar size and different text."""
    ws = alto_words(tid, page, box)
    if not ws:
        return None
    H, W = g.shape
    c = []
    for (a, b_, c_, d_, t, wc), (x0, y0, x1, y1) in ws:
        if len(re.findall(r"\d", t)) < 2:
            continue
        px = lambda u, lo, hi, n: int(round((u - lo) / (hi - lo) * n))
        X0, X1 = px(a, x0, x1, W) - 1, px(c_, x0, x1, W) + 1
        Y0, Y1 = px(b_, y0, y1, H) - 1, px(d_, y0, y1, H) + 1
        if X0 < 0 or Y0 < 0 or X1 > W or Y1 > H or X1 - X0 < 6 or Y1 - Y0 < 5:
            continue
        c.append((X0, Y0, X1 - X0, Y1 - Y0, re.sub(r"\W", "", t)))
    rng.shuffle(c)
    for i, a in enumerate(c):
        for b in c[i + 1:]:
            if a[4] == b[4] or abs(a[1] - b[1]) < 0.8 * max(a[3], b[3]) or not (0.6 < a[2] / b[2] < 1.6) or not (0.7 < a[3] / b[3] < 1.4):
                continue
            pa = g[a[1]:a[1] + a[3], a[0]:a[0] + a[2]].copy(); pb = g[b[1]:b[1] + b[3], b[0]:b[0] + b[2]].copy()
            o = g.copy()
            o[a[1]:a[1] + a[3], a[0]:a[0] + a[2]] = cv2.resize(pb, (a[2], a[3]))
            o[b[1]:b[1] + b[3], b[0]:b[0] + b[2]] = cv2.resize(pa, (b[2], b[3]))
            return o, [list(map(int, a[:4])), list(map(int, b[:4]))], [a[4], b[4]]
    return None


def swap(g, rng):
    """(unused) Swap two price-like words (right part of the column, different lines, similar width, different look)."""
    n = S.norm_img(g)
    n0, _, st, _ = cv2.connectedComponentsWithStats((n > 0.35).astype(np.uint8))
    hs = st[1:, cv2.CC_STAT_HEIGHT]
    ok = (hs > 4) & (hs < 60)
    th = float(np.median(hs[ok])) if ok.any() else 10.0
    ws = S.words(n, th)
    if len(ws) < 8:
        return None
    xs = np.array([x + w for x, y, w, h in ws])
    right = np.percentile(xs, 90)
    cand = [b for b in ws if b[0] + b[2] > right - 6 * th and b[0] > 0.45 * g.shape[1]]
    rng.shuffle(cand)
    for i, a in enumerate(cand):
        for b in cand[i + 1:]:
            if abs(a[1] - b[1]) < 1.5 * th or not (0.7 < a[2] / b[2] < 1.4) or not (0.7 < a[3] / b[3] < 1.4):
                continue
            pa = g[a[1]:a[1] + a[3], a[0]:a[0] + a[2]]
            pb = g[b[1]:b[1] + b[3], b[0]:b[0] + b[2]]
            rb = cv2.resize(pb, (a[2], a[3]))
            na, nb = pa.astype(np.float32), rb.astype(np.float32)
            na -= na.mean(); nb -= nb.mean()
            ncc = float((na * nb).sum() / (np.sqrt((na ** 2).sum() * (nb ** 2).sum()) + 1e-6))
            if ncc > 0.6:
                continue                         # look alike: maybe the same figure
            o = g.copy()
            o[a[1]:a[1] + a[3], a[0]:a[0] + a[2]] = rb
            o[b[1]:b[1] + b[3], b[0]:b[0] + b[2]] = cv2.resize(pa, (b[2], b[3]))
            return o, [list(map(int, a)), list(map(int, b))], ncc
    return None


def enc(g):
    im = Image.fromarray(g); f = min(1, 1600 / max(im.size)); im = im.resize((int(im.width * f), int(im.height * f)))
    b = io.BytesIO(); im.save(b, "JPEG", quality=88); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def ask(ga, gb, model="qwen/qwen4-35b-a3b"):
    m = [{"role": "user", "content": [{"type": "text", "text": "IMAGE A (earlier):"}, {"type": "image_url", "image_url": {"url": enc(ga)}},
          {"type": "text", "text": "IMAGE B (later):"}, {"type": "image_url", "image_url": {"url": enc(gb)}}, {"type": "text", "text": Q}]}]
    r = chat(OPENROUTER, model, m, max_tokens=12000)
    t = r.get("text") or ""
    v = None
    try:
        j = json.loads(t[t.index("{"):t.rindex("}") + 1]); v = j
    except Exception:
        pass
    return {"reply": t, "parsed": v, "cost": r.get("cost")}


def job(k, x):
    rng = np.random.default_rng(1000 + k)
    tid, page, box = x[5], x[9], x[7]
    g = cv2.imread(S.crop_path(tid, page, box), 0)
    if g is None:
        return []
    out = []
    nul = rescan(g, rng)
    cv2.imwrite(os.path.join(IMG, f"{tid}_null.jpg"), nul, [cv2.IMWRITE_JPEG_QUALITY, 85])
    out.append({"id": f"{tid}_null", "a": tid, "kind": "null", "truth": "identical", **ask(g, nul)})
    s = swap_alto(g, tid, page, box, random.Random(k))
    if s:
        d, boxes, ncc = s
        d = rescan(d, rng)
        cv2.imwrite(os.path.join(IMG, f"{tid}_swap.jpg"), d, [cv2.IMWRITE_JPEG_QUALITY, 85])
        out.append({"id": f"{tid}_swap", "a": tid, "kind": "swap", "truth": "changed", "boxes": boxes, "ocr": ncc,
                    "shape": list(g.shape), **ask(g, d)})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int, default=0); ap.add_argument("--par", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(IMG, exist_ok=True)
    rows = json.load(open(ROWS))
    if a.limit:
        rows = rows[:a.limit]
    res = []
    with ThreadPoolExecutor(a.par) as ex:
        for r in ex.map(lambda kx: job(*kx), enumerate(rows)):
            res += r
            for z in r:
                p = z["parsed"] or {}
                print(z["kind"], z["a"], p.get("identical_prices"), (p.get("changed") or [])[:3], flush=True)
    json.dump(res, open(OUT, "w"), indent=1)
    for kind in ("null", "swap"):
        z = [r for r in res if r["kind"] == kind]
        right = sum(1 for r in z if r["parsed"] and r["parsed"].get("identical_prices") == (kind == "null"))
        bad = sum(1 for r in z if not r["parsed"])
        print(f"{kind}: {right}/{len(z)} right, {bad} unparsed, cost ${sum(r['cost'] or 0 for r in z):.3f}")
