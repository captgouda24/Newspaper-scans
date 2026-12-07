"""Cost idea #1 helper: dense local price series from bulk ALTO OCR, with no model, for the issue-sampling test.

  python3 -I scripts/experiments/ocr_local_prices.py OCR_DIR OUT_CSV [--titles ~/.newspaper-queue/tasks/sources/titles/ca_titles.json]

OCR_DIR holds an NDNP batch unpacked as <lccn>/<yyyy>/<mm>/<dd>/ed-<n>/seq-<k>/ocr.xml (+ ocr.txt), e.g. from a bulk
batch tarball. For each page whose ocr.txt has a LOCAL market heading (the paper's own town + market(s), "local/home
market(s)", "corrected weekly/daily by", "produce/grain market" without a distant-city name), the ALTO lines under that
heading in the same column are regrouped into visual rows (so labels and prices split by OCR into separate columns
pair up again) and parsed: commodity label (carried over grade sub-rows like "Mixed.. 30" under "Corn--"), first price.
Prices are normalised to one unit per commodity (cents/bu for grains & potatoes, cents/lb butter, cents/doz eggs,
$/cwt hogs and cattle, $/ton hay) and kept only inside a plausible range. Output: one row per issue x commodity
(median of the rows found), plus every issue scanned (so sampling can be done on issues, found or not).
"""
import argparse, csv, json, os, re, statistics, sys
import xml.etree.ElementTree as ET
from pathlib import Path

DISTANT = r"chicago|omaha|kansas city|st\.? ?louis|new york|minneapolis|duluth|milwaukee|toledo|liverpool|boston|" \
          r"philadelphia|baltimore|cincinnati|buffalo|elgin|st\.? ?joseph|sioux city|denver|lincoln live|south omaha|" \
          r"board of trade|live stock market|stock yards"
COMM = [  # name, label regex (start of row), unit kind, lo, hi
    ("wheat", r"wh[eo]a[tl]|wheal|whent", "c_bu", 35, 250),
    ("corn", r"c[o0]rn|oorn", "c_bu", 15, 180),
    ("oats", r"[o0]ats", "c_bu", 10, 120),
    ("rye", r"rye", "c_bu", 25, 200),
    ("barley", r"barley", "c_bu", 20, 160),
    ("potatoes", r"potat", "c_bu", 15, 300),
    ("butter", r"butter", "c_lb", 6, 70),
    ("eggs", r"eggs?", "c_doz", 4, 80),
    ("hogs", r"h[o0]gs", "d_cwt", 2, 25),
    ("cattle", r"cattle|steers|cows", "d_cwt", 1.5, 20),
    ("hay", r"hay", "d_ton", 2, 40),
]
GRADE = r"(new|old|no\.? ?\d|mixed|white|yellow|red|hard|soft|winter|spring|choice|fancy|fresh|good|common|heavy|light|" \
        r"butchers?|packers?|creamery|dairy|country|roll|packing|upland|prairie|timothy|baled|loose)"
NUM = re.compile(r"\$?\s?(\d{1,3}(?:[.,]\d{1,2})?)")


def norm(kind, x, lo, hi):
    """x as printed -> value in the commodity's unit, or None if implausible."""
    cands = [x]
    if kind in ("c_bu", "c_lb", "c_doz"):
        if x < 5: cands = [x * 100]               # $1.05 -> 105 c
    elif kind in ("d_cwt", "d_ton"):
        if x >= 100: cands = [x / 100]            # 585 -> 5.85 (dropped point)
    for c in cands:
        if lo <= c <= hi:
            return c
    return None


def alto_lines(path):
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return []
    out = []
    for el in root.iter():
        if el.tag.endswith("TextLine"):
            ws = [s for s in el if s.tag.endswith("String")]
            if not ws:
                continue
            for s in ws:
                try:
                    out.append((float(s.get("VPOS")), float(s.get("HPOS")), float(s.get("HEIGHT") or 0),
                                float(s.get("WIDTH") or 0), s.get("CONTENT") or ""))
                except (TypeError, ValueError):
                    pass
    return out


def heading_re(town):
    t = re.escape(town.lower()) if town else "zzzz"
    return re.compile(rf"^(.{{0,25}}\b({t})\b.{{0,25}}(markets?|prices|quotations)|.{{0,15}}(local|home|city|our)\s+(\w+\s+)?markets?|"
                      rf".{{0,30}}corrected\s+(weekly|daily|every)|.{{0,25}}([gdo]r[ao][il][nu]|produce|grain and produce)\s+markets?)\b", re.I)


def parse_page(xml, town):
    words = alto_lines(xml)
    if not words:
        return {}
    hs = statistics.median([w[2] for w in words if w[2] > 0] or [30])
    # rebuild lines: words with ~same VPOS and contiguous HPOS
    words.sort(key=lambda w: (w[0], w[1]))
    hre, dre = heading_re(town), re.compile(DISTANT, re.I)
    # candidate headings: groups of words on one visual line
    rows = []
    for w in words:
        for r in rows[-40:]:
            if abs(r["v"] - w[0]) < 0.5 * hs and w[1] - r["h1"] < 6 * hs and w[1] >= r["h0"] - 8 * hs:
                r["w"].append(w); r["h1"] = max(r["h1"], w[1] + w[3]); r["h0"] = min(r["h0"], w[1]); break
        else:
            rows.append({"v": w[0], "h0": w[1], "h1": w[1] + w[3], "w": [w]})
    for r in rows:
        r["w"].sort(key=lambda w: w[1]); r["t"] = " ".join(w[4] for w in r["w"])
    found = {}
    for r in rows:
        if not hre.search(r["t"]) or dre.search(r["t"]) or len(r["t"]) > 70 or \
                re.search(r"to.?day.?s\s+[gdo]r|futures|furnish|board|option", r["t"], re.I):
            continue
        x0, x1 = r["h0"] - 4 * hs, max(r["h1"], r["h0"] + 14 * hs) + 2 * hs
        sub = [w for w in words if r["v"] + 0.5 * hs < w[0] < r["v"] + 45 * hs and x0 <= w[1] <= x1]
        # visual rows across the column (labels and prices on the same VPOS)
        vr = []   # rows by word centre; tiny specks (dots, dashes) dropped
        for w in sorted((w for w in sub if w[2] >= 0.45 * hs), key=lambda w: (w[0] + w[2] / 2, w[1])):
            c = w[0] + w[2] / 2
            if vr and abs(vr[-1][0] - c) < 0.5 * hs:
                vr[-1][1].append(w)
                vr[-1] = (statistics.mean(x[0] + x[2] / 2 for x in vr[-1][1]), vr[-1][1])
            else:
                vr.append((c, [w]))
        cur, misses, blk = None, 0, {}
        for _, ws in vr:
            t = " ".join(w[4] for w in sorted(ws, key=lambda w: w[1])).strip()
            tl = t.lower()
            if dre.search(tl) or (len(tl) > 60 and not NUM.search(tl)) or re.search(r"market|futures|\b(may|july|sept|dec)\b", tl):
                break
            hit = None
            for name, rx, kind, lo, hi in COMM:
                if re.match(rf"^\W{{0,3}}(({GRADE}|[a-z.]{{1,4}})\W+){{0,2}}({rx})", tl):
                    hit = (name, kind, lo, hi); break
            if hit:
                cur = hit; misses = 0
            elif cur and (re.match(rf"^\W{{0,3}}{GRADE}", tl) or re.match(r"^[\W\d]", tl) or len(tl) <= 12):
                pass   # grade sub-row, or a price whose label OCR lost
            else:
                misses += 1
                if misses > 8:
                    break
                continue
            rest = re.sub(r"^\W*[A-Za-z][A-Za-z .'\-—,]*", "", t)
            m = NUM.search(rest)
            if not m:
                continue
            x = float(m.group(1).replace(",", "."))
            v = norm(cur[1], x, cur[2], cur[3])
            if v is not None and cur[0] not in blk:
                blk[cur[0]] = [v]      # first grade printed for each commodity: the same grade every issue
        for k, v in blk.items():       # first local block that has the commodity
            found.setdefault(k, v)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ocr_dir"); ap.add_argument("out_csv")
    ap.add_argument("--xml-dir", default=None, help="where the ocr.xml files are, same layout (default OCR_DIR)")
    ap.add_argument("--titles", default=str(Path.home() / ".newspaper-queue/tasks/sources/titles/ca_titles.json"))
    a = ap.parse_args()
    titles = json.load(open(a.titles))
    root = Path(a.ocr_dir)
    out = []
    n_iss = 0
    for lccn_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        lccn = lccn_dir.name
        town = (titles.get(lccn) or {}).get("city", "")
        for ed in sorted(lccn_dir.glob("*/*/*/ed-*")):
            y, m, d = ed.parts[-4:-1]
            n_iss += 1
            got = {}
            for seq in sorted(ed.glob("seq-*")):
                txt = seq / "ocr.txt"; xml = (Path(a.xml_dir) / seq.relative_to(root) if a.xml_dir else seq) / "ocr.xml"
                if not xml.exists():
                    continue
                if txt.exists():
                    tt = txt.read_text(errors="replace")
                    if not re.search(heading_re(town).pattern, tt, re.I | re.M):
                        continue
                for k, v in parse_page(xml, town).items():
                    got.setdefault(k, []).extend(v)
            base = {"lccn": lccn, "town": town, "date": f"{y}-{m}-{d}", "edition": ed.name[3:]}
            if not got:
                out.append({**base, "commodity": "", "price": "", "n_rows": 0})
            for k, v in got.items():
                out.append({**base, "commodity": k, "price": round(statistics.median(v), 3), "n_rows": len(v)})
        print(f"{lccn} ({town}) done; {n_iss} issues so far", file=sys.stderr, flush=True)
    with open(a.out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["lccn", "town", "date", "edition", "commodity", "price", "n_rows"])
        w.writeheader(); w.writerows(out)
    print(f"{n_iss} issues, {sum(1 for r in out if r['commodity'])} issue-commodity prices -> {a.out_csv}")


if __name__ == "__main__":
    main()
