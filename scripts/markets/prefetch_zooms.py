"""Fetch every zoom a market_local reader needs before the reader starts (no model cost), and build the compact
reader prompt that lists those images, so a reader opens them all in one turn, writes issue.json and is done.

  python3 -I scripts/markets/prefetch_zooms.py PARAMS.json WORKDIR      (prints the reader prompt; used by tests)

Per region of WORKDIR/regions.json: one zoom of its box, padded a little (work/types/market_local.md, "Worker rules"
1); per page in pages_without_ocr: its overview (rule 4). Images go to WORKDIR/pages/<page_id>/ (as when the reader
fetched them), downscaled to 75% linear (SCALE), and the list to WORKDIR/zooms.json. The prompt asks for issue.json, or
with out="tsv" (Claude lanes) for the compact WORKDIR/issue.tsv (scripts/markets/compact_tsv.py). Used by scripts/markets/feeder.py (in its per-issue pre-locate
threads) and scripts/models/market_local_test.py. If any fetch fails, prefetch() returns None and the issue is read
the old way (the reader fetches its own zooms).
"""
import collections, math, importlib.util, io, json, os, re, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compact_tsv  # noqa: E402  the compact (TSV) output Claude readers write
import staged_images  # noqa: E402  page images staged on Hugging Face (bulk_images.py), used before LoC

ROOT = Path(__file__).resolve().parents[2]
FETCH = ROOT / "scripts" / "ads" / "fetch_page_tiles.py"
PAD_X, PAD_Y = 0.01, 0.06       # OCR region boxes hug the text: reports run on above (heading) and below; in the
# 13-issue test a 0.015 margin left 7 of 13 issues needing one more zoom (two more turns each)
PAD_Y = 0.10                    # below a region too (2026-12-09): single-shot readers cannot fetch another zoom; the
# 25-issue gate lost a report's last 7 rows (New Lexington, 1883: report 0.046 below the 0.06-padded zoom)
PAD_UP = 0.10                   # above a region: a report's heading and first lines often lie above the OCR region
# (Ravenna, 13-issue test: region top 0.817, report top 0.740; 0.06 cut 5 rows off for every single-shot reader;
# output/cost_tests/adjudication.md, notes/all_markets.md)
SCALE = 0.75                    # pre-fetched images are saved at 75% linear size: image tokens scale with area, and
# at 75% the 13-issue test lost no rows (cost -9%; 50% lost some). Zooms a reader fetches itself stay full size.
SCALED = b"prefetch_zooms scale 0.75"


def _shrink(path):
    """Downscale a pre-fetched image in place to SCALE (once: the JPEG comment marks it)."""
    if SCALE >= 1:
        return
    try:
        from PIL import Image
    except ImportError:
        return
    try:
        im = Image.open(path)
        if im.info.get("comment") == SCALED:
            return
        im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
        im = im.resize((max(1, round(im.width * SCALE)), max(1, round(im.height * SCALE))), Image.LANCZOS)
        tmp = path + ".tmp.jpg"
        im.save(tmp, quality=85, comment=SCALED)
        os.replace(tmp, path)
    except Exception:
        pass        # a full-size image is still fine


def _env():
    """the subprocess's environment, with the issue being prepared (profiling: loc_rate.stat, LOC_RATE_TAG)"""
    import threading
    t = getattr(threading.current_thread(), "prep_tag", None)
    return dict(os.environ, LOC_RATE_TAG=t) if t else None


def _stat(kind, **kw):
    try:
        _tiles().loc_rate.stat(kind, **kw)
    except Exception:
        pass


def _run(args):
    r = subprocess.run([sys.executable, "-I", str(FETCH), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900, env=_env())
    return r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else ""


_fpt = None


def _tiles():
    global _fpt
    if _fpt is None:
        spec = importlib.util.spec_from_file_location("fetch_page_tiles", FETCH)
        _fpt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_fpt)
    return _fpt


def _staged(page, box, pages):
    """A zoom (box) or the overview (box None) made from the page staged on Hugging Face as fetch_page_tiles.py makes
    it from LoC: same pixel size, ticks or grid, file name. Returns its path, or None (not staged: fetch from LoC)."""
    from PIL import Image
    im, scale = staged_images.page_image(page), staged_images.SCALE
    pdir = os.path.join(pages, page["page_id"])
    if im is None:      # the page at full size, fetched once for its screen (haiku_screen.native_page)
        im, scale = _native(os.path.join(pdir, "native.jpg")), 1.0
        if im is None:
            return None
    F = _tiles()
    os.makedirs(pdir, exist_ok=True)
    if box is None:
        im = im.copy()      # (a cached full-size page stays whole)
        im.thumbnail((F.OVERVIEW_PX, F.OVERVIEW_PX), Image.LANCZOS)
        b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=90)
        path = os.path.join(pdir, "overview.jpg")
        return path if F.overview(None, path, b.getvalue()) else None
    x0, y0, x1, y1 = box
    if scale == 1.0:    # as LoC's image server cuts a pct: box: from ceil(x0 * W), int(width * W) + 1 pixels wide
        # (measured 2026-12-10 against LoC's own crops: the same pixels, PSNR ~40 dB, i.e. JPEG noise only)
        cx, cy = math.ceil(x0 * im.width - 1e-9), math.ceil(y0 * im.height - 1e-9)
        crop = im.crop((cx, cy, min(im.width, cx + int((x1 - x0) * im.width) + 1),
                        min(im.height, cy + int((y1 - y0) * im.height) + 1)))
    else:
        crop = im.crop((round(x0 * im.width), round(y0 * im.height), round(x1 * im.width), round(y1 * im.height)))
    # LoC sends the box at full size, capped at MAX_PX on the long side; the staged page has SCALE of full size, so
    # below the cap this upsamples by 1/SCALE and _shrink() takes it back to the staged resolution
    f = min(1.0, F.MAX_PX * scale / max(crop.size)) / scale
    if scale == 1.0:    # LoC's "!2000,2000": each side scaled and truncated (1016 x 2856 -> 711 x 1999)
        if f < 1.0:
            crop = crop.resize((max(1, int(crop.width * f)), max(1, int(crop.height * f))), Image.LANCZOS)
    else:
        crop = crop.resize((max(1, round(crop.width * f)), max(1, round(crop.height * f))), Image.LANCZOS)
    n = max([int(x[4:-4]) for x in os.listdir(pdir) if re.fullmatch(r"zoom\d+\.jpg", x)], default=0) + 1
    path = os.path.join(pdir, f"zoom{n}.jpg")
    crop.convert("RGB").save(path, quality=90)
    F.annotate(path, box)
    return path


_NAT = {}            # native.jpg path -> its decoded image (the few last; several zooms are cut from one page)
_NAT_LOCK = __import__("threading").Lock()


def _native(path):
    """The page at full size (haiku_screen.native_page) as a grayscale image, or None if not fetched."""
    if not os.path.exists(path):
        return None
    with _NAT_LOCK:
        if path in _NAT:
            return _NAT[path]
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with staged_images.DECODE, Image.open(path) as im:
            im = staged_images.gray(im)
    except Exception:
        return None
    with _NAT_LOCK:
        _NAT[path] = im
        while len(_NAT) > 4:
            _NAT.pop(next(iter(_NAT)))
    return im


def drop_native(W):
    """Delete the full-size pages of an issue once its zooms are cut (3-8 MB each) and forget them."""
    import glob
    for p in glob.glob(os.path.join(W, "pages", "*", "native.jpg")):
        with _NAT_LOCK:
            _NAT.pop(p, None)
        try:
            os.remove(p)
        except OSError:
            pass


BRIDGE_GAP = 0.08     # two zooms of one page, one above the other and sharing most of their width, with a gap up to
# this between them: the gap is read too (effort_routing.md: Canton's "Retail Prices" head sat in such a gap)
MERGE_MAX_H = 0.5     # ... by one zoom covering both when the union is no taller than this, else by a zoom of the gap
BRIDGE = True         # (tests of main's old zooms turn it off)
TILE_MAX = 0.5        # (= MERGE_MAX_H) a zoom longer than this (fraction of the page) is cut into overlapping
# tiles: a zoom is saved at most MAX_PX (1500 staged) on its long side, so a large region (Lincoln 1895: 0.57 x 0.66
# of the page) came out at a third of the resolution of a column zoom, and a single-shot reader, which cannot fetch
# a closer zoom, misread digits
TILE_OVERLAP = 0.03   # tiles overlap this much, so a row cut by one tile's edge is whole in the next


MIN_W = 0.17          # a region narrower than this (page fractions) is widened to it about its centre (then padded),
MIN_BELOW = 0.40      # and the zooms reach at least this far below the region's top (2026-12-09,
# notes/crop_headnote_fix.md): a pre-located OCR region often covers only part of the report (Alma 1889: the heading
# only, the price column cut on the right; Wichita 1905 and Napoleon 1884: the local block or a second report below
# the padded zoom), and the single shot cannot fetch the rest; about 30% of its missed rows came from such crops
# (notes/crop_errors.md). The part below is a separate CONTINUATION zoom, not a taller zoom: zooms are saved at most
# MAX_PX on the long side, so stretching a zoom to 0.5 of the page cost resolution, and with it digits and rows (the
# gate test of the stretched zooms: -3.1 points), and stacked regions each stretched gave overlapping duplicates.


def _pad(b):
    x0, y0, x1, y1 = b
    if x1 - x0 < MIN_W:                       # widen about the centre, shifted to stay on the page
        c = min(max((x0 + x1) / 2, MIN_W / 2), 1 - MIN_W / 2)
        x0, x1 = min(x0, c - MIN_W / 2), max(x1, c + MIN_W / 2)
    return [round(max(0.0, x0 - PAD_X), 3), round(max(0.0, y0 - PAD_UP), 3),
            round(min(1.0, x1 + PAD_X), 3), round(min(1.0, y1 + PAD_Y), 3)]


def _same_column(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) >= 0.5 * min(a[2] - a[0], b[2] - b[0])


def _continuations(regions, zs):
    """for each region, a zoom of what lies below the zooms of its column down to MIN_BELOW below its top (when at
    least 0.03 of it is not covered yet), overlapping the zoom above by TILE_OVERLAP"""
    out = []
    for r in sorted(regions, key=lambda r: (r["page_id"], -r["box"][1])):   # lowest first: one continuation per column
        want = round(min(1.0, r["box"][1] + MIN_BELOW), 3)
        b = _pad(r["box"])
        bottom, grown = b[3], True
        while grown:                          # follow the zooms of this column that touch the covered part
            grown = False
            for z in zs + out:
                zb = z["box"]
                if z["page_id"] == r["page_id"] and _same_column(zb, b) and zb[1] <= bottom + 0.005 and zb[3] > bottom:
                    bottom, grown = zb[3], True
        if want - bottom >= 0.03:
            out.append({"page_seq": r["page_seq"], "page_id": r["page_id"],
                        "box": [b[0], round(max(0.0, bottom - TILE_OVERLAP), 3), b[2], want]})
    return out


def plan(regions):
    """The zooms to fetch: each region's box padded (PAD_X across, PAD_UP above, PAD_Y below; widened to MIN_W), then
    small vertical gaps between zooms of a page bridged (BRIDGE_GAP, MERGE_MAX_H), then a continuation zoom below a
    region whose zooms stop short of MIN_BELOW below its top (a heading-only region gets its table too).
    Returns [{"page_seq", "page_id", "box"}]."""
    zs = [{"page_seq": r["page_seq"], "page_id": r["page_id"], "box": _pad(r["box"])} for r in regions]
    if not BRIDGE:
        return zs
    def gap_pairs():
        for i, a in enumerate(zs):
            for b in zs[i + 1:]:
                if a["page_id"] != b["page_id"]:
                    continue
                top, bot = (a, b) if a["box"][1] <= b["box"][1] else (b, a)
                ta, tb = top["box"], bot["box"]
                if min(ta[2], tb[2]) - max(ta[0], tb[0]) < 0.5 * min(ta[2] - ta[0], tb[2] - tb[0]):
                    continue
                if 0 < tb[1] - ta[3] <= BRIDGE_GAP:
                    yield top, bot, [min(ta[0], tb[0]), ta[1], max(ta[2], tb[2]), max(ta[3], tb[3])]
    merged = True
    while merged:            # first merge pairs whose union is small enough
        merged = False
        for top, bot, u in gap_pairs():
            if u[3] - u[1] <= MERGE_MAX_H:
                zs = [z for z in zs if z is not top and z is not bot] + [dict(top, box=[round(v, 3) for v in u])]
                merged = True
                break
    for top, bot, u in list(gap_pairs()):      # then a zoom of each remaining gap, overlapping both a little
        zs.append(dict(top, box=[u[0], round(max(0.0, top["box"][3] - 0.03), 3), u[2],
                                 round(min(1.0, bot["box"][1] + 0.03), 3)]))
    if MIN_BELOW:
        zs += _continuations(regions, zs)
    return sorted([t for z in zs for t in _tiles_of(z)], key=lambda z: (z["page_seq"], z["box"][1], z["box"][0]))


def _cuts(a, b):
    """[a, b] cut into equal overlapping pieces no longer than TILE_MAX (one piece if it already fits)"""
    n = max(1, math.ceil((b - a - TILE_OVERLAP - 0.002) / (TILE_MAX - TILE_OVERLAP)))   # 0.002: rounding slack
    step = (b - a - TILE_OVERLAP) / n
    return [(round(a + k * step, 3), round(a + (k + 1) * step + TILE_OVERLAP, 3)) for k in range(n)] if n > 1 \
        else [(a, b)]


def _tiles_of(z):
    """a zoom, or its tiles (each with "region": the zoom's box) when it is longer than TILE_MAX either way"""
    x0, y0, x1, y1 = z["box"]
    xs, ys = _cuts(x0, x1), _cuts(y0, y1)
    if len(xs) == 1 and len(ys) == 1:
        return [z]
    return [dict(z, box=[a, c, b, d], region=z["box"]) for (c, d) in ys for (a, b) in xs]


def fetch_box(page, page_id, box, P, pages):
    """one zoom of a page (staged on Hugging Face, else from LoC), shrunk to SCALE; its path or None"""
    import time
    t0 = time.time()
    zp = _staged(page, box, pages) if page else None
    src = "local"       # staged on Hugging Face, or cut from the page fetched at full size for the screen
    if not zp:
        src = "loc"
        line = _run(["--zoom", page_id, *map(str, box), str(P), pages])
        m = re.match(r"(\S+\.jpg)\s+\(scale", line)
        zp = m.group(1) if m else None
    _stat("zoom", src=src, s=round(time.time() - t0, 2), ok=bool(zp))
    if not zp or not os.path.exists(zp):
        return None
    _shrink(zp)
    return os.path.abspath(zp)


def _natives(prm, reg, zplan, pages):
    """Fetch at full size, once, every page that would otherwise cost LoC two requests or more here (its zooms, its
    overview, and the info.json in front of them): e.g. a page the Haiku screen flagged without OCR regions (4
    quarter zooms + an overview + 2 info.json = 7 requests). Its zooms are then cut locally (_staged). One request
    instead; pages staged on Hugging Face or fetched already (screen) are left alone."""
    try:
        import haiku_screen
        if not haiku_screen.NATIVE:
            return
        need = collections.Counter(r["page_id"] for r in zplan)
        by_seq = {p["page_seq"]: p for p in prm["pages"]}
        for seq in reg.get("pages_without_ocr") or []:
            if seq in by_seq:
                need[by_seq[seq]["page_id"]] += 2       # the overview (and its own info.json)
        by_id = {p["page_id"]: p for p in prm["pages"]}
        for pid, n in need.items():
            pg = by_id.get(pid)
            if not pg or n + 1 < 2 or os.path.exists(os.path.join(pages, pid, "native.jpg")):
                continue
            if os.path.exists(os.path.join(pages, pid, "service.json")) and n < 2:
                continue        # one zoom of a page whose service is known: one request either way
            if staged_images.page_image(pg) is not None:
                continue
            haiku_screen.native_page(pg, pages)
    except Exception:
        pass                    # the zooms are fetched from LoC one by one, as before


def prefetch(P, W):
    """Fetch the zooms (and overviews of pages without OCR) for one issue. Returns the list
    [{"path", "page_seq", "page_id", "box", "kind"}] (also saved to W/zooms.json), or None if a fetch failed."""
    W = os.path.abspath(W)
    f = os.path.join(W, "zooms.json")
    if os.path.exists(f):
        try:
            z = json.load(open(f, encoding="utf-8"))
            if all(os.path.exists(x["path"]) for x in z):
                return z
        except Exception:
            pass
    prm = json.load(open(P, encoding="utf-8"))
    reg = json.load(open(os.path.join(W, "regions.json"), encoding="utf-8"))
    pages = os.path.join(W, "pages")
    os.makedirs(pages, exist_ok=True)
    if os.path.exists(os.path.join(W, "_issues.json")) and not os.path.exists(os.path.join(pages, "_issues.json")):
        shutil.copy(os.path.join(W, "_issues.json"), pages)     # the issue lookup prelocate made: no second loc.gov call
    out = []
    by_id = {p["page_id"]: p for p in prm["pages"]}
    zplan = plan(reg.get("regions") or [])
    _natives(prm, reg, zplan, pages)
    for r in zplan:
        box = r["box"]
        zp = fetch_box(by_id.get(r["page_id"]), r["page_id"], box, P, pages)
        if not zp:
            return None
        out.append(dict({"path": os.path.abspath(zp), "page_seq": r["page_seq"], "page_id": r["page_id"],
                         "box": box, "kind": "zoom"}, **({"region": r["region"]} if "region" in r else {})))
    by_seq = {p["page_seq"]: p["page_id"] for p in prm["pages"]}
    for seq in reg.get("pages_without_ocr") or []:
        pid = by_seq.get(seq)
        if not pid:
            return None
        ov = os.path.join(pages, pid, "overview.jpg")
        import time
        t0, src = time.time(), "cached" if os.path.exists(ov) else "local"
        if not (os.path.exists(ov) or _staged(by_id[pid], None, pages)):
            src = "loc"
            _run(["--overview-only", "--only", pid, str(P), pages])
        _stat("overview", src=src, s=round(time.time() - t0, 2), ok=os.path.exists(ov))
        if not os.path.exists(ov):
            return None
        _shrink(ov)
        out.append({"path": ov, "page_seq": seq, "page_id": pid, "box": [0, 0, 1, 1], "kind": "overview"})
    json.dump(out, open(f, "w", encoding="utf-8"), indent=1)
    return out


RULES_VERSION = ("market_local/v2 (2026-12-09): every market report, wire reports of the big exchanges noted only; "
                 "columns a headnote defines are rows with side and section; "
                 "2026-12-14: securities tables noted as stubs")
# Bump RULES_VERSION and compact_tsv.SCHEMA together whenever the rules below change what a reader transcribes:
# readings made under different rules are not comparable (compare_checks.py, model clearance, the panel).

RULES_BASE = """Transcribe the market prices in one newspaper issue from images that are already fetched.
RULES
- TRANSCRIBE EVERY MARKET REPORT, from whatever town: prices of farm produce, live stock, grain, hay, wood, hides, \
wool, poultry, dairy. "Local Markets", "<Town> Markets", "Corrected weekly by...", "Prices paid for produce", a \
dealer's buying list set as a table, a stock-yard report, a market report of another town or a nearby city (St. \
Joseph, Wichita, Peoria, Indianapolis...), a short item like "Butter sold Saturday at 20 cents". Do not judge whether \
a market is local: a later step does that from market_place.
- market_place: the market's town as printed for that report (heading, dateline or text), with any state printed \
beside it ("St. Joseph", "Toledo, Iowa"); empty if the report names no town (the paper's own market). A table with \
one price column per town is one report per column (same bbox), each with its own market_place and rows: transcribe \
EVERY column, big cities included.
- ONLY EXCEPTION, wire reports of the big exchanges: Chicago, New York, Boston, Philadelphia, Baltimore, Buffalo, \
Cleveland, Toledo (Ohio), Detroit, Cincinnati, St. Louis, Milwaukee, Minneapolis, Duluth, Kansas City, Omaha, New \
Orleans, Liverpool, London or any other foreign market (their stock yards too). Such a report is noted only: \
heading, market_place, bbox, no rows ("distant": true). But transcribe it in full when it is a column of a table \
that also has a column for a town not on this list, or when the ISSUE block lists the city as near this paper.
- SECURITIES TABLES, noted only, never transcribed: a stock, bond or money table ("Stock Exchange", "Stocks and \
Bonds", local bank or company stocks, government bonds, bid / asked lists, the gold premium, exchange or discount \
rates), from any town: heading, market_place, bbox, no rows ("report_type": "securities", "distant": false). Note it \
only if it is in an image you were given: fetch nothing for it. Grain or provision futures are not securities.
- NOT market reports (skip; mention in `notes` only if close): most images. Store retail ads, articles, tax \
valuation lists, prize lists, crop yields, crop statistics, feed-value tables.
- A report's prices given in running text are part of it too (a paragraph of flour brands with their prices): one \
row per price.
- Transcribe exactly what is printed; never invent rows or prices. Write your best reading of EVERY digit: if a \
digit is faint, smudged or broken, put your reading of it in square brackets ("4[0]", "1.[0]0", "12[½]"). Use ? only \
for a digit you cannot read at all, and legible: false only if the row is mostly unreadable.
- Older issues (the study has no lower year bound): a "Prices Current" or "Price Current" list is a market report. \
Prices in shillings and pence ("4s 6d", "3/9", "York shillings"), in fractions ("37½") or "in gold" / "currency" go \
in price_text and per_text exactly as printed, with their marks: never convert them to dollars.
- One row per printed price. "Wheat ... 60@65" is one row with a range; buying and selling columns are two rows \
(side buying / selling; unspecified if not said). Repeat the commodity on every grade line ("Hogs", grade "heavy"; \
"Hogs", grade "light").
- If a report, part or column is labelled as buying or selling prices ("Prices paid", "We pay", "Buying", "Selling", \
"Retail", "Wholesale"), keep that label in the section field of each of its rows, as printed ("Retail prices", \
"Buying prices for country produce"), with any other section words. If a note under the heading says what the columns mean, give \
each column its own row with side buying/selling, and put the note's words for that row's column in section \
("Country produce: merchants paying", "Wholesale", "Retail"). Two figures joined by @ or / that the note calls two \
columns are two rows, not a range.
- bbox: page fractions (0-1, origin top left) read from the image's edge ticks to about 0.01, x0 < x1 and y0 < y1; \
it encloses the heading and every line. Images are labelled with their page box; an overview shows the whole page."""

OUTPUT_JSON = """OUTPUT: issue.json, exactly this shape (null where not printed):
{"schema": "market_local/v2", "issue": "<id>", "pages_checked": [<page_seq of every image>],
 "reports": [{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS.",
   "market_place": "Oskaloosa", "date_text": "Corrected Wednesday", "source_text": "Corrected by ...", "note": null,
   "rows": [{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65",
     "per_text": "per bu", "side": "buying", "legible": true}]},
  {"page_seq": 3, "bbox": [...], "distant": false, "heading": "MARKETS.", "market_place": "St. Joseph", ...,
   "rows": [...]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []},
  {"page_seq": 6, "bbox": [...], "distant": false, "report_type": "securities", "heading": "STOCKS AND BONDS",
   "market_place": "New York", "rows": []}],
 "screen": <copy the SCREEN value given below>, "notes": "anything odd" or null}
"distant": true only for a wire report of the exceptions above; "report_type": "securities" only for a securities \
table (leave the key out on every other report). An issue with no market report gets "reports": []."""

RULES = RULES_BASE + "\n" + OUTPUT_JSON                 # issue.json output (non-Claude readers, scan-worker subagents)
RULES_TSV = RULES_BASE + "\n" + compact_tsv.SPEC       # compact output (Claude lanes): feeder.py finish converts it


def rules(out="json"):
    return RULES_TSV if out == "tsv" else RULES

STEPS = """STEPS (nothing else: don't read other files, don't run other commands)
1. Open ALL the images above in ONE turn (parallel Read calls).
2. Only if a market report is cut off at an image's edge, or a page overview or a LOCATOR image shows a market report, \
fetch one more zoom, page fractions x0 y0 x1 y1, and Read the path it prints:
   python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> {P} {W}/pages
3. Write {OUT} with ONE Write call."""


def out_path(W, out="json"):
    return os.path.join(W, compact_tsv.TSV_NAME) if out == "tsv" else os.path.join(W, "out", "issue.json")


def issue_block(tid, P, W, zooms, out="json"):
    """The per-issue part of the reader prompt: id, images, screen and steps (the rules are rules(out)). With
    out="tsv" the reader writes W/issue.tsv (no SCREEN line: the converter keeps the screen)."""
    try:
        screen = json.load(open(os.path.join(W, "out", "issue.json"), encoding="utf-8")).get("screen")
    except Exception:
        screen = None
    try:
        regs = json.load(open(os.path.join(W, "regions.json"), encoding="utf-8")).get("regions") or []
    except Exception:
        regs = []
    hints = {(r["page_seq"], tuple(r["box"])): r.get("distant_hint") for r in regs}
    # regions from the Haiku page screen (haiku_screen.py) are quarter pages: too coarse to transcribe from
    located = [(r["page_seq"], r["box"]) for r in regs if r.get("source") == "haiku_screen"]
    lines = [f"ISSUE {tid}"] + paper_lines(P) + ["IMAGES (page_seq, page_id, page box shown):"]
    for z in zooms:
        h = " (distant hint)" if z["kind"] == "zoom" and any(v and k[0] == z["page_seq"] for k, v in hints.items()
                                                               if _inside(k[1], z.get("region", z["box"]))) else ""
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        if "region" in z:
            what += " (a tile of a large region; tiles overlap: write a row seen in two tiles once)"
        elif z["kind"] == "zoom" and any(sq == z["page_seq"] and _inside(b, z["box"]) for sq, b in located):
            what += (" (LOCATOR ONLY: a quarter page where a screen saw a local market report; too small to read "
                     "prices from: find the report here or on the overview and fetch a zoom of it, step 2)")
        lines.append(f"- {z['path']}  page {z['page_seq']}, {z['page_id']}, {what}{h}")
    if out != "tsv":
        lines.append("SCREEN: " + json.dumps(screen))
    lines.append(STEPS.format(P=P, W=W, OUT=out_path(W, out)))
    return "\n".join(lines)


def paper_lines(P):
    """PAPER: the paper's town (the reader's market_place is compared with it later), and the wire-list exchanges
    within market_place_lookup.WIRE_NEAR_MI of it, whose reports this paper's reader transcribes in full"""
    try:
        pg = json.load(open(P, encoding="utf-8"))["pages"][0]
    except Exception:
        return []
    out = []
    if pg.get("place"):
        out.append(f"PAPER printed in: {pg['place'].split(';')[0].strip().title()}, {pg.get('state') or ''}".strip(", "))
    try:
        import market_place_lookup as mpl
        near = mpl.near_wire(pg.get("lccn") or "")
    except Exception:
        near = []
    if near:
        out.append("NEAR THIS PAPER (not wire for it: transcribe their reports in full): " +
                   ", ".join(f"{c} ({m} mi)" for c, m in near))
    return out


def _inside(b, z):
    return z[0] <= b[0] + 1e-6 and z[1] <= b[1] + 1e-6 and b[2] <= z[2] + 1e-6 and b[3] <= z[3] + 1e-6


def reader_prompt(tid, P, W, zooms, reply=True, out="json"):
    """The whole compact prompt for one reader (subagent): rules, output shape, images, steps."""
    return (rules(out) + "\n\n" + issue_block(tid, P, W, zooms, out) +
            ("\nReply with one line: market reports, price rows, wire reports noted, securities tables noted." if reply else ""))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    P, W = sys.argv[1], sys.argv[2]
    z = prefetch(P, W)
    if z is None:
        sys.exit("FAILED: a zoom could not be fetched")
    tid = json.load(open(P, encoding="utf-8"))["task_id"]
    print(reader_prompt(tid, os.path.abspath(P), os.path.abspath(W), z))


if __name__ == "__main__":
    main()
