"""Internet Archive sources for the railroad-date tasks (notes/rail_dates.md): Poor's Manual of the Railroads
(26 editions 1869-1903 + Poor's 1860 History) and the Railroad Gazette's annual "Record of New Railroad
Construction" (January issues, 1872-1917). Only the Internet Archive is used: public-domain scans, OCR and page
images served to scripts without a challenge (HathiTrust's page server answers scripts with a Cloudflare challenge
and is never touched). Every request carries the project's User-Agent and waits PACE seconds after the last one.

    python3 scripts/rail_dates/rail_sources.py fetch-poors DIR       # OCR search text + page index of each edition
    python3 scripts/rail_dates/rail_sources.py fetch-gazette DIR     # the same for the Gazette's Dec-Feb issues
    python3 scripts/rail_dates/rail_sources.py records DIR OUT.csv   # pages of the annual construction records

Used by scripts/rail_dates/build_tasks.py (task building: town search, crops) and tested in
scripts/tests/test_rail_tasks.py.
"""
import bisect
import gzip
import html
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from poors_search import VOLS  # noqa: E402  IA identifier -> Poor's edition year

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
PACE = float(os.environ.get("RAIL_IA_PACE", "1.0"))     # seconds between archive.org requests (one at a time)
_last = [0.0]
_lock = threading.Lock()
_list_lock = threading.Lock()

GAZ_FIRST, GAZ_LAST = 1872, 1917        # record years 1871-1916 appear in issues Dec 15 (Y) - Feb (Y+1)


class RangeIgnored(OSError):
    pass


def http_to_file(url, path, tries=3):
    """GET a large file to PATH (paced like http, streamed, no whole-request deadline)"""
    for k in range(tries):
        with _lock:
            wait = _last[0] + PACE - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r, \
                    open(path + f".part{os.getpid()}", "wb") as fh:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    fh.write(b)
            os.replace(path + f".part{os.getpid()}", path)
            return path
        except (urllib.error.URLError, OSError):
            time.sleep(15 * (k + 1))
    raise OSError(f"failed after {tries} tries: {url}")


def http(url, rng=None, tries=4, timeout=120):
    """GET url (bytes), paced and retried; rng=(start, end) inclusive for a byte range."""
    for k in range(tries):
        with _lock:
            wait = _last[0] + PACE - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        h = {"User-Agent": UA}
        if rng:
            h["Range"] = f"bytes={rng[0]}-{rng[1]}"
        try:
            t_end = time.time() + 3 * timeout       # a whole-request deadline: a trickling answer is given up
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=min(timeout, 60)) as r:
                if rng and r.status != 206:
                    # archive.org streams some items' _hocr.html without a length (decompressed on the fly) and then
                    # ignores Range: the caller fetches the whole file once instead (page_hocr)
                    raise RangeIgnored(f"range ignored (HTTP {r.status}): {url}")
                buf = io.BytesIO()
                while True:
                    b = r.read(1 << 16)
                    if not b:
                        return buf.getvalue()
                    buf.write(b)
                    if rng and buf.tell() > rng[1] - rng[0] + 1:
                        raise OSError("range answer longer than asked")
                    if time.time() > t_end:
                        raise OSError("download too slow")
        except RangeIgnored:
            raise
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise
            time.sleep(10 * (k + 1))
        except (urllib.error.URLError, OSError):
            time.sleep(10 * (k + 1))
    raise OSError(f"failed after {tries} tries: {url}")


def save(url, path):
    if os.path.exists(path):
        return path
    b = http(url)
    part = path + f".part{os.getpid()}.{threading.get_ident()}"
    with open(part, "wb") as fh:
        fh.write(b)
    os.replace(part, path)
    return path


# ---------------------------------------------------------------- editions and issues
def gazette_issues(d):
    """[(date, identifier)] of the Railroad Gazette issues Dec 15 - Feb of each record year (cached in DIR)."""
    f = os.path.join(d, "gazette_issues.json")
    if not os.path.exists(f):
        q = (f"identifier:sim_railway-age_* AND date:[{GAZ_FIRST - 1}-12-01 TO {GAZ_LAST}-03-01]")
        url = ("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
            {"q": q, "fl[]": ["identifier", "date"], "rows": 10000, "output": "json"}, doseq=True))
        docs = json.loads(http(url))["response"]["docs"]
        out = sorted((x["date"][:10], x["identifier"]) for x in docs
                     if x["date"][5:7] in ("01", "02") or (x["date"][5:7] == "12" and x["date"][8:10] >= "15"))
        os.makedirs(d, exist_ok=True)
        json.dump(out, open(f, "w"))
    return [tuple(x) for x in json.load(open(f))]


def record_year(date):
    """the construction year an issue's annual record covers: Dec 15+ of Y and Jan-Feb of Y+1 -> Y"""
    y = int(date[:4])
    return y if date[5:7] == "12" else y - 1


def fetch(d, idents, workers=3):
    """the OCR search text and page index of each item. Requests START at most one per PACE seconds (http()); a few
    run at once because archive.org takes several seconds to answer each (redirect to a data node)."""
    import concurrent.futures
    os.makedirs(d, exist_ok=True)

    def one(job):
        ident, suf = job
        try:
            save(f"https://archive.org/download/{ident}/{ident}_{suf}", os.path.join(d, f"{ident}_{suf}"))
            return 1
        except Exception as e:
            print(f"skip {ident} {suf}: {e}", file=sys.stderr)
            return 0
    jobs = [(i, s) for i in idents for s in ("hocr_searchtext.txt.gz", "hocr_pageindex.json.gz")]
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        return sum(ex.map(one, jobs))


_cache = {}


def load(d, ident):
    """(search text, [start char of each leaf], page index rows) of one item, or None if not fetched"""
    if ident not in _cache:
        try:
            t = gzip.open(os.path.join(d, f"{ident}_hocr_searchtext.txt.gz"), "rt", encoding="utf-8").read()
            p = json.load(gzip.open(os.path.join(d, f"{ident}_hocr_pageindex.json.gz")))
            _cache[ident] = (t, [x[0] for x in p], p)
        except (OSError, EOFError, ValueError):
            _cache[ident] = None
    return _cache[ident]


def leaf_of(starts, pos):
    return bisect.bisect_right(starts, pos) - 1


# ---------------------------------------------------------------- construction records (rail_segment pages)
REC_HEAD = re.compile(r"(record\s+of\s+new\s+railroad\s+construction|new\s+railroad\s+construction\s+(in|for|during)\s+18\d\d"
                      r"|railroad\s+construction\s+(in|for|during)\s+(the\s+year\s+)?1[89]\d\d)", re.I)
# a construction-record line: "<Company>: from X to Y ... 12.5 miles" (or "X to Y, 12 miles")
REC_ROW = re.compile(r"\bto\b[^\n]{2,80}?\b\d{1,3}(\.\d+)?\s*(miles|m\.)", re.I)


def record_pages(d, issues, min_rows=8):
    """Pages of the annual construction records: a page with the heading and its following pages while they still
    read like the record (>= min_rows 'X to Y ... N miles' lines). Returns [dict(year, date, ident, leaf, rows)]."""
    out = []
    for date, ident in issues:
        x = load(d, ident)
        if not x:
            continue
        t, st, _ = x
        heads = {leaf_of(st, m.start()) for m in REC_HEAD.finditer(t)}
        for lf in sorted(heads):
            k = lf
            while k < len(st):
                seg = t[st[k]: st[k + 1] if k + 1 < len(st) else len(t)]
                rows = len(REC_ROW.findall(seg))
                if rows < min_rows and k != lf:
                    break
                if rows >= min_rows:
                    out.append({"year": record_year(date), "date": date, "ident": ident, "leaf": k, "rows": rows})
                k += 1
                if k - lf > 8:
                    break
    seen, uniq = set(), []
    for r in out:
        if (r["ident"], r["leaf"]) not in seen:
            seen.add((r["ident"], r["leaf"]))
            uniq.append(r)
    return uniq


POORS_TABLE = re.compile(r"(miles\s+of\s+railroad\s+constructed\s+in\s+the\s+united\s+states|railroad\s+construction\.?"
                         r"\s+statement\s+showing|termini\s+o[fp]\s+line)", re.I)
POORS_ROW = re.compile(r"\bto\b[^\d\n]{2,60}?\d{1,4}\.\d\d\b")


def poors_table_pages(d, min_rows=10):
    """Poor's yearly construction statement ("Statement showing the number of miles of railroad constructed in the
    United States during the year ...": state, railroad, termini, miles; e.g. 1885 edition pp. xxiii-xxvi)"""
    out = []
    for ident, yr in VOLS.items():
        x = load(d, ident)
        if not x or yr < 1869:
            continue
        t, st, _ = x
        heads = sorted({leaf_of(st, m.start()) for m in POORS_TABLE.finditer(t)})
        for lf in heads:
            for k in range(lf, min(lf + 12, len(st))):
                seg = t[st[k]: st[k + 1] if k + 1 < len(st) else len(t)]
                if len(POORS_ROW.findall(seg)) < min_rows:
                    if k == lf:
                        continue
                    break
                out.append({"year": yr - 1, "date": str(yr), "ident": ident, "leaf": k, "rows": len(POORS_ROW.findall(seg))})
    seen, uniq = set(), []
    for r in out:
        if (r["ident"], r["leaf"]) not in seen:
            seen.add((r["ident"], r["leaf"]))
            uniq.append(r)
    return uniq


# ---------------------------------------------------------------- page hOCR and crops
WORD = re.compile(r'<span class=.ocrx_word.[^>]*title=.bbox (\d+) (\d+) (\d+) (\d+)[^>]*>(.*?)</span>', re.S)
PAR = re.compile(r'<p class=.ocr_par.[^>]*title=.bbox (\d+) (\d+) (\d+) (\d+)', re.S)
PAGE = re.compile(r'class=.ocr_page.[^>]*bbox (\d+) (\d+) (\d+) (\d+)')


def page_hocr(ident, row, cache_dir=None):
    """the hOCR of one page (byte range of the item's _hocr.html given by its page index row)"""
    f = os.path.join(cache_dir, f"{ident}_{row[2]}.hocr") if cache_dir else None
    if f and os.path.exists(f) and os.path.getsize(f) <= row[3] - row[2]:
        return open(f, encoding="utf-8").read()
    url = f"https://archive.org/download/{ident}/{ident}_hocr.html"
    whole = os.path.join(cache_dir or ".", f"{ident}_hocr.html")
    try:
        if os.path.exists(whole):
            raise RangeIgnored("have the whole file")
        b = http(url, rng=(row[2], row[3] - 1)).decode("utf-8", "replace")
    except RangeIgnored:
        with _list_lock:
            if not os.path.exists(whole):
                http_to_file(url, whole)
        with open(whole, "rb") as fh:
            fh.seek(row[2])
            b = fh.read(row[3] - row[2]).decode("utf-8", "replace")
    if f:
        part = f + f".part{os.getpid()}.{threading.get_ident()}"
        open(part, "w", encoding="utf-8").write(b)
        os.replace(part, f)
    return b


def words_of(hocr):
    """(page (w, h), [(x0, y0, x1, y1, text, par index)], [par boxes])"""
    pg = PAGE.search(hocr)
    size = (int(pg.group(3)), int(pg.group(4))) if pg else None
    words, pars = [], []
    # walk paragraphs in order; words belong to the last paragraph opened before them
    marks = sorted([(m.start(), "p", m) for m in PAR.finditer(hocr)] + [(m.start(), "w", m) for m in WORD.finditer(hocr)],
                   key=lambda x: x[0])
    for _, k, m in marks:
        if k == "p":
            pars.append(tuple(int(m.group(i)) for i in range(1, 5)))
        else:
            txt = html.unescape(re.sub(r"<[^>]+>", "", m.group(5))).strip()
            if txt:
                words.append((*(int(m.group(i)) for i in range(1, 5)), txt, len(pars) - 1))
    return size, words, pars


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find_words(words, name):
    """indices of the words matching `name` (several words in a row; case- and punctuation-blind)"""
    toks = [_norm(x) for x in name.split() if _norm(x)]
    out = []
    for i in range(len(words) - len(toks) + 1):
        if all(_norm(words[i + j][4]).startswith(toks[j]) and len(_norm(words[i + j][4])) <= len(toks[j]) + 2
               for j in range(len(toks))):
            out.append(list(range(i, i + len(toks))))
    return out


def crop_box(size, words, pars, idx, min_h=0.10, max_h=0.30, above=0.06):
    """a crop around matched words: their paragraph (column width), at least min_h of the page high (the lines
    around the hit), extended `above` upward for the entry's heading, at most max_h; page fractions (x0,y0,x1,y1)"""
    W, H = size
    p = pars[words[idx[0]][5]] if pars and words[idx[0]][5] >= 0 else None
    wx0, wy0 = min(words[i][0] for i in idx), min(words[i][1] for i in idx)
    wx1, wy1 = max(words[i][2] for i in idx), max(words[i][3] for i in idx)
    x0, x1 = (p[0], p[2]) if p else (wx0, wx1)
    y0, y1 = (p[1], p[3]) if p else (wy0, wy1)
    # a column at least 40% of the page wide (one column of a two-column page; tables get the page width)
    if x1 - x0 < 0.4 * W:
        cx = (wx0 + wx1) / 2
        x0, x1 = max(0, cx - 0.22 * W), min(W, cx + 0.22 * W)
    y0 -= above * H
    if y1 - y0 < min_h * H:
        c = (wy0 + wy1) / 2
        y0, y1 = min(y0, c - min_h * H / 2), max(y1, c + min_h * H / 2)
    if y1 - y0 > max_h * H:      # a long paragraph: centre on the hit
        c = (wy0 + wy1) / 2
        y0, y1 = c - max_h * H * 0.6, c + max_h * H * 0.4
    pad = 0.01 * W
    return (max(0.0, (x0 - pad) / W), max(0.0, y0 / H), min(1.0, (x1 + pad) / W), min(1.0, y1 / H))


def text_in(words, box, size):
    """the words inside a crop box, in reading order (lines by their vertical centre, then left to right)"""
    W, H = size
    x0, y0, x1, y1 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
    keep = [w for w in words if w[0] >= x0 - 5 and w[2] <= x1 + 5 and w[1] >= y0 - 5 and w[3] <= y1 + 5]
    if not keep:
        return ""
    hs = sorted(w[3] - w[1] for w in keep)
    lh = max(8, hs[len(hs) // 2])
    keep.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines, cur, cy = [], [], None
    for w in keep:
        y = (w[1] + w[3]) / 2
        if cy is not None and y - cy > 0.6 * lh:
            lines.append(" ".join(x[4] for x in sorted(cur, key=lambda x: x[0]))); cur = []
        if not cur:
            cy = y
        cur.append(w)
    if cur:
        lines.append(" ".join(x[4] for x in sorted(cur, key=lambda x: x[0])))
    return "\n".join(lines)


def column_box(size, words, idx, half_w=0.125, up=0.07, down=0.05):
    """a crop for a many-column newspaper page (the Gazette): the hit's column (half_w of the page each side of the
    hit, cut at the nearest gutter) from `up` above to `down` below the hit; page fractions"""
    W, H = size
    wx0, wy0 = min(words[i][0] for i in idx), min(words[i][1] for i in idx)
    wx1, wy1 = max(words[i][2] for i in idx), max(words[i][3] for i in idx)
    cx = (wx0 + wx1) / 2
    near = [w for w in words if abs((w[1] + w[3]) / 2 - (wy0 + wy1) / 2) < up * H]
    # the column's edges: the nearest x where no nearby word spans, left and right of the hit
    cover = bytearray(W + 1)
    for w in near:
        for x in range(max(0, w[0]), min(W, w[2]) + 1):
            cover[x] = 1
    a = int(wx0)
    while a > max(0, cx - half_w * W) and not all(cover[max(0, a - k)] == 0 for k in range(int(0.006 * W))):
        a -= 1
    b = int(wx1)
    while b < min(W, cx + half_w * W) and not all(cover[min(W, b + k)] == 0 for k in range(int(0.006 * W))):
        b += 1
    return (max(0.0, a / W - 0.005), max(0.0, wy0 / H - up), min(1.0, b / W + 0.005), min(1.0, wy1 / H + down))


def leaf_files(ident, cache_dir):
    """the item's scan files in leaf order (the OCR page index counts the same leaves): the listing of its
    _jp2.zip, fetched once and cached as JSON"""
    f = os.path.join(cache_dir, f"{ident}_jp2_files.json")
    with _list_lock:
        if not os.path.exists(f):
            lst = http(f"https://archive.org/download/{ident}/{ident}_jp2.zip/").decode("utf-8", "replace")
            names = sorted(set(re.findall(r'href="[^"]*?/([^/"]+_jp2)%2F([^"/]+\.jp2)"', lst)), key=lambda x: x[1])
            json.dump(names, open(f + f".part{os.getpid()}", "w"))
            os.replace(f + f".part{os.getpid()}", f)
    return [tuple(x) for x in json.load(open(f))]


def page_image(ident, leaf, cache_dir, n_leaves=None):
    """the full-resolution scan of leaf LEAF, by its file in the item's _jp2.zip. Not /page/n<leaf>.jpg (the viewer's
    numbers skip leaves some items hide) and not <ident>_<leaf>.jp2 (some items number their scans from 0001)."""
    out = os.path.join(cache_dir, f"{ident}_L{leaf}.jpg")
    if os.path.exists(out):
        return out
    files = leaf_files(ident, cache_dir)
    if n_leaves is not None and len(files) != n_leaves:
        raise OSError(f"{ident}: {len(files)} scan files but {n_leaves} OCR pages")
    folder, name = files[leaf]
    return save(f"https://archive.org/download/{ident}/{folder}.zip/{folder}%2F{name}&ext=jpg&reduce=0", out)


def cut(img_path, box, out, max_side=1800):
    """crop page fractions out of a page image, longest side at most max_side, JPEG q85"""
    from PIL import Image
    im = Image.open(img_path).convert("L")
    W, H = im.size
    c = im.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)))
    if max(c.size) > max_side:
        r = max_side / max(c.size)
        c = c.resize((int(c.size[0] * r), int(c.size[1] * r)), Image.LANCZOS)
    c.save(out, "JPEG", quality=85)
    return c.size


def main():
    cmd, d = sys.argv[1], sys.argv[2]
    if cmd == "fetch-poors":
        print(fetch(d, list(VOLS)), "files")
    elif cmd == "fetch-gazette":
        print(fetch(d, [i for _, i in gazette_issues(d)]), "files")
    elif cmd == "records":
        import csv
        rows = record_pages(d, gazette_issues(d))
        w = csv.DictWriter(open(sys.argv[3], "w", newline=""), ["year", "date", "ident", "leaf", "rows"])
        w.writeheader(); w.writerows(rows)
        print(len(rows), "pages")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
