"""Run many readers at once for local market prices (market_local): N separate headless agent processes ("lanes"),
each reading issue after issue, fed by one feeder. Works with Claude Code or Codex (OpenAI); no subagents needed.

  python3 scripts/lanes.py --who "Jane Doe (GPT-6.1 Sol, medium)" --engine codex --lanes 40
  python3 scripts/lanes.py --who "Jane Doe" --engine claude --lanes 16 --stop-at 90 --week-stop-at 95 --until 07:30
  python3 scripts/lanes.py --who "Jane Doe" --stop          (stop a running lanes.py gently, from any terminal)
(`py` instead of `python3` on Windows.) It can run detached (`nohup ... &`, `setsid`, `start /b`): it never reads the
terminal, ignores hang-ups, and logs to work/lanes/.

Usage caps: every 5 minutes it reads the plan meters (one tiny probe; Codex: its session log). When the 5-hour
window reaches --stop-at percent (default 95) it starts no more lanes, lets running readers finish their issue,
releases unread issues, sleeps until the window resets and goes on. When the weekly meter reaches --week-stop-at
(default 97) it does the same and exits for good. --until stops at a local time.

From the repository root, on your own computer, with the tool installed and logged in. It:
  1. starts the feeder (scripts/markets/feeder.py run --fixed-width N): it claims issues, pre-locates them from the OCR
     (several at once, under one machine-wide Library of Congress rate limit), finishes empty issues itself, and
     queues the flagged ones;
  2. runs up to N lanes, but only as many as the feed keeps busy (lanes alive <= issues ready + issues being read).
     Each lane is one headless `codex exec` or `claude -p` process that takes one issue at a time (`feeder.py next
     --one`), opens the zooms the feeder already fetched for it in one turn, writes its output, and submits it while
     asking for the next one (`feeder.py finish --next`): about 3 turns an issue. After a few issues, or as soon as
     nothing is ready (WAIT), it exits: the next lane starts with a fresh, cheap context, and no lane re-sends its
     whole context just to poll. Claude lanes run a minimal `claude -p` (short replaced system prompt, tools Read,
     Write, Bash; no CLAUDE.md, MCP or slash commands), with the 5-minute prompt cache (FORCE_PROMPT_CACHING_5M=1),
     and write the compact issue.tsv that `feeder.py finish` converts to issue.json (output/cost_tests/
     reader_variants.md, "COMBINED": about $0.08 an issue instead of $0.15, same accuracy). Codex lanes write
     issue.json;
  3. when lanes keep exiting at once (usage limit reached), pauses all of them until the limit resets, then goes on;
  4. stops at --until, when no work is open, or on Ctrl-C (unread issues are released).
Only one lanes.py may run per --who (a lock in work/lanes/); a second one exits at once.
Logs: work/lanes/. Each lane's output is in work/lanes/<engine>-<lane>-<time>.log.

The Library of Congress allows about 15 issue lookups a minute from one address, so one machine can pre-locate about
15 issues a minute however many lanes run. Codex readers (several minutes an issue) can use about 40 lanes; Claude
readers (1-2 minutes an issue) are held by that feed at about 20-30 lanes.
"""
import argparse, datetime as dt, importlib.util, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
LOGS = Path(os.environ.get("LANES_STATE_DIR", ROOT / "work" / "lanes"))

sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms  # noqa: E402  the reader rules, inline (no instruction file to read)

PROMPT = """You are reader lane {lane} of {n} for the Newspaper-scans project, started by scripts/lanes.py for "{who}". \
Nobody is watching: never ask questions; decide sensibly and put doubts in the issue's `notes`. Work from the \
repository root. You read issues one after another; each START block lists that issue's images, already fetched.

{rules}

LOOP (at most {k} issues), one command between issues:
1. First run: {py} scripts/markets/feeder.py next --who "{who}" --one --wait 300 --brief{flag}
2. For each `START <task_id>` block: Read ALL its images in one turn (parallel Read calls), then Write its \
{outfile} with one Write call (the path its STEPS give). (A START block with "no images pre-fetched": follow \
work/types/market_local.md, "Worker rules", for that issue instead, and write its out/issue.json.)
3. Then submit it and get the next issue with ONE command:
   {py} scripts/markets/feeder.py finish <task_id> --who "{who}" --next --brief{flag}
   For your {k}th issue drop `--next --brief{flag}`, then stop. FIX NEEDED: fix the file as it says, run the same finish again.
   `FINISHED`, `WAIT` or `FULL`: stop at once (don't ask again: lanes.py starts a fresh lane when issues are ready).
Then stop with a one-line summary.
Commands: run each exactly as shown, on its own, from the repository root, in the foreground with the Bash timeout \
set to 400000 (`next` and `finish --next` can wait up to 5 minutes for an issue; never run them in the background). No `cd`, `&&`, `;`, pipes, loops, heredocs \
or `python3 -c`: they are refused. Run no other commands (only the fetch command a START block gives, if a report is \
cut off). Never run git, never edit files other than the issue's {outfile}, and don't change instructions, \
prompts or schemas."""

# Claude lanes: a replaced, short system prompt and only the Read, Write and Bash tools (no CLAUDE.md, settings
# sources, MCP or slash commands): about 4k tokens of fixed context a turn instead of about 6.5k with
# `--agent scan-worker` (output/cost_tests/reader_variants.md, #10). Permissions still come from
# .claude/settings.json (--settings), so the lane's `python3 scripts/...` commands and Writes under work/ are allowed.
MIN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
           "image files, the Write tool to write output files at the paths the user gives, and Bash only for the "
           "commands the user gives, exactly as written. Follow the user's rules exactly; never ask questions. Be brief.")


def queue_mod():
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    try:
        print(line, flush=True)
    except (OSError, ValueError):
        pass                  # started detached and the terminal is gone: the log file below still gets it
    with open(LOGS / f"{dt.date.today():%Y-%m-%d}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def until_dt(s, *, overnight=False):
    if not s:
        return None
    if "T" in s:
        stamp = dt.datetime.fromisoformat(s)
        if stamp.utcoffset() is None:
            raise ValueError("absolute deadline requires a UTC offset")
        return stamp.astimezone()
    h, m = map(int, s.split(":"))
    t = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    return t + dt.timedelta(days=1) if overnight and t <= dt.datetime.now() else t


def lane_prompt(a, lane):
    # Claude lanes write the compact issue.tsv (feeder `--tsv`; `finish` converts it to issue.json): about 35% fewer
    # output tokens. Codex lanes keep issue.json.
    tsv = a.engine == "claude"
    return PROMPT.format(lane=lane, n=a.lanes, who=a.who, k=a.issues_per_run, py="python3" if os.name != "nt" else "py",
                         rules=prefetch_zooms.rules("tsv" if tsv else "json"), flag=" --tsv" if tsv else "",
                         outfile="issue.tsv" if tsv else "out/issue.json")


def lane_env(a):
    if a.engine == "claude":
        # Claude Code writes its prompt cache with the 1-hour lifetime (2x the input price); a lane's turns are
        # seconds to minutes apart, so the 5-minute cache (1.25x) loses nothing: about -23% per issue
        return dict(os.environ, FORCE_PROMPT_CACHING_5M="1")
    return None


def lane_cmd(a, lane):
    p = lane_prompt(a, lane)
    if a.engine == "claude":
        return [a.cmd or "claude", "-p", p, "--system-prompt", MIN_SYS, "--tools", "Read,Write,Bash",
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                "--permission-mode", "dontAsk", "--settings", str(ROOT / ".claude" / "settings.json"),
                "--model", a.model or "opus", "--effort", a.effort, "--output-format", "stream-json", "--verbose"]
    extra = a.codex_args.split() if a.codex_args else [
        "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
        "--add-dir", str(Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue"))))]
    return [a.cmd or "codex", "exec", "-m", a.model or "gpt-6.1-sol", "-c", f'model_reasoning_effort="{a.effort}"',
            "--skip-git-repo-check", "--json", *extra, p]


def feeder_state(who):
    f = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed")))
    import re
    f = f / re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") / "state.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _slug(who):
    import re
    return re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") or "anon"


def lock_path(who):
    return LOGS / f"lanes-{_slug(who)}.lock"


def stop_path(who):
    return LOGS / f"lanes-{_slug(who)}.stop"


def try_lock(who):
    """The open lock file if this process now holds the --who's lock, else None (another lanes.py holds it).
    fcntl on Linux and macOS, msvcrt on Windows; the OS drops the lock when the process ends, however it ends."""
    f = open(lock_path(who), "a+", encoding="utf-8")
    try:
        try:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    return f


def lock_owner(who):
    try:
        return Path(str(lock_path(who)) + ".info").read_text(encoding="utf-8").strip()
    except OSError:
        return "pid unknown"


def single_instance(who):
    """Hold an exclusive lock for this --who for the life of the process; exit if another lanes.py holds it (two
    lanes.py runs for one name share one feeder state and each would start its own feeder and lanes)."""
    f = try_lock(who)
    if not f:
        sys.exit(f"another scripts/lanes.py is already running for {who!r} ({lock_owner(who)}): stop it first "
                 f'(python3 scripts/lanes.py --who "{who}" --stop), or use another --who')
    Path(str(lock_path(who)) + ".info").write_text(f"pid {os.getpid()}, started {dt.datetime.now():%Y-%m-%d %H:%M:%S}", encoding="utf-8")
    stop_path(who).unlink(missing_ok=True)       # an old stop request is not for this run
    return f      # keep the file open: the lock lasts until this process exits


def request_stop(who, wait=1800):
    """--stop: ask the running lanes.py for this --who to stop gently (a file it checks every 15 s; works the same on
    Windows), then wait for it to exit (readers finish their issue, unread issues are released)."""
    f = try_lock(who)
    if f:
        f.close()
        stop_path(who).unlink(missing_ok=True)
        print(f"no scripts/lanes.py is running for {who!r}: nothing to stop")
        return
    stop_path(who).write_text(f"requested {dt.datetime.now():%Y-%m-%d %H:%M:%S}", encoding="utf-8")
    print(f"asked lanes.py for {who!r} ({lock_owner(who)}) to stop: running readers finish their issue, unread issues "
          f"are released. Waiting for it to exit (up to {wait // 60} min; Ctrl-C here does not cancel the stop)...",
          flush=True)
    t_end = time.time() + wait
    while time.time() < t_end:
        time.sleep(5)
        f = try_lock(who)
        if f:
            f.close()
            print("stopped.")
            return
    print("still stopping (readers are finishing); it will exit on its own. Log: work/lanes/")


METER_EVERY = int(os.environ.get("LANES_METER_EVERY", "300"))   # seconds between meter readings (never per issue)
FEEDER = Path(os.environ.get("LANES_FEEDER", str(ROOT / "scripts" / "markets" / "feeder.py")))   # tests: a fake feeder


def read_meters(engine, q):
    """The plan meters, {"five_hour": {"used_pct", "resets_at"}, "seven_day": {...}}, or {} if unknown. Tests: set
    LANES_METER_FILE to a JSON file of that shape (it is re-read every time, so a test can change it mid-run)."""
    f = os.environ.get("LANES_METER_FILE")
    if f:
        try:
            return json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            return {}
    if engine == "codex":
        try:
            lim = q.codex_probe() or {}
        except (OSError, ValueError, TypeError, OverflowError):
            lim = {}
        if codex_verdict(lim, 100, 100, time.time())[0] == "unknown":
            from codex_limits import account_limits
            return account_limits()
        return lim
    saved = os.environ.pop("QUEUE_NO_LIMITS", None)     # set for the lanes' `done` calls; the probe itself must run
    try:
        return q.limits_probe() or {}
    finally:
        if saved is not None:
            os.environ["QUEUE_NO_LIMITS"] = saved


def meter_verdict(lim, stop_at, week_stop_at, now=None):
    """What the meters allow: ("go", None), ("pause", resume_time) when the 5-hour window is at stop_at percent (resume a
    minute after its reset), or ("week", None) when the weekly meter is at week_stop_at (stop for good). Times are
    POSIX seconds. An unknown meter never stops anything."""
    now = time.time() if now is None else now
    five, week = (lim or {}).get("five_hour") or {}, (lim or {}).get("seven_day") or {}
    if week.get("used_pct") is not None and week["used_pct"] >= week_stop_at:
        return "week", None
    if stop_at is not None and five.get("used_pct") is not None and five["used_pct"] >= stop_at:
        try:
            t = dt.datetime.fromisoformat(five["resets_at"]).timestamp() + 60
        except Exception:
            t = now + 1800                # no reset time known: look again in half an hour
        return "pause", max(t, now + 120)  # a reset time already past: the reading is stale, look again soon
    return "go", None


def codex_verdict(lim, short_cap, week_cap, now):
    try:
        stamp = dt.datetime.fromisoformat(lim["observed_at"])
        if stamp.utcoffset() is None or not 0 <= now - stamp.timestamp() <= 300:
            return "unknown", None
        for window in ("seven_day", "five_hour") if "five_hour" in lim else ("seven_day",):
            percent = lim[window]["used_pct"]
            if type(percent) not in (int, float) or not 0 <= percent <= 100:
                return "unknown", None
    except (KeyError, TypeError, ValueError, OverflowError):
        return "unknown", None
    return meter_verdict(lim, short_cap, week_cap, now)


def meter_note(lim):
    five, week = (lim or {}).get("five_hour") or {}, (lim or {}).get("seven_day") or {}
    return f"5-hour {five.get('used_pct', '?')}%, weekly {week.get('used_pct', '?')}%"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", required=True, help='your name; for a non-Claude model add it in brackets, e.g. "Jane (GPT-6.1 Sol, medium)"')
    ap.add_argument("--stop", action="store_true", help="stop the lanes.py running for this --who gently (readers "
                    "finish their issue, unread issues are released) and wait for it to exit")
    ap.add_argument("--engine", choices=["claude", "codex"])
    ap.add_argument("--lanes", type=int, default=None, help="readers running at once")
    ap.add_argument("--issues-per-run", type=int, default=6, help="issues a lane reads before restarting fresh")
    ap.add_argument("--model", default=None, help="default: opus (claude), gpt-6.1-sol (codex)")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--until", default=None, help="ISO deadline with UTC offset or local HH:MM (today for Codex)")
    ap.add_argument("--stop-at", type=float, default=None, help="optional: use each 5-hour window up to "
                    "this percent, then let running readers finish, sleep until the window resets and go on (default: "
                    "no 5-hour limit; at the plan's own limit readers fail fast and lanes.py waits and retries)")
    ap.add_argument("--week-stop-at", type=float, default=97.0, help="stop for good when the weekly meter reaches this "
                    "percent: running readers finish, unread issues are released (default 97)")
    ap.add_argument("--cmd", default=None, help="path of the claude or codex command")
    ap.add_argument("--codex-args", default=None, help="replace the default Codex sandbox flags (quoted string)")
    a = ap.parse_args()
    if a.lanes is None:
        a.lanes = 2 if a.engine == "codex" else 40
    if not 0 < a.week_stop_at <= 100 or (a.stop_at is not None and not 0 < a.stop_at <= 100) or a.lanes < 1:
        ap.error("caps must be in (0, 100] and lanes must be positive")
    if a.issues_per_run < 1:
        ap.error("--issues-per-run must be positive")
    if a.engine == "codex":
        a.stop_at = 100 if a.stop_at is None else a.stop_at
    LOGS.mkdir(parents=True, exist_ok=True)
    if a.stop:
        request_stop(a.who)
        return
    if not a.engine:
        ap.error("--engine claude or --engine codex is required")
    stop = until_dt(a.until, overnight=a.engine == "claude")
    _lock = single_instance(a.who)
    status_file = LOGS / ("status-" + _slug(a.who) + ".json")
    if stop and status_file.exists():
        previous = json.loads(status_file.read_text())
        if previous.get("deadline") == stop.timestamp() and previous.get("reason") == "weekly limit":
            log("this run already stopped at its weekly limit")
            _lock.close()
            return
    cmd0 = a.cmd or a.engine
    if not shutil.which(cmd0) and not Path(cmd0).exists():
        sys.exit(f"{cmd0} not found: install it and log in first")
    if a.engine == "codex":
        os.environ["QUEUE_METER"] = "codex"
    else:
        # each `done` would otherwise start a tiny claude call to read the meter, one per issue, under the queue lock
        os.environ["QUEUE_NO_LIMITS"] = "1"
    q = queue_mod()
    g = q.model_gate(a.who, "market_local")
    if g:
        sys.exit(g)
    if a.engine == "codex" and not q.non_claude(a.who):
        sys.exit('with --engine codex, put the model in --who, e.g. --who "Jane (GPT-6.1 Sol, medium)"')
    if a.engine == "codex":
        auth = subprocess.run([cmd0, "login", "status"], capture_output=True, text=True, timeout=20)
        if auth.returncode or "chatgpt" not in (auth.stdout + auth.stderr).lower():
            sys.exit("headless Codex requires ChatGPT subscription login")
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)    # survive the terminal closing (also for the lanes it starts)
    lanes = {}            # lane -> (Popen, start time)
    if a.engine == "codex":
        import uuid
        identity = LOGS / ("supervisor-" + _slug(a.who) + ".id")
        if not identity.exists():
            temp = identity.with_suffix(".tmp")
            temp.write_text(str(uuid.uuid4()), encoding="ascii")
            temp.replace(identity)
        os.environ["NEWSPAPER_SUPERVISOR"] = identity.read_text(encoding="ascii").strip()
    def sleep_active(seconds):
        if stop:
            seconds = min(seconds, max(0, stop.timestamp() - time.time()))
        time.sleep(seconds)

    fd = {"p": None}      # the running feeder

    def start_feeder():
        fd["p"] = subprocess.Popen([PY, str(FEEDER), "run", "--who", a.who, "--budget",
                                    "fixed", "--fixed-width", str(a.lanes), "--notes", f"lanes.py {a.engine} x{a.lanes}"],
                                   cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(LOGS / "feeder.log", "a", encoding="utf-8"),
                                   stderr=subprocess.STDOUT)

    def stop_feeder():
        feeder = fd["p"]
        if not feeder:
            return
        subprocess.run([PY, str(FEEDER), "stop", "--who", a.who], cwd=ROOT,
                       stdin=subprocess.DEVNULL, capture_output=True)
        # the feeder finishes the batch it is pre-locating (it can take minutes when loc.gov is slow), releases every
        # unread issue, then waits for readers; once it is only waiting (idle_stop), the readers are gone: end it
        t_end = time.time() + 900
        while feeder.poll() is None and time.time() < t_end and not feeder_state(a.who).get("idle_stop"):
            time.sleep(5)
        if feeder.poll() is None:
            feeder.terminate()
            try:
                feeder.wait(timeout=10)
            except subprocess.TimeoutExpired:
                feeder.kill()
                feeder.wait()
        fd["p"] = None

    def shutdown():
        """Stop now: end the lanes, release unread issues (issues being read are handed out again next run)."""
        for p, _ in lanes.values():
            if p.poll() is None:
                if os.name == "posix" and a.engine == "codex":
                    try:
                        os.killpg(p.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                else:
                    p.terminate()
        for p, _ in lanes.values():
            try:
                p.wait(30)
            except subprocess.TimeoutExpired:
                p.kill()
        lanes.clear()
        stop_feeder()

    def drain(why):
        """Stop gently: start no more lanes, have the feeder release unread issues and hand out nothing more (lanes then
        get WAIT or FINISHED after their current issue and exit), wait for the running lanes, then end the feeder."""
        log(f"{why}: no new lanes; running readers finish their issue; unread issues are released")
        subprocess.run([PY, str(FEEDER), "stop", "--who", a.who], cwd=ROOT,
                       stdin=subprocess.DEVNULL, capture_output=True)
        t_end = time.time() + 1800
        while any(p.poll() is None for p, _ in lanes.values()) and time.time() < t_end:
            if stop and dt.datetime.now(stop.tzinfo) >= stop:
                break
            time.sleep(10)
        shutdown()

    def on_signal(sig, frm):
        log("interrupted (Ctrl-C or kill): stopping lanes and releasing unread issues")
        shutdown()
        status("interrupted")
        sys.exit(0)


    def sleep_until(t, why):
        """Sleep until POSIX time t (or --until). Returns False if --until comes first."""
        if stop and t >= stop.timestamp():
            log(f"{why}; the window resets after --until {stop:%H:%M}: done")
            return False
        log(f"{why}: sleeping until {dt.datetime.fromtimestamp(t):%Y-%m-%d %H:%M}")
        while time.time() < t:
            if stop_path(a.who).exists():
                return False
            time.sleep(min(15, max(1, t - time.time())))
        return True

    log(f"lanes started: {a.engine}, {a.lanes} lanes, for {a.who}" + (f", until {stop:%H:%M}" if stop else "") +
        (f"; stops at {a.stop_at:g}% of each 5-hour window, " if a.stop_at is not None else "; ") +
        f"stops for good at {a.week_stop_at:g}% of the week")
    initial = feeder_state(a.who)
    initial_count = len(initial.get("finished", [])) + initial.get("empty_done", 0)
    def status(reason):
        state = feeder_state(a.who)
        count = len(state.get("finished", [])) + state.get("empty_done", 0)
        temp = status_file.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(reason=reason, at=time.time(), deadline=stop.timestamp() if stop else None, readers=sum(
            p.poll() is None for p, _ in lanes.values()), finished=max(0, count-initial_count))))
        temp.replace(status_file)
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    width = a.lanes
    quick = []            # times of lanes that exited within 90 s
    pause_until = 0.0
    last_meter = 0.0
    short_paused = False
    try:
        while True:
            if stop and dt.datetime.now(stop.tzinfo) >= stop:
                log("reached --until: stopping")
                shutdown()
                status("deadline")
                break
            if stop_path(a.who).exists():
                if fd["p"]:
                    drain("stop requested (--stop)")
                stop_path(a.who).unlink(missing_ok=True)
                status("stopped on request")
                log("stopped on request")
                break
            if time.time() - last_meter >= (min(30, METER_EVERY) if a.engine == "codex" else METER_EVERY) or (quick and len(quick) >= max(5, a.lanes // 4)):
                lim = read_meters(a.engine, q)
                last_meter = time.time()
                if a.engine == "codex":
                    v, t = codex_verdict(lim, a.stop_at, a.week_stop_at, time.time())
                    if v == "unknown" or (v == "go" and short_paused and not lim.get("five_hour")):
                        shutdown()
                        status("weekly meter unavailable or stale" if not short_paused else "reset unconfirmed")
                        sys.exit(2)
                    remaining = a.week_stop_at - lim["seven_day"]["used_pct"]
                    if remaining <= 0.5:
                        v = "week"
                    width = max(1, min(a.lanes, int(remaining - 0.5)))
                else:
                    v, t = meter_verdict(lim, a.stop_at, a.week_stop_at)
                if v == "week":
                    if fd["p"]:
                        if a.engine == "codex":
                            shutdown()
                        else:
                            drain(f"weekly meter at {meter_note(lim)} (limit {a.week_stop_at:g}%)")
                    status("weekly limit")
                    log(f"weekly limit reached ({meter_note(lim)}): done for this week")
                    break
                if v == "pause":
                    if fd["p"]:
                        drain(f"5-hour window used up to {meter_note(lim)} (limit {a.stop_at:g}%)")
                    short_paused = True
                    status("short-window pause")
                    quick = []
                    if not sleep_until(t, f"5-hour limit reached ({meter_note(lim)})"):
                        status("stopped during pause")
                        break
                    last_meter = 0.0          # read again before starting anything
                    continue
                short_paused = False
                if quick and len(quick) >= max(5, a.lanes // 4) and time.time() >= pause_until:
                    # lanes keep exiting at once but the meters look fine: some other error; don't spin
                    pause_until = time.time() + 900
                    log(f"lanes keep exiting at once ({meter_note(lim)}): pausing new lanes for 15 min; see the newest "
                        f"work/lanes/{a.engine}-*.log for why")
                quick = []
            if fd["p"] is None:
                start_feeder()
                sleep_active(20)        # let the feeder queue its first issues
            feeder = fd["p"]
            st = feeder_state(a.who)
            if feeder.poll() not in (None, 0):
                log(f"the feeder stopped with an error (exit {feeder.returncode}): see work/lanes/feeder.log. Stopping.")
                shutdown()
                status("feeder failed")
                sys.exit(1)
            if st.get("done") or feeder.poll() is not None:
                if not any(p.poll() is None for p, _ in lanes.values()):
                    log(f"feeder finished and every lane is done: {len(st.get('finished', []))} issues read, "
                        f"{st.get('empty_done', 0)} empty issues finished")
                    fd["p"] = None
                    status("completed")
                    break
            for lane, (p, t0) in list(lanes.items()):
                if p.poll() is not None:
                    took = time.time() - t0
                    del lanes[lane]
                    if took < 90:
                        quick.append(time.time())
            quick = [t for t in quick if time.time() - t < 300]
            if st.get("handed") and not lanes and not st.get("stopping") and not st.get("done"):
                # No reader remains to ask for its abandoned issue. Stop the feeder
                # before restarting so recovery runs with exclusive access to handoffs.
                log("recovering handoffs after the last reader exited")
                stop_feeder()
                continue
            if time.time() >= pause_until and not st.get("done") and not st.get("stopping"):
                # start only as many lanes as the feed keeps busy: a lane with nothing to read stops (WAIT) instead of
                # polling, and every poll re-sends the lane's whole context. Lanes alive but not holding an issue
                # (starting up, or between issues in `finish --next`) will take ready issues first.
                alive = sum(1 for p, _ in lanes.values() if p.poll() is None)
                idle = max(0, alive - len(st.get("handed", {})))
                want = min(width - len(lanes), len(st.get("ready", [])) - idle)
                for lane in range(1, a.lanes + 1):
                    if want <= 0 or (stop and dt.datetime.now(stop.tzinfo) >= stop):
                        break
                    if lane in lanes:
                        continue
                    f = open(LOGS / f"{a.engine}-{lane:02d}-{dt.datetime.now():%H%M%S}.log", "w", encoding="utf-8")
                    lanes[lane] = (subprocess.Popen(lane_cmd(a, lane), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=f,
                                                    stderr=subprocess.STDOUT, env=lane_env(a),
                                                    start_new_session=os.name == "posix" and a.engine == "codex"), time.time())
                    want -= 1
                    sleep_active(2)     # stagger the starts
            status("running")
            sleep_active(15)
            running = sum(1 for p, _ in lanes.values() if p.poll() is None)
            if int(time.time()) % 300 < 15:
                log(f"{running} lanes running; read {len(st.get('finished', []))}, empty {st.get('empty_done', 0)}, "
                    f"ready {len(st.get('ready', []))}, reading {len(st.get('handed', {}))}")
    except Exception:
        shutdown()
        status("supervisor error")
        raise
    if stop_path(a.who).exists():
        stop_path(a.who).unlink(missing_ok=True)
        log("stopped on request")
    _lock.close()


if __name__ == "__main__":
    main()
