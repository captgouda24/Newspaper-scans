"""Fetch whole newspaper pages as an overview plus overlapping tiles, for an ads_page task (rate-limited, ~1 request/s).

python3 -I scripts/ads/fetch_page_tiles.py PARAMS.json OUTDIR [--grid COLSxROWS] [--min-scale 0.8] [--crop (experimental, off by default)]
python3 -I scripts/ads/fetch_page_tiles.py --zoom PAGE_ID X0 Y0 X1 Y1 PARAMS.json OUTDIR   (fractions of the PAGE)
  --overview-only     fetch only overview.jpg for each page (one request per page; used by market_tables to find the reports)
  --only ID1,ID2      fetch tiles only for these page_ids

PARAMS.json: {"task_id": ..., "pages": [{"page_id": ..., "iiif_base": "https://tile.loc.gov/image-services/iiif/service:...",
              "lccn": ..., "pub_date": "YYYY-MM-DD", "page_seq": N, ...}, ...]}

For each page writes OUTDIR/<page_id>/:
  overview.jpg      whole page, long side 1600 px, page-fraction grid every 0.05 (labels every 0.1)
  tile_r<R>c<C>.jpg one tile per grid cell (R, C from 1), overlapping by ~8%; page-fraction ticks on every edge
                    (every 0.01, labelled every 0.05) and the tile's extent printed in the top-left corner
  tiles.json        native page size, grid, and each tile's page-fraction box, "core" box and scale
  zoom<N>.jpg       made by --zoom; same edge ticks
The grid is the smallest one whose tiles are at most 2000/min_scale native px on the long side, so tiles are
shown at native resolution or downscaled by at most min_scale (default 0.8). The server is never asked to upscale:
a region smaller than 2000 px is requested at native size ("full") and enlarged locally only for viewing.
If the batch id 404s (LoC reissued it as _ver02, _ver03, ...), later versions are tried, as in fetch_crops.py.
"""
import json, math, os, re, sys, threading, time, urllib.error, urllib.request

UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}
MAX_PX = 2000      # long side of a saved tile or zoom
OVERLAP = 0.08     # overlap between neighbouring tiles, as a fraction of tile size
OVERVIEW_PX = 1600
_last = [0.0]


sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # appended: scripts/queue.py must not shadow Python's queue
import loc_rate  # noqa: E402  shared per-machine limiter for all loc.gov requests (scripts/loc_rate.py)


def throttle(url=""):
    loc_rate.wait(url)


def get(url, tries=5, as_json=False):
    for k in range(tries):
        throttle(url)
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
            loc_rate.note(url, 200)
            return json.loads(b) if as_json else b
        except urllib.error.HTTPError as e:
            loc_rate.note(url, e.code)          # LoC health (loc_rate.loc_down): 5xx / Cloudflare 52x count as failing
            if e.code == 429 or (e.code == 403 and "www.loc.gov" in url):
                loc_rate.backoff(url)
            if 400 <= e.code < 500 and e.code not in (408, 429) and not (e.code == 403 and "www.loc.gov" in url):
                print(f"  HTTP {e.code}, not retrying: {url}", file=sys.stderr)
                return None
            wait = 5 * (2 ** k)
            print(f"  retry {k+1} in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:
            if "loc.gov" in url:
                loc_rate.note(url, 0)           # no HTTP answer (timeout, TLS, reset)
            wait = 5 * (2 ** k)
            print(f"  retry {k+1} in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
    return None


def resolve_service(base):
    """Return (service_url, (W, H), note). Tries reissued batch versions if the given one is gone."""
    d = get(base + "/info.json", as_json=True)
    if d:
        return base, (d["width"], d["height"]), ""
    m = re.search(r"(batch_[a-z0-9_]+?_ver)(\d\d)", base)
    if m:
        known = _versions().get(m.group(0))      # what an earlier page of this batch found: try only that
        tries = [known] if isinstance(known, int) else [] if known == "none" else \
            range(int(m.group(2)) + 1, int(m.group(2)) + 4)
        for v in tries:
            alt = base.replace(m.group(0), f"{m.group(1)}{v:02d}")
            d = get(alt + "/info.json", tries=2, as_json=True)
            if d:
                _versions(m.group(0), v)
                return alt, (d["width"], d["height"]), (f"batch reissued as {m.group(1)}{v:02d}: check the page is the right one "
                                                         "(paper, date, page number)")
        if known is None:
            _versions(m.group(0), "none")     # no reissue answered: later pages of this batch skip the 3 guesses
    return None, None, "fetch failed"


_VERSIONS_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "work", "batch_versions.json")


def _versions(key=None, value=None):
    """Batch version guesses that worked ("batch_x_ver01" -> 3) or all failed ("none"), shared by every process on the
    machine through work/batch_versions.json: one 404 for each wrong guess per batch, not per page (2026-12-08: up to
    four 404s per page wasted the image-service allowance)."""
    try:
        cur = json.load(open(_VERSIONS_F))
    except (OSError, ValueError):
        cur = {}
    if key is None:
        return cur
    cur[key] = value
    try:
        os.makedirs(os.path.dirname(_VERSIONS_F), exist_ok=True)
        tmp = f"{_VERSIONS_F}.{os.getpid()}"
        json.dump(cur, open(tmp, "w")); os.replace(tmp, _VERSIONS_F)
    except OSError:
        pass
    return cur


_ILOCK = threading.Lock()      # guards _KEYLOCKS, _FILELOCKS, _FAILED
_KEYLOCKS = {}                 # (cache path, issue key) -> Lock: one loc.gov lookup per issue at a time
_FILELOCKS = {}                # cache path -> Lock: read-modify-write of _issues.json
_FAILED = {}                   # (cache path, issue key) -> time.monotonic() when a lookup last failed


def _named_lock(table, name):
    with _ILOCK:
        lk = table.get(name)
        if lk is None:
            lk = table[name] = threading.Lock()
        return lk


def _read_issues(cache_p):
    try:
        with open(cache_p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _store_issue(cache_p, key, entry):
    """Merge one entry into _issues.json: under a thread lock and a file lock (other processes may share the file),
    re-read, update, write to a temp file and os.replace, so readers never see a half-written file. No network here."""
    with _named_lock(_FILELOCKS, cache_p):
        lf = None
        try:
            lf = open(cache_p + ".lock", "a")
            loc_rate._lock(lf)
        except OSError:
            lf = None
        try:
            cache = _read_issues(cache_p)
            cache[key] = entry
            tmp = f"{cache_p}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w") as f:
                json.dump(cache, f, indent=1)
            os.replace(tmp, cache_p)
        finally:
            if lf is not None:
                loc_rate._unlock(lf)
                lf.close()


def resolve_issue(page, out):
    """Look up an issue on loc.gov (one request per issue, cached in OUTDIR/_issues.json) and return the IIIF service
    of every page, in page order, from the item record's per-page file list.
    Image file numbers are NOT always consecutive within an issue (e.g. Evening Journal 1910-04-01 skips 0549-0550),
    so never compute a page's image from page 1's number.
    Thread-safe: no lock is held across the loc.gov request except this issue's own, so concurrent pages of the same
    issue wait for one lookup (and share its failure) while other issues proceed (2026-12-12: a global lock held over
    a slow lookup froze every page screen on the machine)."""
    key = f"{page['lccn']}/{page['pub_date']}/ed-{page.get('edition') or 1}"
    cache_p = os.path.join(out, "_issues.json")
    hit = _read_issues(cache_p).get(key) or {}
    if hit.get("pages"):
        return hit["pages"], hit.get("n_pages")
    started = time.monotonic()
    with _named_lock(_KEYLOCKS, (cache_p, key)):
        hit = _read_issues(cache_p).get(key) or {}
        if hit.get("pages"):                     # another thread looked it up while this one waited
            return hit["pages"], hit.get("n_pages")
        if _FAILED.get((cache_p, key), -1.0) >= started:   # it failed while this one waited: don't repeat at once
            return None, None
        d = get(f"https://www.loc.gov/item/{key}/?fo=json", as_json=True)
        pages = []
        for res in (d or {}).get("resources") or []:
            for pg in res.get("files") or []:
                svc = None
                for f in pg:
                    m = re.match(r"(https://tile\.loc\.gov/image-services/iiif/[^/]+)/info\.json$", f.get("info") or "")
                    if m:
                        svc = m.group(1); break
                pages.append(svc)
        entry = {"pages": pages or None, "n_pages": len(pages) or None}
        if not pages:
            _FAILED[(cache_p, key)] = time.monotonic()
        try:
            _store_issue(cache_p, key, entry)
        except OSError as e:
            print(f"  could not write {cache_p}: {e}", file=sys.stderr)
        return entry["pages"], entry["n_pages"]


def page_service(page, out):
    """The page's IIIF service: from loc.gov's issue record when the params ask for it (resolve: true) or give none,
    else the iiif_base in params. Returns (base, note); base None means the page does not exist or the lookup failed."""
    if page.get("iiif_base") and not page.get("resolve"):
        return page["iiif_base"], ""
    pages, n = resolve_issue(page, out)
    seq = int(page["page_seq"])
    if not pages:
        return None, ("issue lookup on loc.gov failed, so the page image could not be identified; wait a few minutes "
                      "and fetch again (do not guess the image address)")
    if seq > n:
        return None, f"the issue has only {n} pages on loc.gov: page {seq} does not exist"
    if not pages[seq - 1]:
        return None, f"loc.gov lists no image for page {seq}"
    return pages[seq - 1], f"issue has {n} pages on loc.gov"


def n_tiles(native, limit):
    n = 1
    while native / (n - (n - 1) * OVERLAP) > limit:
        n += 1
    return n


def spans(n):
    """n overlapping [a, b] intervals covering [0, 1]; plus non-overlapping 'core' intervals (split at overlap midpoints)."""
    w = 1 / (n - (n - 1) * OVERLAP)
    step = w * (1 - OVERLAP)
    iv = [(min(i * step, 1 - w), min(i * step + w, 1.0)) for i in range(n)]
    iv[-1] = (1 - w, 1.0)
    core = []
    for i, (a, b) in enumerate(iv):
        lo = 0.0 if i == 0 else (iv[i - 1][1] + a) / 2
        hi = 1.0 if i == n - 1 else (b + iv[i + 1][0]) / 2
        core.append((lo, hi))
    return iv, core


def content_box(path, pad=0.012):
    """Page-fraction box (x0, y0, x1, y1) of the printed area of an un-annotated page image.

    Strips solid dark film borders, then blank margins, and adds `pad` on each side. Returns (0, 0, 1, 1) if Pillow
    is missing or the result looks implausible (under 40% of the page in either direction)."""
    try:
        from PIL import Image
    except ImportError:
        return (0.0, 0.0, 1.0, 1.0)
    im = Image.open(path).convert("L")
    w, h = im.size
    px = im.load()
    dark = [[px[x, y] < 110 for x in range(w)] for y in range(h)]
    rows = [sum(r) / w for r in dark]
    cols = [sum(dark[y][x] for y in range(h)) / h for x in range(w)]

    def smooth(v, k=4):
        return [sum(v[max(0, i - k):i + k + 1]) / len(v[max(0, i - k):i + k + 1]) for i in range(len(v))]

    def bounds(v):
        v = smooth(v)
        n = len(v)
        a, b = 0, n - 1
        while a < n // 3 and v[a] > 0.5:          # film border (mostly dark)
            a += 1
        while b > 2 * n // 3 and v[b] > 0.5:
            b -= 1
        while a < n // 3 and v[a] < 0.006:        # blank margin
            a += 1
        while b > 2 * n // 3 and v[b] < 0.006:
            b -= 1
        return a / n, (b + 1) / n

    x0, x1 = bounds(cols)
    y0, y1 = bounds(rows)
    box = (max(0.0, x0 - pad), max(0.0, y0 - pad), min(1.0, x1 + pad), min(1.0, y1 + pad))
    if box[2] - box[0] < 0.4 or box[3] - box[1] < 0.4:
        return (0.0, 0.0, 1.0, 1.0)
    return tuple(round(v, 4) for v in box)


def fetch_region(svc, dims, box, path, label=True):
    """Fetch page-fraction box (x0, y0, x1, y1) at native resolution (downscaled only if > MAX_PX). Returns scale or None."""
    x0, y0, x1, y1 = box
    W, H = dims
    nw, nh = (x1 - x0) * W, (y1 - y0) * H
    native = max(nw, nh)
    size = f"!{MAX_PX},{MAX_PX}" if native > MAX_PX else "full"
    scale = min(1.0, MAX_PX / native)
    url = f"{svc}/pct:{100*x0:.4f},{100*y0:.4f},{100*(x1-x0):.4f},{100*(y1-y0):.4f}/{size}/0/default.jpg"
    b = get(url)
    if b is None:
        return None
    with open(path + ".part", "wb") as f:
        f.write(b)
    os.replace(path + ".part", path)
    if label:
        annotate(path, box)
    return round(scale, 3)


def annotate(path, box, min_long=1200):
    """Enlarge small images locally for viewing, then draw page-fraction ticks on all edges. Needs Pillow (skipped if absent)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return
    im = Image.open(path).convert("RGB")
    if max(im.size) < min_long:
        f = min_long / max(im.size)
        im = im.resize((round(im.size[0] * f), round(im.size[1] * f)), Image.LANCZOS)
    w, h = im.size
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(im)
    F = ImageFont.load_default(size=max(14, w // 90))
    col, lab = (255, 0, 160), (200, 0, 120)
    for k in range(math.ceil(x0 * 100), math.floor(x1 * 100) + 1):
        px = (k / 100 - x0) / (x1 - x0) * w
        L = 22 if k % 5 == 0 else 9
        d.line([(px, 0), (px, L)], fill=col, width=2)
        d.line([(px, h - L), (px, h)], fill=col, width=2)
        if k % 5 == 0:
            d.text((px + 3, L - 4), f"{k/100:.2f}", fill=lab, font=F)
            d.text((px + 3, h - L - F.size - 2), f"{k/100:.2f}", fill=lab, font=F)
    for k in range(math.ceil(y0 * 100), math.floor(y1 * 100) + 1):
        py = (k / 100 - y0) / (y1 - y0) * h
        L = 22 if k % 5 == 0 else 9
        d.line([(0, py), (L, py)], fill=col, width=2)
        d.line([(w - L, py), (w, py)], fill=col, width=2)
        if k % 5 == 0:
            d.text((L + 2, py + 2), f"{k/100:.2f}", fill=lab, font=F)
            d.text((w - L - 3 * F.size, py + 2), f"{k/100:.2f}", fill=lab, font=F)
    txt = f"x {x0:.3f}-{x1:.3f}  y {y0:.3f}-{y1:.3f}"
    d.rectangle([30, 30, 40 + len(txt) * F.size * 0.6, 36 + F.size + 6], fill=(255, 255, 255))
    d.text((35, 33), txt, fill=lab, font=F)
    im.save(path, quality=90)


CONTENT = {}  # overview path -> content box of the page (page fractions), filled by overview()


def overview(svc, path, b=None):
    """Fetch the page overview (or take its JPEG bytes b, e.g. a staged page) and draw the page-fraction grid."""
    if b is None:
        b = get(f"{svc}/full/!{OVERVIEW_PX},{OVERVIEW_PX}/0/default.jpg")
    if b is None:
        return False
    with open(path, "wb") as f:
        f.write(b)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return True
    try:
        CONTENT[path] = content_box(path)
    except Exception:
        CONTENT[path] = (0.0, 0.0, 1.0, 1.0)
    im = Image.open(path).convert("RGB")
    w, h = im.size
    d = ImageDraw.Draw(im)
    F = ImageFont.load_default(size=20)
    for k in range(21):
        v = k / 20
        c = (0, 120, 255) if k % 2 == 0 else (160, 205, 255)
        d.line([(v * w, 0), (v * w, h)], fill=c, width=1)
        d.line([(0, v * h), (w, v * h)], fill=c, width=1)
        if k % 2 == 0 and k < 20:
            d.text((v * w + 2, 2), f"{v:.1f}", fill=(255, 0, 255), font=F)
            d.text((2, v * h + 2), f"{v:.1f}", fill=(255, 0, 255), font=F)
    im.save(path, quality=88)
    return True


def page_by_id(P, pid):
    for p in P["pages"]:
        if p["page_id"] == pid:
            return p
    sys.exit(f"page {pid} not in params")


def main():
    args = sys.argv[1:]
    zoom, grid, min_scale = None, None, 0.8
    # Margin crop is off by default: on the 60 audit pages it saved 2.6% of tiles and cut 6 of 563 hand-labelled ads
    # (output/efficiency_test/crop_test.csv). --crop turns it on for experiments only.
    crop = "--crop" in args
    if crop:
        args.remove("--crop")
    if args and args[0] == "--zoom":
        zoom = (args[1], tuple(map(float, args[2:6])))
        args = args[6:]
    if "--grid" in args:
        i = args.index("--grid"); grid = tuple(map(int, args[i + 1].lower().split("x"))); del args[i:i + 2]
    if "--min-scale" in args:
        i = args.index("--min-scale"); min_scale = float(args[i + 1]); del args[i:i + 2]
    ov_only = "--overview-only" in args
    if ov_only:
        args.remove("--overview-only")
    only = None
    if "--only" in args:
        i = args.index("--only"); only = set(args[i + 1].split(",")); del args[i:i + 2]
    params, out = args
    P = json.load(open(params))
    if zoom:
        pid, box = zoom
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            sys.exit("zoom box must be page fractions with x0 < x1, y0 < y1")
        pdir = os.path.join(out, pid)
        os.makedirs(pdir, exist_ok=True)
        pg = page_by_id(P, pid)
        if pg.get("portal"):        # a portal page (not on loc.gov): cut from its image staged on Hugging Face
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "markets"))
            import prefetch_zooms
            zp = prefetch_zooms._staged(pg, box, out)
            if zp:
                prefetch_zooms._shrink(zp)
            print(f"{zp}  (scale staged)" if zp else "FAILED")
            return
        meta_path = os.path.join(pdir, "tiles.json")
        svc_path = os.path.join(pdir, "service.json")     # this page's IIIF service and size, from its first zoom
        if os.path.exists(meta_path) or os.path.exists(svc_path):
            m = json.load(open(meta_path if os.path.exists(meta_path) else svc_path))
            svc, dims = m["service"], tuple(m["native_size"])
        else:
            base, _ = page_service(page_by_id(P, pid), out)
            svc, dims, note = resolve_service(base) if base else (None, None, "")
            if not svc:
                print("FAILED"); return
            # a second zoom of the same page needs no second info.json request (image-service allowance)
            json.dump({"page_id": pid, "service": svc, "native_size": list(dims), "note": note}, open(svc_path, "w"))
        n = max([int(f[4:-4]) for f in os.listdir(pdir) if re.fullmatch(r"zoom\d+\.jpg", f)], default=0) + 1
        path = os.path.join(pdir, f"zoom{n}.jpg")
        sc = fetch_region(svc, dims, box, path)
        if sc is not None:
            log = os.path.join(pdir, "zooms.json")
            z = json.load(open(log)) if os.path.exists(log) else []
            z.append({"file": f"zoom{n}.jpg", "box": list(box), "scale": sc})
            json.dump(z, open(log, "w"), indent=1)
        print(f"{path}  (scale {sc})" if sc is not None else "FAILED")
        return
    os.makedirs(out, exist_ok=True)
    index = {}
    for p in P["pages"]:
        pid = p["page_id"]
        if only and pid not in only:
            continue
        pdir = os.path.join(out, pid)
        os.makedirs(pdir, exist_ok=True)
        if ov_only:
            ovp = os.path.join(pdir, "overview.jpg")
            if os.path.exists(ovp):
                index[pid] = "ok"; print(f"{pid}: overview already fetched"); continue
            base, inote = page_service(p, out)
            svc, dims, note = resolve_service(base) if base else (None, None, inote)
            note = "; ".join(x for x in (inote, note) if x) if base else inote
            ok = bool(svc) and overview(svc, ovp)
            if svc:
                json.dump({"page_id": pid, "service": svc, "native_size": list(dims), "note": note, "complete": False,
                           "overview_only": True}, open(os.path.join(pdir, "tiles.json"), "w"), indent=1)
            index[pid] = "ok" if ok else "fetch_failed"
            print(f"{pid}: overview {'ok' if ok else 'FAILED'} {note or ''}")
            continue
        meta_path = os.path.join(pdir, "tiles.json")
        if os.path.exists(meta_path) and json.load(open(meta_path)).get("complete"):
            index[pid] = "ok"; print(f"{pid}: already fetched"); continue
        base, inote = page_service(p, out)
        svc, dims, note = resolve_service(base) if base else (None, None, inote)
        note = "; ".join(x for x in (inote, note) if x) if base else inote
        if not svc:
            index[pid] = "fetch_failed"; print(f"{pid}: FAILED ({note or 'info.json'})"); continue
        W, H = dims
        ovp = os.path.join(pdir, "overview.jpg")
        ok = overview(svc, ovp)
        # Crop: tile only the printed area (film borders and blank margins removed). Cores still reach the page edges.
        cb = CONTENT.get(ovp, (0.0, 0.0, 1.0, 1.0)) if crop else (0.0, 0.0, 1.0, 1.0)
        limit = MAX_PX / min_scale
        nc, nr = grid if grid else (n_tiles(W * (cb[2] - cb[0]), limit), n_tiles(H * (cb[3] - cb[1]), limit))

        def mapped(n, a, b):
            iv, core = spans(n)
            iv = [(a + (b - a) * u, a + (b - a) * v) for u, v in iv]
            core = [(a + (b - a) * u, a + (b - a) * v) for u, v in core]
            core[0] = (0.0, core[0][1]); core[-1] = (core[-1][0], 1.0)
            return iv, core
        xs, xcore = mapped(nc, cb[0], cb[2])
        ys, ycore = mapped(nr, cb[1], cb[3])
        tiles = []
        for r in range(nr):
            for c in range(nc):
                box = (xs[c][0], ys[r][0], xs[c][1], ys[r][1])
                name = f"tile_r{r+1}c{c+1}.jpg"
                sc = fetch_region(svc, dims, box, os.path.join(pdir, name))
                ok = ok and sc is not None
                tiles.append({"file": name, "row": r + 1, "col": c + 1, "box": [round(v, 4) for v in box],
                              "core": [round(xcore[c][0], 4), round(ycore[r][0], 4), round(xcore[c][1], 4), round(ycore[r][1], 4)],
                              "scale": sc, "fetched": sc is not None})
        meta = {"page_id": pid, "service": svc, "native_size": [W, H], "grid": [nc, nr], "overlap": OVERLAP,
                "content_box": list(cb),
                "tiles": tiles, "note": note, "complete": ok}
        json.dump(meta, open(meta_path, "w"), indent=1)
        index[pid] = "ok" if ok else "partial"
        print(f"{pid}: {W}x{H} grid {nc}x{nr}, tile scale {min(t['scale'] or 1 for t in tiles):.2f} {'ok' if ok else 'SOME FAILED'} {note}")
    ip = os.path.join(out, "index.json")
    old = json.load(open(ip)) if os.path.exists(ip) else {}
    old.update(index)
    json.dump(old, open(ip, "w"), indent=1)


if __name__ == "__main__":
    main()
