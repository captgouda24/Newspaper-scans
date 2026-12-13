#!/usr/bin/env python3
"""The monthly price of gold in greenbacks, January 1862 - December 1878, for the dataset build's gold columns.

Source: Wesley C. Mitchell, "Gold, Prices, and Wages under the Greenback Standard", University of California
Publications in Economics vol. 1 (1908), Table 2 ("Lowest, average, and highest price of gold in greenbacks, and of
greenbacks in gold, by months, quarters, and years: 1862-1878"; public domain). Its monthly averages are E. B.
Elliott's (Actuary of the Treasury), from the opening, highest, lowest and closing New York quotations of each business
day. Two independent scans on archive.org are read from their OCR word boxes (djvu XML):
  A  goldpriceswages0000unse    (1908 printing)
  B  goldpricesandwa00mitcgoog  (Google scan, 1966 reprint metadata, same plates)
Per month: the average price of gold where both OCRs agree; where they differ, the one nearer 10000 / (the same
row's average price of greenbacks in gold, Table 2's fifth column), which is an independent check printed in the same
row; where one OCR is illegible, the other. Every month is also checked against that reciprocal (within 2%).

  python3 scripts/dataset/greenback_series.py [--work DIR]
writes data/raw/greenback/mitchell1908_table2_rows_{A,B}.json (the OCR rows), data/raw/greenback/
mitchell1908_table2_monthly.csv (both readings and the resolution) and data/ref/greenback_gold_monthly.csv
(ym, gold_premium = currency price of $100 in gold, greenback_in_gold, source) used by scripts/dataset/build.py.
"""
import argparse, csv, difflib, json, re, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "greenback"
REF = ROOT / "data" / "ref" / "greenback_gold_monthly.csv"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
SCANS = {"A": "goldpriceswages0000unse", "B": "goldpricesandwa00mitcgoog"}
FULL = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
        "november", "december"]


def month_of(t):
    t = re.sub(r"[^a-z]", "", t.lower())
    if len(t) < 3:
        return None
    m = difflib.get_close_matches(t, FULL, n=1, cutoff=0.7)
    return FULL.index(m[0]) + 1 if m else None


def table_rows(xml):
    """Rows of Table 2 from a djvu XML: each month label with the words to its right on the same text row."""
    rows = []
    for pi, p in enumerate(xml.split("<OBJECT ")[1:]):
        W = int(re.search(r'width="(\d+)"', p).group(1))
        ws = [(*map(int, c.split(",")[:4]), t) for c, t in
              re.findall(r'<WORD coords="([^"]+)"[^>]*>([^<]*)</WORD>', p)]
        if not re.search(r"[bh]y\s+months,?\s+quarters", " ".join(w[4] for w in ws)):
            continue
        for (l, b, r, tp, t) in ws:
            if l > 0.35 * W or month_of(t) is None:
                continue
            yc, h = (b + tp) / 2, b - tp
            cells = sorted((w for w in ws if w[0] > r and abs((w[1] + w[3]) / 2 - yc) < max(h, 20) * 0.6),
                           key=lambda w: w[0])
            rows.append({"page": pi + 1, "y": tp, "label": t.strip(), "cells": [w[4].strip() for w in cells]})
    return rows


def _num(cells, pat):
    for c in cells:
        c = c.replace(",", ".")
        if re.fullmatch(pat, c):
            return float(c)
    return None


def monthly(rows):
    """{ym: (average price of gold, average price of greenbacks in gold, cells)}: months in page order, 1862-01 on."""
    out, y, last = {}, 1862, 0
    for r in sorted(rows, key=lambda r: (r["page"], r["y"])):
        m = month_of(r["label"])
        if m is None or not any(re.fullmatch(r"[\d.,%H^]+", c) for c in r["cells"][:2]):
            continue                      # a month name in running text
        if m == 1 and last == 12:
            y += 1
        elif m <= last:
            continue
        last = m
        out[f"{y}-{m:02d}"] = (_num(r["cells"], r"[12]\d\d\.\d"), _num(r["cells"], r"\d\d\.\d"), " ".join(r["cells"]))
    return out


def resolve(a, b):
    """Rows ym, gold_avg, greenback_avg, check, reading_a, reading_b, resolution from the two scans' months."""
    out = []
    for ym in sorted(set(a) | set(b)):
        ga, gba, _ = a.get(ym, (None, None, ""))
        gb, gbb, _ = b.get(ym, (None, None, ""))
        gbk = gba if gba is not None and (gbb is None or gba == gbb) else gbb if gba is None else gba
        imp = 10000 / gbk if gbk else None
        cand = [x for x in (ga, gb) if x is not None]
        if ga is not None and ga == gb:
            v, res = ga, "both scans agree"
        elif len(cand) == 1:
            v, res = cand[0], "one scan legible"
        elif cand and imp:
            v, res = min(cand, key=lambda x: abs(x - imp)), "scans differ: nearer 10000 / greenbacks-in-gold average"
        else:
            v, res = None, "illegible"
        if v is not None and imp and abs(v / imp - 1) > 0.02:
            res += f"; greenbacks-in-gold column off by {v / imp - 1:+.3f} (its OCR)"
        out.append({"ym": ym, "gold_avg": v, "greenback_in_gold_avg": gbk,
                    "check_10000_over_greenback": round(imp, 2) if imp else None,
                    "reading_scan_a": ga, "reading_scan_b": gb, "resolution": res})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default="/tmp/greenback_work", help="where the archive.org djvu XML is downloaded")
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    per = {}
    for k, ident in SCANS.items():
        x = work / f"{ident}_djvu.xml"
        if not x.exists():
            req = urllib.request.Request(f"https://archive.org/download/{ident}/{ident}_djvu.xml",
                                         headers={"User-Agent": UA})
            x.write_bytes(urllib.request.urlopen(req, timeout=300).read())
        rows = table_rows(x.read_text(encoding="utf-8", errors="replace"))
        (RAW / f"mitchell1908_table2_rows_{k}.json").write_text(json.dumps(rows, indent=0), encoding="utf-8")
        per[k] = monthly(rows)
        print(k, ident, len(rows), "rows,", len(per[k]), "months")
    res = resolve(per["A"], per["B"])
    with open(RAW / "mitchell1908_table2_monthly.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    with open(REF, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ym", "gold_premium", "greenback_in_gold", "source"])
        for r in res:
            w.writerow([r["ym"], r["gold_avg"], r["greenback_in_gold_avg"],
                        "Mitchell 1908 Table 2 (E. B. Elliott monthly average, New York)"])
    print("months", len(res), "illegible", sum(r["gold_avg"] is None for r in res))


if __name__ == "__main__":
    main()
