"""Low-resolution Haiku page screen for market_local: which pages of an issue carry a LOCAL market report.

The OCR pre-locator (prelocate.py) misses local reports on badly or oddly OCR'd pages and sends readers to many pages
with no local report (distant markets, price-y ads). In the screen test (notes/screen_test.md, 2026-12-08) a Haiku
call looking at five low-resolution views of a page found 15/16 local-report pages with 0 false alarms on 224 pages,
and all 4 local reports the OCR screen missed; OCR found 21/26 with 33 false alarms.

Per page: ONE image request to the Library of Congress (IIIF, 2300 px wide; none if the page is staged on Hugging
Face, staged_images.py), cut locally into an overview and four
overlapping quarters (as scripts/markets/screen_test/views.py); then ONE headless Haiku call (no tools, one turn) for
up to 4 pages of the issue with their five images each (MARKET_SCREEN_PAGES_PER_CALL, default 4; 1 = one page a call,
as before 2026-12-12; see classify_many): about 16,000 input tokens and $0.002 a page at API prices with prompt
caching off (the call is never repeated, so a cache write would only cost more).

  python3 -I scripts/markets/haiku_screen.py PARAMS.json WORKDIR [--pages 1,3]   (screens and prints the result)
  python3 -I scripts/markets/haiku_screen.py --self-test        (one call on the bundled test page; doctor.py runs it)

A failed page (no image, the CLI missing or failing, a timeout, a reply not understood) is never silent any more: its
reason goes into haiku_screen.json ("errors") and regions.json ("haiku_screen.fail_reason"), and from there into the
issue's finish notes (2026-12-09: the screen had failed on every page on some volunteers' machines for a day, unseen).

Used by scripts/markets/feeder.py (pre-locate threads): screen_issue() then merge().
"""
import base64, concurrent.futures, importlib.util, json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import staged_images  # noqa: E402  page images staged on Hugging Face (bulk_images.py), used before LoC
import distant_filter as _DF  # noqa: E402  its STRONG_CUE (local-market words) protects regions from a "distant" page verdict

ROOT = Path(__file__).resolve().parents[2]
WIDTH = 2300            # page width the quarters are cut from (as tested)
OVERLAP = 0.06          # quarter overlap, as tested
OVERVIEW_PX = 1600
MODEL = os.environ.get("MARKET_SCREEN_MODEL", "haiku")
CLAUDE = os.environ.get("MARKET_SCREEN_CLAUDE", "claude")
CALLS = threading.Semaphore(int(os.environ.get("MARKET_SCREEN_CALLS", "12")))   # Haiku processes at once, machine-wide per feeder
QUARTERS = {"r1c1": (0, 0), "r1c2": (0, 1), "r2c1": (1, 0), "r2c2": (1, 1)}

SYSTEM = "You screen scanned historical newspaper pages for market reports. Answer with one JSON line only."
# Buying-price ads (2026-12-14, notes/screen_misses.md): the reader rules (work/types/market_local.md rule 5) count a
# dealer's buying list and a short local price item, but the old line "Retail store advertisements with prices are NOT
# market reports" made Haiku call such pages none. Of a random sample of 150 Nebraska issues this screen had called
# empty, 3 held a dealer's, mill's or creamery's price list it saw and passed over, and 3-4 more a single local buying
# price. On the test pages the reworded line below found 12 of 12 runs on 6 dealer-list pages (old wording 5 of 12),
# kept 19 of 20 known local-report pages as before (same verdicts), flagged 0 of 4 retail-only ads, and flagged 3 of 74
# random pages of screen-empty issues (one creamery "paying 24 cents for cream", one cream ad, one "highest market
# prices paid" with no figure).
QUESTION = """Above: one newspaper page ({paper}, {date}, page {seq}): the whole page, then its four quarters (slightly
overlapping).

A MARKET REPORT is a list of prices of farm and staple goods: grain, flour, live stock, butter, eggs, poultry, potatoes,
hides, wool, hay, wood, etc. It usually looks like a narrow block of short lines each ending in a figure, often under a
heading such as "Markets", "Local Markets", "Home Markets", "<Town> Markets", "Prices Paid", "Produce", "Corrected
weekly by ...", or a paragraph of telegraphed quotations. It can be small. It is LOCAL if the prices are for the
paper's own town or nearby towns (or the heading names no city and it is not obviously telegraphed); DISTANT if it is
a big-city market (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo, Cincinnati, Detroit, Liverpool...).
Retail store advertisements selling groceries or goods are NOT market reports, BUT a dealer's, mill's, creamery's,
elevator's or store's list of the prices it PAYS farmers (or charges) for farm produce -- poultry, eggs, butter,
cream, grain, hogs, hides, feed -- ("Poultry Wanted ... we will pay", "We pay ... for eggs", "Mill prices for
feed", "Cash for produce") IS a LOCAL market report, even when it is set as an advertisement.

Reply with ONE JSON line and nothing else:
{{"market_report": "none|local|distant|both", "local_quarters": ["r1c1", ...], "confidence": "high|medium|low"}}
local_quarters: the quarters (r1c1 top-left, r1c2 top-right, r2c1 bottom-left, r2c2 bottom-right) the LOCAL report
is in; [] if there is none."""

_fpt = None
_FLOCK = threading.Lock()     # the one-time module load only; never held across network I/O (resolve_issue locks
                              # its own cache, per issue)


def _fetcher():
    global _fpt
    if _fpt is not None:
        return _fpt
    with _FLOCK:
        if _fpt is not None:
            return _fpt
        spec = importlib.util.spec_from_file_location("fetch_page_tiles", ROOT / "scripts" / "ads" / "fetch_page_tiles.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _fpt = mod            # published only once fully loaded, so the unlocked fast path never sees a half-made module
        return _fpt


def available():
    """True if the screen can run here: on unless MARKET_HAIKU_SCREEN=0, and the claude CLI is installed."""
    return os.environ.get("MARKET_HAIKU_SCREEN", "1") != "0" and shutil.which(CLAUDE) is not None


# ---- a screen broken by THIS machine (2026-12-10): no Pillow. Every page then fails with "No module named 'PIL'",
# and before this guard the feeder went on: issues the OCR alone found empty were closed as EMPTY without the screen,
# the others went to readers unscreened (one volunteer's machines: ~7,150 issues). A local import error is not a
# passing failure like a timeout: it fails every page of every issue until someone installs the module.
PILLOW_FIX = "pip install pillow"
LOCAL_FAIL = re.compile(r"ModuleNotFoundError|ImportError|No module named|cannot import name", re.I)


def pillow_problem():
    """None if Pillow (PIL.Image, PIL.ImageDraw) imports here, else why not (one line)."""
    try:
        from PIL import Image, ImageDraw  # noqa: F401
        return None
    except Exception as e:      # ImportError, or a broken install (e.g. a missing shared library)
        return f"{type(e).__name__}: {e}"[:300]


# ---- a screen stopped by the ACCOUNT (2026-12-12): the claude CLI answers every call with the plan's usage limit
# ("You've hit your 5-hour limit", "session limit", "weekly limit") or a dead login ("Failed to authenticate: OAuth
# session expired"). Like a local import error it fails every page until it lifts, but it does lift: the feeder
# releases the issue (never an OCR-only empty verdict) and claims nothing for a while. Between 2026-12-09 and 12-12,
# 484 issues were closed as empty on the OCR alone during a usage limit, and 15 during an expired login.
ACCOUNT_FAIL = re.compile(r"hit your (?:[\w-]+ )?limit|(?:session|weekly|usage|5-hour) limit|rate.?limit(?:ed| reached| "
                          r"exceeded)|\b429\b|too many requests|failed to authenticate|oauth (?:session|token)"
                          r"|please run /login|invalid api key|not logged in", re.I)


def account_failure(reason):
    """True if a screen failure reason is the claude account's usage limit or a dead login: every call fails until
    it lifts (or the person signs in again), so no issue may be closed on the OCR alone meanwhile."""
    return bool(reason) and bool(ACCOUNT_FAIL.search(reason))


def local_failure(reason):
    """True if a screen failure reason is a local import error (a module missing or broken on this machine): it will
    fail every page of every issue, so no issue may be finished on what the OCR alone says."""
    return bool(reason) and bool(LOCAL_FAIL.search(reason))


def broken_here():
    """Why the screen cannot work on this machine although it would run (the claude CLI is here, the screen is on),
    with the fix; None if it can (or does not run here at all)."""
    if not available():
        return None
    why = pillow_problem()
    if why is None:
        return None
    return (f"HAIKU SCREEN BROKEN HERE: Pillow (PIL) cannot be imported by {sys.executable} ({why}), so the Haiku page "
            f"screen fails on every page. Fix: `{PILLOW_FIX}` (or `{os.path.basename(sys.executable)} -m pip install "
            f"--user pillow`, or run `python3 scripts/doctor.py --who \"Your Name\"`, which installs it), then start "
            f"again. No issue is claimed or closed until then.")


def quarter_box(name, overlap=OVERLAP):
    r, c = QUARTERS[name]
    return [round(max(0.0, c * 0.5 - overlap), 3), round(max(0.0, r * 0.5 - overlap), 3),
            round(min(1.0, (c + 1) * 0.5 + overlap), 3), round(min(1.0, (r + 1) * 0.5 + overlap), 3)]


_LAST = threading.local()     # why the last classify() in this thread returned None (screen_issue records it)


def _fail(reason):
    _LAST.reason = (reason or "no verdict")[:300]
    return None


def cut_views(page_im, paths):
    """Write the overview (with a light page-fraction grid) and the four overlapping quarters of a grayscale page."""
    from PIL import Image, ImageDraw
    W, H = page_im.size
    ov = page_im.convert("RGB")
    ov.thumbnail((OVERVIEW_PX, OVERVIEW_PX), Image.LANCZOS)
    w, h = ov.size
    dr = ImageDraw.Draw(ov)
    for k in range(1, 20):          # light page-fraction grid, as on the overviews used in the test
        v = k / 20
        dr.line([(v * w, 0), (v * w, h)], fill=(160, 205, 255), width=1)
        dr.line([(0, v * h), (w, v * h)], fill=(160, 205, 255), width=1)
    ov.save(paths[0], quality=85)
    for q, p in zip(QUARTERS, paths[1:]):
        x0, y0, x1, y1 = quarter_box(q)
        page_im.crop((int(x0 * W), int(y0 * H), int(x1 * W), int(y1 * H))).save(p, quality=88)
    return paths


NATIVE = os.environ.get("MARKET_NATIVE_PAGES", "1") != "0"


def native_page(page, pages_dir):
    """The page at full size, fetched once (one LoC request) into pages_dir/<page_id>/native.jpg, for a page whose
    zooms will likely be needed (it has OCR regions): its screen views and its zooms are then cut from this one image
    (prefetch_zooms) instead of a screen request, an info.json request and one request per zoom (2026-12-10, measured
    ~16 image requests an issue; LoC's image service allows 120 a minute here). Writes service.json too, so a zoom a
    reader fetches itself needs no info.json. Returns the path, or None (then the page is fetched as before)."""
    p = os.path.join(pages_dir, page["page_id"], "native.jpg")
    if os.path.exists(p):
        return p
    F = _fetcher()
    base, _ = F.page_service(page, pages_dir)
    if not base:
        return None
    svc, b = base, F.get(f"{base}/full/full/0/default.jpg", tries=3)
    if b is None:           # reissued batch version: resolve the service, then try once more
        svc, _, _ = F.resolve_service(base)
        b = F.get(f"{svc}/full/full/0/default.jpg", tries=3) if svc else None
    if b is None:
        return None
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        size = Image.open(__import__("io").BytesIO(b)).size
    except Exception:
        return None
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p + ".part", "wb").write(b)
    os.replace(p + ".part", p)
    sp = os.path.join(os.path.dirname(p), "service.json")
    if not os.path.exists(sp):
        json.dump({"page_id": page["page_id"], "service": svc, "native_size": list(size), "note": ""}, open(sp, "w"))
    return p


def page_views(page, pages_dir, native=False):
    """Fetch the page at WIDTH px (one request) and write overview.jpg-like and quarter views into
    pages_dir/<page_id>/screen/. Returns the five image paths, or None if the page could not be fetched.
    native: cut them from the page at full size instead (native_page: fetched once for the screen and the zooms)."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    d = os.path.join(pages_dir, page["page_id"], "screen")
    names = ["overview.jpg"] + [f"q_{q}.jpg" for q in QUARTERS]
    paths = [os.path.join(d, n) for n in names]
    if all(os.path.exists(p) for p in paths):
        return paths
    os.makedirs(d, exist_ok=True)
    raw = os.path.join(d, "page.jpg")
    st = staged_images.page_image(page)     # staged on Hugging Face (75% of full size): no LoC request
    if st is None and native and NATIVE:
        nat = native_page(page, pages_dir)
        if nat:
            with staged_images.DECODE, Image.open(nat) as im:
                im = staged_images.gray(im)
                cut_views(im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS), paths)
            return paths
    if st is not None:
        st.convert("L").resize((WIDTH, round(st.height * WIDTH / st.width)), Image.LANCZOS).save(raw, quality=90)
    else:
        F = _fetcher()
        base, _ = F.page_service(page, pages_dir)
        if not base:
            return None
        b = F.get(f"{base}/full/{WIDTH},/0/default.jpg", tries=3)
        if b is None:           # reissued batch version: resolve the service, then try once more
            svc, _, _ = F.resolve_service(base)
            b = F.get(f"{svc}/full/{WIDTH},/0/default.jpg", tries=3) if svc else None
        if b is None:
            return None
        open(raw, "wb").write(b)
    cut_views(Image.open(raw).convert("L"), paths)
    os.remove(raw)
    return paths


LABELS = ["whole page", "top-left quarter (r1c1)", "top-right quarter (r1c2)", "bottom-left quarter (r2c1)",
          "bottom-right quarter (r2c2)"]


def _image(p):
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(open(p, "rb").read()).decode()}}


def _call(content, timeout, exe, tag):
    """One headless `claude -p --model haiku` call (no tools, one turn) with `content` as the user message. Returns
    (result text, cost_usd, tokens), or None with the reason in last_failure()."""
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    # the full path of the CLI: on Windows `claude` is often a claude.cmd shim, which CreateProcess does not find by
    # its bare name
    exe = exe or shutil.which(CLAUDE) or CLAUDE
    cmd = [exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--system-prompt", SYSTEM, "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--model", MODEL]
    env = dict(os.environ, DISABLE_PROMPT_CACHING="1")
    env.pop("FORCE_PROMPT_CACHING_5M", None)       # set by lanes.py for its readers; a one-off call never re-reads
    t_q = time.time()
    with CALLS:
        t_c = time.time()
        try:
            r = subprocess.run(cmd, input=msg, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, env=env, cwd=_neutral())
        except subprocess.TimeoutExpired:
            return _fail(f"timeout: no answer from `{os.path.basename(exe)} --model {MODEL}` in {timeout} s")
        except OSError as e:
            return _fail(f"cannot run {exe}: {type(e).__name__}: {e}")
        finally:
            _stat("haiku", queued=round(t_c - t_q, 2), call=round(time.time() - t_c, 2), page=tag)
    res = None
    for line in r.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if isinstance(x, dict) and x.get("type") == "result":
            res = x
    if not res:
        err = [l.strip() for l in (r.stderr or "").splitlines() if l.strip()]
        return _fail(f"claude exited {r.returncode} without a result" + (f": {err[-1]}" if err else
                     (f": {r.stdout.strip()[-200:]}" if r.stdout.strip() else "")))
    if res.get("is_error"):
        return _fail(f"claude error ({res.get('subtype') or 'is_error'}): {str(res.get('result') or '')[:200]}")
    u = res.get("usage") or {}
    return (res.get("result") or "", res.get("total_cost_usd") or 0.0,
            sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                        "output_tokens")))


def classify(paths, page, timeout=240, exe=None):
    """One Haiku call on the five views. Returns {"market_report", "local_quarters", "confidence", "cost_usd",
    "tokens"} or None if the call failed or the reply was not understood (the reason: last_failure())."""
    _LAST.reason = None
    content = []
    for lab, p in zip(LABELS, paths):
        content.append({"type": "text", "text": lab})
        content.append(_image(p))
    content.append({"type": "text", "text": QUESTION.format(paper=page.get("paper", ""), date=page.get("pub_date", ""),
                                                            seq=page["page_seq"])})
    got = _call(content, timeout, exe, page.get("page_seq"))
    if not got:
        return None
    text, cost, tok = got
    m = re.search(r"\{.*\}", text, re.S)
    try:
        v = json.loads(m.group(0)) if m else None
    except ValueError:
        v = None
    if not isinstance(v, dict) or v.get("market_report") not in ("none", "local", "distant", "both"):
        return _fail(f"reply not understood: {text[:120]!r}")
    return {"market_report": v["market_report"],
            "local_quarters": [q for q in (v.get("local_quarters") or []) if q in QUARTERS],
            "confidence": v.get("confidence"), "cost_usd": round(cost, 5), "tokens": tok}


# ---- several pages of one issue in ONE Haiku call (production since 2026-12-12). Each call is a `claude -p` process
# (~150 MB, ~0.5 CPU-s, a few seconds of start-up); k pages a call cut processes and start-ups by k. Same five views a
# page and the same question, one JSON line per page in the reply. Re-run of the screen test (notes/screen_test.md
# pages, 50 issues, 333 pages with an image; scripts/markets/screen_test/multipage_eval.py,
# output/cost_tests/multipage_screen_2026-12-12.json): k=1 25/26 local pages, 4 false alarms, 6.66 calls an issue;
# k=4 25/26, 0 false alarms, 1.74 calls an issue, a little cheaper; k=8 24/26 with 2 false alarms (pages mixed up).
# MARKET_SCREEN_PAGES_PER_CALL sets k (default 4; 1 = the one-page call of before). A page the reply leaves out, or
# every page of a call that failed (timeout, error, reply not understood), is screened again alone (classify), unless
# the call failed for the account (usage limit, login) or a local import error: those fail every call alike.
def _k(v):
    try:
        return max(1, int(v))
    except (TypeError, ValueError):
        return 4


PAGES_PER_CALL = _k(os.environ.get("MARKET_SCREEN_PAGES_PER_CALL", "4"))
QUESTION_MANY = """Above: {n} pages of one newspaper issue ({paper}, {date}); for each page, the whole page, then its four
quarters (slightly overlapping), each block headed by its PAGE number.

A MARKET REPORT is a list of prices of farm and staple goods: grain, flour, live stock, butter, eggs, poultry, potatoes,
hides, wool, hay, wood, etc. It usually looks like a narrow block of short lines each ending in a figure, often under a
heading such as "Markets", "Local Markets", "Home Markets", "<Town> Markets", "Prices Paid", "Produce", "Corrected
weekly by ...", or a paragraph of telegraphed quotations. It can be small. It is LOCAL if the prices are for the
paper's own town or nearby towns (or the heading names no city and it is not obviously telegraphed); DISTANT if it is
a big-city market (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo, Cincinnati, Detroit, Liverpool...).
Retail store advertisements with prices are NOT market reports. Judge each page on its own images.

Reply with exactly {n} JSON lines, one per page in the order shown, and nothing else:
{{"page": <PAGE number>, "market_report": "none|local|distant|both", "local_quarters": ["r1c1", ...], "confidence": "high|medium|low"}}
local_quarters: the quarters (r1c1 top-left, r1c2 top-right, r2c1 bottom-left, r2c2 bottom-right) the LOCAL report
is in; [] if there is none."""


def classify_many(paths_by_page, pages, timeout=300, exe=None):
    """One Haiku call on several pages' five views each. paths_by_page: [5 paths] per page, in the order of pages.
    Returns {page_seq: verdict or None} (verdict as classify(); the call's cost and tokens split evenly over the
    pages it answered). A page without a verdict: the reason is in last_failure()."""
    _LAST.reason = None
    out = {pg["page_seq"]: None for pg in pages}
    content = []
    for pg, paths in zip(pages, paths_by_page):
        content.append({"type": "text", "text": f"PAGE {pg['page_seq']}"})
        for lab, p in zip(LABELS, paths):
            content.append({"type": "text", "text": f"page {pg['page_seq']}, {lab}"})
            content.append(_image(p))
    content.append({"type": "text", "text": QUESTION_MANY.format(n=len(pages), paper=pages[0].get("paper", ""),
                                                                 date=pages[0].get("pub_date", ""))})
    got = _call(content, timeout, exe, ",".join(str(pg["page_seq"]) for pg in pages))
    if not got:
        return out
    text, cost, tok = got
    found = {}
    for m in re.finditer(r"\{[^{}]*\}", text):
        try:
            v = json.loads(m.group(0))
            seq = int(v.get("page"))
        except (ValueError, TypeError, AttributeError):
            continue
        if seq in out and seq not in found and v.get("market_report") in ("none", "local", "distant", "both"):
            found[seq] = v
    for seq, v in found.items():
        out[seq] = {"market_report": v["market_report"],
                    "local_quarters": [q for q in (v.get("local_quarters") or []) if q in QUARTERS],
                    "confidence": v.get("confidence"), "cost_usd": round(cost / len(found), 5),
                    "tokens": tok // len(found)}
    if len(found) < len(out):
        _fail(f"reply not understood for pages {sorted(set(out) - set(found))}: {text[:120]!r}")
    return out


def groups_of(items, k):
    """items in consecutive groups of at most k, as even as possible (9 pages, k=4: 3, 3, 3; 5 pages: 3, 2), so no
    page is screened alone when it need not be; as many groups as chunks of k would give"""
    if not items:
        return []
    n = -(-len(items) // max(1, k))
    q, r = divmod(len(items), n)
    out, i = [], 0
    for g in range(n):
        j = i + q + (1 if g < r else 0)
        out.append(items[i:j])
        i = j
    return out


def _stat(kind, **kw):
    """preparation profiling (off unless LOC_RATE_STATS is set): through loc_rate.stat, loaded with the fetcher"""
    try:
        _fetcher().loc_rate.stat(kind, **kw)
    except Exception:
        pass


def last_failure():
    """why the last classify() in this thread returned None (None after a verdict)"""
    return getattr(_LAST, "reason", None)


def _neutral():
    """an empty working directory for the call: no project CLAUDE.md or settings reach it (as single_reader.py)"""
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "haiku_screen_cwd")
    os.makedirs(d, exist_ok=True)
    return d


def screen_issue(P, W, pages=None, jobs=8, native=()):
    """Screen the issue's pages (all, or the page_seqs in `pages`; `jobs` page images fetched at once, then the pages
    PAGES_PER_CALL to a Haiku call (classify_many; a lone page: classify), `jobs` calls at once; the pages in `native`
    from the page at full size, native_page). Writes W/haiku_screen.json and returns
    {"pages": {"<seq>": verdict or None}, "cost_usd", "tokens", "seconds"}; a page whose fetch or call failed is None
    (merge() then keeps its OCR regions, as before the screen)."""
    t0 = time.time()
    f = os.path.join(W, "haiku_screen.json")
    prm = json.load(open(P, encoding="utf-8"))
    want = {pg["page_seq"] for pg in prm["pages"] if pages is None or pg["page_seq"] in pages}
    old = {}
    if os.path.exists(f):
        try:
            old = json.load(open(f, encoding="utf-8"))
        except ValueError:
            old = {}
        # a page already screened is not screened again; a wider request (every page after the usual pages showed
        # nothing) screens only the pages not done yet and adds them to the same file
        if want <= {int(s) for s, v in (old.get("pages") or {}).items() if v}:
            return old
    pages_dir = os.path.join(W, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    if os.path.exists(os.path.join(W, "_issues.json")) and not os.path.exists(os.path.join(pages_dir, "_issues.json")):
        shutil.copy(os.path.join(W, "_issues.json"), pages_dir)     # prelocate's issue lookup: no second loc.gov call
    have = {int(s) for s, v in (old.get("pages") or {}).items() if v}      # a failed page (None) is tried again
    todo = [pg for pg in prm["pages"] if pg["page_seq"] in want and pg["page_seq"] not in have]

    errors = {}
    ptag = getattr(threading.current_thread(), "prep_tag", None)
    k = PAGES_PER_CALL

    def views(pg):
        """the page's five views, or None (the reason in errors)"""
        threading.current_thread().prep_tag = ptag      # the issue being prepared (profiling, loc_rate.stat)
        try:
            t0 = time.time()
            paths = page_views(pg, pages_dir, native=True) if pg["page_seq"] in native else page_views(pg, pages_dir)
            _stat("screen_image", s=round(time.time() - t0, 2), ok=bool(paths), page=pg["page_seq"])
            if not paths:
                errors[pg["page_seq"]] = "page image not fetched (Hugging Face and loc.gov)"
            return paths or None
        except Exception as e:      # e.g. no PIL (Pillow) on this machine
            errors[pg["page_seq"]] = f"{type(e).__name__}: {e}"[:300]
            return None

    def alone(pg, paths):
        """one page, one call"""
        threading.current_thread().prep_tag = ptag
        try:
            _LAST.reason = None
            v = classify(paths, pg)
            if not v:
                errors[pg["page_seq"]] = last_failure() or "no verdict"
            return pg["page_seq"], v
        except Exception as e:
            errors[pg["page_seq"]] = f"{type(e).__name__}: {e}"[:300]
            return pg["page_seq"], None

    def group(g):
        """several pages, one call (classify_many); a page left without a verdict is screened alone, unless the call
        failed for the account or a local import error (every call fails alike then: no point in k more calls)"""
        threading.current_thread().prep_tag = ptag
        if len(g) == 1:
            return [alone(*g[0])]
        try:
            res = classify_many([paths for _, paths in g], [pg for pg, _ in g])
            why = last_failure()
        except Exception as e:
            res, why = {pg["page_seq"]: None for pg, _ in g}, f"{type(e).__name__}: {e}"[:300]
        out = [(pg["page_seq"], res.get(pg["page_seq"])) for pg, _ in g if res.get(pg["page_seq"])]
        miss = [(pg, paths) for pg, paths in g if not res.get(pg["page_seq"])]
        if miss and (account_failure(why) or local_failure(why)):
            for pg, _ in miss:
                errors[pg["page_seq"]] = why
            return out + [(pg["page_seq"], None) for pg, _ in miss]
        if len(miss) > 1:       # at once, as the pages of a one-page screen would be (CALLS still caps the processes)
            with concurrent.futures.ThreadPoolExecutor(len(miss)) as ex2:
                return out + list(ex2.map(lambda gp: alone(*gp), miss))
        return out + [alone(*gp) for gp in miss]

    with concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as ex:
        ready = [(pg, p) for pg, p in zip(todo, ex.map(views, todo)) if p]
        got = {pg["page_seq"]: None for pg in todo}
        if k <= 1:
            got.update(ex.map(lambda gp: alone(*gp), ready))
        else:
            got.update(kv for res in ex.map(group, groups_of(ready, k)) for kv in res)
    got.update({int(s): v for s, v in (old.get("pages") or {}).items() if v or int(s) not in got})
    errors = {s: e for s, e in errors.items() if not got.get(s)}
    out = {"model": MODEL, "pages": {str(s): v for s, v in sorted(got.items())},
           "errors": {str(s): e for s, e in sorted(errors.items())},
           "cost_usd": round(sum((v or {}).get("cost_usd", 0) for v in got.values()), 5),
           "tokens": sum((v or {}).get("tokens", 0) for v in got.values()),
           "seconds": round(time.time() - t0 + (old.get("seconds") or 0), 1)}
    json.dump(out, open(f, "w", encoding="utf-8"), indent=1)
    return out


def merge(reg, scr, prm, audit=False):
    """Combine the OCR regions with the screen:
      - a page Haiku calls none/distant loses its OCR regions (and its overview, if it had no OCR);
      - a page Haiku calls local/both keeps its OCR regions; if it has none, it gets one region per quarter Haiku
        named (all four if it named none) plus the page overview, so the reader can zoom elsewhere if the quarter
        is wrong;
      - a page not screened (failed, or not asked for) keeps what it had.
    With audit, nothing is dropped (regions are only added), to keep measuring what the screen misses."""
    by_seq = {pg["page_seq"]: pg["page_id"] for pg in prm["pages"]}
    verdict = {int(s): v for s, v in (scr.get("pages") or {}).items() if v}
    local = {s for s, v in verdict.items() if v["market_report"] in ("local", "both")}
    no = {s for s in verdict if s not in local}
    # a local-override crop (distant_filter.override: the local block under a page's big-city tables) or an OCR region
    # with a strong local cue survives a none/distant verdict: Haiku sees the big-city tables and can miss a small local
    # block below them
    def strong(r):
        return r.get("source") == "local_override" or bool(_DF.STRONG_CUE.search(r.get("ocr_hint") or ""))
    regions = [r for r in reg.get("regions") or [] if audit or r["page_seq"] not in no or strong(r)]
    has = {r["page_seq"] for r in regions}
    added = []
    for s in sorted(local - has):
        for q in verdict[s]["local_quarters"] or list(QUARTERS):
            added.append({"page_id": by_seq[s], "page_seq": s, "box": quarter_box(q), "ocr_hint": f"haiku screen: {q}",
                          "distant_hint": False, "source": "haiku_screen"})
    nwo = [s for s in reg.get("pages_without_ocr") or [] if audit or (s not in verdict) or s in local]
    # Haiku's quarter is a hint, not a box (on a report near the page's middle it named a neighbouring quarter in one
    # of two runs): a page only Haiku flagged also gets its overview, and the reader zooms where the overview shows
    # the report (prefetch_zooms STEPS 2)
    nwo += [s for s in sorted(local - has) if s not in nwo]
    summary = {"model": scr.get("model"), "screened": sorted(verdict), "failed": sorted(int(s) for s, v in (scr.get("pages") or {}).items() if not v),
               "local_pages": sorted(local),
               # every page of the issue has a verdict: what era_status (scripts/queue.py) needs before a
               # paper-decade may close as empty (HAIKU_CLOSE_MIN)
               "all_pages": set(by_seq) <= set(verdict), "ocr_regions_dropped": len(reg.get("regions") or []) - len(regions),
               "regions_added": len(added), "cost_usd": scr.get("cost_usd"), "audit": bool(audit)}
    reason = fail_reason(scr)
    if reason:
        summary["fail_reason"] = reason
    return {**reg, "regions": regions + added, "pages_without_ocr": nwo, "haiku_screen": summary}


def fail_reason(scr):
    """the most common reason the screen failed on a page of this issue (with the count when pages differ), or None"""
    errs = [e for s, e in (scr.get("errors") or {}).items() if not (scr.get("pages") or {}).get(s)]
    if not errs:
        n = sum(1 for v in (scr.get("pages") or {}).values() if not v)
        return "no reason recorded (an older screen)" if n else None
    top, k = __import__("collections").Counter(errs).most_common(1)[0]
    return top if k == len(errs) else f"{top} (and {len(errs) - k} other)"


def outcome(hs):
    """one line for finish notes from regions.json's haiku_screen summary (None: the screen did not run)"""
    if not hs:
        return None
    sc, fl = hs.get("screened") or [], hs.get("failed") or []
    if fl and not sc:
        return f"screen FAILED on all {len(fl)} pages ({hs.get('fail_reason') or 'no reason recorded'})"
    s = (f"screen {len(sc)} pages{' (all)' if hs.get('all_pages') else ''}, {len(hs.get('local_pages') or [])} local, "
         f"${hs.get('cost_usd') or 0}")
    if fl:
        s += f"; failed on {len(fl)} pages ({hs.get('fail_reason') or 'no reason recorded'})"
    return s


TEST_PAGE = ROOT / "scripts" / "markets" / "fixtures" / "haiku_test_page.jpg"   # a page with a local market (Paw Paw, 1903)


def self_test(exe=None, timeout=180):
    """One screen call on the bundled test page (views cut locally, as on a real page): (ok, detail). doctor.py runs it
    as a warning check: the screen failing here means every issue is screened by OCR alone."""
    import tempfile
    try:
        from PIL import Image
    except ImportError as e:
        return False, f"Pillow (PIL) is not installed ({type(e).__name__}: {e}): `{PILLOW_FIX}`"
    with tempfile.TemporaryDirectory(prefix="haiku_selftest_") as d:
        paths = [os.path.join(d, n) for n in ["overview.jpg"] + [f"q_{q}.jpg" for q in QUARTERS]]
        try:
            cut_views(Image.open(TEST_PAGE).convert("L"), paths)
        except Exception as e:
            return False, f"cannot cut the page views: {type(e).__name__}: {e}"
        v = classify(paths, {"page_seq": 8, "paper": "The True Northerner (Paw Paw, Mich.)", "pub_date": "1903-10-16"},
                     timeout=timeout, exe=exe)
    if not v:
        return False, last_failure() or "no verdict"
    return True, f"{v['market_report']} ({v['confidence']}), ${v['cost_usd']}"


def main():
    import argparse
    if "--self-test" in sys.argv:
        ok, why = self_test()
        print(("OK " if ok else "FAILED ") + why)
        sys.exit(0 if ok else 1)
    ap = argparse.ArgumentParser()
    ap.add_argument("params"); ap.add_argument("workdir"); ap.add_argument("--pages")
    a = ap.parse_args()
    pages = {int(x) for x in a.pages.split(",")} if a.pages else None
    print(json.dumps(screen_issue(a.params, a.workdir, pages), indent=1))


if __name__ == "__main__":
    main()
