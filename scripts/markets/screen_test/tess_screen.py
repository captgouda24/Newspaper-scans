"""Second, independent OCR screen for market reports: tesseract on our own page images (no LoC OCR, no model).

Looks for what a market report is made of: a block of short lines that END in a price (60c, 1 25, $4.50, 30@35,
12½) and name farm goods (wheat, corn, butter, eggs, hogs...). A page is flagged when some text block has at least
MIN_PRICE_LINES price-ending lines and MIN_GOODS goods words, or a market heading with some price lines.

  python3 -I scripts/markets/screen_test/tess_screen.py PAGES_DIR [--width 4000] [--jobs 4]
     -> PAGES_DIR/<page_id>/tess.json {"flag", "blocks": [{"bbox", "price_lines", "goods", "heading", "distant",
        "text"}], "n_words", "seconds"}

Uses stitched_<width>.png if views.py made one at that width, else stitches the tiles itself.
"""
import argparse, concurrent.futures as cf, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from views import stitch  # noqa: E402

PRICE_END = re.compile(r"(\$\s?\d+([.,]\d\d)?|\d+\s?(c|cts|ct|¢)\.?|\d+\s?[@a]\s?\$?\d+[½¼¾]?|\d+[½¼¾]|\d{1,3}[.,]\d\d|\d{1,3}\s\d\d|@\s?\d+)\s*[.,]?$", re.I)
GOODS = re.compile(r"\b(wheat|corn|oats|rye|barley|flour|meal|bran|shorts|hay|straw|butter|eggs|cheese|lard|tallow|hogs?|"
                   r"cattle|steers|cows|sheep|lambs|calves|veal|beef|pork|hams?|bacon|shoulders|sides|chickens|hens|"
                   r"turkeys|ducks|geese|poultry|potatoes|apples|beans|onions|hides|pelts|wool|feathers|beeswax|honey|"
                   r"timothy|clover|flax|seed|coal|wood|salt|sugar|coffee|molasses)\b", re.I)
HEAD = re.compile(r"\b(markets?|prices? (paid|current)|quotations|corrected (weekly|every)|produce|grain and|live ?stock)\b", re.I)
DIST = re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|"
                  r"milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? joseph|denver|"
                  r"cleveland|indianapolis|louisville|london", re.I)
MIN_PRICE_LINES, MIN_GOODS = 4, 3


PRICE_ANY = re.compile(r"(\$\s?\d|\d\s?(c|cts|ct|¢)\b|\d\s?[@]\s?\d|\d+[½¼¾]|\b\d{1,3}[.,]\d\d\b|\b\d{1,2}\s?a\s?\d{1,2}\b)", re.I)
WINDOW, MIN_GOODS_LINES, MIN_PRICES = 14, 4, 6


def columns(img):
    """Column strips (x0, x1) from the vertical whitespace profile of the page's middle band; [] if none found."""
    import numpy as np
    a = np.asarray(img.convert("L"))
    H, W = a.shape
    band = a[int(H * .1):int(H * .9)] < 150
    dark = band.mean(axis=0)
    k = max(3, W // 400)
    sm = np.convolve(dark, np.ones(k) / k, mode="same")
    rule = dark > 0.35                                     # column rules: thin, nearly solid vertical lines
    gap = (sm < 0.012) | rule
    cuts, x = [], 0
    while x < W:
        if gap[x]:
            y = x
            while y < W and gap[y]:
                y += 1
            cuts.append((x + y) // 2); x = y
        else:
            x += 1
    cuts = [0] + cuts + [W]
    strips = [(a0, b0) for a0, b0 in zip(cuts, cuts[1:]) if b0 - a0 > W * 0.06]
    return strips if 3 <= len(strips) <= 12 else []


def tess(img, psm):
    tmp = f"/tmp/tess_{os.getpid()}.png"
    img.save(tmp)
    try:
        return subprocess.run(["tesseract", tmp, "-", "--psm", str(psm), "tsv"], capture_output=True, text=True,
                              timeout=1800).stdout
    finally:
        os.remove(tmp)


def ocr_lines(img_path):
    """Lines in reading order, column by column: [(text, [x0,y0,x1,y1] in page px, column index)]."""
    from PIL import Image
    img = Image.open(img_path)
    W, H = img.size
    strips = columns(img) or [(0, W)]
    out = []
    for ci, (x0, x1) in enumerate(strips):
        tsv = tess(img.crop((x0, 0, x1, H)), 4 if len(strips) > 1 else 1)
        lines = {}
        for row in tsv.splitlines()[1:]:
            f = row.split("\t")
            if len(f) < 12 or f[0] != "5" or not f[11].strip():
                continue
            key = (int(f[2]), int(f[3]), int(f[4]))
            x, y, w, h = map(int, f[6:10])
            L = lines.setdefault(key, {"w": [], "b": [x + x0, y, x + x0 + w, y + h]})
            L["w"].append(f[11]); b = L["b"]
            L["b"] = [min(b[0], x + x0), min(b[1], y), max(b[2], x + x0 + w), max(b[3], y + h)]
        for k in sorted(lines, key=lambda k: lines[k]["b"][1]):
            out.append((" ".join(lines[k]["w"]), lines[k]["b"], ci))
    return out, len(strips)


def screen(img_path):
    from PIL import Image
    W, H = Image.open(img_path).size
    lines, n_cols = ocr_lines(img_path)
    hits = []
    for ci in sorted({c for _, _, c in lines}):
        col = [(t, b) for t, b, c in lines if c == ci]
        i = 0
        while i < len(col):
            win = col[i:i + WINDOW]
            gl = sum(bool(GOODS.search(t)) for t, _ in win)
            pr = sum(len(PRICE_ANY.findall(t)) for t, _ in win)
            pe = sum(bool(PRICE_END.search(t)) for t, _ in win)
            if gl >= MIN_GOODS_LINES and pr >= MIN_PRICES:
                j = i + WINDOW                                      # extend while the next lines keep the pattern
                while j < len(col) and (GOODS.search(col[j][0]) or PRICE_ANY.search(col[j][0])):
                    j += 1
                blk = col[i:j]
                texts = [t for t, _ in blk]
                x0 = min(b[0] for _, b in blk); y0 = min(b[1] for _, b in blk)
                x1 = max(b[2] for _, b in blk); y1 = max(b[3] for _, b in blk)
                ctx = " ".join(t for t, _ in col[max(0, i - 3):i + 4])
                hits.append({"bbox": [round(x0 / W, 3), round(y0 / H, 3), round(x1 / W, 3), round(y1 / H, 3)],
                             "goods_lines": gl, "prices": pr, "price_end_lines": pe,
                             "heading": next((t for t, _ in col[max(0, i - 3):i + 3] if HEAD.search(t)), None),
                             "distant": bool(DIST.search(ctx)), "text": " | ".join(texts)[:300]})
                i = j
            else:
                i += 1
    return {"flag": bool(hits), "flag_local": any(not x["distant"] for x in hits), "blocks": hits,
            "n_words": sum(len(t.split()) for t, _, _ in lines), "n_columns": n_cols}


def do_page(d, width):
    outp = os.path.join(d, "tess.json")
    if os.path.exists(outp):
        return outp
    t0 = time.time()
    st = os.path.join(d, f"stitched_{width}.png")
    if not os.path.exists(st):
        stitch(d, width).save(st, optimize=True)
    r = screen(st)
    r["seconds"] = round(time.time() - t0, 1); r["width"] = width
    json.dump(r, open(outp, "w"), indent=1)
    return outp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", nargs="+"); ap.add_argument("--width", type=int, default=4000); ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    dirs = [os.path.join(p, x) for p in a.pages for x in sorted(os.listdir(p)) if os.path.isfile(os.path.join(p, x, "tiles.json"))]
    os.environ["OMP_THREAD_LIMIT"] = "1"
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        for f in ex.map(do_page, dirs, [a.width] * len(dirs)):
            r = json.load(open(f))
            print(f"{f}: flag={r['flag']} local={r['flag_local']} blocks={len(r['blocks'])} {r['seconds']}s", flush=True)


if __name__ == "__main__":
    main()
