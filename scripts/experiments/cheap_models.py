"""Cheaper Claude models (Sonnet 5.5, Haiku 5.5) vs Opus 5.5 as readers: local markets, ad pages, Dun Reference Books.

Same inputs, instructions and scorers as the earlier cost tests (output/cost_tests/reader_variants.md, ads_reader.md,
openweight.md; Dun: the held-out gold pages on branch claude/dun). Within a task every model runs under exactly the same
structure: same prompt text, tools, flags, effort, images and retry policy (one retry if claude returns no result);
only --model differs.

  python3 scripts/experiments/cheap_models.py setup            copy inputs (zooms, tiles, Dun crops, gold) into work/cost_tests/cheap/
  python3 scripts/experiments/cheap_models.py run TASK ARM MODEL [--only ID ...] [--par 4] [--src MODEL]
      TASK  local | ads | dun
      ARM   lean     the production structure (local: scripts/lanes.py's claude flags and the compact prompt with
                     pre-fetched 75% zooms; ads: the opt75 reader of ads_reader_cost.py; dun: a scan-worker with the
                     production worker brief, limited to the test crops)
            single   ONE claude -p call per item, all images in ONE user message, compact instructions, rows out, no tools
            recheck  Opus single-shot with the images AND the --src model's single-shot reply, which it corrects
            single_key / lean_key   (dun) the main arm plus the edition's rating key and look-alike pairs in the prompt
            vfix     (dun) --src model's single-shot reading; a script flags lines whose codes are invalid or not an
                     allowed capital/credit pair; Opus re-reads only those lines (crop + line), one call per crop
      MODEL opus | sonnet | haiku
  python3 scripts/experiments/cheap_models.py score [--write]   score every finished arm; --write: results JSON
  python3 scripts/experiments/cheap_models.py prompt TASK ARM [ID]   print one prompt (no images)

Raw outputs: work/cost_tests/cheap/<task>/<arm>_<model>[_from_<src>]/ (gitignored). Results:
output/cost_tests/cheap_models_results.json, write-up output/cost_tests/cheap_models.md.
"""
import argparse, base64, collections, concurrent.futures as cf, csv, difflib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
C = ROOT / "work" / "cost_tests" / "cheap"
RESULTS_JSON = ROOT / "output" / "cost_tests" / "cheap_models_results.json"
NEUTRAL = Path("/tmp/cheap_models_cwd")
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
sys.path.insert(0, str(ROOT / "scripts" / "models"))
import prefetch_zooms as pz  # noqa: E402
import compact_tsv  # noqa: E402
import ads_reader_cost as arc  # noqa: E402
import openweight_test as ow  # noqa: E402
import market_local_test as mlt  # noqa: E402

LOCAL_SRC = ROOT / "work" / "model_tests" / "market_local" / "combined_prod"   # the production test run: 75% zooms
LOCAL_IDS = ow.LOCAL_IDS
ADS_SRC = ROOT / "work" / "cost_tests" / "ads" / "opt75"                         # opt75: tiles at 75%
ADS_IDS = arc.IDS
# Dun: claude/dun branch checked out (detached) here; build_rows.py and the keys are read from it
DUNWT = Path(os.environ.get("DUN_WORKTREE", str(ROOT / "work" / "dun_wt")))   # git worktree add --detach work/dun_wt origin/claude/dun
DUN_PAGES = {   # page -> loc_id, image, edition, crop columns (printed left page), gold
    "p1905": dict(loc="jan1905v147p2", img=171, ed="1905-01", cols=(2, 3), gold="data/dun/model_test/gold_jan1905v147p2_0171_L_c2-3.csv"),
    "p1920": dict(loc="jan1920v207p1", img=317, ed="1920-01", cols=(2, 3), gold="data/dun/model_test/gold_jan1920v207p1_0317_L_c2-3.csv"),
    "p1910": dict(loc="jan1910v167p1", img=300, ed="1910-01", cols=(1, 2), gold="work/gold/dun_refbook_pages/answers/gold_rows.csv"),
}
DUN_IDS = list(DUN_PAGES)
IDS = {"local": LOCAL_IDS, "ads": ADS_IDS, "dun": DUN_IDS}
EFFORT = {"local": "medium", "ads": "medium", "dun": "low"}   # production settings of each task (lanes.py; Dun guide)
MAXOUT = "64000"
# projections: local = 288,419 sample issues; ads = 17.1 M pages, scaled like ads_reader.md's central estimate
# ($8.4 M for opt75's $0.548 a test page = 15.33 M test-page equivalents); dun = the 16,503 queued tasks x 2 images x
# 2 page sides = 66,012 sides, a test item being 2 of a side's 5 columns (x 2.5)
PROJ = {"local": 288_419, "ads": 8.4e6 / 0.548, "dun": 66_012 * 2.5}

def dun_crops(pid):
    d = DUN_PAGES[pid]
    return [f"{d['loc']}_{d['img']:04d}_L_c{c}_s{s}.jpg" for c in d["cols"] for s in (1, 2, 3)]


# ---------------------------------------------------------------- setup
def setup(a):
    from PIL import Image  # noqa: F401
    # local: params, regions, zooms (75%) from the combined_prod test run; blank issue.json keeps the screen
    for tid in LOCAL_IDS:
        S, T = LOCAL_SRC / tid, C / "inputs" / "local" / tid
        if T.exists():
            shutil.rmtree(T)
        (T / "pages").mkdir(parents=True)
        for f in ("params.json", "regions.json", "_issues.json"):
            if (S / f).exists():
                shutil.copy(S / f, T / f)
        shutil.copy(S / "pages" / "_issues.json", T / "pages" / "_issues.json")
        zs = []
        for z in json.load(open(S / "zooms.json")):     # only the pre-fetched zooms (not extra ones readers fetched)
            p = Path(z["path"])
            (T / "pages" / p.parent.name).mkdir(exist_ok=True)
            shutil.copy(p, T / "pages" / p.parent.name / p.name)
            zs.append(dict(z, path=str(T / "pages" / p.parent.name / p.name)))
        json.dump(zs, open(T / "zooms.json", "w"), indent=1)
    # ads: opt75 inputs (params, overview, 75% tiles), no zooms the opt75 readers fetched
    for pid in ADS_IDS:
        S, T = ADS_SRC / pid, C / "inputs" / "ads" / pid
        if T.exists():
            shutil.rmtree(T)
        shutil.copytree(S / "pages", T / "pages", ignore=shutil.ignore_patterns("zoom*"))
        shutil.copy(S / "params.json", T / "params.json")
    # dun: the 6 test crops per page (fetched with the branch's scripts/dun/crops.py into C/dun/crops) and the gold
    for pid, d in DUN_PAGES.items():
        T = C / "inputs" / "dun" / pid
        (T / "crops").mkdir(parents=True, exist_ok=True)
        for n in dun_crops(pid):
            shutil.copy(C / "dun" / "crops" / d["loc"] / n, T / "crops" / n)
        g = subprocess.run(["git", "show", f"origin/claude/dun:{d['gold']}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        (T / "gold.csv").write_text(g)
    shutil.copy(DUNWT / "scripts" / "dun" / "dun_prompt.md", C / "inputs" / "dun" / "dun_prompt.md")
    print("inputs in", C / "inputs")


def inp(task, i):
    return C / "inputs" / task / i


# ---------------------------------------------------------------- prompts: single-shot (one design for all tasks)
SINGLE_SYS = ("You are a careful transcriber of historical newspaper and directory scans. Reply with the transcription "
              "only, in the exact format the user gives. Never ask questions.")
CONF_TSV = ("Then one last line: C<TAB>sure, or C<TAB>unsure<TAB>why. Say unsure if any figure was hard to read, a report "
            "or entry may continue beyond an image, or you doubt any reading.")
CONF_DUN = ("Then one last line: C|sure, or C|unsure|why. Say unsure if any code or name was hard to read or you doubt "
            "any reading.")
RECHECK = ("A first reader's transcription of these images is below, between the ---- lines. Check every line against "
           "the images: correct wrong values, add what it missed, delete what is not printed, keep the format. Where a "
           "character cannot be read, write ? as the rules say; never guess. Reply with the complete corrected "
           "transcription only.")
LOOKALIKES = ("LOOK-ALIKES: check each rating for these confusable pairs before writing it: 1 vs 1½, 2 vs 2½, 3 vs 3½, "
              "E vs F, H vs K, B vs B+, C vs C+, D vs D+, A1 vs 1.")


def dun_rules():
    t = (C / "inputs" / "dun" / "dun_prompt.md").read_text()
    return re.sub(r"^\(Fetched by each task's setup command\. Subagents read only this file\.\)\n\n", "", t.split("\n", 2)[2]
                  if t.startswith("# ") else t).strip()


def key_rows(ed):
    ks = list(csv.DictReader(open(DUNWT / "data" / "dun" / "keys_ratings.csv")))
    sel = [r for r in ks if r["editions_from"] <= ed[:7] <= r["editions_to"]]
    return sel[0]["key_id"], {r["capital_code"]: [r[f"credit_{g}"] for g in ("high", "good", "fair", "limited")] for r in sel}


def key_text(ed):
    kid, k = key_rows(ed)
    lines = [f"RATING KEY of this edition ({kid}): each capital code allows only these credit codes (high, good, fair, "
             "limited); any other pair is impossible, so look again:"]
    for cap, cr in k.items():
        lines.append(f"  {cap}: {' '.join(c for c in cr if c) or '(none)'}")
    return "\n".join(lines) + "\n" + LOOKALIKES


def local_parts(tid):
    W = inp("local", tid)
    zs = json.load(open(W / "zooms.json"))
    try:
        hints = {(r["page_seq"], tuple(r["box"])): r.get("distant_hint")
                 for r in json.load(open(W / "regions.json")).get("regions") or []}
    except Exception:
        hints = {}
    head = ow.local_rules() + f"\n\nISSUE {tid}\nIMAGES (attached below in this order; page_seq, page_id, page box shown):"
    lines, imgs = [head], []
    for k, z in enumerate(zs, 1):
        h = " (distant hint)" if z["kind"] == "zoom" and any(v and key[0] == z["page_seq"] for key, v in hints.items()
                                                               if pz._inside(key[1], z["box"])) else ""
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        lines.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}{h}")
        imgs.append((f"image {k}: page {z['page_seq']}, box {z['box']}", z["path"]))
    return "\n".join(lines), imgs, "Look at every image, then reply with the compact lines for this issue and nothing else."


def ads_parts(pid):
    D = inp("ads", pid) / "pages" / pid
    tj = json.load(open(D / "tiles.json"))
    pp = next(p for p in arc.PARAMS["pages"] if p["page_id"] == pid)
    lines = [ow.ads_rules(), "", f"PAGE {pid}: {pp.get('paper', pp['lccn'])}, {pp['pub_date']}, page {pp['page_seq']}",
             "IMAGES (attached below in this order):", "- image 1: overview (whole page)"]
    imgs = [("image 1: overview (whole page)", str(D / "overview.jpg"))]
    for k, t in enumerate(tj["tiles"], 2):
        box = " ".join(f"{x:.2f}" for x in t["box"])
        lines.append(f"- image {k}: tile, page box {box}")
        imgs.append((f"image {k}: tile, page box {box}", str(D / t["file"])))
    return "\n".join(lines), imgs, "Go through every tile, then reply with the lines for this page and nothing else."


def dun_parts(pid, key=False):
    d = DUN_PAGES[pid]
    names = dun_crops(pid)
    head = dun_rules() + ("\n\n" + key_text(d["ed"]) if key else "")
    head += (f"\n\nCROPS (attached below in this order): printed left page of scan image {d['img']}, column "
             f"{d['cols'][0]} segments 1-3, then column {d['cols'][1]} segments 1-3, at full resolution. Each column "
             "continues from the bottom of the previous one, and below a full-width city heading all five columns "
             "belong to that city. If you can't see which town a column starts in, use T|?|||||cont.")
    imgs = [(f"crop {n}", str(inp("dun", pid) / "crops" / n)) for n in names]
    tail = ("Reply with, for each crop in order, a line `=== <crop file name>` followed by that crop's lines. "
            "Nothing else.")
    return head, imgs, tail


def parts(task, i, key=False):
    return {"local": local_parts, "ads": ads_parts}[task](i) if task != "dun" else dun_parts(i, key)


def single_content(task, i, key=False, prior=None):
    head, imgs, tail = parts(task, i, key)
    content = [{"type": "text", "text": head}]
    for label, p in imgs:
        content += [{"type": "text", "text": label},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(open(p, "rb").read()).decode()}}]
    if prior is None:
        t = tail + "\n" + (CONF_DUN if task == "dun" else CONF_TSV)
    else:
        t = tail + "\n\n" + RECHECK + "\n----\n" + prior.strip() + "\n----"
    content.append({"type": "text", "text": t})
    return content


# ---------------------------------------------------------------- prompts: lean (production structure)
def lean_dir(task, arm, model, i):
    return C / task / f"{arm}_{model}" / i


def lean_prep(task, W, i):
    """fresh copy of the item's inputs into the arm's work dir"""
    if W.exists():
        shutil.rmtree(W)
    S = inp(task, i)
    shutil.copytree(S, W)
    if task == "local":
        zs = [dict(z, path=z["path"].replace(str(S), str(W))) for z in json.load(open(W / "zooms.json"))]
        json.dump(zs, open(W / "zooms.json", "w"), indent=1)
        (W / "out").mkdir(exist_ok=True)
        old = json.load(open(ROOT / "work/model_tests/market_local/compact2" / i / "out" / "issue.json"))
        json.dump({"schema": "market_local/v1", "issue": i, "pages_checked": [], "reports": [],
                   "screen": old.get("screen"), "notes": None}, open(W / "out" / "issue.json", "w"))
    elif task == "ads":
        (W / "out").mkdir(exist_ok=True)
    elif task == "dun":
        (W / "gold.csv").unlink()


DUN_BRIEF = """Transcribe 6 crops of one Dun Reference Book scan image (the printed left page L, columns {c0} and {c1}). \
Work in {root}. First read {prompt} and follow it exactly for every crop.{key} Then view {crops} in order (column {c0} \
segments 1-3, then column {c1}), one column or more per turn with parallel Read calls. The crops are at full resolution. \
Each column continues from the bottom of the previous one, and below a full-width city heading all five columns belong \
to that city. Write the 6 transcriptions with as few tool calls as possible to {W}/<crop name with .jpg replaced by \
.txt>. If you can't see which town a column starts in, use `T|?|||||cont`. Don't read any other files. Reply with one \
line only: `<files written>, <total lines>, <number of X notes>`."""


def lean_prompt(task, W, i, key=False):
    if task == "local":
        return pz.reader_prompt(i, str(W / "params.json"), str(W), json.load(open(W / "zooms.json")), out="tsv")
    if task == "ads":
        return arc.opt_prompt(W.parent, [i], True)
    d = DUN_PAGES[i]
    crops = ", ".join(str(W / "crops" / n) for n in dun_crops(i))
    kt = (" Also use this rating key while reading:\n" + key_text(d["ed"]) + "\n") if key else ""
    return DUN_BRIEF.format(c0=d["cols"][0], c1=d["cols"][1], root=ROOT, prompt=C / "inputs" / "dun" / "dun_prompt.md",
                            key=kt, crops=crops, W=W)


def lean_cmd(task, model, p):
    common = ["--model", model, "--effort", EFFORT[task], "--output-format", "stream-json", "--verbose"]
    if task == "local":     # exactly scripts/lanes.py lane_cmd (claude engine)
        sys.path.insert(0, str(ROOT / "scripts"))
        import lanes
        return ["claude", "-p", p, "--system-prompt", lanes.MIN_SYS, "--tools", "Read,Write,Bash",
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                "--permission-mode", "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json")] + common, ROOT
    if task == "ads":       # exactly ads_reader_cost.cmd("opt") (the opt75 reader), with --add-dir covering this test
        NEUTRAL.mkdir(exist_ok=True)
        allow = ["Read", "Write", f"Bash(python3 -I {ROOT}/scripts/ads/fetch_page_tiles.py:*)"]
        return ["claude", "-p", p, "--system-prompt", arc.MIN_SYS, "--tools", "Read,Write,Bash", "--allowedTools", *allow,
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                "--permission-mode", "dontAsk", "--add-dir", str(C)] + common, NEUTRAL
    # dun: a scan-worker (Read, Write, Bash) as the Dun guide dispatches it, run headless from the repo root
    return ["claude", "-p", p, "--agent", "scan-worker", "--strict-mcp-config", "--permission-mode", "dontAsk",
            "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--no-session-persistence"] + common, ROOT


def single_cmd(task, model):
    NEUTRAL.mkdir(exist_ok=True)
    return ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--tools", "", "--system-prompt", SINGLE_SYS, "--setting-sources", "", "--strict-mcp-config",
            "--disable-slash-commands", "--no-session-persistence", "--model", model, "--effort", EFFORT[task]], NEUTRAL


ENV = dict(os.environ, FORCE_PROMPT_CACHING_5M="1", CLAUDE_CODE_MAX_OUTPUT_TOKENS=MAXOUT)


# ---------------------------------------------------------------- running
def parse_stream(path):
    res, text, served, rl = None, "", set(), []
    for line in open(path, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        t = e.get("type")
        if t == "result":
            res = e
        elif t == "assistant":
            served.add(e["message"].get("model"))
            for c in e["message"].get("content") or []:
                if c.get("type") == "text":
                    text += c["text"]
        elif t == "rate_limit_event":
            rl.append(e.get("rate_limit_info") or {})
    return res, text, sorted(s for s in served if s), rl


def claude(cmd, cwd, log, stdin=None, timeout=1800):
    """one claude -p call; retried once (same command) if it returns no result. Returns a record."""
    rec = {"attempts": 0}
    for att in (1, 2):
        rec["attempts"] = att
        t0 = time.time()
        with open(log, "w") as f:
            try:
                subprocess.run(cmd, cwd=cwd, env=ENV, input=stdin, stdout=f, stderr=subprocess.STDOUT, text=True,
                               timeout=timeout, **({} if stdin is not None else {"stdin": subprocess.DEVNULL}))
            except subprocess.TimeoutExpired:
                pass
        res, text, served, rl = parse_stream(log)
        rec.update(wall=round(time.time() - t0, 1), text=(res or {}).get("result") if res and res.get("result") else text,
                   cost=(res or {}).get("total_cost_usd") or 0, turns=(res or {}).get("num_turns"), served=served,
                   usage=(res or {}).get("usage"), model_usage=(res or {}).get("modelUsage"),
                   is_error=(res or {}).get("is_error"), denials=len((res or {}).get("permission_denials") or []),
                   meter=[{k: r.get(k) for k in ("rateLimitType", "utilization", "status")} for r in rl][-1:])
        if res and not res.get("is_error"):
            break
        rec["cost_failed_attempt"] = rec.get("cost_failed_attempt", 0) + rec["cost"]
    return rec


def arm_dir(task, arm, model, src=None):
    return C / task / (f"{arm}_{model}" + (f"_from_{src}" if src else ""))


def strip_conf(t):
    keep, conf = [], None
    for l in (t or "").splitlines():
        if re.match(r"^C[\t|](sure|unsure)", l.strip()):
            conf = l.strip()
        else:
            keep.append(l)
    return "\n".join(keep).strip("\n") + "\n", conf


def run_item(task, arm, model, i, src=None):
    A = arm_dir(task, arm, model, src)
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{i}.json"
    if out.exists() and json.load(open(out)).get("ok"):
        return i, "cached"
    log = A / f"{i}.jsonl"
    key = arm.endswith("_key")
    if arm in ("lean", "lean_key"):
        W = A / i
        lean_prep(task, W, i)
        p = lean_prompt(task, W, i, key)
        (A / f"{i}.prompt.txt").write_text(p)
        c, cwd = lean_cmd(task, model, p)
        rec = claude(c, cwd, log)
        rec["text"] = read_lean_output(task, W, i)
    elif arm in ("single", "single_key", "recheck"):
        prior = None
        if arm == "recheck":
            prior = strip_conf(json.load(open(arm_dir(task, "single", src) / f"{i}.json"))["text"])[0]
        content = single_content(task, i, key, prior)
        msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
        (A / f"{i}.prompt.txt").write_text("\n".join(x.get("text", "[image]") for x in content if x["type"] == "text"))
        c, cwd = single_cmd(task, model)
        rec = claude(c, cwd, log, stdin=msg)
    elif arm == "vfix":
        rec = vfix_item(task, model, i, src, A)
    else:
        raise SystemExit(arm)
    rec.update(task=task, arm=arm, model=model, src=src, id=i, ok=bool(rec.get("text")) and not rec.get("is_error"))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return i, f"ok={rec['ok']} ${rec['cost']:.4f} turns={rec.get('turns')} {rec.get('wall')}s served={rec.get('served')}"


def read_lean_output(task, W, i):
    if task == "local":
        f = W / compact_tsv.TSV_NAME
        return f.read_text() if f.exists() else ""
    if task == "ads":
        f = W / "out" / f"{i}.tsv"
        return f.read_text() if f.exists() else ""
    parts_ = []
    for n in dun_crops(i):
        f = W / n.replace(".jpg", ".txt")
        if f.exists():
            parts_.append(f"=== {n}\n" + f.read_text().strip("\n"))
    return "\n".join(parts_)


def run(a):
    ids = a.only or IDS[a.task]
    with cf.ThreadPoolExecutor(a.par) as ex:
        for i, s in ex.map(lambda i: run_item(a.task, a.arm, a.model, i, a.src), ids):
            print(f"{a.task} {a.arm} {a.model} {i}: {s}", flush=True)


# ---------------------------------------------------------------- Dun: rows, key check, Opus fix of flagged lines
def dun_split(text):
    """reply text -> {crop name: lines}"""
    out, cur = {}, None
    for l in (text or "").splitlines():
        m = re.match(r"^=+\s*(\S+\.jpg)\s*=*\s*$", l.strip())
        if m:
            cur = m.group(1)
            out[cur] = []
        elif cur and l.strip() and not l.strip().startswith("```"):
            out[cur].append(l.rstrip())
    return out


def dun_build(text, pid, D):
    """write the crops' .txt files and run the branch's build_rows.py (workers' towns, as the earlier held-out test)"""
    if D.exists():
        shutil.rmtree(D)
    D.mkdir(parents=True)
    for n, ls in dun_split(text).items():
        (D / n.replace(".jpg", ".txt")).write_text("\n".join(ls) + "\n")
    d = DUN_PAGES[pid]
    r = subprocess.run([sys.executable, str(DUNWT / "scripts/dun/build_rows.py"), str(D), "--edition", d["ed"],
                        "--loc-id", d["loc"]], capture_output=True, text=True)
    rows = list(csv.DictReader(open(D / "rows.csv"))) if (D / "rows.csv").exists() else []
    return rows, r.stdout.strip().splitlines()[:3]


CAPS = "AA A+ A B+ B C+ C D+ D E F G H J K L M".split()
CREDS = "A1 1 1½ 2 2½ 3 3½ 4".split()


def code_flag(cap, cred, ed):
    """the validator: invalid capital or credit code, or a pair the edition's key does not allow"""
    _, k = key_rows(ed)
    if cap and cap not in CAPS:
        return "bad capital code"
    if cred and cred not in CREDS:
        return "bad credit code"
    if cap and cred and cred not in k.get(cap, []):
        return "pair not in key"
    if not cap and cred and cred not in k.get("(credit only)", []) and cred not in ("1", "1½", "2", "3", "4"):
        return "credit-only code not in key"
    return None


def vfix_item(task, model, i, src, A):
    """src's single-shot reading; flagged F| lines go to `model` (Opus), one single-shot call per crop with flags"""
    assert task == "dun"
    base = json.load(open(arm_dir(task, "single", src) / f"{i}.json"))
    text = strip_conf(base["text"])[0]
    crops = dun_split(text)
    ed = DUN_PAGES[i]["ed"]
    cost, turns, flagged, fixes, served, meter = 0.0, 0, [], [], set(), []
    for n, ls in crops.items():
        fl = [(k, l) for k, l in enumerate(ls) if l.startswith("F|") and
              code_flag(*(l.split("|") + [""] * 7)[4:6], ed)]
        if not fl:
            continue
        flagged += [(n, k, l) for k, l in fl]
        img = inp("dun", i) / "crops" / n
        ask = (dun_rules() + "\n\nThe crop is attached. A first reader wrote the lines below from it, but their ratings "
               "are not valid codes or not a capital/credit pair this edition's key allows. Find each entry on the crop "
               "and reply with its corrected F| line, exactly as printed, one per line in the same order and nothing "
               "else. If the print really shows that rating, repeat the line unchanged.\n" +
               "\n".join(l for _, l in fl))
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                "data": base64.b64encode(open(img, "rb").read()).decode()}},
                   {"type": "text", "text": ask}]
        msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
        c, cwd = single_cmd(task, model)
        r = claude(c, cwd, A / f"{i}_{n}.jsonl", stdin=msg)
        cost += r["cost"]
        turns += r.get("turns") or 0
        served |= set(r.get("served") or [])
        meter = r.get("meter") or meter
        new = [l.strip() for l in (r.get("text") or "").splitlines() if l.strip().startswith("F|")]
        fixes.append({"crop": n, "asked": [l for _, l in fl], "got": new})
        if len(new) == len(fl):
            for (k, _), l in zip(fl, new):
                ls[k] = l
    out = "\n".join(f"=== {n}\n" + "\n".join(ls) for n, ls in crops.items())
    return {"text": out, "cost": cost, "turns": turns, "served": sorted(served), "meter": meter,
            "flagged": len(flagged), "fixes": fixes, "base_cost": base["cost"], "wall": None}


# ---------------------------------------------------------------- scoring
def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def nt(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


DFIELDS = ["firm_name", "line_of_trade", "capital_rating_code", "credit_rating_code", "town"]


def dun_eq(f, a, b):   # heldout_eval.py's comparisons
    if f == "line_of_trade":
        return nt(a) == nt(b)
    if f in ("firm_name", "town"):
        return norm(a) == norm(b)
    return (a or "") == (b or "")


def dun_align(G, R):   # heldout_eval.py's alignment (by normalised firm name, within a column)
    sm = difflib.SequenceMatcher(None, [norm(g["firm_name"]) for g in G], [norm(r["firm_name"]) for r in R], autojunk=False)
    pairs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            pairs += list(zip(range(i1, i2), range(j1, j2)))
    return pairs


def dun_score(pid, rows):
    gold = list(csv.DictReader(open(inp("dun", pid) / "gold.csv")))
    d = DUN_PAGES[pid]
    if pid == "p1910":    # gold_rows.csv of the calibration page: columns 1-2, town "not on this page" not scored
        for g in gold:
            g["capital_rating_code"] = g.get("capital_rating_code", "")
    s = {"gold_rows": len(gold), "found": 0, **{f: 0 for f in DFIELDS}, "town_n": 0, "extra": 0, "errors": []}
    for col in d["cols"]:
        G = [g for g in gold if str(g["column"]) == str(col)]
        R = [r for r in rows if str(r["column"]) == str(col) and r["side"] == "L"]
        pairs = dun_align(G, R)
        s["found"] += len(pairs)
        s["extra"] += len(R) - len(pairs)
        for gi, ri in pairs:
            g, r = G[gi], R[ri]
            for f in DFIELDS:
                if g.get(f) == "<?>":
                    continue
                if f == "town":
                    if "not on this page" in g["town"] or "continued from" in g["town"]:
                        continue
                    s["town_n"] += 1
                ok = dun_eq(f, g.get(f), r.get(f))
                s[f] += ok
                if not ok and f != "town":
                    s["errors"].append({"col": col, "field": f, "gold": g.get(f), "got": r.get(f), "firm": g["firm_name"],
                                        "flag": r.get("check_flag") or ""})
    return s


def local_score(text, tid, W):
    R = collections.Counter(mlt.rows_of(json.load(open(mlt.REF / f"{tid}.json"))))
    t = strip_conf(ow.clean(text or ""))[0]
    return {"strict": ow._local_variant(t, tid, W / "strict" / tid, R),
            "repaired": ow._local_variant(ow.local_tsv_fix(t), tid, W / "repaired" / tid, R),
            "ref_rows": sum(R.values())}


def local_diffs(text, tid):
    """rows not matched, and digits filled in where the reference has '?'"""
    ref = json.load(open(mlt.REF / f"{tid}.json"))
    try:
        got = compact_tsv.parse(ow.local_tsv_fix(strip_conf(ow.clean(text or ""))[0]), tid)
    except ValueError:
        return [], []
    R, G = collections.Counter(mlt.rows_of(ref)), collections.Counter(mlt.rows_of(got))
    miss, extra = list((R - G).elements()), list((G - R).elements())
    diffs, filled = [], []
    em = collections.defaultdict(list)
    for k, p in extra:
        em[k].append(p)
    for k, p in miss:
        if em.get(k):
            q = em[k].pop(0)
            diffs.append((k, p, q))
            if "?" in p and "?" not in q and len(p) == len(q) and all(a == b or a == "?" for a, b in zip(p, q)):
                filled.append((k, p, q))
        else:
            diffs.append((k, p, None))
    for k, ps in em.items():
        for q in ps:
            diffs.append((k, None, q))
    return diffs, filled


def ads_score(text, pid, W):
    W.mkdir(parents=True, exist_ok=True)
    (W / "out").mkdir(exist_ok=True)
    (W / "pages" / pid).mkdir(parents=True, exist_ok=True)
    shutil.copy(inp("ads", pid) / "params.json", W / "params.json")
    (W / "out" / f"{pid}.tsv").write_text(strip_conf(ow.clean(text or ""))[0])
    inval = None
    try:
        arc.tsv_to_json(W, pid)
        M = arc.load_recs(W / "out" / pid)
    except Exception as e:
        inval, M = f"{type(e).__name__}: {e}"[:200], []
    R = arc.load_recs(arc.ref_dir(pid))
    s = arc.score_page(R, M)
    s["invalid"] = inval
    # unclear digits: reference price_text with '?' (price_cents empty) where the model gives a number for that item
    s["filled_q"] = 0
    pairs = arc.match_ads(R, M)
    for ri, mi in pairs.items():
        for it in R[ri].get("items") or []:
            if "?" in (it.get("price_text") or ""):
                for jt in M[mi].get("items") or []:
                    if jt.get("price_cents") is not None and "?" not in (jt.get("price_text") or "") and \
                            arc.sim(it.get("text"), jt.get("text")) > 0.6:
                        s["filled_q"] += 1
                        break
    return s


def arms_done():
    out = []
    for task in ("local", "ads", "dun"):
        if not (C / task).exists():
            continue
        for d in sorted((C / task).iterdir()):
            if d.is_dir() and any(d.glob("*.json")) and not d.name.startswith("_"):
                out.append((task, d.name))
    return out


def score(a):
    res = {"arms": {}}
    for task, name in arms_done():
        A = C / task / name
        recs = {i: json.load(open(A / f"{i}.json")) for i in IDS[task] if (A / f"{i}.json").exists()}
        if not recs:
            continue
        e = {"task": task, "arm": name, "n": len(recs), "complete": len(recs) == len(IDS[task]), "items": {}}
        tot = collections.Counter()
        for i, r in recs.items():
            it = {"cost": r["cost"], "turns": r.get("turns"), "served": r.get("served"), "ok": r["ok"],
                  "attempts": r.get("attempts"), "conf": strip_conf(r.get("text"))[1]}
            if task == "local":
                s = local_score(r.get("text"), i, C / "_score" / task / name)
                for v in ("strict", "repaired"):
                    for k in ("matched", "differs", "missed", "extra"):
                        tot[f"{v}_{k}"] += s[v][k]
                    tot[f"{v}_invalid"] += 1 if s[v]["invalid"] else 0
                tot["ref_rows"] += s["ref_rows"]
                diffs, filled = local_diffs(r.get("text"), i)
                it.update(strict=s["strict"], repaired=s["repaired"], diffs=diffs, filled_q=filled)
                tot["filled_q"] += len(filled)
            elif task == "ads":
                s = ads_score(r.get("text"), i, C / "_score" / task / name / i)
                for k in ("prices_ref", "prices_matched", "prices_differ", "prices_decimal", "prices_missed",
                          "prices_extra", "ads_ref", "ads_matched", "filled_q"):
                    tot[k] += s[k]
                tot["invalid"] += 1 if s["invalid"] else 0
                it.update(s)
            else:
                rows, rep = dun_build(strip_conf(r.get("text"))[0], i, C / "_score" / task / name / i)
                s = dun_score(i, rows)
                for k in ("gold_rows", "found", "extra", "town_n", *DFIELDS):
                    tot[k] += s[k]
                # validator coverage: code errors on found rows that the key check flags
                ce = [x for x in s["errors"] if x["field"] in ("capital_rating_code", "credit_rating_code")]
                tot["code_errors"] += len(ce)
                tot["code_errors_flagged"] += sum(1 for x in ce if x["flag"])
                tot["rows_flagged"] += sum(1 for x in rows if x.get("check_flag"))
                tot["x_notes"] += sum(1 for l in (r.get("text") or "").splitlines() if l.startswith("X|"))
                it.update(score=s, build=rep, flagged=r.get("flagged"))
            tot["cost"] += r["cost"] + (r.get("base_cost") or 0)
            tot["cost_reader"] += r["cost"]
            tot["turns"] += r.get("turns") or 0
            tot["unsure"] += 1 if "unsure" in (it["conf"] or "") else 0
            e["items"][i] = it
        n = len(recs)
        e["totals"] = dict(tot)
        e["cost_per_item"] = round(tot["cost"] / n, 5)
        e["turns_per_item"] = round(tot["turns"] / n, 2)
        e["served"] = sorted({m for it in e["items"].values() for m in (it["served"] or [])})
        e["projection_usd"] = round(e["cost_per_item"] * PROJ[task])
        res["arms"][f"{task}/{name}"] = e
        t = tot
        if task == "local":
            print(f"{task:5} {name:28} n={n:2} strict {t['strict_matched']}/{t['ref_rows']} inv {t['strict_invalid']} | "
                  f"repaired {t['repaired_matched']} (differ {t['repaired_differs']} missed {t['repaired_missed']} "
                  f"extra {t['repaired_extra']}) filled? {t['filled_q']} | ${e['cost_per_item']:.4f}/issue "
                  f"turns {e['turns_per_item']} unsure {t['unsure']} {e['served']}")
        elif task == "ads":
            print(f"{task:5} {name:28} n={n:2} prices {t['prices_matched']}/{t['prices_ref']} ads {t['ads_matched']}/"
                  f"{t['ads_ref']} differ {t['prices_differ']} dec {t['prices_decimal']} missed {t['prices_missed']} "
                  f"extra {t['prices_extra']} inv {t['invalid']} filled? {t['filled_q']} | ${e['cost_per_item']:.4f}/page "
                  f"turns {e['turns_per_item']} {e['served']}")
        else:
            print(f"{task:5} {name:28} n={n} rows {t['found']}/{t['gold_rows']} name {t['firm_name']} trade "
                  f"{t['line_of_trade']} cap {t['capital_rating_code']} cred {t['credit_rating_code']} town "
                  f"{t['town']}/{t['town_n']} extra {t['extra']} | code errors {t['code_errors']} flagged "
                  f"{t['code_errors_flagged']} | ${e['cost_per_item']:.4f}/6 crops turns {e['turns_per_item']} {e['served']}")
    # spending of this test (prior_opus = the earlier runs, imported, not re-run) and the plan meter seen in the runs
    spent, ms = 0.0, []
    for f in C.glob("*/*/*.json"):
        if f.parent.name == "prior_opus" or f.parent.parent.name == "inputs":
            continue
        r = json.load(open(f))
        spent += (r.get("cost") or 0) + (r.get("cost_failed_attempt") or 0)
        ms += [(f.stat().st_mtime, m.get("rateLimitType"), m.get("utilization")) for m in r.get("meter") or []]
    ms.sort()
    res["meta"] = {"spent_usd": round(spent, 2), "meter_first": ms[0][1:] if ms else None,
                   "meter_last": ms[-1][1:] if ms else None, "effort": EFFORT, "single_system_prompt": SINGLE_SYS,
                   "commands": {"single": " ".join(single_cmd("local", "<MODEL>")[0]).replace("medium", "<EFFORT>"),
                                "lean_local": " ".join(lean_cmd("local", "<MODEL>", "<PROMPT>")[0]),
                                "lean_ads": " ".join(lean_cmd("ads", "<MODEL>", "<PROMPT>")[0]),
                                "lean_dun": " ".join(lean_cmd("dun", "<MODEL>", "<PROMPT>")[0])}}
    print("spent", res["meta"]["spent_usd"], "meter", res["meta"]["meter_first"], "->", res["meta"]["meter_last"])
    if a.write:
        json.dump(res, open(RESULTS_JSON, "w"), indent=1, ensure_ascii=False)
        print("wrote", RESULTS_JSON.relative_to(ROOT))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("setup")
    r = sp.add_parser("run")
    r.add_argument("task", choices=["local", "ads", "dun"])
    r.add_argument("arm", choices=["lean", "single", "recheck", "single_key", "lean_key", "vfix"])
    r.add_argument("model", choices=["opus", "sonnet", "haiku"])
    r.add_argument("--src", choices=["sonnet", "haiku", "opus"])
    r.add_argument("--only", nargs="*")
    r.add_argument("--par", type=int, default=4)
    s = sp.add_parser("score")
    s.add_argument("--write", action="store_true")
    p = sp.add_parser("prompt")
    p.add_argument("task")
    p.add_argument("arm")
    p.add_argument("id", nargs="?")
    a = ap.parse_args()
    if a.cmd == "prompt":
        i = a.id or IDS[a.task][0]
        if a.arm.startswith("lean"):
            print(lean_prompt(a.task, inp(a.task, i), i, a.arm.endswith("_key")))
        else:
            print("\n".join(x.get("text", "[image]") for x in single_content(a.task, i, a.arm.endswith("_key"))))
        return
    if a.cmd == "run" and a.arm in ("recheck", "vfix") and not a.src:
        ap.error("--src is required for recheck and vfix")
    {"setup": setup, "run": run, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
