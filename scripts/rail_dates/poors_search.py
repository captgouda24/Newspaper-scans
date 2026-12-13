"""Search the Internet Archive OCR of Poor's Manual of the Railroads for railroad-opening statements.

Pilot tool for notes/rail_dates.md. Only Internet Archive is used (public-domain scans, OCR and page images
served without a bot challenge); HathiTrust's page server answers scripts with a Cloudflare challenge and is
not touched.

    python3 scripts/rail_dates/poors_search.py fetch DIR            # OCR text + page index of every edition (~65 MB)
    python3 scripts/rail_dates/poors_search.py town DIR "Red Cloud" ...   # town name near an opening verb and a year
    python3 scripts/rail_dates/poors_search.py grep DIR "REGEX" [WIDTH]   # any regex, with edition and page leaf
    python3 scripts/rail_dates/poors_search.py page DIR IA_ID LEAF       # download one page image (DIR/pages/)

A hit prints [edition IA_identifier nLEAF] and the OCR context; the page image is
https://archive.org/download/IA_identifier/page/nLEAF.jpg. OCR has errors ("la." for "Ia.", broken words), so
read the page image before recording a date.
"""
import bisect
import gzip
import json
import os
import re
import sys
import time
import urllib.request

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
# IA identifier -> edition year (approximate: from the IA volume label and the latest "December 31" fiscal date)
VOLS = {
    "poorsmanualofrai1186unse": 1869, "poorsmanualofrai00unse": 1873, "poorsmanu1874a1875newyuoft": 1874,
    "poorsmanualofr1877newyuoft": 1876, "poorsmanualof10a11newyuoft": 1877, "poorsmanualofrai11newyuoft": 1878,
    "poorsmanualofr1880newyuoft": 1880, "poorsmanualofrai14newyuoft": 1881, "poorsmanualofrai15newyuoft": 1882,
    "poorsmanualofrai17newyuoft": 1884, "poorsmanualofrai18newyuoft": 1885, "poorsmanualofrai20newyuoft": 1887,
    "bub_gb_E6koAAAAYAAJ": 1889, "poorsmanualofrai24newyuoft": 1891, "poorsmanualofrai25newyuoft": 1892,
    "poorsmanualofrai26newyuoft": 1893, "poorsmanualofrai27newyuoft": 1894, "poorsmanualofrai28newyuoft": 1895,
    "poorsmanualofrai29newyuoft": 1896, "poorsmanualofrai30newyuoft": 1897, "poorsmanualofrai31newyuoft": 1898,
    "poorsmanualofrai32newyuoft": 1899, "poorsmanualrail00poorgoog": 1900, "poorsmanualofrai34newyuoft": 1901,
    "poorsmanualofrai35newyuoft": 1902, "poorsmanualofrai36newyuoft": 1903,
    "historyrailroad00poorgoog": 1860,  # Poor, History of the Railroads and Canals of the United States (1860)
}
VERB = re.compile(r"open|complet|extend|reach|finish|construct|built|track", re.I)
YEAR = re.compile(r"\b1[89]\d\d\b")
_cache = {}


def get(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as fh:
        fh.write(r.read())
    os.replace(path + ".part", path)


def fetch(d):
    os.makedirs(d, exist_ok=True)
    for ident in VOLS:
        for suf in ("hocr_searchtext.txt.gz", "hocr_pageindex.json.gz"):
            p = f"{d}/{ident}_{suf}"
            if not os.path.exists(p):
                get(f"https://archive.org/download/{ident}/{ident}_{suf}", p)
                time.sleep(1)


def load(d, ident):
    if ident not in _cache:
        t = gzip.open(f"{d}/{ident}_hocr_searchtext.txt.gz", "rt").read()
        p = json.load(gzip.open(f"{d}/{ident}_hocr_pageindex.json.gz"))
        _cache[ident] = (t, [x[0] for x in p])  # leaf i starts at character p[i][0]
    return _cache[ident]


def volumes(d):
    for ident, yr in sorted(VOLS.items(), key=lambda x: x[1]):
        try:
            yield ident, yr, load(d, ident)
        except (OSError, EOFError, ValueError):
            continue


def leaf(starts, pos):
    return bisect.bisect_right(starts, pos) - 1


def town(d, name, win=220):
    pat = re.compile(r"\b" + r"\s+".join(map(re.escape, name.split())) + r"\b")
    for ident, yr, (t, st) in volumes(d):
        for m in pat.finditer(t):
            s = t[max(0, m.start() - win): m.end() + win]
            if VERB.search(s) and YEAR.search(s):
                yield yr, ident, leaf(st, m.start()), re.sub(r"\s+", " ", s)


def grep(d, rx, win=300):
    rx = re.compile(rx, re.I)
    for ident, yr, (t, st) in volumes(d):
        for m in rx.finditer(t):
            yield yr, ident, leaf(st, m.start()), re.sub(r"\s+", " ", t[max(0, m.start() - win): m.end() + win])


def main():
    cmd, d = sys.argv[1], sys.argv[2]
    if cmd == "fetch":
        fetch(d)
    elif cmd == "town":
        for name in sys.argv[3:]:
            hits = list(town(d, name))
            print(f"### {name}: {len(hits)} hits")
            for yr, ident, n, s in hits:
                print(f"[{yr} {ident} n{n}] {s}")
    elif cmd == "grep":
        for yr, ident, n, s in grep(d, sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 300):
            print(f"[{yr} {ident} n{n}] {s}")
    elif cmd == "page":
        ident, n = sys.argv[3], sys.argv[4]
        os.makedirs(f"{d}/pages", exist_ok=True)
        get(f"https://archive.org/download/{ident}/page/n{n}.jpg", f"{d}/pages/{ident}_n{n}.jpg")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
