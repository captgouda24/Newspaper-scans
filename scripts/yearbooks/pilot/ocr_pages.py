#!/usr/bin/env python3
"""Stage 3: OCR per page. Uses the Internet Archive's own OCR (<stem>_djvu.xml: word boxes + confidence) when the item
has it; otherwise runs tesseract (psm 3, eng, on a 1/2-scale decode) on each page.

Writes $YB_PILOT_CACHE/ocr/<id>/<leaf:04d>.json  {"leaf","w","h","words":[[x0,y0,x1,y1,conf,text],...]}  (pixel
coordinates of the full-resolution page image) and data/yearbooks/pilot/ocr_quality.csv (one row per book).
Usage: ocr_pages.py [book_id ...]
"""
import csv, json, re, subprocess, sys, time, zipfile, io, statistics
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA

WORDS = None
# a plausible English word token: letters only, has a vowel, Capitalised/lower/UPPER (not mIxEd)
WORDLIKE = re.compile(r"^(?=.*[aeiouyAEIOUY])([A-Z]?[a-z]+|[A-Z]+)$")


def wordset():
    global WORDS
    if WORDS is None:
        WORDS = set()
        for p in ("/usr/share/dict/words", str(CACHE / "wordlist.txt")):
            if Path(p).exists():
                WORDS |= {w.strip().lower() for w in open(p, errors="ignore")}
    return WORDS


def leaf_of(name):
    m = re.search(r"_(\d{4})\.(djvu|jp2)$", name)
    return int(m.group(1)) if m else None


def from_djvu(xmlpath, outdir):
    n = 0
    for ev, el in ET.iterparse(xmlpath, events=("end",)):
        if el.tag != "OBJECT":
            continue
        page = next((p.get("value") for p in el.iter("PARAM") if p.get("name") == "PAGE"), "")
        leaf = leaf_of(page)
        words = []
        for w in el.iter("WORD"):
            c = [int(v) for v in w.get("coords").split(",")[:4]]
            l, b, r, t = c
            words.append([l, t, r, b, int(w.get("x-confidence") or -1), (w.text or "").strip()])
        (outdir / f"{leaf:04d}.json").write_text(json.dumps({"leaf": leaf, "w": int(el.get("width")),
                                                             "h": int(el.get("height")), "engine": "ia_djvu",
                                                             "words": words}))
        el.clear(); n += 1
    return n


def from_tesseract(jp2zip, outdir):
    from PIL import Image
    z = zipfile.ZipFile(jp2zip)
    n = 0
    for name in sorted(z.namelist()):
        leaf = leaf_of(name)
        if leaf is None or (outdir / f"{leaf:04d}.json").exists():
            continue
        im = Image.open(io.BytesIO(z.read(name)))
        W, H = im.size
        im.reduce = 1  # PIL jp2: decode at 1/2
        im = im.convert("L").reduce(2) if max(W, H) > 3000 else im.convert("L")
        s = W / im.size[0]
        tsv = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "3", "tsv"], input=_png(im),
                             capture_output=True).stdout.decode("utf8", "replace")
        words = []
        for line in tsv.splitlines()[1:]:
            f = line.split("\t")
            if len(f) == 12 and f[11].strip():
                x, y, w, h = (int(v) for v in f[6:10])
                words.append([round(x * s), round(y * s), round((x + w) * s), round((y + h) * s), int(float(f[10])), f[11]])
        (outdir / f"{leaf:04d}.json").write_text(json.dumps({"leaf": leaf, "w": W, "h": H, "engine": "tesseract",
                                                             "words": words}))
        n += 1
    return n


def _png(im):
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def quality(outdir):
    ws = wordset()
    confs, alpha, dict_hits, nw, pages_text = [], 0, 0, 0, 0
    for f in outdir.glob("*.json"):
        d = json.loads(f.read_text())
        if len(d["words"]) > 20:
            pages_text += 1
        for w in d["words"]:
            nw += 1
            if w[4] >= 0:
                confs.append(w[4])
            t = w[5].strip(".,;:!?\"'()")
            if len(t) >= 2:
                alpha += 1
                dict_hits += bool(WORDLIKE.match(t))
    return {"words": nw, "pages_with_text": pages_text, "mean_conf": round(statistics.mean(confs), 1) if confs else "",
            "wordlike_rate": round(dict_hits / alpha, 3) if alpha else ""}


def main():
    only = set(sys.argv[1:])
    books = [{"id": i} for i in sys.argv[1:]] if only else list(csv.DictReader(open(DATA / "pilot_books.csv")))
    qf = DATA / "ocr_quality.csv"
    old = {r["book_id"]: r for r in csv.DictReader(open(qf))} if qf.exists() else {}
    for b in books:
        ident = b["id"]
        if only and ident not in only:
            continue
        d = CACHE / "books" / ident
        out = CACHE / "ocr" / ident; out.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        xml = next(iter(d.glob("*_djvu.xml")), None)
        if xml:
            n, eng = from_djvu(xml, out), "ia_djvu"
        else:
            n, eng = from_tesseract(next(d.glob("*_jp2.zip")), out), "tesseract"
        meta = json.loads((CACHE / "ia_meta" / f"{ident}.json").read_text())["metadata"]
        q = {"book_id": ident, "engine": eng, "ia_ocr_engine": meta.get("ocr", ""), "pages": n,
             "seconds": round(time.time() - t0, 1), **quality(out)}
        old[ident] = q
        print(q, flush=True)
    with open(qf, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(next(iter(old.values()))))
        w.writeheader(); w.writerows(old.values())


if __name__ == "__main__":
    main()
