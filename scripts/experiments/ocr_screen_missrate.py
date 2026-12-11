"""Cost test #2, Part 2: how often does the basic OCR screen miss a local market report?

  python3 scripts/experiments/ocr_screen_missrate.py sample        # draw 40 auto-finished issues (seed fixed)
  python3 scripts/experiments/ocr_screen_missrate.py prep          # ALTO + page tiles for each issue (loc_rate limiter)
  python3 scripts/experiments/ocr_screen_missrate.py read [--jobs 4] [--only ID,...]   # Opus reads every page
  python3 scripts/experiments/ocr_screen_missrate.py crops         # crop each report Opus found (for checking by eye)
  python3 scripts/experiments/ocr_screen_missrate.py report        # miss rate, misses, OCR replay -> output/cost_tests/

Population: the 318 base market_local issues of the Part 1 snapshot (queue-state 0dc8ca2e, copied by
ocr_screen_v2.py to work/cost_tests/ocr_screen_v2/queue) that were finished with no model read: regions.json has no
region and no page without OCR (as in Part 1). For 297 the OCR screen found nothing; for 21 it found regions that the
feeder's usual-pages filter then dropped (issue.json "screen" keeps the count). Sample: 40 issues, stratified by decade
(largest-remainder quotas proportional to the decade counts), within that preferring papers not yet drawn (ties
broken at random), seed 20261211.

Reading: one headless `claude -p --model opus` per issue, with the minimal flags of scripts/lanes.py and
FORCE_PROMPT_CACHING_5M=1, effort medium. It gets, for every page, a small overview and a 2x2 grid of tiles (8%
overlap) fetched through scripts/ads/fetch_page_tiles.py at TILE_PX on the long side (0.3-0.4 of native),
and may fetch up to 3 native-resolution zooms (same script, --zoom) to read figures. It writes the market reports it
finds (rules: work/types/market_local.md and prefetch_zooms.RULES_BASE), each with page, heading, market place,
bbox, distant flag and up to 5 rows.

Checking: every report Opus called non-distant was cropped at native resolution (`crops`) and looked at by eye; the
verdicts (local and real or not; a headed report or a price item in prose; why the screen missed it) are in
<issue>/check.json and copied into the output. Replay: the current screen code (prelocate.page_regions) is re-run on
the issue's ALTO, and candidate rule changes are tested on the ALTO alone (no model cost). Everything is cached under
work/cost_tests/ocr_screen_missrate/ (gitignored).
"""
import collections, glob, json, math, os, random, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts", "markets"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "ads"))
WORK = os.path.join(ROOT, "work", "cost_tests", "ocr_screen_missrate")
SNAP = os.path.join(ROOT, "work", "cost_tests", "ocr_screen_v2", "queue")
OUT = os.path.join(ROOT, "output", "cost_tests", "ocr_screen_missrate.json")
SEED, N = 20261211, 40
TILE_PX = 1300         # long side of a tile (2x2 grid); a 6000x8300 page gives tiles of ~3200x4300 native -> ~0.30
                       # The 2 pilot issues were read at 1700 ($0.36 each) and the next 8 at 1500 ($0.38 each, 4.8
                       # pages): too dear for 40 within $15, so the other 30 were read at 1300. Each run records it.
OVERVIEW_PX = 900      # long side of the page overview (layout only)
MAX_COST = 14.3       # stop starting new reads at this spend (USD, list price); the hard stop is $15

import ocr_lib as L  # noqa: E402
L.RES = os.path.join(SNAP, "results", "market_local")
L.PAR = os.path.join(SNAP, "tasks", "params")
L.DONE = os.path.join(SNAP, "done")


def sample_path():
    return os.path.join(WORK, "sample.json")


def load_sample():
    return json.load(open(sample_path()))


# ---------------------------------------------------------------- sample
def cmd_sample():
    I = L.issues()
    auto = sorted(i for i, r in I.items() if not r["read"])
    meta = {}
    for i in auto:
        p0 = L.params(i)["pages"][0]
        meta[i] = dict(issue=i, lccn=p0["lccn"], paper=p0.get("paper"), place=p0.get("place"), state=p0.get("state"),
                       date=p0["pub_date"], decade=p0["pub_date"][:3] + "0s", pages=len(L.params(i)["pages"]))
    by_dec = collections.defaultdict(list)
    for i in auto:
        by_dec[meta[i]["decade"]].append(i)
    decs = sorted(by_dec)
    raw = {d: N * len(by_dec[d]) / len(auto) for d in decs}
    quota = {d: int(raw[d]) for d in decs}
    for d in sorted(decs, key=lambda d: -(raw[d] - quota[d]))[:N - sum(quota.values())]:
        quota[d] += 1
    rng = random.Random(SEED)
    used = collections.Counter()
    pick = []
    for d in decs:
        pool = list(by_dec[d])
        rng.shuffle(pool)
        key = {i: rng.random() for i in pool}
        for _ in range(quota[d]):
            i = min(pool, key=lambda i: (used[meta[i]["lccn"]], key[i]))
            pool.remove(i); used[meta[i]["lccn"]] += 1; pick.append(meta[i])
    os.makedirs(WORK, exist_ok=True)
    snap = open(os.path.join(ROOT, "work", "cost_tests", "ocr_screen_v2", "snapshot_commit.txt")).read().strip()
    json.dump(dict(seed=SEED, snapshot_commit=snap, n_auto_finished=len(auto), n_read=len(I) - len(auto),
                   decade_counts={d: len(by_dec[d]) for d in decs}, quota=quota,
                   n_papers_auto=len({meta[i]["lccn"] for i in auto}), issues=pick), open(sample_path(), "w"), indent=1)
    print(f"{len(auto)} auto-finished; quota {quota}; {len(pick)} drawn from {len(used)} papers; "
          f"{sum(m['pages'] for m in pick)} pages")


# ---------------------------------------------------------------- prep (ALTO + tiles)
def prep_one(m):
    iid = m["issue"]; W = os.path.join(WORK, iid)
    os.makedirs(W, exist_ok=True)
    P = os.path.join(W, "params.json")
    if not os.path.exists(P):
        json.dump(L.params(iid), open(P, "w"), indent=1)
    if not os.path.exists(os.path.join(W, "regions.json")):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts/markets/prelocate.py"), P, W],
                           capture_output=True, text=True, cwd=ROOT)
        print(r.stdout.strip() or r.stderr.strip()[-300:], flush=True)
    r = subprocess.run([sys.executable, "-I", __file__, "_tiles", P, os.path.join(W, "pages")], capture_output=True,
                       text=True, cwd=ROOT)
    bad = [l for l in r.stdout.splitlines() if "FAILED" in l]
    print(f"{iid}: tiles {'ok' if not bad and r.returncode == 0 else 'PROBLEM ' + str(bad) + r.stderr[-300:]}", flush=True)


def cmd_tiles(P, outdir):
    """fetch_page_tiles.main() with a 2x2 grid, tiles at TILE_PX and a small overview (server-side downscale)."""
    import fetch_page_tiles as fpt
    fpt.MAX_PX = TILE_PX; fpt.OVERVIEW_PX = OVERVIEW_PX
    sys.argv = ["fetch_page_tiles.py", P, outdir, "--grid", "2x2"]
    fpt.main()


def cmd_prep():
    S = load_sample()["issues"]
    with ThreadPoolExecutor(2) as ex:      # loc_rate paces the requests; 2 threads keep it busy
        list(ex.map(prep_one, S))


# ---------------------------------------------------------------- read
def prompt_for(m):
    import prefetch_zooms as pz
    iid = m["issue"]; W = os.path.relpath(os.path.join(WORK, iid), ROOT)
    P = json.load(open(os.path.join(ROOT, W, "params.json")))
    imgs = []
    for p in P["pages"]:
        d = os.path.join(W, "pages", p["page_id"])
        t = json.load(open(os.path.join(ROOT, d, "tiles.json")))
        imgs.append(f"page_seq {p['page_seq']} (page_id {p['page_id']}):")
        imgs.append(f"  {d}/overview.jpg  (whole page, small: layout only)")
        for tl in t["tiles"]:
            imgs.append(f"  {d}/{tl['file']}  page box {tl['box']}")
    p0 = P["pages"][0]
    return f"""You are checking ONE newspaper issue page by page for market reports. Read EVERY page in full: an OCR
screen found nothing in this issue, and we are measuring what it missed, so look carefully at every column of every
tile, including small items, columns of short lines with figures, and reports with garbled or faint type.

ISSUE: {iid}. Paper: {p0.get('paper')}. Town: {p0.get('place')}, {p0.get('state')}. Date: {p0['pub_date']}.
Pages: {len(P['pages'])}.

{pz.RULES_BASE}

WHAT TO REPORT
- Every market report you find (rules above), local or not. Mark "distant": true only for the wire reports of the
  big exchanges named above. "home": true when the report is the paper's own town's market ({p0.get('place')}): a
  heading like "Local/Home Markets", "{(p0.get('place') or '').title()} Markets", "Corrected weekly by" a local dealer,
  or no town named.
- NOT reports: store retail ads, articles, crop statistics, tax lists (mention close calls in notes).
- For each report: page_seq, heading as printed, market_place, bbox (page fractions read from the tile ticks, to about
  0.01), distant, home, n_rows_est (about how many price lines), and up to 5 rows (commodity_text, price_text) read
  exactly. If figures are too small to read, fetch a zoom (at most 3 for the whole issue), exactly:
  python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> {W}/params.json {W}/zooms
  (page fractions), then Read the image path it prints.

IMAGES (each tile is a quarter of the page with 8% overlap; tick labels give page fractions):
{chr(10).join(imgs)}

STEPS
1. Open ALL the images above in ONE turn (parallel Read calls).
2. Zoom only if needed (see above).
3. Write {W}/opus.json with ONE Write, exactly this shape:
{{"issue": "{iid}", "pages_checked": [<every page_seq>], "reports": [{{"page_seq": 2, "heading": "...",
 "market_place": "..." or null, "bbox": [x0,y0,x1,y1], "distant": false, "home": true, "n_rows_est": 12,
 "rows": [{{"commodity_text": "Wheat", "price_text": "60@65"}}]}}], "notes": "..." or null}}
An issue with no market report gets "reports": [].
4. Reply with one line: reports found (local / distant)."""


MIN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
           "image files, the Write tool to write output files at the paths the user gives, and Bash only for the "
           "commands the user gives, exactly as written. Follow the user's rules exactly; never ask questions. Be brief.")


def spent():
    tot = 0.0
    for f in glob.glob(os.path.join(WORK, "*", "opus_run.json")):
        tot += json.load(open(f)).get("cost_usd") or 0
    return tot


def shrink(W):
    """Tiles fetched before TILE_PX was lowered: downscale them locally to TILE_PX on the long side."""
    from PIL import Image
    for f in glob.glob(os.path.join(W, "pages", "*", "tile_r*c*.jpg")):
        im = Image.open(f)
        if max(im.size) > TILE_PX + 2:
            k = TILE_PX / max(im.size)
            im.convert("RGB").resize((round(im.size[0] * k), round(im.size[1] * k)), Image.LANCZOS).save(f, quality=90)


def read_one(m, effort="medium"):
    iid = m["issue"]; W = os.path.join(WORK, iid)
    if os.path.exists(os.path.join(W, "opus.json")) and os.path.exists(os.path.join(W, "opus_run.json")):
        return
    if not all(json.load(open(f)).get("complete") for f in glob.glob(os.path.join(W, "pages", "*", "tiles.json"))) or \
            len(glob.glob(os.path.join(W, "pages", "*", "tiles.json"))) < m["pages"]:
        print(f"{iid}: tiles not complete, not read", flush=True); return
    shrink(W)
    if spent() >= MAX_COST:
        print(f"{iid}: skipped, ${spent():.2f} spent (cap {MAX_COST})", flush=True); return
    cmd = ["claude", "-p", prompt_for(m), "--system-prompt", MIN_SYS, "--tools", "Read,Write,Bash",
           "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
           "--permission-mode", "dontAsk", "--settings", os.path.join(ROOT, ".claude", "headless-settings.json"),
           "--model", "opus", "--effort", effort, "--output-format", "stream-json", "--verbose"]
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=1800,
                       env=dict(os.environ, FORCE_PROMPT_CACHING_5M="1"))
    open(os.path.join(W, "opus_stream.jsonl"), "w").write(r.stdout)
    res = {}
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            res = e
    run = dict(tile_px=TILE_PX, cost_usd=res.get("total_cost_usd"), usage=res.get("usage"), models=list((res.get("modelUsage") or {}).keys()),
               num_turns=res.get("num_turns"), seconds=round(time.time() - t0), result=res.get("result"),
               is_error=res.get("is_error"), returncode=r.returncode)
    json.dump(run, open(os.path.join(W, "opus_run.json"), "w"), indent=1)
    ok = os.path.exists(os.path.join(W, "opus.json"))
    print(f"{iid}: {'ok' if ok else 'NO OUTPUT'} ${run['cost_usd']} {run['seconds']}s {run['models']} :: "
          f"{(run['result'] or '')[:120]}  (total ${spent():.2f})", flush=True)


def cmd_read(args):
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else 4
    S = load_sample()["issues"]
    if "--only" in args:
        only = set(args[args.index("--only") + 1].split(","))
        S = [m for m in S if m["issue"] in only]
    random.Random(SEED + 1).shuffle(S)     # random order: if the cost cap stops the run, the unread are random
    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(read_one, S))
    print(f"total spent ${spent():.2f}")


# ---------------------------------------------------------------- crops for checking by eye
def cmd_crops():
    """Fetch every non-distant report's bbox (padded) at native resolution into <issue>/check/ (fetch_page_tiles --zoom)."""
    for m in load_sample()["issues"]:
        W = os.path.join(WORK, m["issue"]); f = os.path.join(W, "opus.json")
        if not os.path.exists(f) or os.path.exists(os.path.join(W, "check.json")):
            continue
        P = json.load(open(os.path.join(W, "params.json")))
        for k, rep in enumerate(json.load(open(f)).get("reports") or []):
            if rep.get("distant"):
                continue
            pid = next(p["page_id"] for p in P["pages"] if int(p["page_seq"]) == int(rep["page_seq"]))
            b = rep["bbox"]
            box = [max(0, b[0] - 0.02), max(0, b[1] - 0.03), min(1, b[2] + 0.02), min(1, b[3] + 0.03)]
            out = os.path.join(W, "check", f"r{k}")
            if os.path.isdir(out):
                continue
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts/ads/fetch_page_tiles.py"), "--zoom", pid,
                                *[f"{v:.3f}" for v in box], os.path.join(W, "params.json"), out],
                               capture_output=True, text=True, cwd=ROOT)
            print(m["issue"], k, rep.get("heading"), "->", r.stdout.strip())


# ---------------------------------------------------------------- report and OCR replay
def alto_for(W, page_id):
    f = os.path.join(W, "alto", page_id + ".xml")
    return f if os.path.exists(f) else None


def ocr_at(W, page_id, bbox):
    """ALTO lines inside the report's bbox (raw TextLines), their mean word confidence, and the locate.lines() rows."""
    f = alto_for(W, page_id)
    if not f:
        return None
    raw = L.box_raw_lines(f, bbox, tol=0.01)
    wcs = [l["wc"] for l in raw if l["wc"] is not None]
    return dict(n_lines=len(raw), mean_wc=round(sum(wcs) / len(wcs), 3) if wcs else None,
                text="\n".join(l["t"] for l in raw)[:1500])


def cmd_report():
    S = load_sample()
    rows, cost, models = [], 0.0, collections.Counter()
    for m in S["issues"]:
        W = os.path.join(WORK, m["issue"])
        P = json.load(open(os.path.join(W, "params.json")))
        run = json.load(open(os.path.join(W, "opus_run.json"))) if os.path.exists(os.path.join(W, "opus_run.json")) else {}
        cost += run.get("cost_usd") or 0
        for x in run.get("models") or []:
            models[x] += 1
        o = json.load(open(os.path.join(W, "opus.json"))) if os.path.exists(os.path.join(W, "opus.json")) else None
        rg = json.load(open(os.path.join(W, "regions.json"))) if os.path.exists(os.path.join(W, "regions.json")) else {}
        chk = json.load(open(os.path.join(W, "check.json"))) if os.path.exists(os.path.join(W, "check.json")) else {}
        reps = []
        for k, r in enumerate((o or {}).get("reports") or []):
            pid = next((p["page_id"] for p in P["pages"] if int(p["page_seq"]) == int(r["page_seq"])), None)
            reps.append(dict(r, page_id=pid, ocr=ocr_at(W, pid, r["bbox"]) if pid and not r.get("distant") else None,
                             check=chk.get(str(k))))
        at_finish = json.load(open(os.path.join(L.RES, m["issue"], "issue.json"))).get("screen") or {}
        rows.append(dict(m, read_ok=o is not None, cost_usd=run.get("cost_usd"), tile_px=run.get("tile_px"),
                         screen_regions_at_finish=at_finish.get("regions"),
                         replay_regions=len(rg.get("regions") or []), replay_no_ocr=rg.get("pages_without_ocr"),
                         reports=reps))
    done = [r for r in rows if r["read_ok"]]

    def confirmed(rep):          # a market report of the paper's own or a nearby town, checked by eye (check.json)
        c = rep.get("check") or {}
        return bool(c.get("local_real", not rep.get("distant"))) and c.get("kind", "report") == "report"

    def confirmed_any(rep):      # the same, or local prices in prose (news items, a dealer's buying notice)
        c = rep.get("check") or {}
        return bool(c.get("local_real", not rep.get("distant")))
    n = len(done)

    def exact(k, n, a=0.05):     # Clopper-Pearson, by bisection on the binomial tail
        from math import comb
        def cdf(k, n, p):
            return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
        def solve(f, lo=0.0, hi=1.0):
            for _ in range(60):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if f(mid) else (lo, mid)
            return (lo + hi) / 2
        lo = 0.0 if k == 0 else solve(lambda p: 1 - cdf(k - 1, n, p) < a / 2)
        hi = 1.0 if k == n else solve(lambda p: cdf(k, n, p) > a / 2)
        return [round(lo, 4), round(hi, 4)]

    def wilson(k, n, z=1.96):
        p = k / n; d = 1 + z * z / n
        c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
        return [round(max(0, c - h), 4), round(min(1, c + h), 4)]

    def rate(pred, sub=None):
        D = [r for r in done if sub is None or sub(r)]
        k = sum(1 for r in D if any(pred(x) for x in r["reports"])); n_ = len(D)
        return dict(k=k, n=n_, rate=round(k / n_, 4), ci95_exact=exact(k, n_), ci95_wilson=wilson(k, n_))
    auto_share = S["n_auto_finished"] / (S["n_auto_finished"] + S["n_read"])
    home = lambda x: confirmed(x) and (x.get("check") or {}).get("home", x.get("home"))  # noqa: E731
    import ocr_quality                       # paper language from data/raw/ca_titles.csv
    foreign = lambda r: (ocr_quality.title_language(r["lccn"]) or "English") != "English"  # noqa: E731
    res = dict(snapshot_commit=S["snapshot_commit"], seed=SEED, n_auto_finished=S["n_auto_finished"], n_read=S["n_read"],
               auto_finished_share=round(auto_share, 4), quota=S["quota"], n_sample=len(rows), n_read_ok=n,
               n_papers=len({r["lccn"] for r in rows}), pages=sum(r["pages"] for r in rows),
               tile_px_by_issue=dict(collections.Counter(r["tile_px"] for r in rows)), overview_px=OVERVIEW_PX,
               models=dict(models), cost_usd=round(cost, 2),
               miss_local_report=rate(confirmed), miss_local_report_or_item=rate(confirmed_any),
               miss_home_report=rate(home), miss_local_report_english_papers=rate(confirmed, lambda r: not foreign(r)),
               miss_local_report_no_ocr_region=rate(confirmed, lambda r: not r["screen_regions_at_finish"]),
               miss_local_report_regions_dropped_by_page_filter=rate(confirmed, lambda r: bool(r["screen_regions_at_finish"])),
               replay_regions_now=sum(1 for r in rows if r["replay_regions"]),
               issues=rows)
    m = res["miss_local_report"]
    res["implied_local_report_issues_lost_share_of_all_screened"] = round(auto_share * m["rate"], 4)
    res["implied_local_report_issues_lost_share_of_all_screened_ci95"] = [round(auto_share * v, 4) for v in m["ci95_exact"]]
    # what share of all issues with a local report the auto-finish loses, given the Part 1 read issues
    # (280 local of the 474 labelled reads; scaled to all 526 reads of the snapshot by that share)
    loc_read = S["n_read"] * 280 / 474
    lost = S["n_auto_finished"] * m["rate"]
    res["implied_share_of_local_report_issues_lost"] = round(lost / (lost + loc_read), 4)
    res["implied_share_of_local_report_issues_lost_ci95"] = [round(S["n_auto_finished"] * v / (S["n_auto_finished"] * v + loc_read), 4)
                                                             for v in m["ci95_exact"]]
    res["rule_replay"] = rule_replay(rows, confirmed)
    json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in res.items() if k not in ("issues", "rule_replay")}, indent=1))
    print(json.dumps(res["rule_replay"], indent=1))
    for r in done:
        for x in r["reports"]:
            if confirmed_any(x):
                print(r["issue"], r["paper"][:40], r["date"], "p", x["page_seq"], (x.get("check") or {}).get("kind"),
                      (x.get("heading") or "")[:50], "| OCR wc", (x.get("ocr") or {}).get("mean_wc"),
                      repr(((x.get("ocr") or {}).get("text") or "")[:200]))


# Candidate cheap rule changes: variants of screen.market_like(), applied to the same locate.candidates() the
# production screen uses (prelocate.page_regions). A miss is caught when a passing candidate overlaps its bbox.
HEAD_ANY = re.compile(r"\bm\W?a\W?r\W?k\W?[eo]?\W?t\W?s?\b|marktbericht|markedet|markt\b|corrected|price\s*list|"
                      r"prices\s+(paid|current)|quotations|commercial", re.I)
ST_FOREIGN = re.compile(r"\b(weizen|korn|hafer|roggen|gerste|eier|kartoffeln|schmalz|heu|mehl|"
                        r"hvede|havre|rug|byg|sm\u00f8r|sm\u00f6r|\u00e6g|kartofler|svin)\b", re.I)


# locate.candidates() also makes "heading-only" candidates from a short line matching its SH regex, which needs a
# plural ("markets"): "Ashtabula Market", "PAINESVILLE MARKET.", "MARKET REPORTS", "Marktbericht" never match.
SH2 = re.compile(r"m\W?[a-z]?\W?r\W?k\W?[a-z]?\W?t\W?s?\b|markt|marked|\bcorrected\b|quotations|board\s+of\s+trade|"
                 r"prices\s+paid|prices\s+current|price\s*list|commercial|\bproduce\b|grain\s+and|live\s*stock", re.I)


HEAD2 = re.compile(r"\bm\W?a\W?r\W?k\W?e?\W?t\W?s?\b|markt|marked|prices\s+current|corrected", re.I)
NUMEND = re.compile(r"\d\s*$|\d\s*[@a-]\s*\d|\d+\s*c\b")


def extra_heading_cands(L, out):
    """locate.candidates()' heading-only block with SH2 in place of SH (same column walk, same overlap check)."""
    new = []
    for i, l in enumerate(L):
        if len(l["t"].split()) <= 6 and SH2.search(l["t"]):
            seg = [l]
            for m in L[i + 1:i + 25]:
                if abs(m["x0"] - l["x0"]) < 0.06 and 0 <= m["y0"] - seg[-1]["y0"] < 0.02:
                    seg.append(m)
                if len(seg) >= 14:
                    break
            bb = [min(m["x0"] for m in seg), l["y0"], max(m["x1"] for m in seg), max(m["y1"] for m in seg)]
            if any(o["bbox"][0] <= bb[0] + 0.01 and o["bbox"][1] <= bb[1] + 0.005 and o["bbox"][3] >= bb[3] - 0.01
                   for o in out):
                continue
            new.append(dict(bbox=bb, n_lines=len(seg), comm=0, prices=0, heading=l["t"][:80], kind="heading2",
                            text="\n".join(m["t"] for m in seg)))
    return new


def _variants():
    import screen

    def base(c):
        return c.get("kind") != "heading2" and screen.market_like(c)

    def head_anywhere(c):
        """a market word anywhere in a short first line (production wants it at the start, after at most one
        capitalised word: 'J ACKSOIM MARKETS' fails), or a first line in the production heading form"""
        first = c["text"].split("\n")[0]
        return screen.market_like(c) or (len(first.split()) <= 6 and bool(HEAD_ANY.search(first)))

    def many_staples(c):
        """5+ distinct staples pass even with grocery words (production drops a list with 2+ of sugar/coffee/...)"""
        return base(c) or (c.get("kind") != "heading2" and len({m.lower() for m in screen.ST.findall(c["text"])}) >= 5)

    def foreign_staples(c):
        """German / Danish-Norwegian staples count too"""
        t = c["text"]
        st = len({m.lower() for m in screen.ST.findall(t)} | {m.lower() for m in ST_FOREIGN.findall(t)})
        return base(c) or (c.get("kind") != "heading2" and st >= 3 and len(screen.RETAIL.findall(t)) <= 1)

    def heading_rule(c):
        """production, or any candidate (including SH2 heading-only ones: singular 'Market', 'Marktbericht', ...) whose
        first line is a short market heading (HEAD2) with 3+ lines ending in a figure below it and 1+ staple (English or German /
        Danish). Tuned on this sample: an in-sample result, to be checked on other issues before use."""
        if c.get("kind") != "heading2" and screen.market_like(c):
            return True
        first = c["text"].split("\n")[0]
        if not (len(first.split()) <= 6 and HEAD2.search(first)):
            return False
        ls = c["text"].split("\n")[1:]
        st = {m.lower() for m in screen.ST.findall(c["text"])} | {m.lower() for m in ST_FOREIGN.findall(c["text"])}
        return sum(1 for l in ls if NUMEND.search(l)) >= 3 and len(st) >= 1
    # name -> (filter, use the extra heading-only candidates)
    return dict(production=(base, False), head_anywhere=(lambda c: c.get("kind") != "heading2" and head_anywhere(c), False),
                many_staples_5=(many_staples, False), foreign_staples=(foreign_staples, False),
                heading_rule=(heading_rule, True))


def rule_replay(rows, confirmed):
    import locate
    V = _variants()
    cands = {}                      # (issue, page_seq) -> locate candidates + extra heading-only candidates
    for r in rows:
        if not r["read_ok"]:
            continue
        W = os.path.join(WORK, r["issue"])
        for p in json.load(open(os.path.join(W, "params.json")))["pages"]:
            f = alto_for(W, p["page_id"])
            if not f:
                cands[(r["issue"], int(p["page_seq"]))] = []
                continue
            L = locate.lines(f); c = locate.candidates(L)
            cands[(r["issue"], int(p["page_seq"]))] = c + extra_heading_cands(L, c)
    out = {}
    for name, (fn, extra) in V.items():
        caught, flagged, flagged_no_local, flagged_reg = [], 0, 0, 0
        for r in rows:
            if not r["read_ok"]:
                continue
            boxes = {k[1]: [c["bbox"] for c in v if (extra or c.get("kind") != "heading2") and fn(c)]
                     for k, v in cands.items() if k[0] == r["issue"]}
            nreg = sum(len(b) for b in boxes.values())
            flagged += nreg > 0; flagged_reg += nreg
            reps = [x for x in r["reports"] if confirmed(x)]
            if reps:
                if any(any(b[0] < x["bbox"][2] + 0.02 and x["bbox"][0] - 0.02 < b[2] and b[1] < x["bbox"][3] + 0.03 and
                           x["bbox"][1] - 0.03 < b[3] for b in boxes.get(int(x["page_seq"]), [])) for x in reps):
                    caught.append(r["issue"])
            elif nreg:
                flagged_no_local += 1
        out[name] = dict(misses_caught=caught, n_caught=len(caught), issues_flagged=flagged, regions_flagged=flagged_reg,
                         issues_flagged_without_local=flagged_no_local)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    {"sample": lambda: cmd_sample(), "prep": lambda: cmd_prep(), "read": lambda: cmd_read(a[1:]),
     "crops": lambda: cmd_crops(), "report": lambda: cmd_report(),
     "_tiles": lambda: cmd_tiles(a[1], a[2])}[a[0]]()
