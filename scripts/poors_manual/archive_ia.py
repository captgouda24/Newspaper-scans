"""Archive Poor's Manual of the Railroads editions from the Internet Archive to the public HF dataset.

Poor's Manual of the Railroads of the United States (New York: H.V. & H.W. Poor), editions 1868-1903 on IA,
published before 1929 in the US: public domain. Files go to
captgouda24/newspaper-ads-data under poors_manual/:

    poors_manual/ia_ocr/<identifier>/     OCR: _hocr_searchtext.txt.gz, _hocr_pageindex.json.gz, _djvu.txt (gzipped
                                          here as _djvu.txt.gz), _chocr.html.gz (word boxes, for table parsing)
    poors_manual/ia_scans/<identifier>/   page images: IA's processed _jp2.zip (one JP2 per leaf, original
                                          resolution) and IA's text PDF (scan + OCR layer, compressed)

    python3 -I scripts/poors_manual/archive_ia.py ocr   WORKDIR INDEX_CSV   # priority 1 (small OCR files)
    python3 -I scripts/poors_manual/archive_ia.py chocr WORKDIR INDEX_CSV   # word-box OCR (~1.3 GB in total)
    python3 -I scripts/poors_manual/archive_ia.py scans WORKDIR INDEX_CSV [ID ...]   # one edition at a time

Each file is downloaded into a fresh empty directory, its SHA-256 computed, uploaded, checked against the HF
file info (size and LFS sha256), then deleted. Rows are appended to INDEX_CSV (one row per file); files already
listed there and present on HF are skipped, so the script can be re-run after an interruption.
"""
import csv
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

REPO = "captgouda24/newspaper-ads-data"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
# IA identifier -> edition year (first year of the title span); otherwise as in data/rail_dates/poors_editions.csv
EDITIONS = {
    "poorsmanualofrai1186unse": 1868,  # v.1, "for 1868-69" (poors_search.py labels it 1869)
    "india.history.resource.73994": 1869,  # 2nd series, "for 1869-70" (re-upload of a 300 ppi scan, 2026)
    "manualrailroads00unkngoog": 1889,  # second scan of the 1889 edition (Harvard copy via Google)
    "poorsmanualofrai00unse": 1873, "poorsmanu1874a1875newyuoft": 1874,
    "poorsmanualofr1877newyuoft": 1876, "poorsmanualof10a11newyuoft": 1877, "poorsmanualofrai11newyuoft": 1878,
    "poorsmanualofr1880newyuoft": 1880, "poorsmanualofrai14newyuoft": 1881, "poorsmanualofrai15newyuoft": 1882,
    "poorsmanualofrai17newyuoft": 1884, "poorsmanualofrai18newyuoft": 1885, "poorsmanualofrai20newyuoft": 1887,
    "bub_gb_E6koAAAAYAAJ": 1889, "poorsmanualofrai24newyuoft": 1891, "poorsmanualofrai25newyuoft": 1892,
    "poorsmanualofrai26newyuoft": 1893, "poorsmanualofrai27newyuoft": 1894, "poorsmanualofrai28newyuoft": 1895,
    "poorsmanualofrai29newyuoft": 1896, "poorsmanualofrai30newyuoft": 1897, "poorsmanualofrai31newyuoft": 1898,
    "poorsmanualofrai32newyuoft": 1899, "poorsmanualrail00poorgoog": 1900, "poorsmanualofrai34newyuoft": 1901,
    "poorsmanualofrai35newyuoft": 1902, "poorsmanualofrai36newyuoft": 1903,
}
FIELDS = ["edition_year", "source", "identifier", "ia_volume", "leaves", "kind", "ia_file", "hf_path", "bytes",
          "sha256", "source_url", "retrieved", "status", "note"]


def api():
    from huggingface_hub import HfApi
    return HfApi(token="dummy")  # the proxy supplies the real token


def meta(ident):
    req = urllib.request.Request(f"https://archive.org/metadata/{ident}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def download(url, path, expect_size=None, tries=5):
    for attempt in range(tries):
        r = subprocess.run(["curl", "-sSfL", "--retry", "3", "--connect-timeout", "60", "--speed-time", "120", "--speed-limit", "500000", "-A", UA, "-o", path, url])
        if r.returncode == 0 and (expect_size is None or os.path.getsize(path) == expect_size):
            return
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"download failed: {url}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def load_index(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def save_index(path, rows):
    rows.sort(key=lambda r: (int(r["edition_year"] or 0), r["source"], r["identifier"], r["hf_path"]))
    with open(path + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(path + ".tmp", path)


def wanted(kind, m, ident):
    """Files of one kind, chosen by IA format (some items name their files differently from the identifier)."""
    names = {f["name"]: f for f in m["files"]}
    fmt = {}
    for n, f in names.items():
        fmt.setdefault(f.get("format"), []).append(n)
    out = []  # (ia_name, hf_name, gzip_it)
    if kind == "ocr":
        for f in ("OCR Search Text", "OCR Page Index", "DjVuTXT"):
            for n in fmt.get(f, []):
                out.append((n, n + (".gz" if n.endswith(".txt") else ""), n.endswith(".txt")))
    elif kind == "chocr":
        out += [(n, n, False) for n in fmt.get("chOCR", [])]
    elif kind == "scans":
        out += [(n, n, False) for f in ("Text PDF", "Image Container PDF") for n in fmt.get(f, [])]
        imgs = fmt.get("Single Page Processed JP2 ZIP") or fmt.get("Single Page Processed TIFF ZIP") or []
        out += [(n, n, False) for n in imgs]
    return out, names


def run(kind, workdir, index_path, idents):
    a = api()
    rows = load_index(index_path)
    done = {r["hf_path"] for r in rows if r["status"] == "on_hf"}
    sub = "ia_ocr" if kind in ("ocr", "chocr") else "ia_scans"
    for ident in idents:
        m = meta(ident)
        files, names = wanted(kind, m, ident)
        todo = [f for f in files if f"poors_manual/{sub}/{ident}/{f[1]}" not in done]
        if not todo:
            continue
        d = os.path.join(workdir, ident)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        new = []
        for ia_name, hf_name, gz in todo:
            url = f"https://archive.org/download/{ident}/{ia_name}"
            p = os.path.join(d, hf_name)
            raw = p[:-3] if gz else p
            # the archive.org/download redirect sometimes lands on a slow mirror; the item's own servers are fast
            direct = [f"https://{m[h]}{m['dir']}/{ia_name}" for h in ("d1", "d2") if m.get(h) and m.get("dir")]
            for i, u in enumerate(direct + [url]):
                try:
                    download(u, raw, int(names[ia_name]["size"]), tries=2 if i < len(direct) else 5)
                    break
                except RuntimeError:
                    if u == url:
                        raise
            if gz:
                with open(raw, "rb") as fi, gzip.open(p, "wb", 9) as fo:
                    shutil.copyfileobj(fi, fo)
                os.remove(raw)
            new.append({
                "edition_year": EDITIONS[ident], "source": "internet_archive", "identifier": ident,
                "ia_volume": m["metadata"].get("volume", ""), "leaves": m["metadata"].get("imagecount", ""),
                "kind": kind if kind != "scans" else ("pdf" if hf_name.endswith(".pdf") else "page_images"),
                "ia_file": ia_name, "hf_path": f"poors_manual/{sub}/{ident}/{hf_name}",
                "bytes": os.path.getsize(p), "sha256": sha256(p), "source_url": url,
                "retrieved": time.strftime("%Y-%m-%d"), "status": "on_hf",
                "note": "gzipped copy of the IA file" if gz else "",
            })
        for attempt in range(4):
            try:
                a.upload_folder(folder_path=d, path_in_repo=f"poors_manual/{sub}/{ident}", repo_id=REPO,
                                repo_type="dataset", commit_message=f"Poor's Manual {EDITIONS[ident]}: {ident} ({kind})")
                break
            except Exception as e:  # noqa: BLE001
                print("upload retry", ident, e, flush=True)
                time.sleep(60 * (attempt + 1))
        else:
            raise RuntimeError(f"upload failed: {ident}")
        info = {x.path: x for x in a.get_paths_info(REPO, [r["hf_path"] for r in new], repo_type="dataset")}
        for r in new:
            x = info.get(r["hf_path"])
            ok = x is not None and x.size == r["bytes"] and (x.lfs is None or x.lfs.sha256 == r["sha256"])
            if not ok:
                raise RuntimeError(f"verify failed: {r['hf_path']} {x}")
        shutil.rmtree(d)
        rows = [r for r in rows if r["hf_path"] not in {n["hf_path"] for n in new}] + new
        save_index(index_path, rows)
        print("ok", ident, EDITIONS[ident], sum(r["bytes"] for r in new) // 2**20, "MB", flush=True)


if __name__ == "__main__":
    kind, workdir, index_path = sys.argv[1:4]
    idents = sys.argv[4:] or sorted(EDITIONS, key=EDITIONS.get)
    run(kind, workdir, index_path, idents)
