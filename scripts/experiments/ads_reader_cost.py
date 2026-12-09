"""Cost experiments for the ads_page reader (headless `claude -p`): the current procedure vs a fully optimized reader.

  python3 scripts/experiments/ads_reader_cost.py setup NAME [--scale 0.75]
      work/cost_tests/ads/NAME/<page_id>/: params.json (one page), pages/<page_id>/ (overview, tiles, tiles.json copied
      from work/cost_tests/ads/prefetch, fetched once with scripts/ads/fetch_page_tiles.py; optionally downscaled), out/.
  python3 scripts/experiments/ads_reader_cost.py run NAME --mode base|opt|opt_nobash [--batch 1] [--par 4] [--cache5m]
      base: the current worker procedure (work/types/ads_page.md steps A-E, read by the worker; lanes.py's claude flags:
            --agent scan-worker, project settings; JSON records written by the worker; validator run by the worker).
      opt:  replaced short system prompt, tools Read,Write,Bash (Bash only for the zoom fetch), no setting sources /
            MCP / slash commands / CLAUDE.md, compact rules inline, all images opened in one turn, TSV output
            (converted to ads_page/v2 by `stats`).  opt_nobash: the same with tools Read,Write only.
  python3 scripts/experiments/ads_reader_cost.py stats NAME      converts TSV, validates, scores, prints token use
  python3 scripts/experiments/ads_reader_cost.py score DIR [--ref DIR2]   score any ads_page out dir vs the reference
Reference: the finished queue readings (~/.newspaper-queue/results/ads_page/<task>/<page_id>/), listed in
work/cost_tests/ads/prefetch/ref_tasks.json; the Claude replicate (_R) where it exists gives the reader-vs-reader floor.
"""
import argparse, concurrent.futures as cf, difflib, glob, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "work" / "cost_tests" / "ads"
PRE = BASE / "prefetch"
QRES = Path.home() / ".newspaper-queue" / "results" / "ads_page"
NEUTRAL_CWD = Path("/tmp/ads_reader_minimal_cwd")
def optional_json(path, default):
    # Local-market experiments import this module without staging ads inputs.
    return json.loads(path.read_text()) if path.exists() else default


PARAMS = optional_json(PRE / "params.json", {"pages": []})
REFT = optional_json(PRE / "ref_tasks.json", {})
IDS = [p["page_id"] for p in PARAMS["pages"]]


# ---------------------------------------------------------------- setup
def setup(a):
    from PIL import Image
    D = BASE / a.name
    for p in PARAMS["pages"]:
        pid = p["page_id"]
        W = D / pid
        if W.exists():
            shutil.rmtree(W)
        (W / "out" / pid).mkdir(parents=True)
        (W / "pages").mkdir()
        json.dump({"task_id": f"COST_{pid}", "type": "ads_page", "instructions_version": "v2", "pages": [p]},
                  open(W / "params.json", "w"), indent=1)
        shutil.copy(PRE / "pages" / "_issues.json", W / "pages" / "_issues.json")
        S, T = PRE / "pages" / pid, W / "pages" / pid
        T.mkdir()
        for f in S.iterdir():
            if f.suffix == ".jpg" and a.scale and a.scale != 1 and f.name.startswith("tile_"):
                im = Image.open(f)
                im.resize((round(im.width * a.scale), round(im.height * a.scale)), Image.LANCZOS).save(T / f.name, quality=85)
            elif f.name.startswith("zoom"):
                continue
            else:
                shutil.copy(f, T / f.name)
    print(f"set up {len(IDS)} pages in {D} (tile scale {a.scale or 1})")


# ---------------------------------------------------------------- prompts
def base_prompt(W, pid):
    return f"""You are a worker on an ads_page task. Follow work/types/ads_page.md (read it first): do steps A-E for ONE page.
Page: {pid}. The coordinator has already fetched it (step 2): {W}/pages/{pid}/ holds overview.jpg, the tiles tile_r<R>c<C>.jpg and tiles.json.
Params file: {W}/params.json
Zooms: python3 -I scripts/ads/fetch_page_tiles.py --zoom {pid} <x0> <y0> <x1> <y1> {W}/params.json {W}/pages
Write the records to {W}/out/{pid}/a001.json, a002.json, ... and the summary to {W}/out/{pid}/page.json.
Validate: python3 -I scripts/ads/validate_page.py {W}/params.json {W}/out   and fix what it reports.
transcriber.who: "cost test (headless worker)". Don't checkpoint or finish (the coordinator does that).
Reply with one line: page id, ads, tiles viewed, zooms."""


RULES = """Find and transcribe EVERY paid ad on a newspaper page (Chronicling America, 1870-1922). Transcribe what is printed; never infer or guess a digit (a wrong value is worse than a missing one).

WHAT IS AN AD (one record each): format D display (set apart by rules, display type or a cut; incl. timetables, the paper's own job-printing/subscription ads), C card (small professional/business/lodge card set alone), K classified (ONE record per individual want ad/local/candidate notice, never one per column; heading above it = section heading), L legal (one per notice: sheriff's/executor's/trustee's notices, citations, ordinances, bank statements), N reading notice (paid ad set as news: testimonials as articles, locals pushing a store or product, items marked "adv."). A ruled box holding several ads = one record per ad. Separately ruled ads under a directory heading = separate records. Not ads: masthead, the paper's terms/rate box, news, editorials, fiction, poems, calendars, stand-alone market reports, unpaid announcements. Unsure: record it and say why in notes ("possible reading notice").

HOW: the overview shows the whole page with a page-fraction grid; the tiles are overlapping pieces at near native resolution, each with page-fraction ticks on every edge (every 0.01, labelled every 0.05) and its extent printed top left. Count the text columns (1 = leftmost). Go column by column, top to bottom, through every tile, including news columns (reading notices and one-line wants hide there). An ad in two tiles' overlap is ONE record. An ad continued into the next column is one record (box of the larger part; say so in notes). Read boxes off the tile edge ticks (+-0.005), never by eye from the overview. Number ads in reading order.

FIELDS: ad_kind one of retail_store mail_order manufacturer_brand patent_medicine services real_estate transport_travel bank_finance entertainment auction_or_public_sale legal_notice classified other (house for rent = real_estate; a cow for sale = classified; dentist card = services; legal notices legal_notice except bank statements bank_finance). Advertiser = the business placing the ad; town/state only if printed, verbatim, unexpanded ("S. C."). Full text: the whole ad verbatim, every word and figure, original spelling; illegible word [?], illegible stretch [illegible: about N words]; cuts/logos as [cut: a stove].
ITEMS: one per product or service named, priced or not, in printed order (a price list = one per line; several prices on a line = one per price; long unpriced lists: every one). product = generic, lower case ("sugar, granulated"). brand = trade name if any.
PRICES: price_text verbatim ("3 for 25c", "$1.19", "10c lb"). price_cents = cents in that price ("$1.19" 119; "3 for 25c" 25; "2 1/2c" 2.5). qty = units that price buys ("3 for 25c" 3; else 1). unit one of lb oz doz each pair yd gal qt pt bu bbl sack can pkg box bar bottle loaf ton cwt set suit pc week month year other (week/month/year for rent, board, wages, subscriptions; not stated: pair for shoes/hose/gloves, each for other countable goods, else empty). size_text = pack size if printed separately ("24-lb sack"). Range "$10 to $25": price_cents 1000, high 2500. Discount ("1/4 off"): price_cents empty, discount_text set. "Worth/value/regular/was" price goes in regular_cents, never price_cents (if only a worth price: price_text = the phrase, price_cents empty). FREE: price_text FREE, price_cents 0. Interest rates/percentages that are not discounts: price_text verbatim, price_cents empty, unit other. Unclear digit ("1?c"): price_text "1?c", price_cents empty. Two conflicting prices: both in price_text, price_cents empty. Bank statements: totals (resources, deposits, capital) as items, unit other. Legal notices: items = what the notice concerns (land, goods, "estate of John Smith").
RATES (railroad/steamboat/express/interurban fares and freight rates between places) go on R lines, not items: mode rail|steamboat|express|interurban|other (rail only if the advertiser is a railroad), kind freight|express|passenger, rate_cents, unit per_100lb|per_ton|per_car|per_bbl|per_bu|per_head|per_trip|other, round trip 1/0.
DECIMALS: before writing, re-check the largest prices on the page against the tile: $1.25 read as $125, or 12 1/2c as 125c, is the worst mistake.

OUTPUT: a plain-text file, one record per line, fields separated by a TAB; an empty field = not printed (null). No tabs inside fields; a line break inside full text is written as \\n.
P<TAB>number of text columns<TAB>ads per column counted on the overview, space separated<TAB>page notes (condition, doubts)
A<TAB>x0 y0 x1 y1<TAB>first_col last_col<TAB>format D/C/K/L/N<TAB>ad_kind<TAB>section heading<TAB>advertiser name<TAB>address<TAB>town<TAB>state<TAB>phone<TAB>legible y/p/n<TAB>flags (letters, may be empty: X cut off, M contains a market table, S found only on the tile sweep)<TAB>sale dates text<TAB>notes
T<TAB>full text
I<TAB>item text as printed (short)<TAB>product<TAB>brand<TAB>price_text<TAB>price_cents<TAB>high_cents<TAB>qty<TAB>unit<TAB>size_text<TAB>regular_cents<TAB>discount_text
R<TAB>text<TAB>mode<TAB>kind<TAB>origin<TAB>destination<TAB>commodity<TAB>rate_text<TAB>rate_cents<TAB>unit<TAB>round trip 1/0<TAB>valid text
Each A line is followed by its T line, then its I and R lines. Example:
P\t6\t3 2 0 1 4 5\tright edge torn
A\t0.02 0.10 0.17 0.31\t1 1\tD\tretail_store\t\tJ. M. Brown & Co.\t14 Main St.\t\t\t\ty\t\t\t
T\tGROCERIES!\\nJ. M. Brown & Co.,\\n14 Main St.\\nGranulated Sugar, 6c lb\\nArbuckle's Coffee, 3 lbs for 50c\\nDry goods and notions.
I\tGranulated Sugar, 6c lb\tsugar, granulated\t\t6c lb\t6\t\t1\tlb\t\t\t
I\tArbuckle's Coffee, 3 lbs for 50c\tcoffee\tArbuckle's\t3 lbs for 50c\t50\t\t3\tlb\t\t\t
I\tDry goods\tdry goods\t\t\t\t\t\t\t\t\t
I\tnotions\tnotions\t\t\t\t\t\t\t\t\t
A page with no ads: only the P line."""


def page_block(W, pid, with_bash):
    tj = json.load(open(W / "pages" / pid / "tiles.json"))
    pp = json.load(open(W / "params.json"))["pages"][0]
    tl = "\n".join(f"  {W}/pages/{pid}/{t['file']}  box {' '.join(f'{x:.2f}' for x in t['box'])}" for t in tj["tiles"])
    s = f"""PAGE {pid}: {pp.get('paper', pp['lccn'])}, {pp['pub_date']}, page {pp['page_seq']}
IMAGES (already fetched):
  {W}/pages/{pid}/overview.jpg  (whole page)
{tl}
WRITE TO: {W}/out/{pid}.tsv"""
    if with_bash:
        s += f"""
ZOOM (only if a price or small type is unreadable even on its tile; page fractions; then Read the path it prints):
  python3 -I {ROOT}/scripts/ads/fetch_page_tiles.py --zoom {pid} <x0> <y0> <x1> <y1> {W}/params.json {W}/pages"""
    return s


def opt_prompt(D, pids, with_bash):
    parts = [RULES]
    if len(pids) > 1:
        parts.append(f"This call has {len(pids)} pages. Read each separately; never mix pages.")
    for pid in pids:
        parts.append(page_block(D / pid, pid, with_bash))
    z = ("\n2. Only if needed: zoom (one fetch per Bash call, exactly the form given, no cd, ;, &&, pipes or variables), "
         "and Read the zoom.") if with_bash else ""
    w = "the file" if len(pids) == 1 else "every page's file (one Write per page, all in one turn)"
    parts.append(f"""STEPS (nothing else: don't read other files, don't run other commands, don't read your output back)
1. Open ALL the images above in ONE turn (parallel Read calls).{z}
{3 if with_bash else 2}. Write {w} with ONE Write call each.
Reply with one line per page: page id, ads, priced items.""")
    return "\n\n".join(parts)


MIN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
           "image files and the Write tool to write output files, at the absolute paths the user gives (and Bash, if "
           "available, only for the one fetch command the user gives). Follow the user's rules exactly; never ask "
           "questions. Be brief.")


def cmd(mode, p):
    common = ["--model", "opus", "--effort", "medium", "--output-format", "stream-json", "--verbose"]
    if mode == "base":
        allow = [f"Bash(python3 {BASE}/*)", "Bash(python3 work/cost_tests/ads/*)", f"Write({BASE}/**)", f"Write(/{BASE}/**)"]
        return ["claude", "-p", p, "--agent", "scan-worker", "--strict-mcp-config", "--permission-mode", "dontAsk",
                "--settings", str(ROOT / ".claude" / "settings.json"), "--allowedTools", *allow] + common, ROOT
    NEUTRAL_CWD.mkdir(exist_ok=True)
    tools = "Read,Write" if mode == "opt_nobash" else "Read,Write,Bash"
    allow = ["Read", "Write"] + ([] if mode == "opt_nobash" else [f"Bash(python3 -I {ROOT}/scripts/ads/fetch_page_tiles.py:*)"])
    return ["claude", "-p", p, "--system-prompt", MIN_SYS, "--tools", tools, "--allowedTools", *allow,
            "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
            "--permission-mode", "dontAsk", "--add-dir", str(BASE)] + common, NEUTRAL_CWD


def run_one(D, pids, a, k):
    p = base_prompt(D / pids[0], pids[0]) if a.mode == "base" else opt_prompt(D, pids, a.mode == "opt")
    c, cwd = cmd(a.mode, p)
    L = D / "logs"
    L.mkdir(exist_ok=True)
    (L / f"call{k:02d}.prompt.txt").write_text(p)
    t0 = time.time()
    env = dict(os.environ, **({"FORCE_PROMPT_CACHING_5M": "1"} if a.cache5m else {}))
    with open(L / f"call{k:02d}.jsonl", "w") as f:
        r = subprocess.run(c, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, timeout=3600)
    json.dump({"pids": pids, "wall": time.time() - t0, "rc": r.returncode, "mode": a.mode, "cache5m": a.cache5m},
              open(L / f"call{k:02d}.meta.json", "w"))
    return k, r.returncode, time.time() - t0


def run(a):
    D = BASE / a.name
    ids = [i for i in IDS if not a.only or i in a.only]
    groups = [ids[i:i + a.batch] for i in range(0, len(ids), a.batch)]
    if a.mode == "base":
        assert a.batch == 1
    with cf.ThreadPoolExecutor(a.par) as ex:
        for k, rc, w in ex.map(lambda kg: run_one(D, kg[1], a, kg[0] + a.k0), enumerate(groups, 1)):
            print(f"call {k}: rc {rc}, {w:.0f} s", flush=True)


# ---------------------------------------------------------------- TSV -> ads_page/v2
def _num(s):
    s = (s or "").strip().replace(",", "")
    if not s:
        return None
    try:
        v = float(s)
        return int(v) if v == int(v) else v
    except ValueError:
        return None


def tsv_to_json(W, pid):
    src = W / "out" / f"{pid}.tsv"
    pp = json.load(open(W / "params.json"))["pages"][0]
    O = W / "out" / pid
    O.mkdir(parents=True, exist_ok=True)
    for f in O.glob("*.json"):
        f.unlink()
    nul = lambda s: (s.strip() or None) if s is not None else None
    fmt = {"D": "display", "C": "card", "K": "classified", "L": "legal", "N": "reading_notice"}
    leg = {"y": "yes", "p": "partly", "n": "no"}
    recs, page = [], {"n_columns": None, "ov": None, "notes": None}
    for line in open(src, encoding="utf-8"):
        line = line.rstrip("\n").rstrip("\r")
        if not line.strip():
            continue
        f = line.split("\t")
        t = f[0].strip()
        if t == "P":
            f += [""] * (4 - len(f))
            page["n_columns"] = _num(f[1])
            page["ov"] = [int(x) for x in f[2].split()] if f[2].strip() else None
            page["notes"] = nul("\t".join(f[3:]))
        elif t == "A":
            f += [""] * (15 - len(f))
            b = [float(x) for x in f[1].replace(",", " ").split()][:4]
            cols = [int(float(x)) for x in f[2].replace(",", " ").replace("-", " ").split()] or [1]
            cols = (cols + cols)[:2]
            fl = f[12].upper()
            recs.append({"bbox": b, "columns": cols, "format": fmt.get(f[3].strip().upper()[:1], f[3].strip()),
                         "ad_kind": f[4].strip() or "other", "section_heading": nul(f[5]),
                         "advertiser": {"name": nul(f[6]), "address_text": nul(f[7]), "town": nul(f[8]), "state": nul(f[9]),
                                        "branch_or_chain": False, "phone_text": nul(f[10])},
                         "legible": leg.get(f[11].strip().lower()[:1], "yes"), "cut_off": "X" in fl,
                         "contains_market_table": "M" in fl, "found_in": "sweep" if "S" in fl else "overview",
                         "sale_dates_text": nul(f[13]), "notes": nul("\t".join(f[14:])) or "", "full_text": "",
                         "items": [], "rates": []})
        elif t == "T" and recs:
            recs[-1]["full_text"] = "\t".join(f[1:]).replace("\\n", "\n").strip()
        elif t == "I" and recs:
            f += [""] * (12 - len(f))
            pt, pc, hi, disc = nul(f[4]), _num(f[5]), _num(f[6]), nul(f[11])
            priced = bool(pt or disc or pc is not None)
            recs[-1]["items"].append({
                "text": nul(f[1]), "product": nul(f[2]) or (nul(f[1]) or "").lower() or None, "brand": nul(f[3]),
                "branded": bool(nul(f[3])), "priced": priced, "price_text": pt if priced else None,
                "price_cents": pc if priced else None, "price_high_cents": hi if priced else None,
                "is_range": hi is not None and priced, "qty_for_price": (_num(f[7]) or 1) if priced else None,
                "unit": nul(f[8]), "size_text": nul(f[9]), "regular_price_cents": _num(f[10]) if priced else None,
                "discount_text": disc if priced else None, "legible": "yes"})
        elif t == "R" and recs:
            f += [""] * (12 - len(f))
            recs[-1]["rates"].append({"text": nul(f[1]), "mode": nul(f[2]) or "other", "kind": nul(f[3]) or "passenger",
                                      "origin": nul(f[4]), "destination": nul(f[5]), "commodity": nul(f[6]),
                                      "rate_text": nul(f[7]) or nul(f[1]), "rate_cents": _num(f[8]), "unit": nul(f[9]) or "other",
                                      "round_trip": f[10].strip() == "1", "valid_text": nul(f[11])})
    nc = page["n_columns"] or max([r["columns"][1] for r in recs] + [1])
    cr = [0] * nc
    for k, r in enumerate(recs, 1):
        if 1 <= r["columns"][0] <= nc:
            cr[r["columns"][0] - 1] += 1
        r.update({"schema": "ads_page/v2", "page_id": pid, "ad_id": f"{pid}_a{k:03d}", "lccn": pp["lccn"],
                  "pub_date": pp["pub_date"], "page_seq": pp["page_seq"],
                  "has_prices": any(i["priced"] for i in r["items"]),
                  "transcriber": {"who": "cost test (optimized reader)", "model_note": "claude-opus-5-5 medium",
                                  "zoom_used": False}})
        json.dump(r, open(O / f"a{k:03d}.json", "w"), indent=1, ensure_ascii=False)
    tiles = len(list((W / "pages" / pid).glob("tile_*.jpg")))
    zooms = len(list((W / "pages" / pid).glob("zoom*.jpg")))
    json.dump({"schema": "ads_page/v2", "page_id": pid, "lccn": pp["lccn"], "pub_date": pp["pub_date"],
               "page_seq": pp["page_seq"], "fetch_failed": False, "n_columns": nc, "n_ads": len(recs),
               "column_counts_overview": page["ov"] or cr, "column_counts_records": cr, "tiles_viewed": tiles,
               "zooms": zooms, "page_notes": page["notes"] or "",
               "transcriber": {"who": "cost test (optimized reader)", "model_note": "claude-opus-5-5 medium"}},
              open(O / "page.json", "w"), indent=1)


# ---------------------------------------------------------------- scoring
def load_recs(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "a*.json"))):
        try:
            out.append(json.load(open(f)))
        except Exception:
            pass
    return out


def ref_dir(pid, replicate=False):
    t = REFT[pid] + ("_R" if replicate else "")
    d = QRES / t / pid
    return d if d.is_dir() else None


norm = lambda s: re.sub(r"[^a-z0-9 ]", "", (s or "").lower())
sim = lambda a, b: difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def _box(r):
    b = r.get("bbox")
    return b if isinstance(b, list) and len(b) == 4 else None


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - ix * iy
    return ix * iy / u if u > 0 else 0


def ctr_in(a, b):
    c = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
    return b[0] <= c[0] <= b[2] and b[1] <= c[1] <= b[3]


def match_ads(R, M):
    """One-to-one: candidate pairs where either box centre lies in the other box; best IoU first."""
    cand = []
    for i, r in enumerate(R):
        for j, m in enumerate(M):
            rb, mb = _box(r), _box(m)
            if rb and mb and (ctr_in(rb, mb) or ctr_in(mb, rb)):
                cand.append((iou(rb, mb) + 0.2 * sim((r.get("advertiser") or {}).get("name"), (m.get("advertiser") or {}).get("name")), i, j))
    cand.sort(reverse=True)
    ur, um, pairs = set(), set(), {}
    for _, i, j in cand:
        if i not in ur and j not in um:
            ur.add(i); um.add(j); pairs[i] = j
    return pairs


def prices(recs):
    out = []
    for k, r in enumerate(recs):
        for it in r.get("items") or []:
            if it.get("price_cents") is not None:
                out.append({"ad": k, "c": float(it["price_cents"]), "t": f"{it.get('text') or ''} {it.get('product') or ''}"})
    return out


def score_page(R, M):
    pairs = match_ads(R, M)
    s = {"ads_ref": len(R), "ads_model": len(M), "ads_matched": len(pairs)}
    PR, PM = prices(R), prices(M)
    s.update(prices_ref=len(PR), prices_model=len(PM))
    used_m, used_r = set(), set()
    cand = []
    for i, p in enumerate(PR):
        for j, q in enumerate(PM):
            if abs(p["c"] - q["c"]) < 0.01:
                same_ad = pairs.get(p["ad"]) == q["ad"]
                sc = sim(p["t"], q["t"]) + (0.5 if same_ad else 0)
                if sc >= 0.45:
                    cand.append((sc, i, j))
    cand.sort(reverse=True)
    for _, i, j in cand:
        if i not in used_r and j not in used_m:
            used_r.add(i); used_m.add(j)
    s["prices_matched"] = len(used_r)
    dec = diff = 0
    for i, p in enumerate(PR):
        if i in used_r:
            continue
        for j, q in enumerate(PM):
            if j in used_m:
                continue
            same_ad = pairs.get(p["ad"]) == q["ad"]
            st = sim(p["t"], q["t"])
            if not (same_ad and st >= 0.6) and st < 0.8:
                continue
            ratio = q["c"] / p["c"] if p["c"] else None
            if ratio and any(abs(ratio - x) < 1e-6 for x in (10, 100, 0.1, 0.01)):
                dec += 1
            else:
                diff += 1
            used_r.add(i); used_m.add(j)
            break
    s.update(prices_decimal=dec, prices_differ=diff, prices_missed=len(PR) - len(used_r),
             prices_extra=len(PM) - len(used_m))
    return s


def score_dirs(get_model, pids, get_ref=lambda pid: ref_dir(pid)):
    tot, rows = {}, []
    for pid in pids:
        rd = get_ref(pid)
        if rd is None:
            continue
        s = score_page(load_recs(rd), load_recs(get_model(pid)))
        rows.append((pid, s))
        for k, v in s.items():
            tot[k] = tot.get(k, 0) + v
    return tot, rows


def fmt_score(tot):
    if not tot:
        return "no pages"
    p = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"
    return (f"ads: ref {tot['ads_ref']}, model {tot['ads_model']}, matched {tot['ads_matched']} "
            f"({p(tot['ads_matched'], tot['ads_ref'])} of ref), missed {tot['ads_ref'] - tot['ads_matched']}, "
            f"extra {tot['ads_model'] - tot['ads_matched']} | prices: ref {tot['prices_ref']}, model {tot['prices_model']}, "
            f"matched {tot['prices_matched']} ({p(tot['prices_matched'], tot['prices_ref'])}), differ {tot['prices_differ']}, "
            f"decimal {tot['prices_decimal']}, missed {tot['prices_missed']}, extra {tot['prices_extra']}")


def score_cmd(a):
    d = Path(a.dir)
    get = (lambda pid: d / pid / "out" / pid) if (d / IDS[0] / "out").exists() else (lambda pid: d / pid)
    tot, rows = score_dirs(get, IDS)
    for pid, s in rows:
        print(pid, fmt_score(s))
    print("TOTAL", fmt_score(tot))


# ---------------------------------------------------------------- stats
def usage(log):
    msgs, res, lim = {}, None, []
    for line in open(log, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            m = e["message"]
            msgs[m["id"]] = m.get("usage") or {}
        elif e.get("type") == "result":
            res = e
        elif e.get("type") == "rate_limit_event":
            lim.append(e.get("rate_limit_info") or {})
    turns = [{"in": u.get("input_tokens", 0), "cr": u.get("cache_read_input_tokens", 0),
              "cc": u.get("cache_creation_input_tokens", 0), "out": u.get("output_tokens", 0)} for u in msgs.values()]
    return turns, res, lim


def stats(a):
    D = BASE / a.name
    conv = []
    for pid in IDS:
        W = D / pid
        if (W / "out" / f"{pid}.tsv").exists():
            try:
                tsv_to_json(W, pid)
                conv.append(pid)
            except Exception as e:
                print(f"TSV conversion failed for {pid}: {e}")
    inval = 0
    for pid in IDS:
        W = D / pid
        if not (W / "out" / pid / "page.json").exists():
            print(f"{pid}: no output"); inval += 1; continue
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/ads/validate_page.py"), str(W / "params.json"), str(W / "out")],
                           capture_output=True, text=True)
        if r.returncode:
            inval += 1
            print(f"{pid}: validator errors:\n" + "\n".join(r.stdout.splitlines()[-6:]))
    tot = dict(calls=0, pages=0, turns=0, sent=0, out=0, cost=0.0, wall=0.0, cr=0, cc=0, inp=0, think=0, denials=0)
    print(f"{'call':6} {'pg':>2} {'turns':>5} {'sent':>8} {'ccreate':>8} {'out':>6} {'cost$':>6} {'wall':>5}")
    for m in sorted((D / "logs").glob("call*.meta.json")):
        meta = json.load(open(m))
        turns, res, _ = usage(m.with_name(m.name.replace(".meta.json", ".jsonl")))
        n = len(meta["pids"])
        ru = (res or {}).get("usage") or {}
        o = ru.get("output_tokens", sum(t["out"] for t in turns))
        cost = (res or {}).get("total_cost_usd") or 0
        sent = sum(t["in"] + t["cr"] + t["cc"] for t in turns)
        cc = sum(t["cc"] for t in turns)
        print(f"{m.name[:6]:6} {n:2} {len(turns):5} {sent:8} {cc:8} {o:6} {cost:6.3f} {meta['wall']:5.0f}  {' '.join(meta['pids'])}")
        for k, v in (("calls", 1), ("pages", n), ("turns", len(turns)), ("sent", sent), ("out", o), ("cost", cost),
                     ("wall", meta["wall"]), ("cr", sum(t["cr"] for t in turns)), ("cc", cc),
                     ("inp", sum(t["in"] for t in turns)), ("denials", len((res or {}).get("permission_denials") or []))):
            tot[k] += v
    n = max(tot["pages"], 1)
    get = lambda pid: D / pid / "out" / pid
    sc, rows = score_dirs(get, IDS)
    for pid, s in rows:
        print("  ", pid, fmt_score(s))
    found = sum(len(prices(load_recs(get(pid)))) for pid in IDS)
    summ = {"variant": a.name, "pages": tot["pages"], "calls": tot["calls"], "turns_per_page": round(tot["turns"] / n, 2),
            "sent_per_page": round(tot["sent"] / n), "cache_read_per_page": round(tot["cr"] / n),
            "cache_create_per_page": round(tot["cc"] / n), "uncached_in_per_page": round(tot["inp"] / n),
            "out_per_page": round(tot["out"] / n), "cost_per_page": round(tot["cost"] / n, 4), "cost_total": round(tot["cost"], 3),
            "wall_per_call": round(tot["wall"] / max(tot["calls"], 1)), "permission_denials": tot["denials"],
            "invalid_pages": inval, "prices_found_per_page": round(found / len(IDS), 1), **sc}
    print("TOTAL", fmt_score(sc))
    print(json.dumps(summ))
    json.dump(summ, open(D / "summary.json", "w"), indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("setup"); s.add_argument("name"); s.add_argument("--scale", type=float, default=None)
    r = sp.add_parser("run"); r.add_argument("name"); r.add_argument("--mode", default="base", choices=["base", "opt", "opt_nobash"])
    r.add_argument("--cache5m", action="store_true"); r.add_argument("--batch", type=int, default=1)
    r.add_argument("--par", type=int, default=4); r.add_argument("--only", nargs="*"); r.add_argument("--k0", type=int, default=0)
    t = sp.add_parser("stats"); t.add_argument("name")
    c = sp.add_parser("score"); c.add_argument("dir")
    p = sp.add_parser("prompt"); p.add_argument("name"); p.add_argument("--mode", default="opt"); p.add_argument("--batch", type=int, default=1)
    a = ap.parse_args()
    if not IDS and a.cmd != "score":
        ap.error(f"stage the ads input manifest at {PRE / 'params.json'} first")
    if a.cmd == "prompt":
        D = BASE / a.name
        print(base_prompt(D / IDS[0], IDS[0]) if a.mode == "base" else opt_prompt(D, IDS[:a.batch], a.mode == "opt"))
        return
    {"setup": setup, "run": run, "stats": stats, "score": score_cmd}[a.cmd](a)


if __name__ == "__main__":
    main()
