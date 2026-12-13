#!/usr/bin/env python3
"""Locate county crop-statistics table pages in Internet Archive scans of state agricultural reports.

For each IA identifier in the input list (CSV: identifier,state,series), fetch the per-page OCR
(`_hocr_searchtext.txt.gz` + `_hocr_pageindex.json.gz`) and metadata, then score every page:
  counties  = distinct county names of the state found on the page
  crop      = crop words (wheat, corn, oats, barley, rye, bushels, acres, yield)
A page is a candidate county crop table if counties >= MINC and it has a crop word (kind=county_ocr), or if its OCR
is the garble a ROTATED (landscape) table produces ("siaqsnq" = "bushels" read sideways, many stray symbols) and it
lies within 24 leaves after a page that announces a table "by counties" with a crop word (kind=rotated_near_heading).
Rotated tables are common in the Iowa Year Book and other wide tables; their IA OCR is unusable, so they need
re-OCR after rotation or human transcription from the image.
Writes <out>/pages.csv (one row per candidate page) and <out>/ocr/<id>/n<leaf>.txt (page OCR),
<out>/volumes.csv (one row per volume, with year hints from title page / metadata).

Usage: ia_locate_tables.py candidates.csv OUTDIR [--minc 12]
"""
import argparse, csv, gzip, io, json, os, re, sys, time, urllib.request

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
HERE = os.path.dirname(os.path.abspath(__file__))
CROPW = re.compile(r"\b(wheat|corn|oats|barley|rye|bushels|acres|yield|potatoes|buckwheat)\b", re.I)
ROT = re.compile(r"siaqsnq|saaov|sa[ij1l]ov|IB[jJ]O[XT]|aSBjaAV|qiuora|squoui|spqsnq|ajov jad", re.I)
HEAD = re.compile(r"by\s+counties|counties\s+of\s+the\s+state|each\s+county", re.I)
YEAR = re.compile(r"\b(18[3-9]\d|19[0-2]\d)\b")


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    raise RuntimeError("failed " + url)


def pages(ident):
    base = f"https://archive.org/download/{ident}/{ident}"
    try:
        txt = gzip.decompress(get(base + "_hocr_searchtext.txt.gz")).decode("utf-8", "replace")
        idx = json.loads(gzip.decompress(get(base + "_hocr_pageindex.json.gz")))
        return [txt[a:b] for a, b, *_ in idx]
    except urllib.error.HTTPError:
        # older items: no hOCR derivative; split the DjVu XML by page OBJECT
        x = get(base + "_djvu.xml").decode("utf-8", "replace")
        objs = x.split("<OBJECT")[1:]
        return [" ".join(re.findall(r"<WORD[^>]*>([^<]*)</WORD>", o)) for o in objs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cands"); ap.add_argument("out"); ap.add_argument("--minc", type=int, default=12)
    a = ap.parse_args()
    counties = json.load(open(os.path.join(HERE, "state_counties.json")))
    # one alternation per state (longest names first), matched once per page
    pats = {st: re.compile(r"\b(" + "|".join(re.escape(n).replace(r"\ ", r"\s+") for n in sorted(v, key=len, reverse=True)) + r")\b", re.I)
            for st, v in counties.items()}
    os.makedirs(a.out, exist_ok=True)
    done = set()
    pc = os.path.join(a.out, "pages.csv"); vc = os.path.join(a.out, "volumes.csv")
    if os.path.exists(vc):
        done = {r["identifier"] for r in csv.DictReader(open(vc)) if r["status"] == "ok"}
    new = not os.path.exists(vc) or os.path.getsize(vc) == 0
    pf = open(pc, "a", newline=""); vf = open(vc, "a", newline="")
    pw = csv.writer(pf); vw = csv.writer(vf)
    if new:
        pw.writerow(["identifier", "state", "series", "leaf", "kind", "n_counties", "crop_words", "years_on_page", "head"])
        vw.writerow(["identifier", "state", "series", "title", "date", "volume", "imagecount", "years_title", "n_pages", "n_table_pages", "status"])
    for row in csv.DictReader(open(a.cands)):
        ident, st, series = row["identifier"], row["state"], row["series"]
        if ident in done:
            continue
        try:
            meta = json.loads(get(f"https://archive.org/metadata/{ident}"))["metadata"]
            pg = pages(ident)
        except Exception as e:
            vw.writerow([ident, st, series, "", "", "", "", "", 0, 0, f"error {e}"]); vf.flush(); continue
        title_txt = " ".join(pg[:12])
        yrs = sorted(set(YEAR.findall(title_txt)))
        ntab = 0; last_head = -999
        for leaf, t in enumerate(pg):
            words = CROPW.findall(t)
            if words and HEAD.search(t):
                last_head = leaf
            found = {re.sub(r"\s+", " ", m).title() for m in pats[st].findall(t)}
            garbled = bool(ROT.search(t)) or (t.count("\u00a9") + t.count("\u25a0") >= 6)
            if words and len(found) >= a.minc:
                kind = "county_ocr"
            elif garbled and 0 <= leaf - last_head <= 24 and len(found) < a.minc:
                kind = "rotated_near_heading"
            else:
                continue
            ntab += 1
            d = os.path.join(a.out, "ocr", ident); os.makedirs(d, exist_ok=True)
            open(os.path.join(d, f"n{leaf:04d}.txt"), "w").write(t)
            head = re.sub(r"\s+", " ", t[:160])
            pw.writerow([ident, st, series, leaf, kind, len(found), ";".join(sorted(set(w.lower() for w in words))),
                         ";".join(sorted(set(YEAR.findall(t)))), head])
        vw.writerow([ident, st, series, (meta.get("title") or "")[:120], meta.get("date", ""), meta.get("volume", ""),
                     meta.get("imagecount", ""), ";".join(yrs), len(pg), ntab, "ok"])
        pf.flush(); vf.flush()
        print(ident, st, len(pg), ntab, file=sys.stderr)
        time.sleep(1)


if __name__ == "__main__":
    main()
