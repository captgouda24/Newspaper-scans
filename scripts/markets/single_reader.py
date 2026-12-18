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
  - check readings (task ids ending in _R that clear or measure another reading: checks/ issues and accuracy
    replicates; params "reread": "check") are read by the Opus lean reader (the agent lane: it can fetch more zooms),
    as before (Codex: its agent reader, as before);
  - rescue re-reads (_R of a first reading that failed or came back empty: data/markets/rescreen/
    requeue_failed_screen.txt and reopen.json; or of a single-shot reading made with the old crops:
    requeue_crop*.txt; params "reread": "rescue", owner 2026-12-09) are read like first
    readings, by the single shot (Sonnet; Codex: its single shot);
  - an issue whose zooms could not be pre-fetched, or whose reply is still invalid after the retry, goes to the Opus
    lean reader too.

  python3 scripts/markets/single_reader.py lane --who NAME [--issues 6] [--model sonnet] [--effort medium] [--cmd claude]
  python3 scripts/markets/single_reader.py lane --engine codex --who "NAME (GPT-6.1 Terra, xhigh)" --model gpt-6.1-terra --effort xhigh
      (started by scripts/lanes.py; reads up to --issues issues, stops at WAIT / FULL / FINISHED)
  python3 scripts/markets/single_reader.py prompt PARAMS.json WORKDIR      print the single-shot prompt text (no images)
"""
import argparse, base64, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compact_tsv  # noqa: E402
import reader_auth  # noqa: E402  login failures of the reader CLI (not counted as reader failures)
import prefetch_zooms as pz  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rail_dates"))
import rail_tasks  # noqa: E402  rail_town / rail_segment tasks the feeder hands out among the issues (rail_one)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "maps"))
import bluebook_tasks  # noqa: E402  bluebook_routes: road-guide pages, the feeder's fallback work (rail_one)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stat_tables"))
import table_tasks  # noqa: E402  stat_table / news_items: printed-table and GDJ news pages, fallback work (rail_one)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "coops"))
import coop_tasks  # noqa: E402  coop_cards: NARA T947 co-op record cards, fallback work (rail_one)
SIDE = {**{t: rail_tasks for t in rail_tasks.RAIL_TYPES}, **{t: bluebook_tasks for t in bluebook_tasks.TYPES},
        **{t: table_tasks for t in table_tasks.TYPES}, **{t: coop_tasks for t in coop_tasks.TYPES}}


def pages_conf(ttype=None):
    """(model, effort) for Claude page tasks (bluebook_routes, coop_cards, stat_table, news_items): scripts/reader_settings.json
    claude.pages_model / pages_effort (per type: pages_by_type.<type>.model / effort), else sonnet / medium"""
    try:
        c = json.load(open(ROOT / "scripts" / "reader_settings.json", encoding="utf-8")).get("claude") or {}
    except (OSError, ValueError):
        c = {}
    t = (c.get("pages_by_type") or {}).get(ttype) or {}
    return t.get("model") or c.get("pages_model") or "sonnet", t.get("effort") or c.get("pages_effort") or "medium"


def codex_conf(who=None):
    """(model, effort) of a Codex reader: the model and setting its --who names ("Jane (GPT-6.1 Terra, xhigh)", as
    lanes.py labels it: self_update.who_label), else scripts/reader_settings.json codex, else the built-in default"""
    m = re.search(r"\(([^)]*)\)", who or "")
    if m and "," in m.group(1):
        mod, eff = [x.strip() for x in m.group(1).split(",", 1)]
        if mod and eff:
            return "-".join(mod.lower().split()), eff.lower()
    try:
        c = json.load(open(ROOT / "scripts" / "reader_settings.json", encoding="utf-8")).get("codex") or {}
    except (OSError, ValueError):
        c = {}
    return c.get("model") or CODEX_MODEL, c.get("effort") or CODEX_EFFORT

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


# Prompt caching of the single-shot call (notes/cost_map.md, 2026-12-09). The CLI puts its only cache marker at the end
# of the message, after the images, so every issue wrote its whole message to the cache at 1.25x the input price and
# no issue ever read another's. Now the fixed rules block (the first text block, identical for every issue) carries
# its own cache_control marker, so each call after the first in 5 minutes reads it at 0.1x. CACHE_MODE:
#   "rules"   (default) the rules marker only: DISABLE_PROMPT_CACHING=1 stops the CLI's own end-of-message marker, so
#             the images and the issue's text are sent at 1x instead of being written at 1.25x; a retry or MORE
#             re-read then pays its images again at 1x (about 8% of issues).
#   "force5m" the rules marker plus the CLI's end-of-message 5-minute write (FORCE_PROMPT_CACHING_5M=1), as before:
#             a retry reads the earlier message at 0.1x, every first call writes it at 1.25x.
CACHE_MODE = os.environ.get("SINGLE_CACHE_MODE", "rules")


def _env(lean=False):
    """the CLI's environment: the lean (agent) reader re-sends its context every turn and keeps the 5-minute cache"""
    e = dict(os.environ)
    if lean or CACHE_MODE != "rules":
        e.pop("DISABLE_PROMPT_CACHING", None)
        e["FORCE_PROMPT_CACHING_5M"] = "1"
    else:
        e.pop("FORCE_PROMPT_CACHING_5M", None)      # lanes.py sets it for every lane
        e["DISABLE_PROMPT_CACHING"] = "1"
    return e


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


def rules_text():
    """the fixed start of every single-shot prompt (rules and output format), cached across issues"""
    return pz.RULES_BASE + "\n" + SPEC_REPLY


def content(tid, P, zooms):
    """the user message: the rules block (with its own cache marker), the issue block, then each image. The model sees
    the same text as head() + images: the rules block ends where the issue block ("\n\nISSUE ...") begins."""
    h, fixed = head(tid, P, zooms), rules_text()
    assert h.startswith(fixed)
    c = [{"type": "text", "text": fixed, "cache_control": {"type": "ephemeral"}}, {"type": "text", "text": h[len(fixed):]}]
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
        if compact_tsv.is_securities(r):
            if r["rows"]:
                errs.append(f"{w}: an S (securities) table gets no rows; if it holds farm produce or other commodity "
                            f"prices, it is an M report")
            continue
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
        out.append("\t".join(["R", str(r["page_seq"]), " ".join(f"{v:g}" for v in r["bbox"]), compact_tsv.kind_letter(r),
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
def _stream(out, err_text=""):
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
    use = usage_of(u)
    tok = use["in"] + use["out"] + use["cache_read"] + use["cache_write"]
    error = (res or {}).get("result") if res and res.get("is_error") else None
    if not res and (err_text or "").strip():      # no result event: the CLI failed before the call (e.g. not logged in)
        error = (err_text.strip().splitlines() or [""])[-1][:300]
    auth = reader_auth.is_auth_error(error) or (not res and reader_auth.is_auth_error(err_text))
    why0 = None
    if not tok:
        why0 = ("no result event from the CLI" if not res else "the CLI's result carried no usage" if not u
                else "the CLI reported 0 tokens")
    return dict(text=text, ok=bool(res) and not res.get("is_error"), cost=(res or {}).get("total_cost_usd") or 0,
                tokens=tok, error=error, auth=bool(auth) and not (res and not res.get("is_error")), usage=use,
                calls=(res.get("num_turns") or 1) if res else 0, why0=why0)


USAGE_KEYS = ("in", "cache_read", "cache_write", "out", "think")


def usage_of(u):
    """the usage split of one result event: input (uncached), cache read, cache write, output (thinking included), thinking"""
    u = u or {}
    return {"in": u.get("input_tokens") or 0, "cache_read": u.get("cache_read_input_tokens") or 0,
            "cache_write": u.get("cache_creation_input_tokens") or 0, "out": u.get("output_tokens") or 0,
            "think": (u.get("output_tokens_details") or {}).get("thinking_tokens") or 0}


def add_usage(*rs):
    """the summed usage of several call records (each may lack it)"""
    return {k: sum(((r or {}).get("usage") or {}).get(k) or 0 for r in rs) for k in USAGE_KEYS}


def usage_note(use, calls=None, cost=None):
    """the usage part of the finish notes: measured, so cost maps need not infer it"""
    s = " ".join(f"{k}={(use or {}).get(k) or 0}" for k in USAGE_KEYS)
    return s + (f" calls={calls}" if calls is not None else "") + (f" cost=${cost:.4f}" if cost else "")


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
            r2 = _stream(p.stdout, p.stderr)
        except subprocess.TimeoutExpired:
            r2 = dict(text="", ok=False, cost=0, tokens=0, error="timeout", why0="the call timed out")
        except OSError as e:
            r2 = dict(text="", ok=False, cost=0, tokens=0, error=f"cannot run {cmd}: {e}", why0="the CLI did not start")
        r = {**r2, "cost": r2["cost"] + r.get("cost", 0), "tokens": r2["tokens"] + r.get("tokens", 0),
             "usage": add_usage(r, r2), "calls": (r.get("calls") or 0) + (r2.get("calls") or 0)}
        if r2["ok"] or r2.get("auth"):      # a dead login fails again at once: no retry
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


def _codex_usage(out):
    """the usage split of `codex exec --json` events (input includes cached input: in = input - cached)"""
    use = dict.fromkeys(USAGE_KEYS, 0)
    for line in (out or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "turn.completed":
            u = e.get("usage") or {}
            c = u.get("cached_input_tokens") or 0
            use["in"] += max(0, (u.get("input_tokens") or 0) - c)
            use["cache_read"] += c
            use["out"] += u.get("output_tokens") or 0
            use["think"] += u.get("reasoning_output_tokens") or 0
    return use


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
                auth = not ok and (reader_auth.is_auth_error(err) or reader_auth.is_auth_error(p.stderr))
                if auth and not reader_auth.is_auth_error(err):
                    err = next(l.strip() for l in (p.stderr or "").splitlines() if reader_auth.is_auth_error(l))[:300]
                r2 = dict(text=text, ok=ok, cost=0, tokens=tok, error=None if ok else (err or "no reply"), auth=auth,
                          usage=_codex_usage(p.stdout), calls=1 if done else 0,
                          why0=None if tok else ("no turn.completed event" if not done else "codex reported 0 tokens"))
            except subprocess.TimeoutExpired:
                r2 = dict(text="", ok=False, cost=0, tokens=0, error="timeout", why0="the call timed out")
            except OSError as e:
                r2 = dict(text="", ok=False, cost=0, tokens=0, error=f"cannot run {cmd}: {e}", why0="codex did not start")
        r = {**r2, "tokens": r2["tokens"] + r.get("tokens", 0), "usage": add_usage(r, r2),
             "calls": (r.get("calls") or 0) + (r2.get("calls") or 0)}
        if r2["ok"] or r2.get("auth"):      # a dead login fails again at once: no retry
            break
    return r


def ask(tid, P, zooms, model, effort, cmd, engine="claude", extra=None):
    """one single-shot call for an issue (extra: text added after the images, e.g. the retry)"""
    if engine == "codex":
        t = codex_prompt(tid, P, zooms) + ("\n\n" + extra if extra else "")
        return codex_call(t, [z["path"] for z in zooms], model, effort, cmd)
    c = content(tid, P, zooms) + ([{"type": "text", "text": extra}] if extra else [])
    return single_call(c, model, effort, cmd)


MORE_ROUNDS = 2       # re-reads with enlarged zooms per issue: a second one when the re-read still says a report is
# cut off (Alma 1889: in 2 of 5 gold runs the one enlargement was not enough; notes/crop_headnote_fix.md)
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
    an image (MORE, or a report it says is cut off at a zoom's edge) is read again with that zoom enlarged (up to
    MORE_ROUNDS times, while the re-read still asks); then
    one retry on an invalid reply. On success writes W/issue.tsv. Returns a record (with "zooms": the images finally
    shown)."""
    r = ask(tid, P, zooms, model, effort, cmd, engine)
    calls = [r]
    if r.get("auth"):          # the CLI's login is dead: no MORE re-read, no retry
        return dict(cost=r["cost"], tokens=r["tokens"], retried=False, first_errors=[r.get("error")], enlarged=0,
                    zooms=zooms, ok=False, errors=[r.get("error") or "login failed"], text="", call_failed=True,
                    auth=True, usage=add_usage(r), calls=r.get("calls") or 0, why0=r.get("why0"))
    enlarged = rounds = 0
    while rounds < MORE_ROUNDS:
        want = more_requests(r["text"], tid, zooms) if r["ok"] and W else {}
        z2 = enlarge(zooms, want, P, W) if want else None
        if not z2 or [z["box"] for z in z2] == [z["box"] for z in zooms]:
            break                      # nothing asked, a fetch failed, or the zooms cannot grow (page edge)
        cost, tokens = r["cost"], r["tokens"]
        zooms, enlarged, rounds = z2, enlarged + len(want), rounds + 1
        r = ask(tid, P, zooms, model, effort, cmd, engine)
        calls.append(r)
        r = {**r, "cost": r["cost"] + cost, "tokens": r["tokens"] + tokens}
    errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
    rec = dict(cost=r["cost"], tokens=r["tokens"], retried=False, first_errors=errs, enlarged=enlarged, zooms=zooms,
               more_rounds=rounds)
    if errs and r["ok"]:
        r = ask(tid, P, zooms, model, effort, cmd, engine,
                "Your earlier reply:\n----\n" + (r["text"] or "").strip() + "\n----\n" +
                RETRY.format(errs="\n".join("- " + e for e in errs[:20])))
        calls.append(r)
        errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
        rec["auth"] = bool(r.get("auth"))
        rec.update(retried=True, cost=rec["cost"] + r["cost"], tokens=rec["tokens"] + r["tokens"])
    rec.update(ok=not errs, errors=errs, text=r["text"], call_failed=not r["ok"], usage=add_usage(*calls),
               calls=sum(c.get("calls") or 0 for c in calls), why0=next((c.get("why0") for c in calls if c.get("why0")), None))
    if not errs and W:
        tmp = os.path.join(W, compact_tsv.TSV_NAME + ".tmp")
        open(tmp, "w", encoding="utf-8").write(to_tsv(check(r["text"], tid, P, zooms)[1]))
        os.replace(tmp, os.path.join(W, compact_tsv.TSV_NAME))
    return rec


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
            proc = subprocess.run(argv, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout)
            out, errout = proc.stdout, proc.stderr
        except (subprocess.TimeoutExpired, OSError):
            out, errout = "", ""
        text, tok, err, done = _codex_events(out)
        ok = done and not err
        auth = not ok and (reader_auth.is_auth_error(err) or reader_auth.is_auth_error(errout))
        return dict(text=text, ok=ok, cost=0, tokens=tok, error=err, auth=auth, usage=_codex_usage(out),
                    calls=sum(1 for l in out.splitlines() if '"turn.completed"' in l),
                    why0=None if tok else ("no turn.completed event (timeout or crash)" if not done else "0 tokens"))
    argv = [cmd, "-p", p, "--system-prompt", LEAN_SYS, "--tools", "Read,Write,Bash", "--setting-sources", "",
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--permission-mode",
            "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--model", model,
            "--effort", effort, "--output-format", "stream-json", "--verbose"]
    try:
        proc = subprocess.run(argv, cwd=ROOT, env=_env(lean=True), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out, errout = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        # killed at the timeout: the turns it made are not reported (no result event); its file may be written
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        errout = "timeout"
    r = _stream(out, errout)
    if errout == "timeout" and not r["tokens"]:
        r["why0"] = f"the lean reader was stopped at the {timeout} s timeout before its result"
    return r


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
    if failed and reader_auth.is_auth_error(error):
        return False          # a dead login: the agent lane would fail too (one_issue stops on it before this)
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


def login_failed(a, engine, tid, error):
    """The reader CLI's login is dead (token could not be refreshed, sign in again, invalid API key): every further
    call fails the same way, so this is no reader failure (not counted toward the agent-lane fallback) and no issue
    is read. Leave the marker lanes.py watches (it stops every lane), release this issue and every other unread
    claimed issue at once, and print the one command to sign in again."""
    reader_auth.mark_expired(engine, error)
    log(f"{tid}: the {engine} command's login failed ({(error or '?')[:200]}): no more issues are read; releasing "
        "every unread claimed issue")
    try:
        rc, out = feeder("release-left", "--who", a.who, "--why", f"{engine} login expired")
        log((out.strip().splitlines() or ["?"])[-1])
    except Exception as e:      # lanes.py releases them again when it stops
        log(f"release failed ({e!r}); lanes.py releases them when it stops")
    log(reader_auth.expired_line(engine, os.environ.get("LANES_RESTART_CMD") or reader_auth.restart_command()))
    a.issues = 0


def issue_notes(how, recs, tok):
    """the reader's part of `finish --notes`: the path taken, the measured usage split, and why tokens are 0 if they
    are (2026-12-09: cost maps had to infer all three from token totals)"""
    recs = [r for r in recs if r]
    cost = sum(r.get("cost") or 0 for r in recs)
    n = f"path={how}; usage {usage_note(add_usage(*recs), sum(r.get('calls') or 0 for r in recs), cost)}"
    if not tok:
        why = next((r.get("why0") for r in recs if r.get("why0")), None) or "no call reported usage"
        err = next((r.get("error") or (r.get("errors") or [None])[0] for r in recs
                    if r.get("error") or r.get("errors")), None)
        n += f"; tokens=0 ({why}" + (f": {str(err)[:120]}" if err else "") + ")"
    return n


RESCREEN = ROOT / "data" / "markets" / "rescreen"
_RESCUE = {}


def rescue_ids():
    """Issues whose second reading is a rescue re-read (the lists queue.py reopened_hits offers as <id>_R)."""
    if "s" not in _RESCUE:
        ids = set()
        # the first field of each line; requeue_crop*.txt: single-shot readings made with the old crops
        for f in ("requeue_failed_screen.txt", "requeue_crop.txt", "requeue_crop_edge.txt",
                  "requeue_kansas_unscreened.txt"):      # also queue.py REQUEUE_UNSCREENED
            try:
                ids |= {l.split()[0] for l in (RESCREEN / f).read_text(encoding="utf-8").splitlines()
                        if l.strip() and not l.lstrip().startswith("#")}
            except OSError:
                pass
        try:
            ro = json.loads((RESCREEN / "reopen.json").read_text(encoding="utf-8"))
            ids |= {t for v in ro.values() for t in v.get("issues") or []}
        except (OSError, ValueError, AttributeError):
            pass
        _RESCUE["s"] = ids
    return _RESCUE["s"]


def reread_kind(tid, params_file=None):
    """None for a first reading; for <id>_R: "check" (Opus lean reader) or "rescue" (single shot). From the claim's
    params ("reread", stamped by queue.py reread_kind); else (params from before that field) from the rescue lists,
    with checks/ in the queue worktree winning, as in queue.py."""
    if not tid.endswith("_R"):
        return None
    try:
        k = json.load(open(params_file, encoding="utf-8")).get("reread") if params_file else None
    except (OSError, ValueError, AttributeError):
        k = None
    if k in ("check", "rescue"):
        return k
    base = tid[:-2]
    for wt in (os.environ.get("QUEUE_WORKTREE"), Path.home() / ".newspaper-queue", ROOT / "work" / ".newspaper-queue"):
        if wt and os.path.exists(os.path.join(wt, "checks", base)):
            return "check"
    return "rescue" if base in rescue_ids() else "check"


RAIL_SYS = ("You are a careful reader of historical railroad reference books. Reply with the JSON object only, in the "
            "exact format the user gives. Never ask questions.")


def rail_content(Pd, images, m=rail_tasks):
    """a side task's single-shot message: the fixed rules (cached), the task block, each image with its number (and
    its label, for modules that give one: bluebook_tasks.image_labels)"""
    c = [{"type": "text", "text": m.rules(Pd["type"]), "cache_control": {"type": "ephemeral"}},
         {"type": "text", "text": "\n\n" + m.task_block(Pd, images)}]
    labels = m.image_labels(images) if hasattr(m, "image_labels") else [None] * len(images)
    for z, lab in zip(images, labels):
        c += [{"type": "text", "text": f"image {z['image']}" + (f": {lab}" if lab else "")},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(open(z["path"], "rb").read()).decode()}}]
    c.append({"type": "text", "text": "Look at every image, then reply with the JSON object only."})
    return c


def side_text(Pd, images, m=rail_tasks):
    """a side task's single-shot prompt as text, for `codex exec` (its images are attached with -i, in this order)"""
    return (m.rules(Pd["type"]) + "\n\n" + m.task_block(Pd, images, "attached to this message") +
            "\nLook at every image, then reply with the reply format above only. Do not use tools or run commands: "
            "everything you need is in this message and its images.")


def side_call(engine, Pd, images, m, model, effort, cmd, extra=None):
    """one single-shot call for a side task: `claude -p` (content blocks) or `codex exec` (text + -i images)"""
    if engine == "codex":
        return codex_call(side_text(Pd, images, m) + ("\n\n" + extra if extra else ""), [z["path"] for z in images],
                          model, effort, cmd)
    c = rail_content(Pd, images, m)
    return single_call(c + ([{"type": "text", "text": extra}] if extra else []), model, effort, cmd)


def side_read(engine, Pd, images, m, model, effort, cmd):
    """read a side task single-shot; an invalid reply is sent back once with the problems. Returns (reply object or
    None, errors, [call records])"""
    r = side_call(engine, Pd, images, m, model, effort, cmd)
    recs, d, errs = [r], None, ["no reply"]
    for attempt in (1, 2):
        if r.get("auth"):
            return None, [r.get("error") or "login failed"], recs
        try:
            d = m.parse_reply(r["text"]) if r["ok"] else None
            errs = m.validate(Pd, d) if d is not None else [r.get("error") or "no reply"]
        except ValueError as e:
            d, errs = None, [f"not valid: {e}"]
        if not errs or attempt == 2 or not r["ok"]:
            break
        r = side_call(engine, Pd, images, m, model, effort, cmd,
                      "Your earlier reply:\n----\n" + (r["text"] or "").strip() + "\n----\nIt failed the format "
                      "check:\n" + "\n".join("- " + e for e in errs[:20]) + "\nReply again with the COMPLETE "
                      "corrected reply only, in the same format.")
        recs.append(r)
    if errs and d is not None and hasattr(m, "salvage"):
        d2 = m.salvage(Pd, d, errs)     # bluebook_tasks.salvage: keep a reading whose only fault is a route total
        if d2 is not None:
            d, errs = d2, []
    return (d if not errs else None), errs, recs


def rail_one(a, it):
    """A side task (rail_town / rail_segment, work/types/rail_town.md; the fallback page types bluebook_routes,
    stat_table, news_items): ONE call with every image, the reply checked (the module's validate) and sent back once
    with the problems; then `feeder.py finish`. Still invalid, or no reply: nothing is written, and finish releases
    the task for another reader. Claude reads every side type; Codex (`codex exec` with the images attached, the
    lane's model and setting) only the fallback page types, which the feeder claims for it once that model passed the
    type's calibration (feeder.py claim_fallback)."""
    tid, W = it["task_id"], it["workdir"]
    m = SIDE.get(it.get("kind"), rail_tasks)
    Pd = m.load_params(it["params_file"])
    engine = getattr(a, "engine", "claude") or "claude"
    if engine == "codex":
        model, effort = a.model, a.effort
    else:
        model, effort = (a.model, a.effort) if m is rail_tasks else pages_conf(it.get("kind"))
    recs, ok = [], False
    if engine == "claude" or m is not rail_tasks:
        d, errs, recs = side_read(engine, Pd, it["zooms"], m, model, effort, a.cmd)
        if recs and recs[-1].get("auth"):
            return login_failed(a, engine, tid, recs[-1].get("error"))
        if d is not None:
            m.write(W, Pd, d)
            ok = True
    tok = sum(x.get("tokens") or 0 for x in recs)
    how = f"{'rail' if m is rail_tasks else it.get('kind')} single {model}" + (" + retry" if len(recs) > 1 else "") + ("" if ok else " (invalid: released)")
    rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok), "--notes", issue_notes(how, recs, tok))
    log(f"{tid}: {how} " + (f"${sum(x.get('cost') or 0 for x in recs):.4f}" if engine == "claude" else f"{tok} tokens")
        + "; " + (out.strip().splitlines() or ["?"])[-1])


def one_issue(a, it):
    if it.get("kind") in SIDE:
        return rail_one(a, it)
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    engine = getattr(a, "engine", "claude") or "claude"
    lean_model = getattr(a, "lean_model", None) or (a.model if engine == "codex" else LEAN_MODEL)
    codex_args = getattr(a, "codex_args", None)
    kind = reread_kind(tid, P)
    lean = kind == "check" or not it.get("zooms")
    tok, how = 0, "lean (check reading)" if kind == "check" else "lean (no images pre-fetched)"
    recs = []
    if not lean:
        r = read_single(tid, P, W, it["zooms"], a.model, a.effort, a.cmd, engine)
        recs.append(r)
        if r.get("auth"):
            return login_failed(a, engine, tid, (r.get("errors") or [None])[0])
        tok = r["tokens"]
        how = (("rescue re-read: " if kind == "rescue" else "") + f"single {a.model}"
               + (" + retry" if r["retried"] else "") + (f" + enlarged" if r["enlarged"] else ""))
        if engine == "codex" and record_health(r.get("call_failed"), (r.get("errors") or [None])[0]):
            log(f"single-shot codex calls failed on {HEALTH_FAILS} issues in a row ({r['errors'][0]}): Codex lanes use "
                f"the agent reader for a while (scripts/lanes.py single_disabled); this lane stops after this issue")
            a.issues = 0
        if not r["ok"]:
            log(f"{tid}: single-shot reply invalid after the retry ({'; '.join(r['errors'][:3])}): "
                f"{lean_model} lean reads it")
            lean = True
            how += f" -> lean {lean_model}"
    elif engine == "claude":
        how += f" {lean_model}"
    if lean:
        try:
            os.remove(os.path.join(W, compact_tsv.TSV_NAME))
        except OSError:
            pass
        r = read_lean(it, lean_model, a.effort, a.cmd, engine=engine, codex_args=codex_args)
        recs.append(r)
        if r.get("auth"):
            return login_failed(a, engine, tid, r.get("error"))
        tok += r["tokens"]
    rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok), "--notes", issue_notes(how, recs, tok))
    if "FIX NEEDED" in out:
        try:
            os.remove(os.path.join(W, compact_tsv.TSV_NAME))     # the lean reader writes its own file
        except OSError:
            pass
        r = read_lean(it, lean_model, a.effort, a.cmd, fix=out[-1500:], engine=engine, codex_args=codex_args)
        recs.append(r)
        if r.get("auth"):
            return login_failed(a, engine, tid, r.get("error"))
        tok += r["tokens"]
        how += " + fix (lean)"
        rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok), "--notes", issue_notes(how, recs, tok))
    if "NO READING" in out:
        # every call failed and nothing was written: the feeder released the issue instead of submitting it as read
        # and empty. Calls failing like this (a usage limit, the network) fail again for the next issue: stop this
        # lane; lanes.py pauses when lanes keep exiting at once
        errs = "; ".join(str(r.get("error") or (r.get("errors") or [""])[0])[:120] for r in recs if r)
        log(f"{tid}: {how}; no reading ({errs or 'no error reported'}); released, this lane stops")
        a.issues = 0
        return
    log(f"{tid}: {how}" + (f" ${sum(r.get('cost') or 0 for r in recs):.4f}" if engine == "claude" else f" {tok} tokens")
        + "; " + (out.strip().splitlines() or ["?"])[-1])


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


def calibrate(a):
    """read every gold task of a side type (work/gold/<type>/params.json) single-shot, as a lane would, into a results
    folder, then `queue.py calibrate-score` (which records pass or fail for this --who on the queue branch; with
    --score-only the gold's scorer runs here and nothing is recorded). --engine codex reads with `codex exec` and the
    model and setting the --who names (a Codex lane's label). Returns the exit code."""
    m = SIDE[a.type]
    gold = ROOT / "work" / "gold" / a.type
    G = json.load(open(gold / "params.json", encoding="utf-8"))
    engine = getattr(a, "engine", "claude") or "claude"
    base = Path(getattr(a, "workdir", None) or ROOT / "work" / "queue-tasks" / f"CAL_{a.type}_{engine}")
    res = base / "results"
    if res.exists():
        shutil.rmtree(res)
    res.mkdir(parents=True, exist_ok=True)
    model, effort = codex_conf(a.who) if engine == "codex" else pages_conf(a.type)
    if getattr(a, "model", None):
        model = a.model
    if getattr(a, "effort", None):
        effort = a.effort
    cmd = a.cmd or engine
    for P in G["tasks"]:
        tid = P["task_id"]
        W = base / tid
        W.mkdir(parents=True, exist_ok=True)
        pf = W / "params.json"
        pf.write_text(json.dumps(P), encoding="utf-8")
        imgs = m.prepare(str(pf), str(W))
        d, errs, recs = side_read(engine, P, imgs, m, model, effort, cmd)
        print(f"{tid}: {engine} {model} {effort} {'valid' if not errs else 'INVALID: ' + '; '.join(errs[:3])}; "
              f"tokens {sum(r.get('tokens') or 0 for r in recs)}"
              + (f", ${sum(r.get('cost') or 0 for r in recs):.3f}" if engine == "claude" else ""), flush=True)
        if d is not None:
            m.write(str(W), P, d)
            (res / tid).mkdir(parents=True, exist_ok=True)
            for f in (W / "out").iterdir():
                shutil.copy(f, res / tid / f.name)
    if getattr(a, "score_only", False):
        sc = (gold / "score_cmd.txt").read_text().strip().format(gold=str(gold), results=str(res))
        q = subprocess.run(sc, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=900)
        print(q.stdout[-4000:], q.stderr[-1000:])
        return q.returncode
    q = subprocess.run([PY, str(ROOT / "scripts" / "queue.py"), "calibrate-score", "--who", a.who, "--type", a.type,
                        "--results", str(res)], cwd=ROOT, capture_output=True, text=True, timeout=900)
    print(q.stdout[-3000:], q.stderr[-1000:])
    return 0 if "CALIBRATION PASSED" in q.stdout else 1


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
    c = sp.add_parser("calibrate", help="read a side type's gold pages with this reader and record the score "
                                        "(queue.py calibrate-score); feeder.py runs it before the type's first claim")
    c.add_argument("--who", required=True)
    c.add_argument("--type", required=True, choices=sorted(set(SIDE) - set(rail_tasks.RAIL_TYPES)))
    c.add_argument("--engine", choices=["claude", "codex"], default="claude")
    c.add_argument("--cmd", default=None, help="the claude or codex command (default: the engine's name)")
    c.add_argument("--model", default=None, help="default: reader_settings.json (Claude: pages_model; Codex: the "
                   "model the --who names)")
    c.add_argument("--effort", default=None)
    c.add_argument("--workdir", default=None, help="where the gold pages and readings go (default work/queue-tasks/)")
    c.add_argument("--score-only", action="store_true", help="score here with the gold's scorer; record nothing")
    a = ap.parse_args()
    if a.cmd_ == "calibrate":
        sys.exit(calibrate(a))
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
