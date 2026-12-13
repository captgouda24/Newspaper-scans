#!/usr/bin/env python3
"""OCR the published census tables of incorporated-place populations (stage 1 of the census place list).

Sources (all public-domain US Census volumes, PDFs from www2.census.gov, image-only or poor text layers):
  t1930  1930 Census vol. I, state chapters, Table 5 "Population of incorporated places: 1930 and 1920"
         columns: place | county | 1930 | 1920
  t1920  1920 Census vol. I, Table 51 "Population of incorporated places, 1920, 1910, and 1900"
         columns: place | county | 1920 | 1910 | 1900
  t1900  1900 Census vol. I, Table 8 "Population of incorporated cities, towns, villages and boroughs in
         1900, with population for 1890" columns: place | 1900 | 1890 (state headings inline)
  t1890  1890 Census vol. I, Table 8 "Population of cities, towns, villages and boroughs having 1,000
         inhabitants or more in 1890, with population for 1880" columns: "place, St." | 1890 | 1880

Method: render each page at 300 dpi (the scans' native resolution), find the table's vertical rules,
cut the page into column strips, OCR each strip with tesseract (--psm 6, TSV), and re-align the strips'
lines by their y position (with a linear drift fit, as the scans are slightly skewed). Output: one CSV
row per table row, raw OCR text plus parsed integers, to raw/census/ocr/<table>_rows.csv. Stage 2
(census_02_build.py) cleans and merges.

Usage (tables t1930 t1920 t1900 t1890):
  nice -n 19 python3 census_01_ocr.py find1930         # locate 1930 Table 5 pages per state
  nice -n 19 python3 census_01_ocr.py layout <table>   # 150-dpi OCR of candidate pages -> headings, zones
  python3 census_01_ocr.py zones <table>               # show the table zones found
  nice -n 19 python3 census_01_ocr.py extract <table>  # column-strip OCR of the zones -> ocr/<table>_rows.csv
For t1930 the candidate pages per state come from ocr/t1930_t5ranges.json (built from a 150-dpi OCR of the
running heads of every page of chapters 4-11: pages from the last "Table 4" page to the first "Table 6" page).
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw", "census")
OCR = os.path.join(RAW, "ocr")

STATE_NAMES = {
    "IL": "ILLINOIS", "IN": "INDIANA", "IA": "IOWA", "KS": "KANSAS", "MI": "MICHIGAN", "MN": "MINNESOTA",
    "MO": "MISSOURI", "NE": "NEBRASKA", "ND": "NORTH DAKOTA", "SD": "SOUTH DAKOTA", "OH": "OHIO",
    "WI": "WISCONSIN", "OK": "OKLAHOMA", "MT": "MONTANA", "WY": "WYOMING", "CO": "COLORADO",
}
ALL_STATES = ["ALABAMA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "COLORADO", "CONNECTICUT", "DELAWARE",
              "DISTRICT OF COLUMBIA", "FLORIDA", "GEORGIA", "IDAHO", "ILLINOIS", "INDIANA", "INDIAN TERRITORY",
              "IOWA", "KANSAS", "KENTUCKY", "LOUISIANA", "MAINE", "MARYLAND", "MASSACHUSETTS", "MICHIGAN",
              "MINNESOTA", "MISSISSIPPI", "MISSOURI", "MONTANA", "NEBRASKA", "NEVADA", "NEW HAMPSHIRE",
              "NEW JERSEY", "NEW MEXICO", "NEW YORK", "NORTH CAROLINA", "NORTH DAKOTA", "OHIO", "OKLAHOMA",
              "OREGON", "PENNSYLVANIA", "RHODE ISLAND", "SOUTH CAROLINA", "SOUTH DAKOTA", "TENNESSEE",
              "TEXAS", "UTAH", "VERMONT", "VIRGINIA", "WASHINGTON", "WEST VIRGINIA", "WISCONSIN", "WYOMING"]

TABLES = {
    "t1930": {"pdfs": [f"1930v1/03815512v1ch{i:02d}.pdf" for i in range(2, 12)],
              "cols": ["name", "county", "p1930", "p1920"], "nrules": 7},
    "t1920": {"pdfs": ["1920v1/41084484v1ch2.pdf", "1920v1/41084484v1ch3.pdf"],
              "cols": ["name", "county", "p1920", "p1910", "p1900"], "nrules": 9},
    "t1900": {"pdfs": ["1900v1/volume-1-p9.pdf"], "cols": ["name", "p1900", "p1890"], "nrules": 8},
    "t1890": {"pdfs": ["1890v1/1890a_v1-12.pdf"], "cols": ["name", "p1890", "p1880"], "nrules": 8},
}


def npages(pdf):
    out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
    return int(re.search(r"Pages:\s+(\d+)", out).group(1))


def render(pdf, page, dpi=300):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-f", str(page), "-l", str(page), pdf,
                        os.path.join(td, "p")], check=True)
        f = [x for x in os.listdir(td)][0]
        return np.array(Image.open(os.path.join(td, f)))


def tess_tsv(img, psm=6, extra=(), scale=1):
    """Run tesseract on a numpy image; return list of lines {y0,y1,x0,x1,text,conf} (coords unscaled)."""
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "s.png")
        im = Image.fromarray(img)
        if scale != 1:
            im = im.resize((im.size[0] * scale, im.size[1] * scale), Image.LANCZOS)
        im.save(p)
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        out = subprocess.run(["tesseract", p, "-", "--psm", str(psm), *extra, "tsv"],
                             capture_output=True, text=True, env=env).stdout
    lines = {}
    for i, row in enumerate(out.splitlines()):
        if i == 0:
            continue
        f = row.split("\t")
        if len(f) < 12 or f[0] != "5":
            continue
        txt = f[11].strip()
        if not txt:
            continue
        key = (int(f[2]), int(f[3]), int(f[4]))
        l, t, w, h, conf = int(f[6]), int(f[7]), int(f[8]), int(f[9]), float(f[10])
        d = lines.setdefault(key, {"x0": l, "x1": l + w, "y0": t, "y1": t + h, "words": [], "conf": []})
        d["x0"] = min(d["x0"], l); d["x1"] = max(d["x1"], l + w)
        d["y0"] = min(d["y0"], t); d["y1"] = max(d["y1"], t + h)
        d["words"].append(txt); d["conf"].append(conf)
    res = []
    for d in lines.values():
        res.append({"x0": d["x0"] / scale, "x1": d["x1"] / scale, "y0": d["y0"] / scale, "y1": d["y1"] / scale,
                    "yc": (d["y0"] + d["y1"]) / 2 / scale, "text": " ".join(d["words"]),
                    "conf": round(sum(d["conf"]) / len(d["conf"]), 1)})
    res.sort(key=lambda r: r["yc"])
    return res


# ---------------------------------------------------------------- table extraction
def vertical_rules(img, band=300, thr=0.8):
    """Find (possibly slanted) vertical table rules. Returns list of {"a","b","y0","y1"} with x = a*y + b."""
    d = img < 170
    H, W = d.shape
    pts = []
    for y0 in range(0, H - band // 2, band // 2):
        y1 = min(H, y0 + band)
        b = d[y0:y1]
        b3 = b.copy()
        b3[:, 1:] |= b[:, :-1]
        b3[:, :-1] |= b[:, 1:]  # a row counts if any of x-1..x+1 is dark (thin, slanted, broken rules)
        fr = b3.mean(0)
        xs = np.where(fr > thr)[0]
        grp = []
        for x in xs:
            if grp and x <= grp[-1][1] + 3:
                grp[-1][1] = x
            else:
                grp.append([x, x])
        for g0, g1 in grp:
            if g1 - g0 <= 10:
                pts.append(((y0 + y1) / 2, (g0 + g1) / 2))
    # chain points into lines: greedy by band order
    chains = []
    for yc, x in sorted(pts):
        best = None
        for c in chains:
            ly, lx = c[-1]
            if 0 < yc - ly <= band * 1.6 and abs(lx - x) <= 9:
                if best is None or abs(lx - x) < abs(best[-1][1] - x):
                    best = c
        if best is not None:
            best.append((yc, x))
        else:
            chains.append([(yc, x)])
    rules = []
    for c in chains:
        if len(c) < 4:
            continue
        ys = np.array([p[0] for p in c]); xs = np.array([p[1] for p in c])
        a, b = np.polyfit(ys, xs, 1) if len(set(ys)) > 1 else (0.0, xs.mean())
        rules.append({"a": float(a), "b": float(b), "y0": int(ys.min() - band / 2), "y1": int(ys.max() + band / 2),
                      "n": len(c)})
    # merge near-duplicate (double) rules
    rules.sort(key=lambda r: r["a"] * H / 2 + r["b"])
    merged = []
    for r in rules:
        xm = r["a"] * H / 2 + r["b"]
        if merged and xm - (merged[-1]["a"] * H / 2 + merged[-1]["b"]) < 14:
            if r["n"] > merged[-1]["n"]:
                merged[-1] = r
            continue
        merged.append(r)
    return merged


def skew_slope(img, max_slope=0.025, step=0.0008):
    """Slope a (dx/dy) of the page's vertical rules, by maximising the sharpness of the column profile."""
    d = img < 170
    ys, xs = np.nonzero(d[::2])
    ys = ys * 2
    H, W = d.shape
    best = (0, -1)
    for a in np.arange(-max_slope, max_slope + 1e-9, step):
        xx = np.round(xs - a * (ys - H / 2)).astype(int)
        ok = (xx >= 0) & (xx < W)
        h = np.bincount(xx[ok], minlength=W).astype(float)
        sc = (h ** 2).sum()
        if sc > best[1]:
            best = (a, sc)
    return float(best[0])


def deskew_rows(img, a):
    """Shift each row so that lines of slope a become vertical: out[y, x] = img[y, x + a*(y-H/2)]."""
    H, W = img.shape
    out = np.full_like(img, 255)
    for y in range(H):
        s = int(round(a * (y - H / 2)))
        if s >= 0:
            out[y, : W - s] = img[y, s:]
        else:
            out[y, -s:] = img[y, : W + s]
    return out


def find_rules(img, want):
    """Rules of a table zone: deskew, then band-wise detection with a relaxing threshold."""
    H = img.shape[0]
    a0 = skew_slope(img)
    ds = deskew_rows(img, a0)
    best = None
    for thr in (0.8, 0.68, 0.56, 0.45, 0.36):
        rules = vertical_rules(ds, band=min(300, max(100, H // 4)), thr=thr)
        rules = [r for r in rules if r["y1"] - r["y0"] > max(0.3 * H, 140)]
        if rules:
            mx = max(r["n"] for r in rules)
            rules = [r for r in rules if r["n"] >= 0.6 * mx]
        if best is None or (abs(len(rules) - want) < abs(len(best) - want) and len(rules) <= want + 1):
            best = rules
        if len(rules) >= want:
            break
    out = []
    for r in best or []:
        out.append(dict(r, a=r["a"] + a0, b=r["b"] - a0 * H / 2))
    return out


def fill_separators(rules, H, n_num=2):
    """Panel separators (double rules) are sometimes missed. When a gap is far wider than a number column and
    the strip before it is number-column wide, insert a rule one number-column further on."""
    rules = sorted(rules, key=lambda r: rx(r, H / 2))
    for _ in range(4):
        xs = [rx(r, H / 2) for r in rules]
        gaps = np.diff(xs)
        if len(gaps) < 2:
            return rules
        w = max(60, float(np.min(gaps)))
        done = True
        for i in range(1, len(gaps)):
            run = 0  # narrow (number-column) gaps just before this one
            j = i - 1
            while j >= 0 and 0.8 * w <= gaps[j] <= 1.3 * w:
                run += 1; j -= 1
            if gaps[i] > 2.4 * w and 1 <= run < n_num:
                r = dict(rules[i]); r["b"] = r["b"] + gaps[i - 1]
                rules = rules[: i + 1] + [r] + rules[i + 1:]
                done = False
                break
        if done:
            break
    return rules


def rx(rule, y):
    return rule["a"] * y + rule["b"]


def shear_strip(img, left, right, y0, y1, pad_l=4, pad_r=3):
    """Cut a strip whose left/right boundaries are functions of y; shift rows so the left edge is straight."""
    w = int(max(right(y) - left(y) for y in (y0, y1))) - pad_l - pad_r
    out = np.full((y1 - y0, max(w, 10)), 255, np.uint8)
    W = img.shape[1]
    for y in range(y0, y1):
        xa = int(round(left(y))) + pad_l
        xb = min(W, xa + out.shape[1])
        xa = max(0, xa)
        seg = img[y, xa:xb]
        out[y - y0, :len(seg)] = seg
    return out


NUM_RE = re.compile(r"^[\d,.\s'’`]+$")


def parse_int(s):
    s = s.strip()
    s2 = re.sub(r"[^\d]", "", s)
    if not s2:
        return None
    return int(s2)


def numeric_share(lines):
    if not lines:
        return 0
    n = 0
    for l in lines:
        t = re.sub(r"[\s.,'’`|\-_:;]", "", l["text"])
        if t and sum(ch.isdigit() for ch in t) >= 0.6 * len(t):
            n += 1
    return n / len(lines)


def align(anchor, other, tol=14):
    """Match lines of `other` to `anchor` lines by yc with a linear drift fit. Returns dict anchor_idx->[lines]."""
    if not anchor or not other:
        return {}
    ay = np.array([a["yc"] for a in anchor])
    def match(fn, tol):
        m = {}
        for o in other:
            y = fn(o["yc"])
            i = int(np.argmin(np.abs(ay - y)))
            if abs(ay[i] - y) <= tol:
                m.setdefault(i, []).append(o)
        return m
    m = match(lambda y: y, tol)
    pairs = [(o["yc"], anchor[i]["yc"]) for i, os_ in m.items() for o in os_]
    if len(pairs) >= 6:
        x = np.array([p[0] for p in pairs]); y = np.array([p[1] for p in pairs])
        a, b = np.polyfit(x, y, 1)
        resid = np.abs(a * x + b - y)
        keep = resid < 8
        if keep.sum() >= 6:
            a, b = np.polyfit(x[keep], y[keep], 1)
        m = match(lambda v: a * v + b, 11)
    return m


def page_job(args):
    table, pdf, page, state_hint, ya, yb = args
    cfg = TABLES[table]
    ncols = len(cfg["cols"])
    full = render(pdf, page)
    ya = max(0, int(ya)); yb = min(full.shape[0], int(yb))
    img = full[ya:yb]
    H, W = img.shape
    if H < 150:
        return []
    rules = find_rules(img, cfg["nrules"])
    rules = fill_separators(rules, H, sum(1 for c in cfg["cols"] if c.startswith("p")))
    if len(rules) < 2:
        return []
    y0 = max(0, int(np.median([r["y0"] for r in rules])))
    y1 = min(H, max(r["y1"] for r in rules))
    widths = np.diff([rx(r, (y0 + y1) / 2) for r in rules])
    dark = (img[y0:y1] < 140).mean(0)
    cols = np.where(dark > 0.003)[0]
    left_edge, right_edge = int(cols.min()), int(cols.max())
    # boundaries: page content left edge, rules, right content edge (all as functions of y)
    first, last = rules[0], rules[-1]
    mids = [rx(r, (y0 + y1) / 2) for r in rules]
    gaps = np.diff(mids)
    lw = rx(first, (y0 + y1) / 2) - left_edge
    lw = min(lw, 1.1 * float(gaps.max()))  # gutter shadows / page edges: cap at the widest column
    bounds = [lambda y, f=first, lw=lw: rx(f, y) - lw - 2]
    bounds += [lambda y, r=r: rx(r, y) for r in rules]
    rw = right_edge - rx(last, (y0 + y1) / 2)
    rw = min(rw, 1.4 * float(gaps.min()) if len(gaps) else rw)
    bounds += [lambda y, l=last, rw=rw: rx(l, y) + rw + 3]
    strips = []
    for L, R in zip(bounds[:-1], bounds[1:]):
        ym = (y0 + y1) / 2
        if R(ym) - L(ym) < 45:
            continue
        crop = shear_strip(img, L, R, y0, y1)
        lines = tess_tsv(crop, psm=6, scale=2)
        isnum = numeric_share(lines) > 0.5
        if not isnum and numeric_share(lines) > 0.2:  # noisy edge strips: decide on a native-resolution reading
            isnum = numeric_share(tess_tsv(crop, psm=6, scale=1)) > 0.4
        alt = []
        if isnum:
            # two readings of number columns: native resolution, and 3x with a digit whitelist
            lines = tess_tsv(crop, psm=6, scale=1)
            alt = tess_tsv(crop, psm=6, scale=3, extra=("-c", "tessedit_char_whitelist=0123456789,"))
        for l in lines + alt:
            l["yc"] += y0
        strips.append({"x0": int(L(ym)), "x1": int(R(ym)), "lines": lines, "alt": alt, "num": isnum, "crop": crop,
                       "y0": y0})
        if os.environ.get("CDI_DEBUG"):
            print("strip", int(L(ym)), int(R(ym)), isnum, len(lines), [l["text"][:12] for l in lines[:4]], file=sys.stderr)
    # group strips into panels: [text]{ntext} + [num]{ncols-ntext}
    rows = []
    i = 0
    while i < len(strips):
        if strips[i]["num"]:
            i += 1; continue
        seq = strips[i:i + ncols]
        pattern = [not s["num"] for s in seq]
        want = [not c.startswith("p") for c in cfg["cols"]]
        if pattern != want and len(seq) == ncols and \
                all(p == w or (p and not w) for p, w in zip(pattern, want)) and pattern[0] and \
                sum(p != w for p, w in zip(pattern, want)) == 1:
            # one expected number column read as text (noisy page edge): re-read it as numbers
            for j, (p, w) in enumerate(zip(pattern, want)):
                if p != w:
                    st_ = seq[j]
                    st_["lines"] = tess_tsv(st_["crop"], psm=6, scale=1)
                    st_["alt"] = tess_tsv(st_["crop"], psm=6, scale=3,
                                          extra=("-c", "tessedit_char_whitelist=0123456789,"))
                    for l in st_["lines"] + st_["alt"]:
                        l["yc"] += st_["y0"]
                    st_["num"] = True
            pattern = want
        if pattern != want:
            i += 1; continue
        name = seq[0]["lines"]
        cells = {0: {k: [l] for k, l in enumerate(name)}}
        alts = {}
        for j in range(1, ncols):
            cells[j] = align(name, seq[j]["lines"])
            alts[j] = align(name, seq[j]["alt"]) if seq[j]["alt"] else {}
        for k, nl in enumerate(name):
            r = {"table": table, "pdf": os.path.relpath(pdf, RAW), "page": page, "y": int(nl["yc"]) + ya,
                 "x": seq[0]["x0"], "name_raw": nl["text"], "name_conf": nl["conf"]}
            for j in range(1, ncols):
                got = cells[j].get(k, [])
                r[cfg["cols"][j] + "_raw"] = " | ".join(g["text"] for g in got)
                if seq[j]["num"]:
                    r[cfg["cols"][j] + "_alt"] = " | ".join(g["text"] for g in alts[j].get(k, []))
            rows.append(r)
        i += ncols
    return rows


# ---------------------------------------------------------------- page layout (zones)
def layout_job(args):
    pdf, page = args
    img = render(pdf, page, dpi=150)
    lines = tess_tsv(img, psm=4)
    return {"pdf": os.path.relpath(pdf, RAW), "page": page, "h": int(img.shape[0] * 2),
            "lines": [[int(l["y0"] * 2), int(l["y1"] * 2), l["text"]] for l in lines]}


def candidate_pages(table):
    """(pdf, page, state_or_None) to lay out."""
    out = []
    if table == "t1930":
        rng = json.load(open(os.path.join(OCR, "t1930_t5ranges.json")))
        for stname, pages in rng.items():
            code = {v: k for k, v in STATE_NAMES.items()}.get(stname)
            if code:
                out += [(os.path.join(RAW, "1930v1", p[0]), p[1], code) for p in pages]
    elif table == "t1920":
        # Table 51 runs over printed pp. 178-319: ch2 pdf pages 86-150, ch3 pdf pages 1-78
        out += [(os.path.join(RAW, "1920v1/41084484v1ch2.pdf"), p, None) for p in range(86, 151)]
        out += [(os.path.join(RAW, "1920v1/41084484v1ch3.pdf"), p, None) for p in range(1, 79)]
    elif table == "t1900":  # Table 8, printed pp. 438-480 = pdf pages 10-52 of part 9
        out += [(os.path.join(RAW, "1900v1/volume-1-p9.pdf"), p, None) for p in range(9, 53)]
    elif table == "t1890":  # Table 8 inside part 12 (printed pp. 369-392)
        pdf = os.path.join(RAW, "1890v1/1890a_v1-12.pdf")
        out += [(pdf, p, None) for p in range(1, npages(pdf) + 1)]
    return out


def cmd_layout(table):
    os.makedirs(OCR, exist_ok=True)
    out = os.path.join(OCR, f"{table}_layout.jsonl")
    done = set()
    if os.path.exists(out):
        for l in open(out):
            d = json.loads(l); done.add((d["pdf"], d["page"]))
    jobs = [(p[0], p[1]) for p in candidate_pages(table) if (os.path.relpath(p[0], RAW), p[1]) not in done]
    with open(out, "a") as fo, ProcessPoolExecutor(3) as ex:
        for r in ex.map(layout_job, jobs):
            fo.write(json.dumps(r) + "\n"); fo.flush()
    print("layout done", table, len(jobs), file=sys.stderr)


def _up(t):
    return re.sub(r"[^A-Z0-9 ]", " ", t.upper())


def line_kind(table, text):
    t = text; u = _up(text)
    if table == "t1930":
        if re.search(r"\bWAR[DP]S?\b|5 000 OR [O0]V", u):
            return "wards"
        if re.search(r"M[IR]NOR C|DIVISION|DRVIS|TOWNSHIP", u) and not re.search(r"INC\w+ P", u):
            return "other"
        if re.search(r"[CO0][OA0]?[UN][NM]?[TI]?[YVK]\b", u) and re.search(r"19[23]0|1990|t9[23]0", t) and not re.search(r"1910|t010|1940", t):
            return "places"
        if re.search(r"INC\w*\s*P\w+\W+19[38]0 AN", u) or "TABLE 4]" in u.replace(" ", ""):
            return "places"
    elif table == "t1920":
        if re.search(r"WARDS? OF CIT|^\s*WARD\s*1920", u):
            return "wards"
        if re.search(r"MINOR CIVIL", u):
            return "other"
        if re.search(r"INCORPORATED PLACES\W*1920", u) and "TABLE" not in u and "WARDS" not in u:
            return "places"
        if re.search(r"COUNTY", u) and re.search(r"1910", u) and re.search(r"1900", u):
            return "places"
    return None


def state_heading(text):
    head = re.split(r"[—-]", text)[0]
    letters = [c for c in head if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) < 0.8 * len(letters):
        return None  # state headings are set in capitals; county names in data rows are not
    u = re.sub(r"[^A-Z ]", " ", text.upper())
    u = re.sub(r"\s+", " ", u).strip()
    u = re.sub(r" ?CONT\w*$", "", u).strip()
    if u in ALL_STATES:
        return u
    return None


def zones(table):
    """Sequentially derive table zones (pdf, page, state, y0, y1) of kind 'places'."""
    cand = {(os.path.relpath(p[0], RAW), p[1]): p[2] for p in candidate_pages(table)}
    lay = {}
    for l in open(os.path.join(OCR, f"{table}_layout.jsonl")):
        d = json.loads(l); lay[(d["pdf"], d["page"])] = d
    code_of = {v: k for k, v in STATE_NAMES.items()}
    out = []
    kind, state = ("places" if table in ("t1900", "t1890") else None), None
    for key in sorted(lay, key=lambda k: (k[0], k[1])):
        d = lay[key]
        if cand.get(key):
            state_code = cand[key]
        else:
            state_code = None
        H = d["h"]
        if table in ("t1900", "t1890"):
            out.append((key[0], key[1], "", 0, H)); continue
        marks = []  # (y, kind or None, state or None)
        for y0, y1, text in d["lines"]:
            k = line_kind(table, text)
            st = state_heading(text) if table == "t1920" else None
            if k or st:
                marks.append((y0, k, st))
        cur_y = 0
        segs = []
        cur_kind, cur_state = kind, state
        for y, k, st in sorted(marks, key=lambda m: m[0]):
            if st and st != cur_state:
                segs.append((cur_y, y, cur_kind, cur_state)); cur_y = y; cur_state = st
            if k and k != cur_kind:
                # the new table's title block sits above its column header: cut ~250 px (300 dpi) higher
                cut = max(cur_y, y - (60 if k == "places" else 250))
                segs.append((cur_y, cut, cur_kind, cur_state)); cur_y = cut; cur_kind = k
        segs.append((cur_y, H, cur_kind, cur_state))
        kind, state = cur_kind, cur_state
        for a, b, k, st in segs:
            if k != "places" or b - a < 150:
                continue
            code = state_code or code_of.get(st or "", "")
            if table == "t1920" and not state_code:
                code = code_of.get(st or "", "OTHER:" + (st or ""))
            out.append((key[0], key[1], code, a, b))
    return out


def cmd_extract(table, states=None):
    zs = zones(table)
    if table in ("t1930", "t1920"):
        want = set(states or STATE_NAMES)
        zs = [z for z in zs if z[2] in want]
    print(table, "zones to extract:", len(zs), file=sys.stderr)
    out = os.path.join(OCR, f"{table}_rows.csv")
    jobs = [(table, os.path.join(RAW, z[0]), z[1], z[2], z[3], z[4]) for z in zs]
    allrows = []
    with ProcessPoolExecutor(3) as ex:
        for job, rows in zip(jobs, ex.map(page_job, jobs)):
            for r in rows:
                r["state_hint"] = job[3]
            allrows.extend(rows)
            print(f"  {os.path.basename(job[1])} p{job[2]} {job[3]} y{job[4]}-{job[5]}: {len(rows)} rows",
                  file=sys.stderr, flush=True)
    cols = TABLES[table]["cols"]
    fields = ["table", "pdf", "page", "state_hint", "x", "y", "name_raw", "name_conf"] + \
        [c + s for c in cols[1:] for s in ("_raw", "_alt")]
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        allrows.sort(key=lambda r: (r["pdf"], r["page"], r["x"], r["y"]))
        w.writerows(allrows)
    print("wrote", out, len(allrows), file=sys.stderr)


# ---------------------------------------------------------------- 1930: find Table 5 pages per state
def _head1930_job(a):
    pdf, p = a
    img = render(pdf, p, dpi=150)
    t = tess_tsv(img[: int(img.shape[0] * 0.12)], psm=6)
    return os.path.basename(pdf), p, " ".join(l["text"] for l in t)


def cmd_find1930():
    """OCR the top strip of every page of 1930 vol. I chapters 4-11 (Georgia-Wyoming); per state, Table 5 runs
    from the last page headed 'Table 4' to the first page headed 'Table 6' (wards)."""
    import difflib
    jobs = []
    for i in range(4, 12):
        pdf = os.path.join(RAW, "1930v1", f"03815512v1ch{i:02d}.pdf")
        jobs += [(pdf, p) for p in range(1, npages(pdf) + 1)]
    with ProcessPoolExecutor(3) as ex:
        heads = sorted(ex.map(_head1930_job, jobs))
    with open(os.path.join(OCR, "t1930_heads.tsv"), "w") as f:
        for h in heads:
            f.write("\t".join(map(str, h)) + "\n")

    def kind(t):
        if re.search(r"War[dp]s|5,000 or [O0]v|by [Ww]ard", t):
            return "T6"
        if re.search(r"Minor|M[ri]nor|Dr?[vi]?[iv]?[si]?[si]?ons|Div\w*ions: 19|4\.\s*—", t) and not re.search(r"Inc\w+ P", t):
            return "T4"
        if re.search(r"Inc\w*\s*P\w*|[Tt]able 4\]|5\.\s*—", t):
            return "T5"
        return ""
    cur, bys = None, {}
    for pdf, pg, t in heads:
        m = re.search(r"POPULATION\W{1,4}([A-Z][A-Z ]{3,})", t)
        if m:
            c = difflib.get_close_matches(m.group(1).strip(), ALL_STATES, 1, 0.75)
            if c:
                cur = c[0]
        bys.setdefault(cur, []).append((pdf, pg, kind(t)))
    res = {}
    for st, L in bys.items():
        t4 = [i for i, o in enumerate(L) if o[2] == "T4"]
        t5 = [i for i, o in enumerate(L) if o[2] == "T5"]
        t6 = [i for i, o in enumerate(L) if o[2] == "T6"]
        if not st or not t5:
            continue
        a = max([i for i in t4 if i < t5[0]] or [t5[0] - 1])
        b = min([i for i in t6 if i > t5[-1]] or [t5[-1] + 1])
        res[st] = [(L[i][0], L[i][1]) for i in range(a, min(b + 1, len(L)))]
    json.dump(res, open(os.path.join(OCR, "t1930_t5ranges.json"), "w"), indent=0)


if __name__ == "__main__":
    cmd, table = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    if cmd == "find1930":
        cmd_find1930()
    elif cmd == "layout":
        cmd_layout(table)
    elif cmd == "zones":
        for z in zones(table):
            print(*z)
    elif cmd == "extract":
        cmd_extract(table, sys.argv[3].split(",") if len(sys.argv) > 3 else None)
    elif cmd == "page":  # debug: one page
        pdf = os.path.join(RAW, sys.argv[3]); page = int(sys.argv[4])
        ya = int(sys.argv[5]) if len(sys.argv) > 5 else 0
        yb = int(sys.argv[6]) if len(sys.argv) > 6 else 99999
        for r in page_job((table, pdf, page, "", ya, yb)):
            print(r)
