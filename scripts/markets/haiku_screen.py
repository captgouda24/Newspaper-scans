"""Low-resolution Haiku page screen for market_local: which pages of an issue carry a LOCAL market report.

The OCR pre-locator (prelocate.py) misses local reports on badly or oddly OCR'd pages and sends readers to many pages
with no local report (distant markets, price-y ads). In the screen test (notes/screen_test.md, 2026-12-08) a Haiku
call looking at five low-resolution views of a page found 15/16 local-report pages with 0 false alarms on 224 pages,
and all 4 local reports the OCR screen missed; OCR found 21/26 with 33 false alarms.

Per page: ONE image request to the Library of Congress (IIIF, 2300 px wide; none if the page is staged on Hugging
Face, staged_images.py), cut locally into an overview and four
overlapping quarters (as scripts/markets/screen_test/views.py), and ONE headless Haiku call with the five images
attached, no tools, one turn: about 16,500 input tokens, $0.002 a page at API prices with prompt caching off (the call
is never repeated, so a cache write would only cost more).

  python3 -I scripts/markets/haiku_screen.py PARAMS.json WORKDIR [--pages 1,3]   (screens and prints the result)

Used by scripts/markets/feeder.py (pre-locate threads): screen_issue() then merge().
"""
import base64, concurrent.futures, importlib.util, json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import staged_images  # noqa: E402  page images staged on Hugging Face (bulk_images.py), used before LoC

ROOT = Path(__file__).resolve().parents[2]
WIDTH = 2300            # page width the quarters are cut from (as tested)
OVERLAP = 0.06          # quarter overlap, as tested
OVERVIEW_PX = 1600
MODEL = os.environ.get("MARKET_SCREEN_MODEL", "haiku")
CLAUDE = os.environ.get("MARKET_SCREEN_CLAUDE", "claude")
# Machines without the claude CLI (e.g. Codex-only workers) used to get no screen at all (OCR regions only, which miss
# ~30% of local reports: notes/local_llm/REPORT.md). Backends, chosen by MARKET_SCREEN_BACKEND (default auto):
#   claude      claude -p --model haiku (as tested)
#   openrouter  Qwen4-35B-A3B through OpenRouter, needs OPENROUTER_API_KEY (screen test: 25/26 local pages, 2 false
#               alarms, vs Haiku 26/26, 4; notes/local_llm/screen_results.md)
#   codex       codex exec with the five images attached (-i), read-only sandbox, on the worker's own Codex plan
# auto = claude if installed, else openrouter if OPENROUTER_API_KEY is set, else codex if installed.
BACKEND = os.environ.get("MARKET_SCREEN_BACKEND", "auto")
OR_MODEL = os.environ.get("MARKET_SCREEN_OPENROUTER_MODEL", "qwen/qwen4-35b-a3b")
CODEX = os.environ.get("MARKET_SCREEN_CODEX", "codex")
CODEX_MODEL = os.environ.get("MARKET_SCREEN_CODEX_MODEL", "gpt-6.1-sol")
CALLS = threading.Semaphore(int(os.environ.get("MARKET_SCREEN_CALLS", "12")))   # Haiku processes at once, machine-wide per feeder
QUARTERS = {"r1c1": (0, 0), "r1c2": (0, 1), "r2c1": (1, 0), "r2c2": (1, 1)}

SYSTEM = "You screen scanned historical newspaper pages for market reports. Answer with one JSON line only."
QUESTION = """Above: one newspaper page ({paper}, {date}, page {seq}): the whole page, then its four quarters (slightly
overlapping).

A MARKET REPORT is a list of prices of farm and staple goods: grain, flour, live stock, butter, eggs, poultry, potatoes,
hides, wool, hay, wood, etc. It usually looks like a narrow block of short lines each ending in a figure, often under a
heading such as "Markets", "Local Markets", "Home Markets", "<Town> Markets", "Prices Paid", "Produce", "Corrected
weekly by ...", or a paragraph of telegraphed quotations. It can be small. It is LOCAL if the prices are for the
paper's own town or nearby towns (or the heading names no city and it is not obviously telegraphed); DISTANT if it is
a big-city market (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo, Cincinnati, Detroit, Liverpool...).
Retail store advertisements with prices are NOT market reports.

Reply with ONE JSON line and nothing else:
{{"market_report": "none|local|distant|both", "local_quarters": ["r1c1", ...], "confidence": "high|medium|low"}}
local_quarters: the quarters (r1c1 top-left, r1c2 top-right, r2c1 bottom-left, r2c2 bottom-right) the LOCAL report
is in; [] if there is none."""

_fpt = None
_FLOCK = threading.Lock()     # module load and the issue-lookup cache file (_issues.json) are not thread-safe


def _fetcher():
    global _fpt
    with _FLOCK:
        if _fpt is not None:
            return _fpt
        spec = importlib.util.spec_from_file_location("fetch_page_tiles", ROOT / "scripts" / "ads" / "fetch_page_tiles.py")
        _fpt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_fpt)
        return _fpt


def backend():
    """The screen backend this machine uses ("claude", "openrouter", "codex"), or None (no screen: OCR regions only)."""
    if os.environ.get("MARKET_HAIKU_SCREEN", "1") == "0":
        return None
    have = {"claude": shutil.which(CLAUDE) is not None, "openrouter": bool(os.environ.get("OPENROUTER_API_KEY")),
            "codex": shutil.which(CODEX) is not None}
    if BACKEND != "auto":
        return BACKEND if have.get(BACKEND) else None
    return next((b for b in ("claude", "openrouter", "codex") if have[b]), None)


def label():
    b = backend()
    return {"claude": MODEL, "openrouter": "openrouter:" + OR_MODEL, "codex": "codex:" + CODEX_MODEL}.get(b, "none")


def available():
    """True if the screen can run here: on unless MARKET_HAIKU_SCREEN=0, and one backend is usable (backend())."""
    return backend() is not None


def quarter_box(name, overlap=OVERLAP):
    r, c = QUARTERS[name]
    return [round(max(0.0, c * 0.5 - overlap), 3), round(max(0.0, r * 0.5 - overlap), 3),
            round(min(1.0, (c + 1) * 0.5 + overlap), 3), round(min(1.0, (r + 1) * 0.5 + overlap), 3)]


def page_views(page, pages_dir):
    """Fetch the page at WIDTH px (one request) and write overview.jpg-like and quarter views into
    pages_dir/<page_id>/screen/. Returns the five image paths, or None if the page could not be fetched."""
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
    d = os.path.join(pages_dir, page["page_id"], "screen")
    names = ["overview.jpg"] + [f"q_{q}.jpg" for q in QUARTERS]
    paths = [os.path.join(d, n) for n in names]
    if all(os.path.exists(p) for p in paths):
        return paths
    os.makedirs(d, exist_ok=True)
    raw = os.path.join(d, "page.jpg")
    st = staged_images.page_image(page)     # staged on Hugging Face (75% of full size): no LoC request
    if st is not None:
        st.convert("L").resize((WIDTH, round(st.height * WIDTH / st.width)), Image.LANCZOS).save(raw, quality=90)
    else:
        F = _fetcher()
        with _FLOCK:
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
    page_im = Image.open(raw).convert("L")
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
    os.remove(raw)
    return paths


def classify(paths, page, timeout=240):
    """One screen call on the five views, by backend(): Claude (below), OpenRouter or Codex (same prompt and reply).
    Returns the same dict for every backend, or None if the call failed or the reply was not understood."""
    b = backend()
    if b == "openrouter":
        return _classify_openrouter(paths, page, timeout)
    if b == "codex":
        return _classify_codex(paths, page, timeout)
    return _classify_claude(paths, page, timeout)


def _verdict(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        v = json.loads(m.group(0)) if m else None
    except ValueError:
        v = None
    if not isinstance(v, dict) or v.get("market_report") not in ("none", "local", "distant", "both"):
        for c in reversed(re.findall(r"\{[^{}]*\}", text or "")):      # a reply with prose or a reasoning echo
            try:
                v = json.loads(c)
            except ValueError:
                continue
            if isinstance(v, dict) and v.get("market_report") in ("none", "local", "distant", "both"):
                break
        else:
            return None
    return {"market_report": v["market_report"], "local_quarters": [q for q in (v.get("local_quarters") or []) if q in QUARTERS],
            "confidence": v.get("confidence")}


LABELS = ["whole page", "top-left quarter (r1c1)", "top-right quarter (r1c2)", "bottom-left quarter (r2c1)",
          "bottom-right quarter (r2c2)"]


def _classify_openrouter(paths, page, timeout):
    import urllib.request
    content = []
    for lab, p in zip(LABELS, paths):
        content.append({"type": "text", "text": lab})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()}})
    content.append({"type": "text", "text": QUESTION.format(paper=page.get("paper", ""), date=page.get("pub_date", ""), seq=page["page_seq"])})
    body = {"model": OR_MODEL, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
            "temperature": 0, "max_tokens": 8000}
    with CALLS:
        for k in range(4):
            try:
                req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json",
                                                      "Authorization": "Bearer " + os.environ.get("OPENROUTER_API_KEY", "")})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    x = json.loads(r.read())
                break
            except Exception as e:
                code = getattr(e, "code", None)
                if code in (429, 500, 502, 503, 504) and k < 3:
                    time.sleep(10 * 2 ** k); continue
                return None
    ch = (x.get("choices") or [{}])[0]
    v = _verdict((ch.get("message") or {}).get("content"))
    if not v:
        return None
    u = x.get("usage") or {}
    return {**v, "cost_usd": round(u.get("cost") or 0.0, 5), "tokens": (u.get("prompt_tokens") or 0) + (u.get("completion_tokens") or 0)}


def _classify_codex(paths, page, timeout):
    import tempfile
    prompt = (SYSTEM + "\n\nThe attached images are, in order: " + "; ".join(LABELS) + ".\n\n" +
              QUESTION.format(paper=page.get("paper", ""), date=page.get("pub_date", ""), seq=page["page_seq"]))
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "reply.txt")
        cmd = [CODEX, "exec", "-m", CODEX_MODEL, "-c", 'model_reasoning_effort="low"', "--skip-git-repo-check",
               "--sandbox", "read-only", "--ephemeral", "-C", d]
        for p in paths:
            cmd += ["-i", os.path.abspath(p)]
        cmd += ["-o", out, prompt]
        with CALLS:
            try:
                subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                               stdin=subprocess.DEVNULL)
            except (subprocess.TimeoutExpired, OSError):
                return None
        try:
            v = _verdict(open(out, encoding="utf-8").read())
        except OSError:
            return None
    return {**v, "cost_usd": 0.0, "tokens": 0} if v else None    # billed to the worker's Codex plan, not in dollars


def _classify_claude(paths, page, timeout=240):
    """One Haiku call on the five views. Returns {"market_report", "local_quarters", "confidence", "cost_usd",
    "tokens"} or None if the call failed or the reply was not understood."""
    labels = ["whole page", "top-left quarter (r1c1)", "top-right quarter (r1c2)", "bottom-left quarter (r2c1)",
              "bottom-right quarter (r2c2)"]
    content = []
    for lab, p in zip(labels, paths):
        content.append({"type": "text", "text": lab})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.b64encode(open(p, "rb").read()).decode()}})
    content.append({"type": "text", "text": QUESTION.format(paper=page.get("paper", ""), date=page.get("pub_date", ""),
                                                            seq=page["page_seq"])})
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    cmd = [CLAUDE, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--system-prompt", SYSTEM, "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--model", MODEL]
    env = dict(os.environ, DISABLE_PROMPT_CACHING="1")
    with CALLS:
        try:
            r = subprocess.run(cmd, input=msg, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, env=env)
        except (subprocess.TimeoutExpired, OSError):
            return None
    res = None
    for line in r.stdout.splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("type") == "result":
            res = x
    if not res or res.get("is_error"):
        return None
    m = re.search(r"\{.*\}", res.get("result") or "", re.S)
    try:
        v = json.loads(m.group(0)) if m else None
    except ValueError:
        v = None
    if not isinstance(v, dict) or v.get("market_report") not in ("none", "local", "distant", "both"):
        return None
    u = res.get("usage") or {}
    return {"market_report": v["market_report"],
            "local_quarters": [q for q in (v.get("local_quarters") or []) if q in QUARTERS],
            "confidence": v.get("confidence"), "cost_usd": round(res.get("total_cost_usd") or 0.0, 5),
            "tokens": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                                  "cache_read_input_tokens", "output_tokens"))}


def screen_issue(P, W, pages=None, jobs=4):
    """Screen the issue's pages (all, or the page_seqs in `pages`). Writes W/haiku_screen.json and returns
    {"pages": {"<seq>": verdict or None}, "cost_usd", "tokens", "seconds"}; a page whose fetch or call failed is None
    (merge() then keeps its OCR regions, as before the screen)."""
    t0 = time.time()
    f = os.path.join(W, "haiku_screen.json")
    if os.path.exists(f):
        try:
            return json.load(open(f, encoding="utf-8"))
        except ValueError:
            pass
    prm = json.load(open(P, encoding="utf-8"))
    pages_dir = os.path.join(W, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    if os.path.exists(os.path.join(W, "_issues.json")) and not os.path.exists(os.path.join(pages_dir, "_issues.json")):
        shutil.copy(os.path.join(W, "_issues.json"), pages_dir)     # prelocate's issue lookup: no second loc.gov call
    todo = [pg for pg in prm["pages"] if pages is None or pg["page_seq"] in pages]

    def one(pg):
        try:
            paths = page_views(pg, pages_dir)
            return pg["page_seq"], (classify(paths, pg) if paths else None)
        except Exception:
            return pg["page_seq"], None

    with concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as ex:
        got = dict(ex.map(one, todo))
    out = {"model": label(), "pages": {str(s): v for s, v in sorted(got.items())},
           "cost_usd": round(sum((v or {}).get("cost_usd", 0) for v in got.values()), 5),
           "tokens": sum((v or {}).get("tokens", 0) for v in got.values()), "seconds": round(time.time() - t0, 1)}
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
    regions = [r for r in reg.get("regions") or [] if audit or r["page_seq"] not in no]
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
               "local_pages": sorted(local), "ocr_regions_dropped": len(reg.get("regions") or []) - len(regions),
               "regions_added": len(added), "cost_usd": scr.get("cost_usd"), "audit": bool(audit)}
    return {**reg, "regions": regions + added, "pages_without_ocr": nwo, "haiku_screen": summary}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("params"); ap.add_argument("workdir"); ap.add_argument("--pages")
    a = ap.parse_args()
    pages = {int(x) for x in a.pages.split(",")} if a.pages else None
    print(json.dumps(screen_issue(a.params, a.workdir, pages), indent=1))


if __name__ == "__main__":
    main()
