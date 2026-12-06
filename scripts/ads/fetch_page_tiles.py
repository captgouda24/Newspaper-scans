"""Fetch whole newspaper pages as an overview plus overlapping tiles, for an ads_page task (rate-limited, ~1 request/s).

python3 -I scripts/ads/fetch_page_tiles.py PARAMS.json OUTDIR [--grid COLSxROWS] [--min-scale 0.8] [--crop] [--gutter-tiles]   (both experimental, off by default)
python3 -I scripts/ads/fetch_page_tiles.py --zoom PAGE_ID X0 Y0 X1 Y1 PARAMS.json OUTDIR   (fractions of the PAGE)
  --overview-only     fetch only overview.jpg for each page (one request per page; used by market_tables to find the reports)
  --only ID1,ID2      fetch tiles only for these page_ids

PARAMS.json: {"task_id": ..., "pages": [{"page_id": ..., "iiif_base": "https://tile.loc.gov/image-services/iiif/service:...",
              "lccn": ..., "pub_date": "YYYY-MM-DD", "page_seq": N, ...}, ...]}

For each page writes OUTDIR/<page_id>/:
  overview.jpg      whole page, long side 1600 px, page-fraction grid every 0.05 (labels every 0.1)
  tile_r<R>c<C>.jpg one tile per grid cell (R, C from 1), overlapping by ~8%; page-fraction ticks on every edge
                    (every 0.01, labelled every 0.05) and the tile's extent printed in the top-left corner
  tiles.json        native page size, grid, tiling ("gutter" or "grid"), and each tile's page-fraction box, "core" box and scale
                    With --gutter-tiles (experimental) tiles are cut along column gutters from LoC ALTO OCR, with no
                    overlap; strips may hold different numbers of rows; falls back to the overlapping grid.
  zoom<N>.jpg       made by --zoom; same edge ticks
The grid is the smallest one whose tiles are at most 2000/min_scale native px on the long side, so tiles are
shown at native resolution or downscaled by at most min_scale (default 0.8). The server is never asked to upscale:
a region smaller than 2000 px is requested at native size ("full") and enlarged locally only for viewing.
If the batch id 404s (LoC reissued it as _ver02, _ver03, ...), later versions are tried, as in fetch_crops.py.
"""
import json, math, os, re, sys, time, urllib.error, urllib.request

UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}
MAX_PX = 2000      # long side of a saved tile or zoom
OVERLAP = 0.08     # overlap between neighbouring tiles, as a fraction of tile size
OVERVIEW_PX = 1600
_last = [0.0]


def throttle():
    dt = time.time() - _last[0]
    if dt < 1.0:
        time.sleep(1.0 - dt)
    _last[0] = time.time()


def get(url, tries=5, as_json=False):
    for k in range(tries):
        throttle()
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
            return json.loads(b) if as_json else b
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code not in (408, 429):
                print(f"  HTTP {e.code}, not retrying: {url}", file=sys.stderr)
                return None
            wait = 5 * (2 ** k)
            print(f"  retry {k+1} in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:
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
        for v in range(int(m.group(2)) + 1, int(m.group(2)) + 4):
            alt = base.replace(m.group(0), f"{m.group(1)}{v:02d}")
            d = get(alt + "/info.json", tries=2, as_json=True)
            if d:
                return alt, (d["width"], d["height"]), (f"batch reissued as {m.group(1)}{v:02d}: check the page is the right one "
                                                         "(paper, date, page number)")
    return None, None, "fetch failed"


def resolve_issue(page, out):
    """Look up an issue on loc.gov (one request per issue, cached in OUTDIR/_issues.json) and return
    (iiif service of page 1, number of pages in the issue). Pages of an issue are consecutive image files."""
    key = f"{page['lccn']}/{page['pub_date']}/ed-{page.get('edition') or 1}"
    cache_p = os.path.join(out, "_issues.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    if key not in cache:
        d = get(f"https://www.loc.gov/resource/{key}/?sp=1&fo=json", as_json=True)
        res = (d or {}).get("resource") or {}
        img = res.get("image") or ""
        m = re.match(r"(https://tile\.loc\.gov/image-services/iiif/[^/]+)", img)
        cache[key] = {"page1": m.group(1) if m else None, "n_pages": int(res.get("segment_count") or 0) or None}
        json.dump(cache, open(cache_p, "w"), indent=1)
    return cache[key]["page1"], cache[key]["n_pages"]


def page_service(page, out):
    """The page's IIIF service: from loc.gov's issue record when the params ask for it (resolve: true) or give none,
    else the iiif_base in params. Returns (base, note); base None means the page does not exist or the lookup failed."""
    if page.get("iiif_base") and not page.get("resolve"):
        return page["iiif_base"], ""
    first, n = resolve_issue(page, out)
    seq = int(page["page_seq"])
    if not first:
        return page.get("iiif_base"), "issue lookup on loc.gov failed; using the estimated image address from params"
    if n and seq > n:
        return None, f"the issue has only {n} pages on loc.gov: page {seq} does not exist"
    m = re.match(r"(.*:)(\d{4})$", first)
    return f"{m.group(1)}{int(m.group(2)) + seq - 1:04d}", (f"issue has {n} pages on loc.gov" if n else "")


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


def alto_blocks(svc):
    """Text blocks (page fractions) from the page's LoC ALTO OCR, or None. One request to tile.loc.gov storage."""
    import xml.etree.ElementTree as ET
    m = re.search(r"service:(ndnp:.*)$", svc)
    if not m:
        return None
    url = "https://tile.loc.gov/storage-services/service/" + m.group(1).replace(":", "/") + ".xml"
    b = get(url, tries=3)
    if not b:
        return None
    try:
        root = ET.fromstring(b)
    except ET.ParseError:
        return None
    ns = root.tag.split("}")[0].strip("{") if root.tag.startswith("{") else ""
    q = (lambda t: f"{{{ns}}}{t}") if ns else (lambda t: t)
    pg = root.find(f".//{q('Page')}")
    if pg is None:
        return None
    PW, PH = float(pg.get("WIDTH")), float(pg.get("HEIGHT"))
    out = []
    for tb in root.iter(q("TextLine")):   # lines, not blocks: some ALTO files lump whole page sections into one block
        x, y, w, h = (float(tb.get(k, 0)) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        if w > 0 and h > 0:
            out.append((x / PW, y / PH, (x + w) / PW, (y + h) / PH))
    return out


def _split(a, b, n):
    """n overlapping pieces of [a, b] with cores split at overlap midpoints (as the grid does)."""
    iv, core = spans(n)
    iv = [(a + (b - a) * u, a + (b - a) * v) for u, v in iv]
    core = [(a + (b - a) * u, a + (b - a) * v) for u, v in core]
    return iv, core


def gutter_layout(bl, W, H, limit):
    """Tiles cut along column gutters and horizontal whitespace, from ALTO block boxes.

    Returns a list of (row, col, box, core) in page fractions, or None if the layout looks unreliable.
    Columns are x ranges where ALTO text lines cover at least 12% of the page's median coverage; cuts fall at gutter midpoints.
    Adjacent columns are grouped while the tile stays <= limit native px wide; a column wider than that is split
    with the grid's overlap. Each strip is cut at the lowest whitespace (no block crossing) in the lower half of
    the allowed height; if there is none, it is cut with overlap. Non-forced cuts have no overlap and core = box.
    """
    if not bl or len(bl) < 8:
        return None
    N = 1000
    cov = [0.0] * N
    for x0, y0, x1, y1 in bl:
        for i in range(max(0, int(x0 * N)), min(N, int(x1 * N) + 1)):
            cov[i] += y1 - y0
    nz = sorted(v for v in cov if v > 0)
    if not nz:
        return None
    thr = 0.12 * nz[len(nz) // 2]          # a gutter has under 12% of the page's median column coverage
    cols, start = [], None
    for i in range(N):
        g = cov[i] < thr
        if not g and start is None:
            start = i
        if g and start is not None:
            cols.append((start / N, i / N)); start = None
    if start is not None:
        cols.append((start / N, 1.0))
    cols = [c for c in cols if c[1] - c[0] > 0.02]
    if len(cols) < 2:
        return None
    edges = [0.0] + [(cols[i][1] + cols[i + 1][0]) / 2 for i in range(len(cols) - 1)] + [1.0]
    strips, cur = [], [0.0, None]
    for i in range(len(cols)):
        b = edges[i + 1]
        if cur[1] is None or (b - cur[0]) * W <= limit:
            cur[1] = b
        else:
            strips.append((cur[0], cur[1])); cur = [edges[i], b]
    strips.append((cur[0], cur[1]))
    xs = []   # (box x0, x1, core x0, x1)
    for a, b in strips:
        if (b - a) * W <= limit:
            xs.append((a, b, a, b))
        else:
            iv, core = _split(a, b, n_tiles(W * (b - a), limit))
            xs += [(u, v, cu, cv) for (u, v), (cu, cv) in zip(iv, core)]
    tiles = []
    for c, (x0, x1, cx0, cx1) in enumerate(xs):
        sb = [t for t in bl if t[2] > x0 and t[0] < x1]
        y, cy, r = 0.0, 0.0, 0
        while True:
            r += 1
            ymax = min(1.0, y + limit / H)
            if ymax >= 1.0:
                tiles.append((r, c + 1, (x0, y, x1, 1.0), (cx0, cy, cx1, 1.0))); break
            cut = None
            k = int(ymax * 1000)
            while k > int((y + 0.5 * (ymax - y)) * 1000):
                v = k / 1000
                if not any(t[1] < v < t[3] for t in sb):
                    cut = v; break
                k -= 1
            if cut is not None:
                tiles.append((r, c + 1, (x0, y, x1, cut), (cx0, cy, cx1, cut))); y = cy = cut
            else:
                ny = ymax - OVERLAP * (ymax - y)
                mid = (ny + ymax) / 2
                tiles.append((r, c + 1, (x0, y, x1, ymax), (cx0, cy, cx1, mid))); y, cy = ny, mid
    return tiles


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


def overview(svc, path):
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
    # Tiling: the fixed overlapping grid is the default. --gutter-tiles (experimental) cuts tiles along column
    # gutters found in the page's ALTO OCR, without overlap, falling back to the grid. On 90 Evening Journal pages it
    # found columns on 56% of pages and gave 96% of the grid's pixels with slightly more ads split
    # (notes/efficiency.md, section 23), so it is not used by default.
    tiling = "gutter" if "--gutter-tiles" in args else "grid"
    if "--gutter-tiles" in args:
        args.remove("--gutter-tiles")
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
        meta_path = os.path.join(pdir, "tiles.json")
        if os.path.exists(meta_path):
            m = json.load(open(meta_path)); svc, dims = m["service"], tuple(m["native_size"])
        else:
            base, _ = page_service(page_by_id(P, pid), out)
            svc, dims, note = resolve_service(base) if base else (None, None, "")
            if not svc:
                print("FAILED"); return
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
        layout = None
        if tiling == "gutter" and not grid:
            layout = gutter_layout(alto_blocks(svc), W, H, limit)
        used = "gutter" if layout else "grid"
        if not layout:
            layout = [(r + 1, c + 1, (xs[c][0], ys[r][0], xs[c][1], ys[r][1]),
                       (xcore[c][0], ycore[r][0], xcore[c][1], ycore[r][1])) for r in range(nr) for c in range(nc)]
        tiles = []
        for r, c, box, core in layout:
            name = f"tile_r{r}c{c}.jpg"
            sc = fetch_region(svc, dims, box, os.path.join(pdir, name))
            ok = ok and sc is not None
            tiles.append({"file": name, "row": r, "col": c, "box": [round(v, 4) for v in box],
                          "core": [round(v, 4) for v in core], "scale": sc, "fetched": sc is not None})
        if used == "gutter":
            nc, nr = max(t["col"] for t in tiles), max(t["row"] for t in tiles)
        meta = {"page_id": pid, "service": svc, "native_size": [W, H], "grid": [nc, nr], "overlap": OVERLAP,
                "content_box": list(cb), "tiling": used,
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
