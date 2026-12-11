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

The API (--engine api, notes/api_lane.md): the SAME message (the cached rules block, the issue text, every zoom as a
base64 image) sent through the Anthropic Python SDK (`import anthropic`) instead of the `claude -p` CLI, so the
project's monthly Claude Platform API credits can read issues with the same prompts, validation, retry and MORE
re-read, and the outputs stay comparable. The CLI alias (sonnet) is mapped to the model id the CLI resolves it to
(api_models.ALIASES), and each call's cost is computed from the response's usage at API list prices and appended to the
spend ledger work/lanes/api_spend.jsonl (`single_reader.py spend` sums it). There is no Claude Code on the API, so no
lean (agent) reader: what would go to it (a check reading, an issue with no pre-fetched zooms, a reply still invalid
after the retry, FIX NEEDED) is released for a Claude Code lane (`feeder.py finish --why ...` prints NO READING) and the
lane goes on with the next issue. A dead credential (401/403) or exhausted credits (the 400 "credit balance is too low")
stops every lane as a CLI login failure does.

  python3 scripts/markets/single_reader.py lane --who NAME [--issues 6] [--model sonnet] [--effort medium] [--cmd claude]
  python3 scripts/markets/single_reader.py lane --engine codex --who "NAME (GPT-6.1 Terra, xhigh)" --model gpt-6.1-terra --effort xhigh
  python3 scripts/markets/single_reader.py lane --engine api --who "NAME (Claude Sonnet 5 API, medium)" --model sonnet --effort medium
      (started by scripts/lanes.py; reads up to --issues issues, stops at WAIT / FULL / FINISHED)
  python3 scripts/markets/single_reader.py prompt PARAMS.json WORKDIR      print the single-shot prompt text (no images)
  python3 scripts/markets/single_reader.py spend [--since YYYY-MM-DD]      API spend (USD, calls, issues) since the date
  python3 scripts/markets/single_reader.py api-test                        one tiny real API call (Haiku): credentials OK?
"""
import argparse, base64, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compact_tsv  # noqa: E402
import reader_auth  # noqa: E402  login failures of the reader CLI (not counted as reader failures)
import prefetch_zooms as pz  # noqa: E402
import api_models as am  # noqa: E402  the API engine's model ids, prices, client and spend ledger (no SDK import here)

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
    """the usage split of one result event: input (uncached), cache read, cache write, output (thinking included), thinking
    (api_models.usage_split reads the CLI's usage dict and the SDK's usage object alike)"""
    return am.usage_split(u)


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


# ---------------------------------------------------------------- the API engine (notes/api_lane.md)
API_MAX_TOKENS = 16000        # the reply is a few hundred lines at most; 16k keeps a non-streaming call under the timeout
API_RATE_WAITS = 4            # 429s after the SDK's own retries: sleep the retry-after header this many times, then fail
API_RATE_CAP, API_RATE_DEFAULT = 120, 20   # (default 20 s: without a retry-after header a lane gives up within ~1.5 min)
API_TIMEOUT = 600             # one request; the SDK retries a hung connection once (max_retries=1): at most 2 x this
_CLIENT = {}                  # one client per lane process, made on the first call
API_WHO = {"who": None}       # the lane's --who, for the spend ledger (set by lane())


def api_client(timeout=API_TIMEOUT):
    if "c" not in _CLIENT:
        _CLIENT["c"] = am.make_client(timeout=timeout, max_retries=1)
    return _CLIENT["c"]


def api_request(c, model, effort):
    """the messages.create keyword arguments: the same system prompt and the same single user message as the CLI path;
    adaptive thinking with output_config.effort on models that take them (Sonnet 5: low/medium/high/xhigh/max), neither
    on Haiku 4.5 (the API rejects both there). The rules block's cache_control marker (content()) is honoured as is."""
    mid = am.model_id(model)
    kw = dict(model=mid, max_tokens=API_MAX_TOKENS, system=SYS, messages=[{"role": "user", "content": c}])
    if not am.no_thinking(mid):
        kw["thinking"] = {"type": "adaptive"}
        kw["output_config"] = {"effort": effort}
    return kw


def _retry_after(e):
    """seconds to wait after a 429: the retry-after header, capped (API_RATE_CAP), default API_RATE_DEFAULT"""
    try:
        v = float((e.response.headers.get("retry-after") or "").strip())
        return max(1.0, min(API_RATE_CAP, v))
    except (AttributeError, TypeError, ValueError):
        return float(API_RATE_DEFAULT)


def _api_fail(error, calls, why0, auth=False, credits=False, rate_limited=False):
    return dict(text="", ok=False, cost=0.0, tokens=0, error=error, auth=auth, credits=credits,
                usage=dict.fromkeys(USAGE_KEYS, 0), calls=calls, why0=why0, answered=False, rate_limited=rate_limited)


def api_call(c, model=MODEL, effort=EFFORT, timeout=API_TIMEOUT, tid=None):
    """one Messages API call with the content as one user message; the same record as single_call(): text, ok, cost
    (USD from api_models.PRICES), tokens (the billed categories summed), error, auth (a dead credential, or exhausted
    credits: every further call fails the same way), usage, calls (requests made), why0, answered (a response came),
    rate_limited (gave up on 429s: one_issue releases the issue and stops the lane; lanes.py pauses new lanes).
    Errors, most specific first: 401/403 -> auth; the 400 "credit balance is too low" -> auth (credits); 429 (after the
    SDK's own retry) -> sleep retry-after and try again, up to API_RATE_WAITS times; 5xx -> one more request (the SDK
    already retried once; this one without SDK retries, so a call makes at most 3 requests of API_TIMEOUT each); a
    connection error or timeout -> a failed call (the SDK already retried it once); another 4xx -> a failed call. A
    refusal or a reply cut off at max_tokens is a failed call that was answered (one_issue releases the issue for a
    Claude Code lane)."""
    import anthropic
    kw = api_request(c, model, effort)
    mid, calls, waits, resp = kw["model"], 0, 0, None
    while resp is None:
        calls += 1
        try:
            client = api_client(timeout)
            if calls > 1 and waits == 0:          # our one more try after a 5xx: no SDK retries on top of it
                client = client.with_options(max_retries=0)
            resp = client.messages.create(**kw)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            kind = "authentication_error" if e.status_code == 401 else "permission_error"
            return _api_fail(f"{kind} ({e.status_code}): {str(e.message)[:300]}", calls, "the API refused the "
                             "credentials", auth=True)
        except anthropic.BadRequestError as e:
            msg = str(e.message)
            if reader_auth.is_credits_error(msg):
                return _api_fail(f"{reader_auth.CREDITS_FIX} ({msg[:200]})", calls, "the Console organization has no "
                                 "API credits left", auth=True, credits=True)
            return _api_fail(f"API error {e.status_code}: {msg[:300]}", calls, "the API rejected the request")
        except anthropic.RateLimitError as e:
            if waits >= API_RATE_WAITS:
                # (this text matches reader_auth.LIMIT_RE: lanes.py finds it in the lane's log and pauses new lanes)
                return _api_fail(f"rate limited (429) after {waits} waits: {str(e.message)[:200]}", calls, "rate limited",
                                 rate_limited=True)
            waits += 1
            w = _retry_after(e)
            # (worded so that it does NOT match reader_auth.LIMIT_RE: a lane that waited once and then read on is not a
            # rate-limited lane; only giving up is)
            log(f"{tid or '-'}: API throttled this call: waiting {w:.0f} s ({waits} of {API_RATE_WAITS}; more lanes than "
                "the organization's tier allows: lower --lanes)")
            time.sleep(w)
        except anthropic.APIStatusError as e:
            if e.status_code >= 500 and calls < 2:
                log(f"{tid or '-'}: API error {e.status_code}: trying once more")
                continue
            return _api_fail(f"API error {e.status_code}: {str(e.message)[:300]}", calls,
                             f"the API answered {e.status_code}")
        except anthropic.APIConnectionError as e:       # APITimeoutError included; the SDK already retried once
            return _api_fail(f"{type(e).__name__}: {str(getattr(e, 'message', e))[:300]}", calls,
                             "the API could not be reached")
    use = am.usage_split(getattr(resp, "usage", None))
    cost = am.cost_usd(mid, use, warn=log)
    text = "".join(getattr(b, "text", "") or "" for b in (getattr(resp, "content", None) or [])
                   if getattr(b, "type", None) == "text")
    error = None
    if getattr(resp, "stop_reason", None) == "refusal":
        sd = getattr(resp, "stop_details", None)
        cat = getattr(sd, "category", None) if sd is not None else None
        error = "refusal" + (f" ({cat})" if cat else "")
    elif getattr(resp, "stop_reason", None) == "max_tokens":
        error = f"max_tokens: the reply was cut off at {API_MAX_TOKENS} output tokens"
    am.record_spend(API_WHO["who"], tid, mid, use, cost, calls, kind="read")
    return dict(text=text, ok=error is None, cost=cost, tokens=am.billed_tokens(use), error=error, auth=False,
                usage=use, calls=calls, why0=None if am.billed_tokens(use) else "the API reported 0 tokens", answered=True)


def ask(tid, P, zooms, model, effort, cmd, engine="claude", extra=None):
    """one single-shot call for an issue (extra: text added after the images, e.g. the retry)"""
    if engine == "codex":
        t = codex_prompt(tid, P, zooms) + ("\n\n" + extra if extra else "")
        return codex_call(t, [z["path"] for z in zooms], model, effort, cmd)
    c = content(tid, P, zooms) + ([{"type": "text", "text": extra}] if extra else [])
    if engine == "api":
        return api_call(c, model, effort, tid=tid)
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

    def auth_rec(r, cost, tokens, enlarged=0, retried=False):
        # the CLI's login is dead (or, on the API, the credential or the credits): no MORE re-read, no retry; the
        # same record whether the first call, a MORE re-read or the retry said so
        return dict(cost=cost, tokens=tokens, retried=retried, first_errors=[r.get("error")], enlarged=enlarged,
                    zooms=zooms, ok=False, errors=[r.get("error") or "login failed"], text="", call_failed=True,
                    auth=True, credits=bool(r.get("credits")), usage=add_usage(*calls),
                    calls=sum(c.get("calls") or 0 for c in calls), why0=r.get("why0"))
    if r.get("auth"):
        return auth_rec(r, r["cost"], r["tokens"])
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
    if r.get("auth"):          # a MORE re-read met the dead login
        return auth_rec(r, r["cost"], r["tokens"], enlarged)
    errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
    rec = dict(cost=r["cost"], tokens=r["tokens"], retried=False, first_errors=errs, enlarged=enlarged, zooms=zooms,
               more_rounds=rounds)
    if errs and r["ok"]:
        r = ask(tid, P, zooms, model, effort, cmd, engine,
                "Your earlier reply:\n----\n" + (r["text"] or "").strip() + "\n----\n" +
                RETRY.format(errs="\n".join("- " + e for e in errs[:20])))
        calls.append(r)
        if r.get("auth"):      # the retry met the dead login
            return auth_rec(r, rec["cost"] + r["cost"], rec["tokens"] + r["tokens"], enlarged, retried=True)
        errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
        rec["auth"] = False
        rec.update(retried=True, cost=rec["cost"] + r["cost"], tokens=rec["tokens"] + r["tokens"])
    rec.update(ok=not errs, errors=errs, text=r["text"], call_failed=not r["ok"], usage=add_usage(*calls),
               calls=sum(c.get("calls") or 0 for c in calls), why0=next((c.get("why0") for c in calls if c.get("why0")), None),
               answered=bool(r.get("answered")), credits=bool(r.get("credits")), rate_limited=bool(r.get("rate_limited")))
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
    """The reader CLI's login is dead (token could not be refreshed, sign in again, invalid API key; the API engine: a
    401/403, or the Console organization's credits exhausted): every further call fails the same way, so this is no
    reader failure (not counted toward the agent-lane fallback) and no issue is read. Leave the marker lanes.py
    watches (it stops every lane), release this issue and every other unread claimed issue at once, and print the one
    command to sign in again (or where to buy credits)."""
    reader_auth.mark_expired(engine, error)
    credits = reader_auth.is_credits_error(error)
    what = "API credits are exhausted" if credits else f"the {engine} command's login failed"
    log(f"{tid}: {what} ({(error or '?')[:200]}): no more issues are read; releasing every unread claimed issue")
    try:
        rc, out = feeder("release-left", "--who", a.who, "--why",
                         "api credits exhausted" if credits else f"{engine} login expired")
        log((out.strip().splitlines() or ["?"])[-1])
    except Exception as e:      # lanes.py releases them again when it stops
        log(f"release failed ({e!r}); lanes.py releases them when it stops")
    log(reader_auth.expired_line(engine, os.environ.get("LANES_RESTART_CMD") or reader_auth.restart_command(), error))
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
        for f in ("requeue_failed_screen.txt", "requeue_crop.txt", "requeue_crop_edge.txt"):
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


API_RELEASE_WHY = am.RELEASE_PREFIX + " needs the Opus agent reader"      # "api lane: needs the Opus agent reader"
API_RATE_WHY = am.RELEASE_PREFIX + " rate limited"
RELEASED_MARK = "RELEASED BY READER"        # what `feeder.py finish ID --release WHY` prints


def api_release(a, it, reason, recs, note=None):
    """The API engine has no lean (agent) reader: an issue that would need it (a check reading, no pre-fetched zooms, a
    reply still invalid after the retry, a refusal, FIX NEEDED), or one its rate-limited lane gives up on, is given
    back with `feeder.py finish ID --release WHY`: the feeder releases it with that note (the "api lane:" prefix keeps
    this engine's feeder from claiming it again, lanes.py --skip-released-note; Claude Code lanes still see it)."""
    tid = it["task_id"]
    why = note or f"{API_RELEASE_WHY} ({reason})"
    rc, out = feeder("finish", tid, "--who", a.who, "--release", why)
    cost = sum(r.get("cost") or 0 for r in recs if r)
    if RELEASED_MARK in out:
        log(f"{tid}: released for a Claude Code lane ({reason})" + (f" ${cost:.4f}" if recs else ""))
    else:
        log(f"{tid}: release for a Claude Code lane ({reason}) did not go as expected: "
            + (out.strip().splitlines() or ["?"])[-1])


def one_issue(a, it):
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    engine = getattr(a, "engine", "claude") or "claude"
    api = engine == "api"
    lean_model = getattr(a, "lean_model", None) or (a.model if engine == "codex" else LEAN_MODEL)
    codex_args = getattr(a, "codex_args", None)
    kind = reread_kind(tid, P)
    lean = kind == "check" or not it.get("zooms")
    tok, how = 0, "lean (check reading)" if kind == "check" else "lean (no images pre-fetched)"
    recs = []
    if lean and api:
        return api_release(a, it, "check reading" if kind == "check" else "no images pre-fetched", recs)
    if not lean:
        r = read_single(tid, P, W, it["zooms"], a.model, a.effort, a.cmd, engine)
        recs.append(r)
        if r.get("auth"):
            return login_failed(a, engine, tid, (r.get("errors") or [None])[0])
        if api and r.get("rate_limited"):
            # the organization's rate limit, after the waits: give the issue back, stop this lane; lanes.py sees this
            # line in the log (reader_auth.LIMIT_RE) and pauses new lanes for a while
            log(f"{tid}: API RATE LIMIT: {(r.get('errors') or ['?'])[0][:200]}; releasing the issue, this lane stops "
                "(fewer --lanes avoid it)")
            api_release(a, it, "rate limited", recs, note=API_RATE_WHY)
            a.issues = 0
            return
        tok = r["tokens"]
        how = (("rescue re-read: " if kind == "rescue" else "") + f"single {a.model}"
               + (" + retry" if r["retried"] else "") + (f" + enlarged" if r["enlarged"] else ""))
        if engine == "codex" and record_health(r.get("call_failed"), (r.get("errors") or [None])[0]):
            log(f"single-shot codex calls failed on {HEALTH_FAILS} issues in a row ({r['errors'][0]}): Codex lanes use "
                f"the agent reader for a while (scripts/lanes.py single_disabled); this lane stops after this issue")
            a.issues = 0
        if not r["ok"] and api:
            if r.get("call_failed") and not r.get("answered"):
                pass          # the model calls themselves failed: finish below prints NO READING and the lane stops
            else:
                why = ("reply still invalid after the retry" if not r.get("call_failed") else
                       (r.get("errors") or ["?"])[0][:80])
                return api_release(a, it, why, recs)
        elif not r["ok"]:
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
    if "FIX NEEDED" in out and api:
        return api_release(a, it, "FIX NEEDED from finish", recs)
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
    log(f"{tid}: {how}" + (f" ${sum(r.get('cost') or 0 for r in recs):.4f}" if engine in ("claude", "api") else f" {tok} tokens")
        + "; " + (out.strip().splitlines() or ["?"])[-1])


def lane(a):
    API_WHO["who"] = a.who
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
    l.add_argument("--engine", choices=["claude", "codex", "api"], default="claude")
    l.add_argument("--issues", type=int, default=6)
    l.add_argument("--model", default=None, help="default: sonnet (claude, api), gpt-6.1-terra (codex)")
    l.add_argument("--lean-model", default=None, help="the fallback reader's model; default: opus (claude), the "
                   "--model (codex: the model named in --who); none on the api engine")
    l.add_argument("--effort", default=None, help="default: medium (claude, api), xhigh (codex)")
    l.add_argument("--cmd", default=None, help="the claude or codex command (default: the engine's name)")
    l.add_argument("--codex-args", default=None, help="Codex: replace the lean fallback's sandbox flags")
    p = sp.add_parser("prompt")
    p.add_argument("params"); p.add_argument("workdir")
    p.add_argument("--engine", choices=["claude", "codex", "api"], default="claude")
    s = sp.add_parser("spend", help="API spend from the ledger work/lanes/api_spend.jsonl")
    s.add_argument("--since", default=None, help="YYYY-MM-DD (default: the first of this month)")
    sp.add_parser("api-test", help="one tiny real API call with Haiku: are the credentials good?")
    a = ap.parse_args()
    if a.cmd_ == "lane":
        cx = a.engine == "codex"
        a.model = a.model or (CODEX_MODEL if cx else MODEL)
        a.effort = a.effort or (CODEX_EFFORT if cx else EFFORT)
        a.lean_model = a.lean_model or (a.model if cx else LEAN_MODEL)
        a.cmd = a.cmd or a.engine
        lane(a)
    elif a.cmd_ == "spend":
        print(am.spend_line(a.since))
    elif a.cmd_ == "api-test":
        sys.exit(api_test())
    else:
        z = json.load(open(os.path.join(a.workdir, "zooms.json"), encoding="utf-8"))
        tid = json.load(open(a.params, encoding="utf-8"))["task_id"]
        print(codex_prompt(tid, a.params, z) if a.engine == "codex" else head(tid, a.params, z) + "\n" + TAIL)


def api_test():
    """one tiny real call to Haiku 4.5 (well under a cent): prints the credential source, the model, usage and cost;
    returns 0 on success, else prints a one-line reason and returns 1"""
    print(f"credentials: {am.credential_hint()}")
    try:
        import anthropic  # noqa: F401
    except ImportError as e:
        print(f"FAILED: the anthropic Python package is not installed ({e}): python3 -m pip install --user anthropic")
        return 1
    mid = am.model_id("haiku")
    try:
        c = [{"type": "text", "text": "Reply with the single word ok."}]
        kw = dict(model=mid, max_tokens=16, messages=[{"role": "user", "content": c}])
        resp = api_client(timeout=120).messages.create(**kw)
    except Exception as e:
        msg = str(getattr(e, "message", None) or e)[:300]
        why = ("credits exhausted" if reader_auth.is_credits_error(msg) else "credentials refused"
               if getattr(e, "status_code", 0) in (401, 403) else type(e).__name__)
        print(f"FAILED ({why}): {msg}" + (f"; fix: {reader_auth.login_fix('api')}" if why == "credentials refused" else ""))
        return 1
    use = am.usage_split(resp.usage)
    cost = am.cost_usd(mid, use)
    text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", None) == "text").strip()
    am.record_spend(API_WHO["who"] or "api-test", "api-test", mid, use, cost, 1, kind="read")
    print(f"OK model {mid} replied {text!r}; usage {usage_note(use, 1, cost)}; stop_reason {resp.stop_reason}")
    return 0


if __name__ == "__main__":
    main()
