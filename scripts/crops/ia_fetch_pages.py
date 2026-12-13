#!/usr/bin/env python3
"""Download page images (IA BookReader page JPEG, downscaled to at most --width px wide, JPEG q85) for the county crop-table pages selected from
ia_locate_tables.py output, plus their IA OCR text, into OUT/<state>/<series>/<identifier>/n<leaf>.{jpg,txt}.

Usage: ia_fetch_pages.py pages_selected.csv OCRDIR OUT [--width 2000] [--sleep 0.5]
pages_selected.csv needs identifier,state,series,leaf. Existing files are skipped (resumable).
"""
import argparse, csv, io, os, shutil, sys, time, urllib.request
from PIL import Image

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages"); ap.add_argument("ocrdir"); ap.add_argument("out")
    ap.add_argument("--width", type=int, default=2200); ap.add_argument("--sleep", type=float, default=0.5)
    a = ap.parse_args()
    n = 0
    for r in csv.DictReader(open(a.pages)):
        leaf = int(r["leaf"]); d = os.path.join(a.out, r["state"], r["series"], r["identifier"]); os.makedirs(d, exist_ok=True)
        jpg = os.path.join(d, f"n{leaf:04d}.jpg")
        src = os.path.join(a.ocrdir, r["identifier"], f"n{leaf:04d}.txt")
        if os.path.exists(src):
            shutil.copyfile(src, jpg[:-4] + ".txt")
        if os.path.exists(jpg) and os.path.getsize(jpg) > 10000:
            continue
        # IIIF caps some Google scans at ~930 px, so take the BookReader page image and downscale locally
        url = f"https://archive.org/download/{r['identifier']}/page/n{leaf}.jpg"
        for i in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                data = urllib.request.urlopen(req, timeout=180).read()
                im = Image.open(io.BytesIO(data)).convert("RGB")
                if im.width > a.width:
                    im = im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS)
                im.save(jpg, quality=85); n += 1; break
            except Exception as e:
                print("retry", url, e, file=sys.stderr); time.sleep(10 * (i + 1))
        time.sleep(a.sleep)
    print("downloaded", n)


if __name__ == "__main__":
    main()
