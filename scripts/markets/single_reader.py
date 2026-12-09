"""Single-shot reader for market_local: ONE model call per issue with every pre-fetched image in one message and no
tools (Sonnet, effort medium). The default Claude lane of scripts/lanes.py since 2026-12-09 (owner's decision;
notes/all_markets.md has the tests behind it).

Codex (--engine codex, notes/codex_single.md): the same reader with ONE `codex exec` call per issue: the same v2
prompt on stdin, every image attached with `-i`, a read-only sandbox in an empty working directory, and the reply
(the compact lines) taken from the `--output-last-message` file (else the last agent message of the --json events on
stdout). Default GPT-6.1 Terra at xhigh (owner's benchmark: 213, 213, 214 of 225 on the adjudicated 13 issues).
Its fallback (check readings, no pre-fetched images, a reply still invalid after the retry, FIX NEEDED) is the Codex
agent lane's reader for that one issue (`codex exec` with the workspace sandbox; it may fetch more zooms), with the
same model, so the queue's record of the model (--who) stays true.

Per issue: `feeder.py next --one` hands it out; the reply (the compact issue.tsv lines) is checked as `feeder.py
finish` would (compact_tsv.parse + repair, then validate_local.py's checks); an invalid reply is sent back ONCE with
the problems; then `feeder.py finish` submits it. Opus is kept where the single shot cannot do the job:
  - check readings (task ids ending in _R: the Claude re-reads that clear other models) are read by the Opus lean
    reader (the agent lane: it can fetch more zooms), as before;
  - an issue whose zooms could not be pre-fetched, or whose reply is still invalid after the retry, goes to the Opus
    lean reader too.

  python3 scripts/markets/single_reader.py lane --who NAME [--issues 6] [--model sonnet] [--effort medium] [--cmd claude]
  python3 scripts/markets/single_reader.py lane --engine codex --who "NAME (GPT-6.1 Terra, xhigh)" --model gpt-6.1-terra --effort xhigh
      (started by scripts/lanes.py; reads up to --issues issues, stops at WAIT / FULL / FINISHED)
  python3 scripts/markets/single_reader.py prompt PARAMS.json WORKDIR      print the single-shot prompt text (no images)
"""
import argparse, base64, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compact_tsv  # noqa: E402
import page_skip  # noqa: E402  MARKET_PAGE_SKIP (off by default): read the Haiku-local page first, maybe alone
import prefetch_zooms as pz  # noqa: E402

PY = sys.executable
FEEDER = Path(os.environ.get("LANES_FEEDER", str(ROOT / "scripts" / "markets" / "feeder.py")))
MODEL, EFFORT, LEAN_MODEL = "sonnet", "medium", "opus"
CODEX_MODEL, CODEX_EFFORT = "gpt-6.1-terra", "xhigh"
# the Codex agent lane's sandbox flags (scripts/lanes.py): the lean fallback writes into the issue's work dir and may
# fetch a zoom (network)
CODEX_AGENT_ARGS = ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]
SYS = ("You are a careful transcriber of historical newspaper scans. Reply with the transcription only, in the exact "
       "format the user gives. Never ask questions.")
SPEC_REPLY = compact_tsv.SPEC.replace("OUTPUT: write issue.tsv (path below), plain text,",
                                      "OUTPUT: reply with ONLY these lines (no code fences, no commentary), plain text,")
SPEC_REPLY += ("\nIf a market report runs past an edge of an image, so that rows or a price column are cut off, add "
               "a line MORE<TAB><image number><TAB>top, bottom, left or right, and write what you can read: the issue "
               "is then shown again with that image enlarged.")
TAIL = "Look at every image, then reply with the compact lines for this issue and nothing else."
CODEX_TAIL = TAIL + " Do not use tools or run commands: everything you need is in this message and its images."
RETRY = ("Your reply above failed the format check:\n{errs}\nReply again with the COMPLETE corrected lines for this "
         "issue, in the same format, and nothing else.")
# the lean (agent) reader: scripts/lanes.py's claude lane flags
LEAN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
            "image files, the Write tool to write output files at the paths the user gives, and Bash only for the "
            "commands the user gives, exactly as written. Follow the user's rules exactly; never ask questions. Be brief.")


def _env():
    return dict(os.environ, FORCE_PROMPT_CACHING_5M="1")


# ---------------------------------------------------------------- the prompt
def head(tid, P, zooms, engine="claude"):
    """the text part: rules, output format, the issue's paper and image list"""
    lines = [pz.RULES_BASE + "\n" + SPEC_REPLY + f"\n\nISSUE {tid}"] + pz.paper_lines(P)
    where = "attached to this message" if engine == "codex" else "attached below"
    lines.append(f"IMAGES ({where} in this order; page_seq, page_id, page box shown):")
    for k, z in enumerate(zooms, 1):
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        if "region" in z:
            what += " (a tile of a large region; tiles overlap: write a row seen in two tiles once)"
        lines.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}")
    return "\n".join(lines)


def content(tid, P, zooms):
    c = [{"type": "text", "text": head(tid, P, zooms)}]
    for k, z in enumerate(zooms, 1):
        c += [{"type": "text", "text": f"image {k}: page {z['page_seq']}, box {z['box']}"},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(open(z["path"], "rb").read()).decode()}}]
    c.append({"type": "text", "text": TAIL})
    return c


def codex_prompt(tid, P, zooms):
    """the Codex single-shot prompt (stdin of `codex exec`): the same text as content(); the images go with -i"""
    return head(tid, P, zooms, "codex") + "\n" + CODEX_TAIL


# ---------------------------------------------------------------- the format check (what feeder.py finish checks)
def clean(text):
    """the reply's record lines only (code fences, commentary and a confidence line dropped)"""
    keep = [l.rstrip("\r") for l in (text or "").splitlines() if re.match(r"^(P|R|N)\t", l) or l.startswith("\t")]
    return "\n".join(keep) + "\n"


def check(text, tid, P, zooms=None):
    """([problems], parsed dict or None): compact_tsv.parse + repair (bbox, page numbers), then validate_local.py's
    checks, plus: each report's page must be a page shown in the images"""
    try:
        got = compact_tsv.parse(clean(text), tid)
    except ValueError as e:
        return [str(e)], None
    compact_tsv.repair(got, zooms)
    seqs = {p["page_seq"] for p in json.load(open(P, encoding="utf-8"))["pages"]}
    shown = {z["page_seq"] for z in zooms or []}
    errs = []
    for i, r in enumerate(got["reports"]):
        w = f"R line {i + 1} ({r.get('market_place') or r.get('heading') or ''})"
        if r["page_seq"] not in seqs:
            errs.append(f"{w}: page_seq {r['page_seq']} is not a page of this issue")
        elif shown and r["page_seq"] not in shown:
            errs.append(f"{w}: page_seq {r['page_seq']} is not the page of any image shown (pages shown: "
                        f"{', '.join(map(str, sorted(shown)))}); page_seq is the page number given with the image, "
                        f"not the image number")
        b = r["bbox"]
        if not (len(b) == 4 and all(0 <= v <= 1 for v in b) and b[0] < b[2] and b[1] < b[3]):
            errs.append(f"{w}: bbox must be x0 y0 x1 y1 page fractions with x0 < x1 and y0 < y1")
        if r["distant"] and r["rows"]:
            errs.append(f"{w}: a W (wire) report gets no rows")
        if not r["distant"] and not r["rows"]:
            errs.append(f"{w}: an M report needs at least one price row (leave out reports with no readable price)")
        for j, x in enumerate(r["rows"]):
            if not x.get("commodity_text") or not x.get("price_text"):
                errs.append(f"{w} row {j + 1}: commodity_text and price_text are required")
    return errs, got


def to_tsv(d):
    """a parsed (and repaired) reading back to the compact lines, so issue.tsv holds the repaired reading"""
    f = lambda v: "" if v is None else str(v).replace("\t", " ").replace("\n", " ")
    out = ["P\t" + " ".join(map(str, d.get("pages_checked") or []))]
    for r in d["reports"]:
        out.append("\t".join(["R", str(r["page_seq"]), " ".join(f"{v:g}" for v in r["bbox"]), "W" if r["distant"] else "M",
                              f(r.get("heading")), f(r.get("market_place")), f(r.get("date_text")),
                              f(r.get("source_text")), f(r.get("note"))]))
        for w in r["rows"]:
            out.append("\t".join(["", f(w.get("section")), f(w.get("commodity_text")), f(w.get("grade_text")),
                                  f(w.get("price_text")), f(w.get("per_text")), (w.get("side") or "u")[0],
                                  "1" if w.get("legible", True) else "0"]))
    if d.get("notes"):
        out.append("N\t" + f(d["notes"]))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- model calls
def _stream(out):
    res, text = None, ""
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            res = e
        elif e.get("type") == "assistant":
            for c in e["message"].get("content") or []:
                if c.get("type") == "text":
                    text += c["text"]
    if res and res.get("result"):
        text = res["result"]
    u = (res or {}).get("usage") or {}
    tok = sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                      "cache_creation_input_tokens"))
    return dict(text=text, ok=bool(res) and not res.get("is_error"), cost=(res or {}).get("total_cost_usd") or 0,
                tokens=tok, error=(res or {}).get("result") if res and res.get("is_error") else None)


def _neutral():
    """an empty working directory: no project CLAUDE.md or settings reach the call"""
    d = os.path.join(__import__("tempfile").gettempdir(), "single_reader_cwd")
    os.makedirs(d, exist_ok=True)
    return d


def single_call(c, model=MODEL, effort=EFFORT, cmd="claude", timeout=900):
    """one `claude -p` call, no tools, the content as one user message; retried once if it returns no result"""
    argv = [cmd, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
            "--system-prompt", SYS, "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--model", model, "--effort", effort]
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
    r = {}
    for _ in (1, 2):
        try:
            p = subprocess.run(argv, cwd=_neutral(), env=_env(), input=msg, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
            r2 = _stream(p.stdout)
        except subprocess.TimeoutExpired:
            r2 = dict(text="", ok=False, cost=0, tokens=0, error="timeout")
        r = {**r2, "cost": r2["cost"] + r.get("cost", 0), "tokens": r2["tokens"] + r.get("tokens", 0)}
        if r2["ok"]:
            break
    return r


def _codex_events(out):
    """(text, tokens, error, completed) from `codex exec --json` events: the last agent message, input + output tokens
    (cached input is part of input, reasoning part of output), the error of a failed turn"""
    text, tok, err, done = "", 0, None, False
    for line in (out or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        t = e.get("type")
        it = e.get("item") or {}
        if t == "item.completed" and (it.get("type") or it.get("item_type")) in ("agent_message", "assistant_message"):
            text = it.get("text") or text
        elif t == "turn.completed":
            u = e.get("usage") or {}
            tok += (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0)
            done = True
        elif t in ("turn.failed", "error"):
            m = e.get("error") if t == "turn.failed" else e
            err = (m or {}).get("message") if isinstance(m, dict) else str(m)
    return text, tok, err, done


def codex_argv(model, effort, images, last, cmd="codex"):
    """the single-shot `codex exec` command: no approvals, read-only sandbox, the reply also in the file `last`, every
    image attached with -i; the prompt is read from stdin ("-", after "--" so it is not taken for an image)"""
    argv = [cmd, "-a", "never", "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"',
            "--skip-git-repo-check", "--json", "--sandbox", "read-only", "--output-last-message", last]
    for p in images:
        argv += ["-i", os.path.abspath(p)]
    return argv + ["--", "-"]


def codex_call(prompt, images, model=CODEX_MODEL, effort=CODEX_EFFORT, cmd="codex", timeout=900):
    """one `codex exec` call in a fresh empty directory (no AGENTS.md or project files reach it): the reply is the
    --output-last-message file, else the last agent message on stdout. Retried once if it returns no reply."""
    import tempfile
    r = {}
    for _ in (1, 2):
        with tempfile.TemporaryDirectory(prefix="codex_single_") as d:
            last = os.path.join(d, "reply.txt")
            try:
                p = subprocess.run(codex_argv(model, effort, images, last, cmd), cwd=d, input=prompt,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
                text, tok, err, done = _codex_events(p.stdout)
                try:
                    text = open(last, encoding="utf-8").read() or text
                except OSError:
                    pass
                if p.returncode != 0 and not err:
                    err = f"codex exited {p.returncode}: " + ((p.stderr or "").strip().splitlines() or [""])[-1][:300]
                ok = p.returncode == 0 and not err and bool(text.strip())
                r2 = dict(text=text, ok=ok, cost=0, tokens=tok, error=None if ok else (err or "no reply"))
            except subprocess.TimeoutExpired:
                r2 = dict(text="", ok=False, cost=0, tokens=0, error="timeout")
            except OSError as e:
                r2 = dict(text="", ok=False, cost=0, tokens=0, error=f"cannot run {cmd}: {e}")
        r = {**r2, "tokens": r2["tokens"] + r.get("tokens", 0)}
        if r2["ok"]:
            break
    return r


def ask(tid, P, zooms, model, effort, cmd, engine="claude", extra=None):
    """one single-shot call for an issue (extra: text added after the images, e.g. the retry)"""
    if engine == "codex":
        t = codex_prompt(tid, P, zooms) + ("\n\n" + extra if extra else "")
        return codex_call(t, [z["path"] for z in zooms], model, effort, cmd)
    c = content(tid, P, zooms) + ([{"type": "text", "text": extra}] if extra else [])
    return single_call(c, model, effort, cmd)


EXT = {"top": 0.15, "bottom": 0.15, "left": 0.08, "right": 0.08}   # how far a zoom grows on a MORE request
CUT = re.compile(r"cut off|cut-off|cuts off|crop|truncat|continues (below|above|beyond|past|off|on)|runs? (off|past|"
                 r"beyond)|beyond the (image|edge|bottom|top)|past the (image|edge|bottom|top)|(bottom|top|right|left) "
                 r"edge", re.I)


def more_requests(text, tid, zooms):
    """{image index: sides} a reply asks to enlarge: its MORE lines, and, when it says a report is cut off (in a
    note), each side of a zoom that such a report's box reaches (not the page's edge)"""
    want = {}
    for l in (text or "").splitlines():
        m = re.match(r"^MORE\t\s*(?:image\s*)?(\d+)\s*\t\s*(top|bottom|left|right)", l, re.I)
        if m and 1 <= int(m.group(1)) <= len(zooms) and zooms[int(m.group(1)) - 1]["kind"] == "zoom":
            want.setdefault(int(m.group(1)) - 1, set()).add(m.group(2).lower())
    if not CUT.search(text or ""):
        return want
    try:
        d = compact_tsv.parse(clean(text), tid)
    except Exception:
        return want
    for r in d.get("reports") or []:
        b = r.get("bbox")
        if not (isinstance(b, list) and len(b) == 4):
            continue
        for k, z in enumerate(zooms):
            zb = z["box"]
            if z["kind"] != "zoom" or z["page_seq"] != r.get("page_seq") or not compact_tsv._holds(z, ((b[0] + b[2]) / 2,
                                                                                                    (b[1] + b[3]) / 2)):
                continue
            for side, hit, edge in (("bottom", b[3] >= zb[3] - 0.015, zb[3] < 1), ("top", b[1] <= zb[1] + 0.015,
                                    zb[1] > 0), ("right", b[2] >= zb[2] - 0.01, zb[2] < 1),
                                    ("left", b[0] <= zb[0] + 0.01, zb[0] > 0)):
                if hit and edge:
                    want.setdefault(k, set()).add(side)
    return want


def enlarge(zooms, want, P, W):
    """the image list with each wanted zoom replaced by a larger one (tiled if long), fetched into W/pages; None if
    a fetch failed. W/zooms.json is rewritten (feeder.py finish checks pages against it)."""
    try:
        prm = json.load(open(P, encoding="utf-8"))
    except Exception:
        return None
    by_id = {p["page_id"]: p for p in prm.get("pages") or []}
    out = []
    for k, z in enumerate(zooms):
        if k not in want:
            out.append(z)
            continue
        x0, y0, x1, y1 = z["box"]
        s = want[k]
        box = [round(max(0.0, x0 - EXT["left"] * ("left" in s)), 3), round(max(0.0, y0 - EXT["top"] * ("top" in s)), 3),
               round(min(1.0, x1 + EXT["right"] * ("right" in s)), 3),
               round(min(1.0, y1 + EXT["bottom"] * ("bottom" in s)), 3)]
        for t in pz._tiles_of(dict(z, box=box)):
            t = {key: v for key, v in t.items() if key != "path"}
            path = pz.fetch_box(by_id.get(t["page_id"]), t["page_id"], t["box"], P, os.path.join(W, "pages"))
            if not path:
                return None
            out.append(dict(t, path=path, kind="zoom", enlarged=True))
    try:
        json.dump(out, open(os.path.join(W, "zooms.json"), "w", encoding="utf-8"), indent=1)
    except Exception:
        pass
    return out


def read_single(tid, P, W, zooms, model=MODEL, effort=EFFORT, cmd="claude", engine="claude"):
    """read one issue single-shot (engine "claude": `claude -p`; "codex": `codex exec`). A reply that asks for more of
    an image (MORE, or a report it says is cut off at a zoom's edge) is read again once with that zoom enlarged; then
    one retry on an invalid reply. On success writes W/issue.tsv. Returns a record (with "zooms": the images finally
    shown)."""
    r = ask(tid, P, zooms, model, effort, cmd, engine)
    enlarged = 0
    want = more_requests(r["text"], tid, zooms) if r["ok"] and W else {}
    if want:
        z2 = enlarge(zooms, want, P, W)
        if z2:
            cost, tokens = r["cost"], r["tokens"]
            zooms, enlarged = z2, len(want)
            r = ask(tid, P, zooms, model, effort, cmd, engine)
            r = {**r, "cost": r["cost"] + cost, "tokens": r["tokens"] + tokens}
    errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
    rec = dict(cost=r["cost"], tokens=r["tokens"], retried=False, first_errors=errs, enlarged=enlarged, zooms=zooms)
    if errs and r["ok"]:
        r = ask(tid, P, zooms, model, effort, cmd, engine,
                "Your earlier reply:\n----\n" + (r["text"] or "").strip() + "\n----\n" +
                RETRY.format(errs="\n".join("- " + e for e in errs[:20])))
        errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
        rec.update(retried=True, cost=rec["cost"] + r["cost"], tokens=rec["tokens"] + r["tokens"])
    rec.update(ok=not errs, errors=errs, text=r["text"], call_failed=not r["ok"])
    if not errs and W:
        tmp = os.path.join(W, compact_tsv.TSV_NAME + ".tmp")
        open(tmp, "w", encoding="utf-8").write(to_tsv(check(r["text"], tid, P, zooms)[1]))
        os.replace(tmp, os.path.join(W, compact_tsv.TSV_NAME))
    return rec


def read_issue(tid, P, W, zooms, model=MODEL, effort=EFFORT, cmd="claude", engine="claude", skip=None):
    """read_single, or with MARKET_PAGE_SKIP=1 (page_skip.py, notes/page_skip.md) a two-stage read: the page the
    Haiku screen called local, alone; the other pages only if that reading has no local report with at least
    page_skip.MIN_PRODUCTS products. The record gains "page_skip": {"first", "skipped", "second_call"}."""
    if not (page_skip.ENABLED if skip is None else skip) or not W:
        return read_single(tid, P, W, zooms, model, effort, cmd, engine)
    try:
        reg = json.load(open(os.path.join(W, "regions.json"), encoding="utf-8"))
    except Exception:
        reg = {}
    first = page_skip.first_page(zooms, reg)
    if first is None:
        return read_single(tid, P, W, zooms, model, effort, cmd, engine)
    z1 = [z for z in zooms if z["page_seq"] == first]
    z2 = [z for z in zooms if z["page_seq"] != first]
    r1 = read_single(tid, P, W, z1, model, effort, cmd, engine)
    if not r1["ok"]:        # the first page alone failed: read the issue whole, as without the setting
        r = read_single(tid, P, W, zooms, model, effort, cmd, engine)
        return {**r, "cost": r["cost"] + r1["cost"], "tokens": r["tokens"] + r1["tokens"],
                "page_skip": {"first": first, "skipped": [], "second_call": False, "fallback": "whole issue"}}
    d1 = check(r1["text"], tid, P, r1["zooms"])[1]
    lccn = tid.split("_")[1]
    skipped = sorted({z["page_seq"] for z in z2})
    if page_skip.definitely_local(d1, lccn):
        d1["notes"] = "; ".join(x for x in (d1.get("notes"), f"page skip: page {first} read first; pages "
                                f"{', '.join(map(str, skipped))} not read (local report on page {first})") if x)
        _write_reading(W, d1, r1["zooms"])
        return {**r1, "page_skip": {"first": first, "skipped": skipped, "second_call": False}}
    r2 = read_single(tid, P, W, z2, model, effort, cmd, engine)
    rec = {**r2, "cost": r2["cost"] + r1["cost"], "tokens": r2["tokens"] + r1["tokens"],
           "retried": r1["retried"] or r2["retried"], "enlarged": r1["enlarged"] + r2["enlarged"],
           "zooms": r1["zooms"] + r2["zooms"], "page_skip": {"first": first, "skipped": [], "second_call": True}}
    if r2["ok"]:
        d = page_skip.merge_readings(d1, check(r2["text"], tid, P, r2["zooms"])[1])
        _write_reading(W, d, rec["zooms"])
    return rec


def _write_reading(W, d, zooms):
    """W/issue.tsv from a parsed reading, and W/zooms.json = the images actually shown (feeder.py finish repairs page
    numbers against it)"""
    tmp = os.path.join(W, compact_tsv.TSV_NAME + ".tmp")
    open(tmp, "w", encoding="utf-8").write(to_tsv(d))
    os.replace(tmp, os.path.join(W, compact_tsv.TSV_NAME))
    try:
        json.dump(zooms, open(os.path.join(W, "zooms.json"), "w", encoding="utf-8"), indent=1)
    except Exception:
        pass


def read_lean(it, model=LEAN_MODEL, effort=EFFORT, cmd="claude", fix=None, timeout=1800, engine="claude",
              codex_args=None):
    """the lean (agent) reader for one handed-out issue: Claude: Opus with the compact prompt (it writes W/issue.tsv
    and may fetch more zooms); Codex: `codex exec` with the agent lane's sandbox and the JSON prompt the Codex agent
    lanes used (it writes out/issue.json). Without pre-fetched images: the old prompt (out/issue.json)."""
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    if it.get("zooms"):
        p = pz.reader_prompt(tid, P, W, it["zooms"], reply=False, out="json" if engine == "codex" else "tsv")
    else:
        p = (f"Transcribe the market prices in one newspaper issue. Read {ROOT}/work/types/market_local.md, section "
             f"\"Worker rules\", and follow it exactly. Params: {P}. Regions: {W}/regions.json. Work dir: {W}. Write "
             f"{W}/out/issue.json (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, "
             f"`issue` and `screen`).")
    if fix:
        p += "\nAn earlier reading of this issue failed the format check:\n" + fix + "\nWrite a correct file."
    p += "\nThen stop with a one-line summary. Run no other commands."
    if engine == "codex":
        extra = codex_args.split() if codex_args else CODEX_AGENT_ARGS + [
            "--add-dir", str(Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue"))))]
        argv = [cmd, "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"', "--skip-git-repo-check",
                "--json", *extra, "--", p]
        try:
            out = subprocess.run(argv, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=timeout).stdout
        except (subprocess.TimeoutExpired, OSError):
            out = ""
        text, tok, err, done = _codex_events(out)
        return dict(text=text, ok=done and not err, cost=0, tokens=tok, error=err)
    argv = [cmd, "-p", p, "--system-prompt", LEAN_SYS, "--tools", "Read,Write,Bash", "--setting-sources", "",
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--permission-mode",
            "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--model", model,
            "--effort", effort, "--output-format", "stream-json", "--verbose"]
    try:
        out = subprocess.run(argv, cwd=ROOT, env=_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        out = ""
    return _stream(out)


# ---------------------------------------------------------------- the lane loop
def _slug(who):
    return re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") or "anon"


def handed(who, tid):
    f = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / _slug(who) / "state.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))["handed"].get(tid)
    except Exception:
        return None


def feeder(*args, timeout=600):
    p = subprocess.run([PY, str(FEEDER), *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


HEALTH_FAILS = int(os.environ.get("CODEX_SINGLE_MAX_FAILS", "3"))


def health_file():
    return Path(os.environ.get("LANES_LOG_DIR", str(ROOT / "work" / "lanes"))) / "codex-single-health.json"


def record_health(failed, error=None):
    """Codex: count issues in a row whose single-shot call failed (no reply: an error, a crash, a changed CLI) on this
    machine; at HEALTH_FAILS, mark single-shot disabled (lanes.py then starts the Codex agent lane for a while, so a
    single-shot bug cannot stall every Codex volunteer). A good call resets the count. Returns True when it disabled."""
    f = health_file()
    try:
        h = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        h = {}
    if not failed:
        if not h.get("fails"):
            return False
        h = {"fails": 0, "disabled_at": h.get("disabled_at")}
    else:
        h["fails"] = int(h.get("fails") or 0) + 1
        h["last_error"] = (error or "no reply")[:200]
    hit = failed and h["fails"] >= HEALTH_FAILS
    if hit:
        h["disabled_at"] = time.time()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(h), encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass
    return hit


def one_issue(a, it):
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    engine = getattr(a, "engine", "claude") or "claude"
    lean_model = getattr(a, "lean_model", None) or (a.model if engine == "codex" else LEAN_MODEL)
    codex_args = getattr(a, "codex_args", None)
    lean = tid.endswith("_R") or not it.get("zooms")
    tok, how = 0, "lean (check reading)" if tid.endswith("_R") else "lean (no images pre-fetched)"
    if not lean:
        r = read_issue(tid, P, W, it["zooms"], a.model, a.effort, a.cmd, engine)
        tok = r["tokens"]
        ps = r.get("page_skip")
        how = (f"single {a.model}" + (f" page-skip(first {ps['first']}, skipped {ps['skipped'] or 'none'}"
                                      f"{', 2 calls' if ps.get('second_call') else ''})" if ps else "") + (" + retry" if r["retried"] else "") + (f" + enlarged" if r["enlarged"] else "")
               + (f" ${r['cost']:.4f}" if engine == "claude" else f" {r['tokens']} tokens"))
        if engine == "codex" and record_health(r.get("call_failed"), (r.get("errors") or [None])[0]):
            log(f"single-shot codex calls failed on {HEALTH_FAILS} issues in a row ({r['errors'][0]}): Codex lanes use "
                f"the agent reader for a while (scripts/lanes.py single_disabled); this lane stops after this issue")
            a.issues = 0
        if not r["ok"]:
            log(f"{tid}: single-shot reply invalid after the retry ({'; '.join(r['errors'][:3])}): "
                f"{lean_model} lean reads it")
            lean = True
            how += " -> lean"
    if lean:
        try:
            os.remove(os.path.join(W, compact_tsv.TSV_NAME))
        except OSError:
            pass
        r = read_lean(it, lean_model, a.effort, a.cmd, engine=engine, codex_args=codex_args)
        tok += r["tokens"]
    rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok))
    if "FIX NEEDED" in out:
        try:
            os.remove(os.path.join(W, compact_tsv.TSV_NAME))     # the lean reader writes its own file
        except OSError:
            pass
        r = read_lean(it, lean_model, a.effort, a.cmd, fix=out[-1500:], engine=engine, codex_args=codex_args)
        tok += r["tokens"]
        rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok))
    log(f"{tid}: {how}; " + (out.strip().splitlines() or ["?"])[-1])


def lane(a):
    n = 0
    while n < a.issues:
        n += 1
        rc, out = feeder("next", "--who", a.who, "--one", "--wait", "240", "--brief", "--tsv")
        m = re.search(r"^START (\S+)", out, re.M)
        if not m:
            log((out.strip().splitlines() or ["no answer from the feeder"])[-1])
            return
        it = handed(a.who, m.group(1))
        if not it:
            log(f"{m.group(1)}: not in the feeder's handed-out list; stopping")
            return
        one_issue(a, it)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd_", required=True)
    l = sp.add_parser("lane")
    l.add_argument("--who", required=True)
    l.add_argument("--engine", choices=["claude", "codex"], default="claude")
    l.add_argument("--issues", type=int, default=6)
    l.add_argument("--model", default=None, help="default: sonnet (claude), gpt-6.1-terra (codex)")
    l.add_argument("--lean-model", default=None, help="the fallback reader's model; default: opus (claude), the "
                   "--model (codex: the model named in --who)")
    l.add_argument("--effort", default=None, help="default: medium (claude), xhigh (codex)")
    l.add_argument("--cmd", default=None, help="the claude or codex command (default: the engine's name)")
    l.add_argument("--codex-args", default=None, help="Codex: replace the lean fallback's sandbox flags")
    p = sp.add_parser("prompt")
    p.add_argument("params"); p.add_argument("workdir")
    p.add_argument("--engine", choices=["claude", "codex"], default="claude")
    a = ap.parse_args()
    if a.cmd_ == "lane":
        cx = a.engine == "codex"
        a.model = a.model or (CODEX_MODEL if cx else MODEL)
        a.effort = a.effort or (CODEX_EFFORT if cx else EFFORT)
        a.lean_model = a.lean_model or (a.model if cx else LEAN_MODEL)
        a.cmd = a.cmd or a.engine
        lane(a)
    else:
        z = json.load(open(os.path.join(a.workdir, "zooms.json"), encoding="utf-8"))
        tid = json.load(open(a.params, encoding="utf-8"))["task_id"]
        print(codex_prompt(tid, a.params, z) if a.engine == "codex" else head(tid, a.params, z) + "\n" + TAIL)


if __name__ == "__main__":
    main()
