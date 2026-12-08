#!/usr/bin/env python3
"""Town-heading index for a Dun Reference Book volume. No model, no paid service; only tile.loc.gov.

Every town in the book starts with a heading such as `CUMBERLAND, Cass Co.--5 D`, followed by
`Population 637--A Banking Town`. Big cities get a centred heading (`DAVENPORT, IOWA.`) and a line
`Population 39,797 (State Census 1905.)--Location on Map`, and their listing runs in its own band of columns
below. A firm's town is the last heading before it in reading order: image, page side (L, R), band, column,
height on the page.

Sources, combined because each misses headings the other reads:
  * our own tesseract run on each column strip at full resolution (one thread each, 4 at a time);
  * the Library of Congress OCR (ALTO XML with word positions). Its lines often run across columns, or across
    the whole spread, so they are split into columns word by word.
Column edges come from the page image, found the same way as scripts/dun/crops.py (text box per page, five
equal columns), or from a task's crops.json when one is given.

Checks: headings must run in alphabetical order. The longest alphabetical run is trusted (alpha_ok=1); for the
rest, a reading by the other source or a one-letter OCR repair (G/C, O/C, B/R...) that fits is used instead,
and anything still out of order keeps alpha_ok=0 and is not used to assign towns.

Usage:
  python3 scripts/dun_geo/town_index.py <loc_id> <first_image> <last_image> [--out FILE] [--cache DIR] [--crops DIR]
Output, one row per heading: loc_id, image, side, band, column, x, y, kind (town / wide / missing_name / rule),
town, county, grid, population, alpha_ok, src (tess / alto / both), alt (the other reading), repaired, ocr.
`missing_name` = a population line with no readable heading above it. `rule` = a full-width rule (a band break).
The functions here are also used by assign_towns.py.
"""
import argparse, bisect, csv, difflib, json, os, re, subprocess, sys, shutil
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

A = '{http://www.loc.gov/standards/alto/ns-v3#}'   # 1900-24 items; the pre-1900 items use ns-v4 (alto_ns)


def alto_ns(root):
    return root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ''
BASE = "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{id}:{img:04d}"
ALTO = "https://tile.loc.gov/storage-services/service/stb/stbdandb/{id}/{img:04d}.alto.xml"
# the comma after the town is often read as "." or lost in the 1918-24 type ("LAKETON Wabash Co.", "LAPEL. Madison Co.")
# and a county can be read in lower case ("LAKEVILLE. st. Joseph Co.")
# "Go." and "C0." for "Co.", a county read with a digit first ("8tory Co." = Story); a one- or two-letter county
# only when the map grid follows ("COOL, W Co.—6 F")
HEAD = re.compile(r"\b([A-Z]{2}[A-Z'.\- ]*[A-Z])\s*[,.]?\s+([A-Za-z0-9][A-Za-z.'\- ]*?)\s+[CG][oe0]\b\.?(.*)$")
# a heading broken over two lines: "LAPORTE," then "LAPORTE CO.—1 C" (1920)
HEAD1 = re.compile(r"^\W*([A-Z]{2}[A-Z'.\- ]*[A-Z])\s*,\s*$")
HEAD2 = re.compile(r"^\W*([A-Z][A-Za-z.'\- ]*?)\s+C[oOe0]\b\.?(.*)$")
WIDE = re.compile(r"([A-Z]{2}[A-Z'.\- ]*[A-Z])\s*,\s*([A-Z]{3,}|[A-Z][a-z]+)\.?")
POP = re.compile(r"\bPop(?:u\w*|\.)\s*([\d,]+)")
CITY = re.compile(r"Census|Location on Map")
GRID = re.compile(r"(\d{1,2})\s*([A-Z])\b")
CONFUSE = {"G": "C", "C": "G", "O": "C", "Q": "GO", "B": "R", "R": "B", "E": "F", "F": "E", "I": "L", "L": "I",
           "H": "M", "M": "H", "U": "O", "D": "O", "S": "B", "T": "I"}


def norm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def fix_case(t):
    """Upper-case words that are mostly capitals ("COLUMBUS CiTY" -> "COLUMBUS CITY"), so HEAD sees the town."""
    def f(m):
        w = m.group(0)
        up = sum(c.isupper() for c in w)
        return w.upper() if len(w) >= 3 and w[0].isupper() and up >= 2 and up >= 0.6 * len(w) else w
    return re.sub(r"[A-Za-z]+", f, t)


def fix_town(t):
    """OCR repairs that are safe for town names: Q not followed by U is G (QRANGER, STERLINQ), 0 is O."""
    t = re.sub(r"Q(?!U)", "G", t.upper())
    return re.sub(r"(?<=[A-Z])0|0(?=[A-Z])", "O", t)


# last word of a firm name ending in "Co." ("Davis SEAN Telephone Co."): never a county
FIRM_WORDS = set("""TELEPHONE LUMBER GRAIN ELEVATOR MFG HARDWARE MERCANTILE SUPPLY LAND OIL BROS IMPLEMENT FURNITURE
DRUG MILLING MILL CREAMERY PRODUCE BRICK TILE GAS LIGHT ELECTRIC POWER WATER ICE TRUST INVESTMENT REALTY LOAN CIGAR
MACHINE CEMENT SHOE GOODS STORE PACKING CANNING PRINTING PUBLISHING CONSTRUCTION MANUFACTURING MOTOR AUTO WAGON
CARRIAGE COOPERATIVE CLOTHING BANKING BANK STOVE PUMP NAIL SONS SON TOBACCO COMMISSION""".split())


def bad_town(t):
    """Readings that are not town names: Roman-numeral-like rating marks ("III", "IL L", "II. E") and the like."""
    n = norm(t)
    return (len(n) < 3 or len(set(n)) < 2 or re.fullmatch(r"[IVXL]+[A-Z]?", n) is not None
            or not re.search(r"[AEIOUY]", n))


def curl(url, out):
    return subprocess.run(["curl", "-sf", "--retry", "5", "--retry-delay", "3", "-o", out, url]).returncode == 0


def fetch_alto(loc_id, img, cache):
    os.makedirs(cache, exist_ok=True)
    f = os.path.join(cache, f"{loc_id}_{img:04d}.alto.xml")
    if not os.path.exists(f) or os.path.getsize(f) < 1000:
        if not curl(ALTO.format(id=loc_id, img=img), f + ".part"):
            return None
        os.replace(f + ".part", f)
    return f


def geometry(loc_id, img, cache, crops_dir=None):
    """{'L': [6 x-boundaries], 'R': [...]} in full-resolution pixels."""
    gf = os.path.join(cache, f"{loc_id}_{img:04d}_geo.json")
    if os.path.exists(gf):
        return json.load(open(gf))
    geo = {}
    cj = crops_dir and os.path.join(crops_dir, f"{loc_id}_{img:04d}_crops.json")
    if cj and os.path.exists(cj):
        cols = {}
        for c in json.load(open(cj)):
            x, y, w, h = map(int, c["iiif_full_res"].split("/")[-4].split(","))
            cols.setdefault(c["side"], {})[c["column"]] = (x, x + w)
        for side, cs in cols.items():
            # crops overlap their neighbours by 6% of a column on each side: take the midpoints
            b = [cs[1][0] + 0.06 / 1.12 * (cs[1][1] - cs[1][0])]
            b += [(cs[i][1] + cs[i + 1][0]) / 2 for i in range(1, 5)]
            b += [cs[5][1] - 0.06 / 1.12 * (cs[5][1] - cs[5][0])]
            geo[side] = b
    else:
        geo.update(text_box_columns(loc_id, img, cache))
    json.dump(geo, open(gf, "w"))
    return geo


def text_box_columns(loc_id, img, cache):
    """Port of scripts/dun/crops.py's page finder, at 25% scale: text box of each page, five equal columns."""
    import numpy as np
    from PIL import Image, ImageFilter
    f = os.path.join(cache, f"{loc_id}_{img:04d}_q.jpg")
    if not os.path.exists(f):
        curl(BASE.format(id=loc_id, img=img) + "/full/pct:25/0/default.jpg", f)
    im = Image.open(f).convert("L")
    a = np.asarray(im).astype(float); H, W = a.shape
    mid = a[int(H * .15):int(H * .85), int(W * .05):int(W * .95)]
    paper_l, dark = np.percentile(mid, 50), np.percentile(mid, 2)
    ink = a < paper_l - 0.45 * (paper_l - dark)
    def span(m, t):
        i = np.where(m > t)[0]
        return (int(i[0]), int(i[-1])) if len(i) else None
    out = {}
    for side, (x0, x1) in (("L", (0, W // 2)), ("R", (W // 2, W))):
        blur = np.asarray(im.crop((x0, 0, x1, H)).filter(ImageFilter.BoxBlur(20))).astype(float)
        paper = blur > 0.6 * paper_l
        pr, pc = span(paper.mean(1), 0.5), span(paper.mean(0), 0.5)
        if not pr or not pc:
            continue
        sub = ink[:, x0:x1].copy(); sub[~paper] = False
        m = 15; sub[:pr[0] + m] = False; sub[pr[1] - m:] = False; sub[:, :pc[0] + m] = False; sub[:, pc[1] - m:] = False
        cols = np.convolve(sub.mean(0), np.ones(13) / 13, "same")
        on = cols > 0.04; runs = []; st = None
        for x, v in enumerate(list(on) + [False]):
            if v and st is None: st = x
            if not v and st is not None: runs.append((st, x - 1)); st = None
        merged = []
        for r in runs:
            if merged and r[0] - merged[-1][1] < 35: merged[-1] = (merged[-1][0], r[1])
            else: merged.append(r)
        runs = [r for r in merged if r[1] - r[0] >= 40]
        if not runs:
            continue
        left, right = (runs[0][0] + x0) * 4, (runs[-1][1] + x0) * 4
        if right - left < 0.25 * W * 4:
            continue
        out[side] = [left + (right - left) * i / 5 for i in range(6)]
    return out


def locate(x, geo):
    sides = [s for s in ("L", "R") if s in geo]
    side = min(sides, key=lambda s: 0 if geo[s][0] - 40 <= x <= geo[s][-1] + 40 else
               min(abs(x - geo[s][0]), abs(x - geo[s][-1])))
    b = geo[side]; col = 1
    for i in range(1, len(b) - 1):
        if x >= b[i] - 15:
            col = i + 1
    return side, col


def alto_lines(path, geo):
    """LoC OCR lines split into columns word by word, plus whole lines (for city headings) and rules."""
    root = ET.parse(path).getroot()
    A = alto_ns(root)
    page = root.find(f".//{A}Page"); W, H = int(float(page.get("WIDTH"))), int(float(page.get("HEIGHT")))
    parts, whole, rules = [], [], []
    for ln in root.iter(A + "TextLine"):
        x, y, w, h = (int(float(ln.get(k))) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        ws = [(int(float(s.get("HPOS"))), s.get("CONTENT", ""), int(float(s.get("VPOS", y))))
              for s in ln.findall(A + "String")]
        t = " ".join(c for _, c, _ in ws).strip()
        if not re.search(r"[A-Za-z0-9]{2}", t):
            if w > 0.25 * W and h < 45:
                rules.append(dict(x=x, y=y, w=w, h=h))
            continue
        whole.append(dict(x=x, y=y, w=w, h=h, text=t))
        cur = None
        for wx, c, wy in ws:
            if not c.strip():
                continue
            loc = locate(wx, geo)
            if cur is None or loc != cur["loc"]:
                # a line run across columns takes the top of its highest word: use each piece's own words
                cur = dict(x=wx, y=wy, w=0, h=h, text=c, src="alto", side=loc[0], col=loc[1], loc=loc)
                parts.append(cur)
            else:
                cur["text"] += " " + c
                cur["y"] = min(cur["y"], wy)
    return parts, whole, rules, W, H


def compact_geometry(d, ncol=None):
    """Column edges from the LoC OCR word boxes alone (no image request): {'L': [edges], 'R': [...]}.
    A two-page microfilm spread (1900-24) is wider than tall and gives L and R; a single page (pre-1900) gives L only.
    Columns are the runs of word coverage between empty gutters; if that does not give a plausible count, the text
    box is cut into `ncol` equal columns (5 for spreads, 6 for 1875-99 pages, 4 for 1860s-70s pages)."""
    import numpy as np
    W, H = d["W"], d["H"]
    words = [w for ln in d["lines"] for w in ln[4] if w[4].strip() and H * 0.06 < w[1] < H * 0.97 and w[2] < W * 0.2]
    if len(words) < 40:
        return {}
    cov = np.zeros(W // 8 + 2)
    for x, y, w, h, t in words:
        cov[x // 8:(x + w) // 8 + 1] += 1
    sides = {}
    if W > 1.15 * H:
        mid = cov[int(len(cov) * .4):int(len(cov) * .6)]
        cut = (int(len(cov) * .4) + int(np.argmin(np.convolve(mid, np.ones(5), "same")))) * 8
        sides = {"L": (0, cut), "R": (cut, W)}
    else:
        sides = {"L": (0, W)}
    out = {}
    for side, (x0, x1) in sides.items():
        c = cov[x0 // 8:x1 // 8 + 1]
        if c.sum() == 0:
            continue
        c = np.convolve(c, np.ones(3) / 3, "same")
        thr = 0.3 * np.percentile(c[c > 0], 75)   # gutters still hold a few words of long lines
        on = c > thr; runs, st = [], None
        for i, v in enumerate(list(on) + [False]):
            if v and st is None: st = i
            if not v and st is not None: runs.append([st, i - 1]); st = None
        merged = []
        for r in runs:   # gutters are wider than word gaps: join runs split by a short gap
            if merged and r[0] - merged[-1][1] < 4: merged[-1][1] = r[1]
            else: merged.append(r)
        width = sum(r[1] - r[0] for r in merged)
        runs = [r for r in merged if r[1] - r[0] > 0.04 * width]
        if not runs:
            continue
        left, right = x0 + runs[0][0] * 8, x0 + runs[-1][1] * 8 + 8
        n = ncol or (5 if len(sides) == 2 else 6)
        ok = (len(runs) == ncol) if ncol else (len(runs) == 5 if len(sides) == 2 else 4 <= len(runs) <= 6)
        if ok:
            edges = [left] + [x0 + (runs[i][1] + runs[i + 1][0]) * 4 + 4 for i in range(len(runs) - 1)] + [right]
        else:
            edges = [left + (right - left) * i / n for i in range(n + 1)]
        out[side] = edges
    return out


def compact_lines(d, geo):
    """alto_lines() for the compact OCR copy written by scripts/dun_near/fetch_alto_lines.py."""
    W, H = d["W"], d["H"]
    parts, whole, rules = [], [], []
    for x, y, w, h, ws in d["lines"]:
        t = " ".join(c[4] for c in ws).strip()
        if not re.search(r"[A-Za-z0-9]{2}", t):
            if w > 0.25 * W and h < 45:
                rules.append(dict(x=x, y=y, w=w, h=h))
            continue
        whole.append(dict(x=x, y=y, w=w, h=h, text=t))
        cur = None
        for wx, wy, ww, wh, c in ws:
            if not c.strip():
                continue
            loc = locate(wx, geo)
            if cur is None or loc != cur["loc"]:
                cur = dict(x=wx, y=wy, w=0, h=h, text=c, src="alto", side=loc[0], col=loc[1], loc=loc)
                parts.append(cur)
            else:
                cur["text"] += " " + c
                cur["y"] = min(cur["y"], wy)
    return parts, whole, rules, W, H


def _strip(loc_id, img, side, c, rx, rw, H, cache):
    tsv = os.path.join(cache, f"{loc_id}_{img:04d}_{side}{c}_{rx}.tsv")
    if not os.path.exists(tsv):
        jpg = tsv[:-4] + ".jpg"
        if not curl(BASE.format(id=loc_id, img=img) + f"/{rx},0,{rw},{H}/full/0/default.jpg", jpg):
            return []
        part = tsv[:-4] + "_part"
        # one thread per tesseract: several run side by side, and OpenMP threads stall each other
        subprocess.run(["tesseract", jpg, part, "--psm", "6", "tsv"], capture_output=True,
                       env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        os.remove(jpg)
        if not os.path.exists(part + ".tsv"):
            return []
        os.replace(part + ".tsv", tsv)
    words = {}
    for row in csv.DictReader(open(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] != "5" or not (row["text"] or "").strip():
            continue
        words.setdefault((row["block_num"], row["par_num"], row["line_num"]), []).append(row)
    out = []
    for ws in words.values():
        xs = [int(w["left"]) for w in ws]; ys = [int(w["top"]) for w in ws]
        xe = [int(w["left"]) + int(w["width"]) for w in ws]; ye = [int(w["top"]) + int(w["height"]) for w in ws]
        out.append(dict(x=rx + min(xs), y=min(ys), w=max(xe) - min(xs), h=max(ye) - min(ys),
                        text=" ".join(w["text"] for w in ws), src="tess", side=side, col=c))
    return out


def have_tesseract():
    return bool(shutil.which("tesseract")) and not os.environ.get("DUN_NO_TESSERACT")


def tess_lines(loc_id, img, geo, H, cache, workers=4):
    if not have_tesseract():
        return []  # LoC OCR only (main() prints a warning)
    jobs = []
    for side in ("L", "R"):
        if side not in geo:
            continue
        b = geo[side]
        for c in range(1, len(b)):
            rx = max(int(b[c - 1] - 25), 0)
            jobs.append((loc_id, img, side, c, rx, int(b[c] - b[c - 1] + 50), H, cache))
    with ThreadPoolExecutor(workers) as ex:
        return [l for part in ex.map(lambda j: _strip(*j), jobs) for l in part]


def page_lines(loc_id, img, cache, crops_dir=None):
    """All column lines (both sources) of one image, plus whole LoC lines and rules, and the geometry."""
    geo = geometry(loc_id, img, cache, crops_dir)
    if not geo:
        return [], [], [], geo
    f = fetch_alto(loc_id, img, cache)
    parts, whole, rules, W, H = alto_lines(f, geo) if f else ([], [], [], 0, 0)
    if not H:
        H = 8000
    return parts + tess_lines(loc_id, img, geo, H, cache), whole, rules, geo


def headings(lines, whole, rules, geo):
    colw = (geo["L"][-1] - geo["L"][0]) / (len(geo["L"]) - 1) if "L" in geo else 800
    hs_ = sorted(l["h"] for l in lines if l["h"] > 5)
    med_h = hs_[len(hs_) // 2] if hs_ else 35
    found = []
    joined = []
    for l in lines:
        m1 = HEAD1.match(l["text"])
        if m1:
            nxt = [k for k in lines if k["src"] == l["src"] and k["side"] == l["side"] and k["col"] == l["col"]
                   and 0 < k["y"] - l["y"] <= 90]
            nxt.sort(key=lambda k: k["y"])
            if nxt and HEAD2.match(nxt[0]["text"]):
                joined.append(dict(l, text=l["text"].strip() + " " + re.sub(r"\sCO\b", " Co", nxt[0]["text"].strip())))
    for l in list(lines) + joined:
        m = HEAD.search(fix_case(l["text"]))
        if not m or bad_town(m.group(1)):
            continue
        g = GRID.search(m.group(3) or "")
        nc = len(re.sub(r"[^A-Za-z]", "", m.group(2)))
        cw = re.sub(r"[^A-Za-z ]", "", m.group(2)).split()
        if cw and cw[-1].upper() in FIRM_WORDS:
            continue
        if nc >= 3 or (nc >= 1 and g and g.start() <= 4):
            found.append(dict(x=l["x"], y=l["y"], side=l["side"], column=l["col"], src=l["src"], kind="town",
                              town=fix_town(m.group(1).strip()), county=re.sub(r"^8", "S", m.group(2).strip()),
                              grid=f"{g.group(1)} {g.group(2)}" if g else "", ocr=l["text"]))
    # big-city headings: a short line of tall type spanning columns (LoC OCR keeps it whole)
    for l in whole:
        mw = WIDE.search(l["text"])
        # a city heading names county and state in capitals ("DAVENPORT, IOWA.", "CHICAGO, COOK CO., ILL."); a small
        # town's heading ("JESUP, Buchanan Co.—3 J") read as one tall line across columns is not a city
        if (mw and mw.start(1) <= 3 and l["w"] > 1.4 * colw and len(l["text"].split()) <= 8
                and l["h"] >= 1.6 * med_h and "OFFICE" not in l["text"]
                and re.search(r"[A-Z]{3,}|\bIowa\b|\bOhio\b|\bUtah\b", fix_case(l["text"][mw.end(1):]))):
            side, _ = locate(l["x"] + l["w"] / 2, geo)
            found.append(dict(x=l["x"], y=l["y"], side=side, column=0, src="alto", kind="wide",
                              town=mw.group(1).strip(), county="", grid="", ocr=l["text"]))
    # the same heading read twice (both sources, or neighbouring strips): keep one
    found.sort(key=lambda h: (h["kind"] != "wide", h["src"] != "tess", h["y"]))
    kept = []
    for h in found:
        def same(k):
            if k["kind"] != h["kind"] or abs(k["y"] - h["y"]) >= 50 or k["side"] != h["side"]:
                return False
            if abs(k["column"] - h["column"]) > 1:
                return False
            a, b = norm(k["town"]), norm(h["town"])
            return (k["column"] == h["column"] or a.endswith(b) or b.endswith(a)
                    or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75)
        dup = [k for k in kept if same(k)]
        if not dup:
            kept.append(h); continue
        k = dup[0]
        if norm(k["town"]) == norm(h["town"]):
            if k["src"] != h["src"]:
                k["src"] = "both"
        else:
            k.setdefault("alt", h["town"])
            if norm(h["town"]).endswith(norm(k["town"])):  # a clipped reading: keep the longer one
                k["town"], k["alt"] = h["town"], k["town"]
    found = kept
    # population lines: attach to their heading; city population lines open a city band; others with no
    # heading are towns whose name could not be read
    for l in sorted(lines, key=lambda l: l["src"] != "tess"):
        p = POP.search(l["text"])
        if not p:
            continue
        pop = p.group(1).replace(",", "")
        side, col = l["side"], l["col"]
        near = lambda h, d: h["side"] == side and 0 <= l["y"] - h["y"] <= d
        above = [h for h in found if (h["kind"] in ("town", "missing_name") and near(h, 140)
                                      and abs(h["column"] - col) <= 1) or (h["kind"] == "wide" and near(h, 300))]
        if above:
            above[-1].setdefault("population", pop)
            continue
        if any(h["kind"] in ("missing_name", "wide") and h["side"] == side and abs(h["y"] - l["y"]) < 120
               for h in found):
            continue
        if CITY.search(l["text"]):
            # a city whose centred heading was not read: name it from the column-strip pieces just above
            bits = sorted((m for m in lines if m["src"] == "tess" and m["side"] == side
                           and 20 <= l["y"] - m["y"] <= 220 and re.search(r"[A-Z]{3}", m["text"])),
                          key=lambda m: m["x"])
            joined = "".join(re.sub(r"[^A-Z,. ]", "", m["text"]) for m in bits)
            mw = WIDE.search(joined)
            found.append(dict(x=l["x"], y=l["y"] - 100, side=side, column=0, src="tess", kind="wide",
                              town=mw.group(1).strip() if mw else "?", county="", grid="", population=pop,
                              ocr=joined + " / " + l["text"]))
        else:
            found.append(dict(x=l["x"], y=l["y"] - 30, side=side, column=col, src=l["src"], kind="missing_name",
                              town="?", county="", grid="", population=pop, ocr=l["text"]))
    for r in rules:
        side, _ = locate(r["x"] + r["w"] / 2, geo)
        b = geo[side]
        if r["w"] > 0.6 * (b[-1] - b[0]):
            found.append(dict(x=r["x"], y=r["y"], side=side, column=0, src="alto", kind="rule", town="",
                              county="", grid="", ocr=""))
    for side in ("L", "R"):
        cuts = sorted(h["y"] for h in found if h["side"] == side and h["kind"] in ("wide", "rule"))
        for h in found:
            if h["side"] == side:
                h["band"] = sum(1 for c in cuts if c <= h["y"])
    return found


def order_key(h):
    return (int(h["image"]), h["side"], int(h["band"]), int(h["column"]), int(h["y"]))


def lnds(seq):
    """Indices of a longest non-decreasing subsequence."""
    tails, tidx, prev = [], [], [-1] * len(seq)
    for i, v in enumerate(seq):
        j = bisect.bisect_right(tails, v)
        if j == len(tails): tails.append(v); tidx.append(i)
        else: tails[j] = v; tidx[j] = i
        prev[i] = tidx[j - 1] if j else -1
    out, i = set(), tidx[-1] if tidx else -1
    while i >= 0:
        out.add(i); i = prev[i]
    return out


def okey(t):
    """Dun's filing order: Mc before every other M name (MCVEIGH, then MACEDONIA), ST./MT./FT. as SAINT/MOUNT/FORT."""
    t = re.sub(r"^\W*(ST|STE)\b\.?", "SAINT", (t or "").upper())
    t = re.sub(r"^\W*MT\b\.?", "MOUNT", t); t = re.sub(r"^\W*FT\b\.?", "FORT", t)
    n = norm(t)
    return "M@" + n[2:] if n.startswith("MC") else n


def check_order(rows):
    named = [h for h in rows if h["kind"] in ("town", "wide") and h["town"] != "?"]
    ok = lnds([okey(h["town"]) for h in named])
    trusted = sorted(ok)
    for i, h in enumerate(named):
        h["alpha_ok"] = int(i in ok)
    # repair the rest: the other reading, or a one-letter OCR confusion, that sorts between trusted neighbours
    for i, h in enumerate(named):
        if h["alpha_ok"]:
            continue
        j = bisect.bisect_left(trusted, i)
        lo = okey(named[trusted[j - 1]]["town"]) if j else ""
        hi = okey(named[trusted[j]]["town"]) if j < len(trusted) else "~"
        t = h["town"]
        cands = [h["alt"]] if h.get("alt") else []
        for k, ch in enumerate(t):
            for c2 in CONFUSE.get(ch, ""):
                cands.append(t[:k] + c2 + t[k + 1:])
        # first letters lost ("ULKNER" between FARSON and FAYETTE = FAULKNER, "MESTON" = HUMESTON): the
        # neighbours' common prefix put in front of the reading
        pre = os.path.commonprefix([lo, hi]) if lo and hi != "~" else ""
        if pre and not norm(t).startswith(pre[0]) and len(norm(t)) >= 4 and " " not in t.strip():
            cands.append(pre + t.strip())
        for c in cands:
            if c and lo <= okey(c) <= hi:
                h["repaired"] = h["town"]; h["town"] = c; h["alpha_ok"] = 1
                break
    for h in rows:
        h.setdefault("alpha_ok", "")
    return rows


def build(loc_id, first, last, cache, crops_dir=None):
    rows = []
    for img in range(first, last + 1):
        lines, whole, rules, geo = page_lines(loc_id, img, cache, crops_dir)
        if not geo:
            print(f"image {img}: no text pages found", file=sys.stderr)
            continue
        for h in headings(lines, whole, rules, geo):
            h["image"] = img
            rows.append(h)
    rows.sort(key=order_key)
    return check_order(rows)


FIELDS = ["loc_id", "image", "side", "band", "column", "x", "y", "kind", "town", "county", "grid", "population",
          "alpha_ok", "src", "alt", "repaired", "ocr"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("loc_id"); ap.add_argument("first", type=int); ap.add_argument("last", type=int)
    ap.add_argument("--out"); ap.add_argument("--crops", help="folder with <loc_id>_<img>_crops.json from crops.py")
    ap.add_argument("--cache", default=os.environ.get("DUN_ALTO_CACHE", "/tmp/dun_alto"))
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    if not have_tesseract():
        print("WARNING: tesseract not found; using the LoC OCR only (misses some headings). "
              "Install it if you can: apt-get install tesseract-ocr / brew install tesseract", file=sys.stderr)
    rows = build(a.loc_id, a.first, a.last, a.cache, a.crops)
    out = open(a.out, "w", newline="") if a.out else sys.stdout
    w = csv.DictWriter(out, FIELDS, extrasaction="ignore")
    w.writeheader()
    for h in rows:
        w.writerow(dict(h, loc_id=a.loc_id, x=int(h["x"]), y=int(h["y"])))
    named = [h for h in rows if h["kind"] in ("town", "wide")]
    print(f"{len(named)} headings ({sum(h['kind'] == 'wide' for h in named)} cities), "
          f"{sum(h['alpha_ok'] == 0 for h in named)} still out of alphabetical order, "
          f"{sum(1 for h in named if h.get('repaired'))} repaired, "
          f"{sum(h['kind'] == 'missing_name' for h in rows)} with no readable name", file=sys.stderr)


if __name__ == "__main__":
    main()
