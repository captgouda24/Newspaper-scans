#!/usr/bin/env python3
"""Stage 4: map printed page numbers to leaves.

Sources, per leaf:
  ia      IA's <id>_page_numbers.json (pageNumber, pageProb), when the item has one
  ocr     our own read of the OCR: a lone number (arabic, roman, or spelled "Page Twenty-five") in the top or bottom
          9% of the page
Then a book-level offset model: the most common (printed - leaf) offset among arabic readings in each run; a leaf
with no reading between two leaves whose readings agree with the same offset gets `inferred`.
Writes $YB_PILOT_CACHE/pagenum/<id>.json {leaf: {...}}; pages.csv is assembled in build_tables.py.
"""
import json, re, sys, csv
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
       "seventeen eighteen nineteen".split()
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
ROMAN = re.compile(r"^(?=[ivxlc]+$)c{0,3}(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")


def spelled(s):
    s = s.lower().replace("-", " ").split()
    n, ok = 0, False
    for w in s:
        if w == "hundred":
            n = (n or 1) * 100; ok = True
        elif w in TENS:
            n += TENS[w]; ok = True
        elif w in ONES:
            n += ONES.index(w); ok = True
        elif w != "and":
            return None
    return n if ok else None


def roman(s):
    s = s.lower()
    if not s or not ROMAN.match(s):
        return None
    v = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
    t = 0
    for a, b in zip(s, s[1:] + " "):
        t += -v[a] if b != " " and v[b] > v[a] else v[a]
    return t


def ocr_number(d):
    H, W = d["h"], d["w"]
    lines = {}
    for x0, y0, x1, y1, c, t in d["words"]:
        cy = (y0 + y1) / 2
        if cy < 0.09 * H or cy > 0.91 * H:
            key = round(cy / (0.012 * H))
            lines.setdefault(key, []).append((x0, t))
    cands = []
    for key, ws in lines.items():
        ws.sort()
        toks = [t.strip(".,-—–|[]()*'\"") for _, t in ws]
        txt = " ".join(toks)
        m = re.search(r"\bpage\s+([a-z\- ]+)$", txt, re.I)
        if m and spelled(m.group(1)) is not None:
            cands.append(("spelled", spelled(m.group(1)), txt)); continue
        for t in toks:
            if re.fullmatch(r"\d{1,3}", t) and 0 < int(t) < 400:
                # a lone number, not part of a year or a score line (line has few tokens)
                if len(toks) <= 6:
                    cands.append(("arabic", int(t), txt))
            elif roman(t) and len(toks) <= 3 and len(t) >= 1 and t.lower() not in ("i",):
                cands.append(("roman", roman(t), txt))
    return cands


def main():
    ids = sys.argv[1:] or [r["id"] for r in csv.DictReader(open(DATA / "pilot_books.csv"))]
    for ident in ids:
        ocrdir = CACHE / "ocr" / ident
        ia = {}
        pn = CACHE / "books" / ident / f"{ident}_page_numbers.json"
        if pn.exists():
            for p in json.loads(pn.read_text()).get("pages", []):
                if p.get("pageNumber"):
                    ia[p["leafNum"]] = (p["pageNumber"], p.get("pageProb"))
        out = {}
        for f in sorted(ocrdir.glob("*.json")):
            d = json.loads(f.read_text())
            leaf = d["leaf"]
            c = ocr_number(d)
            out[leaf] = {"leaf": leaf, "ia": ia.get(leaf, (None, None))[0], "ia_prob": ia.get(leaf, (None, None))[1],
                         "ocr": [x[1] for x in c], "ocr_kind": [x[0] for x in c]}
        # offset model from arabic/spelled readings
        offs = Counter()
        for L, r in out.items():
            vals = set(v for v, k in zip(r["ocr"], r["ocr_kind"]) if k != "roman")
            if r["ia"] and str(r["ia"]).isdigit():
                vals.add(int(r["ia"]))
            for v in vals:
                offs[v - L] += 1
        leaves = sorted(out)
        good = {o for o, n in offs.items() if n >= 3}
        for L in leaves:
            r = out[L]
            vals = [v for v, k in zip(r["ocr"], r["ocr_kind"]) if k != "roman"]
            agree = [v for v in vals if v - L in good]
            if r["ia"]:
                r["printed_page"], r["page_source"] = str(r["ia"]), "ia"
            elif agree:
                r["printed_page"], r["page_source"] = str(agree[0]), "ocr"
            elif vals and len(set(vals)) == 1:
                r["printed_page"], r["page_source"] = str(vals[0]), "ocr_unconfirmed"
            else:
                r["printed_page"], r["page_source"] = None, None
        # infer gaps between two confirmed leaves with the same offset
        conf = [(L, int(out[L]["printed_page"]) - L) for L in leaves
                if out[L]["page_source"] in ("ia", "ocr") and str(out[L]["printed_page"]).isdigit()]
        for (a, oa), (b, ob) in zip(conf, conf[1:]):
            if oa == ob and b - a <= 12:
                for L in range(a + 1, b):
                    if L in out and not out[L]["printed_page"]:
                        out[L]["printed_page"], out[L]["page_source"] = str(L + oa), "inferred"
        (CACHE / "pagenum").mkdir(exist_ok=True)
        (CACHE / "pagenum" / f"{ident}.json").write_text(json.dumps(out))
        c = Counter(r["page_source"] for r in out.values())
        print(ident, len(out), dict(c), "offsets", offs.most_common(3), flush=True)


if __name__ == "__main__":
    main()
