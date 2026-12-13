#!/usr/bin/env python3
"""Stage 2+3 input: download each pilot book's page images and IA OCR products, resumable and cached.

For each book in data/yearbooks/pilot/pilot_books.csv (Internet Archive items):
  /metadata/<id>          file list
  <stem>_jp2.zip          all page images at full resolution (the scan's own JPEG 2000s; one request per book)
  <stem>_djvu.xml         OCR with word boxes (ABBYY or tesseract, whichever IA ran)
  <stem>_djvu.txt         OCR text
  <id>_page_numbers.json  IA's printed-page-number assignment, when present
  <stem>_scandata.xml     leaf list (page types, add-to-access-formats)
Files go to $YB_PILOT_CACHE/books/<id>/. >= 1 s between requests; a partly downloaded file is resumed (Range).
"""
import csv, json, os, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA, UA, ia_metadata

WANT = ("_jp2.zip", "_djvu.xml", "_djvu.txt", "_page_numbers.json", "_scandata.xml", "_hocr_pageindex.json.gz")


def download(url, dest, size=None):
    dest = Path(dest)
    if dest.exists() and (size is None or dest.stat().st_size == int(size)):
        return "cached"
    part = dest.with_suffix(dest.suffix + ".part")
    lock = dest.with_suffix(dest.suffix + ".lock")
    try:   # one downloader per file (the pipeline and a prefetcher may run at once)
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
    except FileExistsError:
        try:
            alive = os.path.exists(f"/proc/{int(lock.read_text() or 0)}")
        except ValueError:
            alive = False
        if alive:
            while lock.exists() and not dest.exists():
                time.sleep(5)
            if dest.exists():
                return "by_other"
        lock.write_text(str(os.getpid()))
    try:
        return _download(url, dest, part, size)
    finally:
        lock.unlink(missing_ok=True)


def _download(url, dest, part, size):
    for a in range(6):
        have = part.stat().st_size if part.exists() else 0
        hdr = {"User-Agent": UA}
        if have:
            hdr["Range"] = f"bytes={have}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=300) as r, \
                    open(part, "ab" if have and r.status == 206 else "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            if size is None or part.stat().st_size == int(size):
                part.replace(dest)
                return "ok"
        except Exception as e:
            print("  retry", a, url, repr(e)[:120], flush=True)
        time.sleep(5 * 2 ** a)
    raise RuntimeError(f"failed {url}")


def main():
    only = set(sys.argv[1:])
    books = [{"id": i} for i in sys.argv[1:]] if only else list(csv.DictReader(open(DATA / "pilot_books.csv")))
    for b in books:
        ident = b["id"]
        if only and ident not in only:
            continue
        m = ia_metadata(ident)
        d = CACHE / "books" / ident
        d.mkdir(parents=True, exist_ok=True)
        got = []
        for f in m["files"]:
            if f["name"].endswith(WANT) and "/" not in f["name"]:
                t0 = time.time()
                st = download(f"https://archive.org/download/{ident}/{f['name']}", d / f["name"], f.get("size"))
                got.append(f["name"])
                print(ident, f["name"], f.get("size"), st, round(time.time() - t0, 1), "s", flush=True)
                time.sleep(1.0)
        (d / "files.json").write_text(json.dumps(got))


if __name__ == "__main__":
    main()
