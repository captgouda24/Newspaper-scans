"""Reader CLI login checks, shared by scripts/doctor.py, scripts/markets/single_reader.py and scripts/lanes.py.

A dead login of the reader CLI (Codex: "Your access token could not be refreshed ... Please log out and sign in
again."; Claude: "Invalid API key · Please run /login", "OAuth token has expired") makes every model call fail at
once. It is not a passing error: retrying, or falling back to another reader of the same CLI, only burns issues. So:
  - is_auth_error(text): True for the CLIs' login-failure messages (and not for usage limits, timeouts or network);
  - probe(engine, exe): one tiny live model call ("reply OK", cheapest setting, short timeout), classified as
    ok / auth / transient / unknown; a success is cached for CACHE_TTL seconds so repeated doctor runs spend nothing;
  - mark_expired() / expired_since(): the marker file a reader lane writes on its first login failure; lanes.py
    watches it, stops every lane and releases the claimed issues;
  - login_fix(engine) / expired_line(engine, restart): the one command to sign in again, and the one line printed.
"""
import json, os, re, shlex, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE_TTL = int(os.environ.get("READER_AUTH_CACHE_TTL", "600"))
PROBE_TIMEOUT = int(os.environ.get("READER_AUTH_PROBE_TIMEOUT", "120"))
PROMPT = "Reply with the single word OK."

# login failures of the codex and claude CLIs (their real messages); deliberately specific, so a newspaper text or a
# usage-limit message never matches
AUTH_RE = re.compile(
    r"access token could not be refreshed|refresh token (?:has expired|was already used|was revoked|is invalid|expired)"
    r"|failed to refresh (?:the )?(?:access )?token|(?:please )?(?:log out and )?sign in again|please (?:re-?)?log ?in again"
    r"|please run /login|run `?(?:codex|claude) (?:auth )?login|invalid api key|not logged in|you are not logged in"
    r"|token data is not available|oauth token (?:has expired|expired|revoked|is invalid)|authentication_error"
    r"|failed to authenticate|invalid (?:bearer|authentication|access) token|(?:status|http|error)[^\n]{0,15}\b401\b"
    r"|\b401 unauthori[sz]ed|unauthori[sz]ed: (?:missing|invalid)"
    # the Anthropic SDK (the api engine): AuthenticationError's text is "Error code: 401 - {... 'type':
    # 'authentication_error' ...}" (matched above); PermissionDeniedError's is 403 with 'permission_error'
    r"|permission_error", re.I)
# the API's answer when the Console organization's credits are used up (a 400 invalid_request_error): not a login
# failure, but every call fails the same way until credits arrive, so lanes stop as on one
CREDITS_RE = re.compile(r"credit balance is too low", re.I)
CREDITS_FIX = ("API credits exhausted in the Console organization: wait for the next monthly credit or buy credits at "
               "platform.claude.com/spending/billing")
# passing trouble: a usage limit, a timeout, the network. The probe calls these a WARNING (setup stays READY).
TRANSIENT_RE = re.compile(
    r"usage limit|rate.?limit|\b429\b|too many requests|overloaded|\b5\d\d\b|timed? ?out|timeout|connection (?:reset|"
    r"refused|error|closed)|network|could not resolve|getaddrinfo|dns|temporarily unavailable|stream disconnected|"
    r"econn|etimedout|tls|ssl|proxy", re.I)


def is_auth_error(text):
    return bool(text) and bool(AUTH_RE.search(str(text)))


def is_credits_error(text):
    """True for the API's "credit balance is too low" (the Console organization has no API credits left)"""
    return bool(text) and bool(CREDITS_RE.search(str(text)))


def login_fix(engine):
    """the command(s) that sign the reader CLI in again (api: the Anthropic CLI's profile, or a key)"""
    if engine == "codex":
        return ("`codex logout && codex login` (on a computer without a browser: "
                "`codex logout && codex login --device-auth`)")
    if engine == "api":
        return ("`ant auth login` (the Anthropic CLI; or set MARKET_API_KEY to a key of the Console organization that "
                "holds the credits)")
    return ("`claude /login` (or `claude auth login`; on a computer without a browser: `claude setup-token`, then set "
            "CLAUDE_CODE_OAUTH_TOKEN as it says)")


def short_fix(engine):
    return {"codex": "`codex logout && codex login`", "api": "`ant auth login`"}.get(engine, "`claude /login`")


def restart_command(argv=None):
    """the exact command line this run was started with, to print after LOGIN EXPIRED"""
    argv = list(sys.argv if argv is None else argv)
    py = "py" if os.name == "nt" else "python3"
    try:
        script = os.path.relpath(argv[0], str(ROOT))
    except ValueError:
        script = argv[0]
    parts = [py, script] + argv[1:]
    return subprocess.list2cmdline(parts) if os.name == "nt" else shlex.join(parts)


def expired_line(engine, restart, error=None):
    """the one line printed when the lanes stop on a dead login; with the error text of exhausted API credits (the api
    engine), the credits line instead (there is nothing to sign into again)"""
    if is_credits_error(error):
        return f"{CREDITS_FIX}; then start again with: {restart}"
    return (f"LOGIN EXPIRED: run {short_fix(engine)}"
            + (" (headless: `codex logout && codex login --device-auth`)" if engine == "codex" else "")
            + (" (or set MARKET_API_KEY to a key of the Console organization that holds the credits)" if engine == "api"
               else "")
            + f", then start again with: {restart}")


# ---------------------------------------------------------------- the marker a lane leaves on a login failure
def marker_file():
    return Path(os.environ.get("LANES_LOG_DIR", str(ROOT / "work" / "lanes"))) / "login-expired.json"


def mark_expired(engine, error):
    f = marker_file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp%d" % os.getpid())
        tmp.write_text(json.dumps({"engine": engine, "error": str(error or "")[:300], "at": time.time(),
                                   "kind": "credits" if is_credits_error(error) else "login"}), encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass


def expired_since(t0):
    """the marker ({"engine", "error", "at"}) if a lane wrote it at or after POSIX time t0, else None"""
    try:
        m = json.loads(marker_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return m if float(m.get("at") or 0) >= t0 - 1 else None


def clear_marker():
    try:
        marker_file().unlink()
    except OSError:
        pass


# ---------------------------------------------------------------- the live probe
def cache_file():
    return Path(os.environ.get("READER_AUTH_CACHE", str(ROOT / "work" / "lanes" / "doctor-auth-probe.json")))


def _cache_key(engine, exe, model):
    return f"{engine}|{exe}|{model or ''}"


def _cached_ok(key):
    try:
        c = json.loads(cache_file().read_text(encoding="utf-8"))
        return time.time() - float(c.get(key, 0)) < CACHE_TTL
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def _remember_ok(key):
    f = cache_file()
    try:
        c = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(c, dict):
            c = {}
    except (OSError, ValueError):
        c = {}
    c[key] = time.time()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(c), encoding="utf-8")
    except OSError:
        pass


def classify(rc, out, replied):
    """("ok" | "auth" | "transient" | "unknown", one-line detail) for a probe call's exit code, output and whether the
    model answered"""
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    hit = next((l for l in lines if AUTH_RE.search(l)), None)
    if hit:
        return "auth", _detail(hit)
    if rc == 0 and replied:
        return "ok", "answered"
    hit = next((l for l in lines if TRANSIENT_RE.search(l)), None)
    if rc == 124 or hit:
        return "transient", _detail(hit or "timed out")
    return "unknown", _detail(lines[-1] if lines else f"exit code {rc}, no reply")


def _detail(line):
    try:
        e = json.loads(line)
    except ValueError:
        return line[:240]
    if isinstance(e, dict):
        err = e.get("error")
        m = e.get("result") or e.get("message") or (err.get("message") if isinstance(err, dict) else err)
        if m:
            return str(m)[:240]
    return line[:240]


def probe_argv(engine, exe, model=None):
    if engine == "codex":
        argv = [exe, "-a", "never", "exec", "--skip-git-repo-check", "--json", "--sandbox", "read-only",
                "-c", 'model_reasoning_effort="low"']
        return argv + (["-m", model] if model else []) + ["--", "-"]
    return [exe, "-p", "--model", model or "haiku", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
            "--disable-slash-commands", "--no-session-persistence", "--output-format", "json", "--max-turns", "1"]


def _replied(engine, out):
    for line in (out or "").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if engine == "codex" and e.get("type") == "item.completed" and \
                ((e.get("item") or {}).get("type") in ("agent_message", "assistant_message")):
            return True
        if engine == "claude" and e.get("type") == "result" and not e.get("is_error") and e.get("result"):
            return True
    return False


def probe(engine, exe, model=None, timeout=None, use_cache=True):
    """One tiny live model call with the reader CLI. Returns {"status", "detail", "cached"}: "ok" (answered), "auth"
    (a login failure: a real blocker), "env" (no usable temporary folder: a blocker), "transient" (timeout, network,
    usage limit: a warning) or "unknown"."""
    key = _cache_key(engine, exe, model)
    if use_cache and _cached_ok(key):
        return {"status": "ok", "detail": "answered (checked in the last %d min)" % (CACHE_TTL // 60), "cached": True}
    timeout = timeout or PROBE_TIMEOUT
    d = None
    try:
        # inside the handler: with no usable temporary folder (a full disk, or no inodes left: "No usable temporary
        # directory found") mkdtemp raises, and the doctor must say so (NOT READY), not crash (2026-12-10)
        try:
            d = tempfile.mkdtemp(prefix="reader_auth_")
        except (OSError, FileNotFoundError) as e:
            return {"status": "env", "cached": False,
                    "detail": f"no usable temporary folder for the test call ({e}). The disk may be full or out of "
                              "inodes; or set TMPDIR to a folder you can write"}
        p = subprocess.run(probe_argv(engine, exe, model), cwd=d, input=PROMPT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        rc, out = p.returncode, (p.stdout or "") + "\n" + (p.stderr or "")
    except subprocess.TimeoutExpired:
        rc, out = 124, f"timed out after {timeout} s"
    except OSError as e:
        rc, out = 126, f"cannot run {exe}: {e}"
    finally:
        try:
            import shutil
            if d:
                shutil.rmtree(d, ignore_errors=True)
        except Exception:
            pass
    status, detail = classify(rc, out, _replied(engine, out))
    if status == "ok":
        _remember_ok(key)
    return {"status": status, "detail": detail, "cached": False}


# the reader CLI's own usage / rate limit (Codex: "You've hit your usage limit ..."): passing, never a login failure
LIMIT_RE = re.compile(r"usage limit|rate.?limit(?:ed| reached| exceeded)|\b429\b|too many requests|quota exceeded|"
                      r"insufficient_quota|hit your (?:usage )?limit", re.I)


def log_limit_error(path, tail=16384):
    """The usage/rate-limit message in a lane's log (its last `tail` bytes), else None: plain (non-JSON) lines (the
    single-shot reader's own log lines quote the CLI's error), a `claude -p` result with is_error, or a `codex exec
    --json` error / turn.failed event; never the transcript."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - tail))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            if LIMIT_RE.search(line):
                return line[:300]
            continue
        if not isinstance(e, dict):
            continue
        t, msg = e.get("type"), None
        if t == "result" and e.get("is_error"):
            msg = e.get("result")
        elif t in ("error", "turn.failed"):
            err = e.get("error") if t == "turn.failed" else e.get("message") or e.get("error")
            msg = err.get("message") if isinstance(err, dict) else err
        if msg and LIMIT_RE.search(str(msg)):
            return str(msg)[:300]
    return None


def log_auth_error(path, tail=16384):
    """The login-failure message in a lane's log (its last `tail` bytes), else None. Only the CLI's own error output
    counts: plain (non-JSON) lines, a `claude -p` result with is_error, a `codex exec --json` error or turn.failed
    event; never the transcript (tool results, file contents), which can quote anything."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - tail))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            if AUTH_RE.search(line):
                return line[:300]
            continue
        if not isinstance(e, dict):
            continue
        t, msg = e.get("type"), None
        if t == "result" and e.get("is_error"):
            msg = e.get("result")
        elif t in ("error", "turn.failed"):
            err = e.get("error") if t == "turn.failed" else e.get("message") or e.get("error")
            msg = err.get("message") if isinstance(err, dict) else err
        if msg and is_auth_error(msg):
            return str(msg)[:300]
    return None
