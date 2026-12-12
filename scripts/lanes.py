"""Run many readers at once for local market prices (market_local): N separate headless agent processes ("lanes"),
each reading issue after issue, fed by one feeder. Works with Claude Code or Codex (OpenAI); no subagents needed.

  python3 scripts/lanes.py --who "Jane Doe" --engine codex --lanes 40
  python3 scripts/lanes.py --who "Jane Doe" --engine claude --lanes 16 --stop-at 90 --week-stop-at 95 --until 07:30
  python3 scripts/lanes.py --who "Jane Doe" --stop          (stop a running lanes.py gently, from any terminal)
(`py` instead of `python3` on Windows.) It can run detached (`nohup ... &`, `setsid`, `start /b`): it never reads the
terminal, ignores hang-ups, and logs to work/lanes/.

Codex runs unmetered (since 2026-12-09; the Codex meter kept stopping runs falsely): no meter is read and nothing
stops at a usage percentage; when Codex's own usage limit is hit, the readers release their issue and lanes.py pauses
new lanes (15, 30, then 60 min) and tries again. --meter (or QUEUE_CODEX_METER=1) restores the metered behaviour below.
Usage caps (Claude, or Codex with --meter): every 5 minutes it reads the plan meters (one tiny probe; Codex: its
session log). When the 5-hour window reaches --stop-at percent (default 95) it starts no more lanes, lets running
readers finish their issue, releases unread issues, sleeps until the window resets and goes on. When the weekly meter
reaches --week-stop-at (default 97) it does the same and exits for good. --until stops at a local time.
No meter, no blind run (metered runs only): if the plan meter stays unreadable for LANES_METER_GRACE seconds (default
30 min), lanes.py drains and stops, unless it was started with --no-meter and an explicit budget (--max-issues N,
--hours H or --until HH:MM), at which it stops by itself.
--max-issues / --hours also work as caps on a metered run. --keep-cache: never delete cached page images, OCR or
lane logs under work/ (scripts/disk_guard.py; only such regenerable caches are ever deleted).

From the repository root, on your own computer, with the tool installed and logged in. It:
  1. starts the feeder (scripts/markets/feeder.py run --fixed-width N): it claims issues, pre-locates them from the OCR
     (several at once, under one machine-wide Library of Congress rate limit), finishes empty issues itself, and
     queues the flagged ones;
  2. runs up to N lanes, but only as many as the feed keeps busy (lanes alive <= issues ready + issues being read).
     Claude lanes (default, --reader single, since 2026-12-09): each lane is a small Python loop
     (scripts/markets/single_reader.py) that takes one issue at a time, sends ALL its pre-fetched zooms to Sonnet in
     ONE call with no tools (effort medium), checks the reply as `finish` would (one automatic retry), and submits it;
     check readings (_R clearing other models; rescue re-reads of failed/empty first readings stay on the single
     shot) and replies still invalid go to the Opus lean reader below (notes/all_markets.md: same rows
     as Opus lean on the 13-issue test and the 25-issue gate, about a quarter of the cost). --reader lean keeps the
     Opus agent lanes described next.
     Codex lanes (default, --reader single, since notes/codex_single.md): the same single-shot loop with ONE `codex
     exec` call per issue (GPT-6.1 Terra, effort xhigh; the images attached with -i, read-only sandbox, the reply
     taken from stdout / --output-last-message); check readings, issues without pre-fetched images and replies still
     invalid go to the Codex agent reader below, same model. --reader lean keeps the Codex agent lanes.
     Agent lanes (Codex or Claude with --reader lean):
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
15 issues not yet prepared a minute (about 9 to read; the rest are empty) however many lanes run. Issues of batches
prepared in bulk (market_local/bulk_regions on Hugging Face, scripts/markets/bulk_prelocate.py) need no lookup: the
feeder claims them first and only their zooms touch loc.gov (image service, 120 a minute), so the feed rises to
about 30-60 issues to read a minute while they last. lanes.py never starts more lanes than the feed keeps busy.

A big plan, all week (--auto): `--auto --every-week` starts at --lanes and every 30 minutes moves the lane count
towards the pace that uses the weekly allowance up to --week-stop-at exactly by the weekly reset (remaining percent /
remaining hours), between --min-lanes and --max-lanes (default: what the computer's memory and cores allow); fewer
lanes when lanes keep failing; it waits out a full 5-hour window, a feeder crash or an empty queue instead of exiting,
and with --every-week sleeps through a used-up week and goes on after the reset.
  python3 scripts/lanes.py --who "Jane Doe" --engine codex --auto --every-week --lanes 40

The last hours before the weekly reset (--sprint, implies --auto): start at the most lanes memory allows (keeping
room for a feeder with twice the Haiku page-screen calls and a third claim round, the feed being the usual limit),
double the count every 10 minutes while the weekly meter is behind the pace that reaches --week-stop-at by the reset
and the lanes are the limit, never fewer for pace; stops at --week-stop-at and the 5-hour limit as above. When the
feed is the limit the log says how many sessions under the same --who the pace needs. --auto alone sprints this way
by itself within 24 hours of the reset when the week is behind.
  python3 scripts/lanes.py --who "Jane Doe" --engine claude --sprint
Several machines or cloud sessions may run under the same --who at once: each keeps its own feeder state, claims and
lock (one lanes.py per --who per checkout); --stop stops only the machine it runs on.
"""
import argparse, datetime as dt, importlib, importlib.util, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
LOGS = Path(os.environ.get("LANES_LOG_DIR", str(ROOT / "work" / "lanes")))   # tests point this at a temp dir

sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms  # noqa: E402  the reader rules, inline (no instruction file to read)
import reader_auth  # noqa: E402  a reader's CLI login failed: stop every lane, release the claims, say how to sign in
import screen_scale  # noqa: E402  the feeder's Haiku screen processes / claim rounds / pool, from memory and cores
# loaded by path: putting scripts/ on sys.path would shadow the stdlib `queue` with scripts/queue.py
_su_spec = importlib.util.spec_from_file_location("self_update", Path(__file__).resolve().parents[1] / "scripts" / "self_update.py")
self_update = importlib.util.module_from_spec(_su_spec)  # noqa: E402  restart on main's new code; central reader settings (scripts/reader_settings.json)
_su_spec.loader.exec_module(self_update)

PROMPT = """You are reader lane {lane} of {n} for the Newspaper-scans project, started by scripts/lanes.py for "{who}". \
Nobody is watching: never ask questions; decide sensibly and put doubts in the issue's `notes`. Work from the \
repository root. You read issues one after another; each START block lists that issue's images, already fetched.

{rules}

LOOP (at most {k} issues), one command between issues:
1. First run: {py} scripts/markets/feeder.py next --who "{who}" --one --wait 240 --brief{flag}
2. For each `START <task_id>` block: Read ALL its images in one turn (parallel Read calls), then Write its \
{outfile} with one Write call (the path its STEPS give). (A START block with "no images pre-fetched": follow \
work/types/market_local.md, "Worker rules", for that issue instead, and write its out/issue.json.)
3. Then submit it and get the next issue with ONE command:
   {py} scripts/markets/feeder.py finish <task_id> --who "{who}" --next --brief{flag}
   For your {k}th issue drop `--next --brief{flag}`, then stop. FIX NEEDED: fix the file as it says, run the same finish again.
   `FINISHED`, `WAIT` or `FULL`: stop at once (don't ask again: lanes.py starts a fresh lane when issues are ready).
Then stop with a one-line summary.
Commands: run each exactly as shown, on its own, from the repository root, in the foreground with the Bash timeout \
set to 400000 (`next` and `finish --next` can wait up to 4 minutes for an issue; never run them in the background). No `cd`, `&&`, `;`, pipes, loops, heredocs \
or `python3 -c`: they are refused. Run no other commands (only the fetch command a START block gives, if a report is \
cut off). Never run git, never edit files other than the issue's {outfile}, and don't change instructions, \
prompts or schemas."""

# Claude lanes: a replaced, short system prompt and only the Read, Write and Bash tools (no CLAUDE.md, settings
# sources, MCP or slash commands): about 4k tokens of fixed context a turn instead of about 6.5k with
# `--agent scan-worker` (output/cost_tests/reader_variants.md, #10). Permissions still come from
# .claude/headless-settings.json (--settings), so the lane's `python3 scripts/...` commands and Writes under work/ are allowed.
MIN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
           "image files, the Write tool to write output files at the paths the user gives, and Bash only for the "
           "commands the user gives, exactly as written. Follow the user's rules exactly; never ask questions. Be brief.")


def disk_guard_keep():
    return (os.environ.get("MARKET_KEEP_CACHE") or "").strip().lower() not in ("", "0", "no", "false")


def disk_guard_warning():
    spec = importlib.util.spec_from_file_location("disk_guard_l", ROOT / "scripts" / "disk_guard.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.keep_cache_warning()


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


def until_dt(s):
    if not s:
        return None
    h, m = map(int, s.split(":"))
    t = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > dt.datetime.now() else t + dt.timedelta(days=1)


def reader_defaults(engine):
    """Built-in reader settings (when scripts/reader_settings.json says nothing) for a reader structure."""
    def d(structure):
        if engine == "codex":
            # single-shot: GPT-6.1 Terra xhigh (213, 213, 214 of 225; notes/codex_single.md); the agent lane: Sol medium
            # (its lean fallback uses the single reader's model: the model named in --who)
            if structure in ("lean", "agent"):
                return {"model": "gpt-6.1-sol", "effort": "medium"}
            return {"model": "gpt-6.1-terra", "effort": "xhigh"}
        if structure == "lean":
            return {"model": "opus", "effort": "medium"}
        return {"model": "sonnet", "effort": "medium", "lean_model": "opus"}
    return d


def reader_conf(a):
    """The reader structure (Claude: single / lean), model and effort for the next lane: the central
    scripts/reader_settings.json (read fresh, so a change pulled from main reaches the next lane), unless --pin keeps
    the volunteer's --reader/--model/--effort. A notice is logged whenever the volunteer's flags are overridden (once
    per change)."""
    try:
        who_model = queue_mod_cached().model_in_who(a.who) if a.engine == "codex" else ""
    except Exception:
        who_model = ""
    st = getattr(a, "reader", None)
    if a.engine == "codex" and st == "lean":
        st = "agent"               # Codex's lean reader is its agent lane (reader_settings.json calls it "agent")
    cli = {"structure": st, "model": a.model, "effort": a.effort}
    c, notes = self_update.effective(a.engine, cli, getattr(a, "pin", False), who_model, reader_defaults(a.engine))
    if a.engine == "claude" and c.get("structure") not in ("single", "lean"):
        c["structure"] = "single"
    if a.engine == "codex":
        c["structure"] = "agent" if c.get("structure") in ("agent", "lean") else "single"
        fixed = getattr(a, "_codex_fixed", None)
        if fixed:
            # the model and setting in the queue's --who label (a.qwho, set at start): every lane of this run reads with
            # them, so the queue's records stay true (a central change restarts lanes.py: self_update)
            c["model"], c["effort"] = fixed
            c["lean_model"] = fixed[0]
        why = single_disabled() if c["structure"] == "single" else None
        if why:
            # the single-shot call kept failing on this machine (single_reader.py): the agent lane, same model, for a
            # while, so a single-shot bug cannot stall every Codex volunteer after an update
            c["structure"] = "agent"
            notes.append(why)
    key = json.dumps([c, notes], sort_keys=True)
    if getattr(a, "_conf_key", None) != key:
        a._conf_key = key
        for n in notes:
            log("NOTICE: " + n)
        log(f"reader settings: " + f"{c.get('structure')} reader, "
            + f"{c.get('model')}, effort {c.get('effort')}"
            + (f", instructions {c['instructions_version']}" if c.get("instructions_version") else "")
            + (" (pinned by --pin)" if getattr(a, "pin", False) else " (scripts/reader_settings.json)"))
    return c


_QM = {}
SINGLE_HEALTH = LOGS / "codex-single-health.json"   # written by single_reader.py (repeated single-shot call failures)
SINGLE_OFF_HOURS = float(os.environ.get("LANES_SINGLE_OFF_HOURS", "6"))


def single_disabled():
    """Why Codex lanes should use the agent reader now instead of single-shot, or None: single_reader.py records
    "disabled_at" when the single-shot `codex exec` call failed on several issues in a row on this machine; the agent
    lane is used for SINGLE_OFF_HOURS, then single-shot is tried again."""
    try:
        h = json.loads(SINGLE_HEALTH.read_text(encoding="utf-8"))
        t = float(h.get("disabled_at") or 0)
    except Exception:
        return None
    if reader_auth.is_auth_error(h.get("last_error")):
        return None        # a dead login (recorded by older code): the agent lane would fail the same way
    if t and time.time() - t < SINGLE_OFF_HOURS * 3600:
        return (f"Codex single-shot calls failed on {h.get('fails', '?')} issues in a row on this machine "
                f"({h.get('last_error', '?')}); using the Codex agent lane until "
                f"{dt.datetime.fromtimestamp(t + SINGLE_OFF_HOURS * 3600):%Y-%m-%d %H:%M}, then single-shot again")
    return None


def queue_mod_cached():
    if "q" not in _QM:
        _QM["q"] = queue_mod()
    return _QM["q"]


def lane_prompt(a, lane):
    importlib.reload(prefetch_zooms)    # the rules as on disk now: a long run picks up a new instructions version
    # (prefetch_zooms.RULES_VERSION) with its next lane, like the feeder's per-issue prompts
    # Claude lanes write the compact issue.tsv (feeder `--tsv`; `finish` converts it to issue.json): about 35% fewer
    # output tokens. Codex lanes keep issue.json.
    tsv = a.engine == "claude"
    return PROMPT.format(lane=lane, n=a.lanes, who=qwho(a), k=a.issues_per_run, py="python3" if os.name != "nt" else "py",
                         rules=prefetch_zooms.rules("tsv" if tsv else "json"), flag=" --tsv" if tsv else "",
                         outfile="issue.tsv" if tsv else "out/issue.json")


def lane_env(a):
    if a.engine == "claude":
        # Claude Code writes its prompt cache with the 1-hour lifetime (2x the input price); a lane's turns are
        # seconds to minutes apart, so the 5-minute cache (1.25x) loses nothing: about -23% per issue
        # as long as no wait reaches 5 minutes: feeder.py caps a lane's wait for its next issue at 240 s
        # (MARKET_WAIT_CAP); waits of 300 s+ missed the cache on 84% of turns (~13k tokens re-written each)
        return dict(os.environ, FORCE_PROMPT_CACHING_5M="1")
    return None


def lane_cmd(a, lane):
    conf = reader_conf(a)
    if a.engine == "claude" and conf["structure"] == "single":
        # Sonnet single-shot (scripts/markets/single_reader.py): one call per issue, every image in one message, no
        # tools; check readings (_R that clear/measure a reading) and replies still invalid after one retry go to the
        # Opus lean reader; rescue re-reads (_R of failed/empty first readings) stay on the single shot
        return [PY, str(ROOT / "scripts" / "markets" / "single_reader.py"), "lane", "--who", qwho(a),
                "--issues", str(a.issues_per_run), "--model", conf["model"], "--effort", conf["effort"],
                "--lean-model", conf.get("lean_model") or "opus", "--cmd", a.cmd or "claude"]
    if a.engine == "codex" and conf["structure"] == "single":
        # Codex single-shot (notes/codex_single.md): one `codex exec` per issue, images attached with -i, read-only
        # sandbox, the TSV reply from stdout (rescue re-reads too); its fallback (check readings, no images, still
        # invalid) is the Codex agent reader with the same model (the --who names it)
        return [PY, str(ROOT / "scripts" / "markets" / "single_reader.py"), "lane", "--engine", "codex",
                "--who", qwho(a), "--issues", str(a.issues_per_run), "--model", conf["model"], "--effort",
                conf["effort"], "--lean-model", conf.get("lean_model") or conf["model"], "--cmd", a.cmd or "codex",
                *(["--codex-args", a.codex_args] if a.codex_args else [])]
    p = lane_prompt(a, lane)
    if a.engine == "claude":
        return [a.cmd or "claude", "-p", p, "--system-prompt", MIN_SYS, "--tools", "Read,Write,Bash",
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
                "--permission-mode", "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"),
                "--model", conf["model"], "--effort", conf["effort"], "--output-format", "stream-json", "--verbose"]
    extra = a.codex_args.split() if a.codex_args else [
        "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
        "--add-dir", str(Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue"))))]
    return [a.cmd or "codex", "exec", "-m", conf["model"], "-c", f'model_reasoning_effort="{conf["effort"]}"',
            "--skip-git-repo-check", "--json", *extra, p]


def qwho(a):
    """the --who the queue and the feeder get: for Codex, the person's name with the model and setting actually run
    (self_update.who_label); for Claude, --who as given. Locks and --stop use --who as given."""
    return getattr(a, "qwho", None) or a.who


def feed_dir(who):
    import re
    return Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / \
        (re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") or "anon")


def feeder_state(who):
    f = feed_dir(who) / "state.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}


def qwho_after_update(a):
    """The queue --who the restarted lanes.py will use: for Codex it names the central model, which the update may have
    changed; then the claims (made under the old label, in the old label's feeder state) cannot be handed off and are
    released as before. None if it cannot be told."""
    if a.engine != "codex":
        return qwho(a)
    saved = getattr(a, "_codex_fixed", None)
    try:
        a._codex_fixed = None
        c = reader_conf(a)
        return self_update.who_label(a.who, c["model"], c["effort"])
    except Exception:
        return None
    finally:
        a._codex_fixed = saved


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
    t_end = time.time() + self_update.lock_retry_seconds()     # restarted after an update: the old process may linger
    while not f and time.time() < t_end:
        time.sleep(2)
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
METER_GRACE = int(os.environ.get("LANES_METER_GRACE", "1800"))  # an unreadable meter for this long stops a metered run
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
        return q.codex_probe() or {}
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
    try:
        week_over = dt.datetime.fromisoformat(week["resets_at"]).timestamp() < now
    except Exception:
        week_over = False
    if week.get("used_pct") is not None and week["used_pct"] >= week_stop_at and not week_over:
        return "week", None       # (a reading from before the weekly reset is stale: the new week has begun)
    if stop_at is not None and five.get("used_pct") is not None and five["used_pct"] >= stop_at:
        try:
            t = dt.datetime.fromisoformat(five["resets_at"]).timestamp() + 60
        except Exception:
            t = now + 1800                # no reset time known: look again in half an hour
        return "pause", max(t, now + 120)  # a reset time already past: the reading is stale, look again soon
    return "go", None


def meter_known(lim):
    """True when a reading has a percentage for at least one window (a Codex reading can carry tokens only)."""
    return any(isinstance((lim or {}).get(k), dict) and lim[k].get("used_pct") is not None
               for k in ("five_hour", "seven_day"))


def budget_state(a, read, now=None):
    """Why the run budget is spent (--max-issues N issues read since the start, --hours H since the start), or None.
    `read` = issues read since this run (and its self-update restarts) began."""
    now = time.time() if now is None else now
    if a.max_issues is not None and read >= a.max_issues:
        return f"issue budget reached ({read} of --max-issues {a.max_issues} read)"
    if a.hours is not None and now >= a._t0 + a.hours * 3600:
        return f"time budget reached (--hours {a.hours:g})"
    return None


def meter_note(lim):
    five, week = (lim or {}).get("five_hour") or {}, (lim or {}).get("seven_day") or {}
    return f"5-hour {five.get('used_pct', '?')}%, weekly {week.get('used_pct', '?')}%"


# ---------------------------------------------------------------- --auto: as many lanes as the week's allowance needs
LANE_MB = int(os.environ.get("LANES_LANE_MB", "250"))   # memory a lane takes, with room: a `codex exec` process, its
# shell and the short `feeder.py` commands it runs (an estimate, not measured on every OS; LANES_LANE_MB changes it)
MIN_FREE_MB = 1500        # start no lane while less memory than this is free (where the OS reports it)
AUTO_EVERY = int(os.environ.get("LANES_AUTO_EVERY", "1800"))   # seconds between --auto lane-count changes
# the weekly burn rate is measured over the readings of the last AUTO_SPAN seconds, once they span AUTO_MIN_SPAN (the
# Codex meter moves in whole percent, so a short span says little)
AUTO_SPAN = int(os.environ.get("LANES_AUTO_SPAN", "7200"))
AUTO_MIN_SPAN = int(os.environ.get("LANES_AUTO_MIN_SPAN", "2700"))


def memory_mb():
    """(total, available) memory in MB; either may be None where the OS does not say."""
    try:
        if sys.platform.startswith("linux"):
            m = {l.split(":")[0]: int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if ":" in l}
            return m.get("MemTotal"), m.get("MemAvailable")
        if sys.platform == "darwin":
            tot = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) // 2**20
            return tot, None
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MS(); ms.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return ms.ullTotalPhys // 2**20, ms.ullAvailPhys // 2**20
    except Exception:
        pass
    return None, None


def machine_max_lanes(total_mb=None, cpus=None, screen_calls=12):
    """The most lanes this computer should run: its memory less 3 GB for the system, the feeder (with its usual 12
    Haiku screen processes) and the browser, less SCREEN_MB for each screen process above those 12
    (screen_scale.choose() gives the feeder more where memory allows), divided by LANE_MB; and 25 a CPU core (lanes
    mostly wait on the model; their short commands need some CPU)."""
    if total_mb is None:
        total_mb = memory_mb()[0]
    cpus = cpus or os.cpu_count() or 4
    by_mem = (total_mb - 3072 - max(0, screen_calls - 12) * SCREEN_MB) // LANE_MB if total_mb else 40
    return int(max(4, min(400, by_mem, 25 * cpus)))


def machine_busy():
    """Why no new lane should start now (memory or CPU short), or None."""
    _, avail = memory_mb()
    if avail is not None and avail < MIN_FREE_MB:
        return f"only {avail} MB of memory free"
    try:
        load, cpus = os.getloadavg()[0], os.cpu_count() or 4
        if load > 3 * cpus:
            return f"CPU load {load:.0f} on {cpus} cores"
    except (AttributeError, OSError):
        pass                           # Windows: no load average
    return None


def same_reset(r1, r2):
    """True if two reset times are the same window (within 10 minutes: a reset computed from "resets in N seconds"
    moves by a second or two between readings)."""
    try:
        return abs(dt.datetime.fromisoformat(r1).timestamp() - dt.datetime.fromisoformat(r2).timestamp()) < 600
    except Exception:
        return r1 == r2


def week_pace(hist, week_stop_at, now=None, min_span=None):
    """(want, got) in weekly-meter percent an hour: want = what is left up to week_stop_at divided by the hours to the
    weekly reset (the pace that uses the whole allowance exactly by then); got = the burn rate measured over the
    readings in hist [(time, used_pct, resets_at)] of the last AUTO_SPAN seconds (None until they span AUTO_MIN_SPAN).
    want is None when the meter or its reset time is unknown."""
    now = time.time() if now is None else now
    if not hist:
        return None, None
    t1, u1, rs = hist[-1]
    try:
        hours = max((dt.datetime.fromisoformat(rs).timestamp() - now) / 3600, 0.25)
    except Exception:
        return None, None
    want = max(0.0, week_stop_at - u1) / hours
    span = [h for h in hist if now - h[0] <= AUTO_SPAN and same_reset(h[2], rs)]
    if len(span) < 2 or span[-1][0] - span[0][0] < (AUTO_MIN_SPAN if min_span is None else min_span):
        return want, None
    return want, max(0.0, span[-1][1] - span[0][1]) / ((span[-1][0] - span[0][0]) / 3600)


def auto_lanes(cap, want, got, busy, lo, hi):
    """The new --auto lane count. Ratio want/got moves the count (at most x1.5 or x2/3 a step; x1.5 when the meter has
    not moved at all). It rises only while the lanes are the limit (busy: most allowed lanes were running), not when
    the feed of ready issues is (more lanes would only wait); it falls when the week would be used up early."""
    if want is None or got is None:
        return cap
    f = 1.5 if got <= 0 else min(1.5, max(2 / 3, want / got))
    if f > 1 and not busy:
        return cap
    return int(max(lo, min(hi, round(cap * f))))


# ---------------------------------------------------------------- --sprint: the last hours before the weekly reset
# Measured 2026-12-09/10 (COLLABORATE.md, "Last night before your reset"): a lane's model call takes about 0.3-0.5 min an issue; one machine's FEED
# (claim, Haiku page screen, zooms) gives about 4-6 issues to read a minute, so most lanes wait for a ready issue.
# The feeder's Haiku screen (12 `claude -p --model haiku` processes at once, ~10 s a page, ~7 pages an issue) was the
# first limit; the Library of Congress image service (120 requests a minute, ~9 per issue) the next. A sprint runs the
# feeder with more screen calls and a third claim round, and as many lanes as memory allows (lanes only start for
# ready issues, so spare lanes cost nothing but a slot).
SPRINT_EVERY = int(os.environ.get("LANES_SPRINT_EVERY", "600"))      # seconds between sprint lane-count steps
SPRINT_MIN_SPAN = int(os.environ.get("LANES_SPRINT_MIN_SPAN", "1200"))  # meter span for the burn rate in a sprint
SPRINT_AUTO_HOURS = float(os.environ.get("LANES_SPRINT_AUTO_HOURS", "24"))  # --auto sprints this close to the reset
SPRINT_SCREEN_CALLS = int(os.environ.get("LANES_SPRINT_SCREEN_CALLS", "24"))   # the feeder's Haiku processes
SPRINT_FILLERS = int(os.environ.get("LANES_SPRINT_FILLERS", "3"))    # the feeder's claim+pre-locate rounds at once
SPRINT_PRE_POOL = int(os.environ.get("LANES_SPRINT_PRE_POOL", "32"))   # issues the feeder prepares at once
SCREEN_MB = screen_scale.SCREEN_MB     # one `claude -p --model haiku` screen process (235 MB at 4 pages a call)


def sprint_max_lanes(total_mb=None, cpus=None, screen_calls=SPRINT_SCREEN_CALLS):
    """machine_max_lanes less the memory of the feeder's Haiku screen processes in a sprint: a 16 GB, 4-core cloud
    session gets about 36 lanes."""
    if total_mb is None:
        total_mb = memory_mb()[0]
    cpus = cpus or os.cpu_count() or 4
    by_mem = (total_mb - 3072 - screen_calls * SCREEN_MB) // LANE_MB if total_mb else 40
    return int(max(4, min(400, by_mem, 25 * cpus)))


def sprint_lanes(cap, want, got, busy, lo, hi):
    """The new lane count in a sprint: x2 (up to hi) while the lanes are the limit (busy) and the weekly meter moves
    slower than the pace that reaches the target by the reset (or its rate is not known yet); otherwise kept. It
    never steps down for pace: in the last hours, usage not spent by the reset is lost, and reaching the weekly stop
    early only ends the run early (errors still cut it, as in --auto)."""
    if not busy or (want is not None and got is not None and got >= want):
        return int(max(lo, min(hi, cap)))
    return int(max(lo, min(hi, cap * 2)))


def hours_to_reset(hist, now=None):
    """Hours to the weekly reset from the newest meter reading in hist [(time, used_pct, resets_at)], or None."""
    now = time.time() if now is None else now
    try:
        return (dt.datetime.fromisoformat(hist[-1][2]).timestamp() - now) / 3600
    except Exception:
        return None


def sprinting(a, hist, want, got, now=None):
    """True for --sprint; with --auto alone, true when the weekly reset is less than SPRINT_AUTO_HOURS away and the
    meter moves slower than the pace that would reach --week-stop-at by then (a deadline-driven shortfall)."""
    if getattr(a, "sprint", False):
        return True
    if not getattr(a, "auto", False) or want is None or got is None or got >= want:
        return False
    h = hours_to_reset(hist, now)
    return h is not None and h <= SPRINT_AUTO_HOURS


def sprint_advice(want, got, rate_h, lim=None):
    """A log line for a sprint whose FEED (not the lane count) is the limit: how many sessions like this one (same
    --who; each its own machine or cloud session) the weekly pace needs. rate_h: issues read an hour here."""
    if want is None or got is None or got <= 0 or got >= want:
        return None
    k = -(-want // got)           # ceil
    s = (f"the feed is the limit here ({rate_h:.0f} issues read an hour, weekly meter {got:.2f}%/h; "
         f"{want:.2f}%/h reaches the target by the reset): about {int(k)} sessions like this one, under the same "
         f"--who, would keep that pace")
    five = (lim or {}).get("five_hour") or {}
    if five.get("used_pct") is not None:
        s += (f"; the 5-hour window ({five['used_pct']:g}% used) also caps it: a full window is about 12-15% of a "
              "week on the plans measured, so a 12-hour sprint spends at most about 3 windows")
    return s


def feeder_env(sprint=False):
    """The feeder's environment: its Haiku screen processes, claim rounds and pre-locate pool for this machine
    (scripts/markets/screen_scale.py: sprint-level or more where memory and cores allow, never below the old 12 / 2 /
    24); a sprint asks for at least SPRINT_SCREEN_CALLS / SPRINT_FILLERS / SPRINT_PRE_POOL where memory allows the
    calls (2026-12-10: on a session shared with other heavy jobs, memory ran out and the kernel killed the feeder).
    A setting the volunteer gave in the environment wins. Returns (env, settings)."""
    e = dict(os.environ)
    c = screen_scale.settings(e, floor=SPRINT_SCREEN_CALLS if sprint else None)
    if sprint:
        if not e.get("MARKET_FILLERS"):
            c["fillers"] = max(c["fillers"], SPRINT_FILLERS)
        if not e.get("MARKET_PRE_POOL"):
            c["pool"] = max(c["pool"], SPRINT_PRE_POOL)
    for k, v in screen_scale.ENV.items():
        e[v] = str(c[k])
    return e, c


def sprint_feeder_env():
    """The feeder's environment in a sprint (feeder_env(sprint=True))."""
    return feeder_env(True)[0]


# restart on new code without draining (scripts/markets/feeder.py, HANDOFF): lanes get this long to finish the issue
# they are reading; the feeder this long to record a claim in progress and finish issues being prepared
HANDOFF = os.environ.get("MARKET_HANDOFF", "1") != "0"
HANDOFF_WAIT = int(os.environ.get("LANES_HANDOFF_WAIT", "180"))
HANDOFF_FEEDER_WAIT = int(os.environ.get("LANES_HANDOFF_FEEDER_WAIT", "600"))


SCREEN_BROKEN_EXIT = 11      # this machine's Haiku page screen cannot work (no Pillow): not worth restarting


def screen_broken_here():
    """haiku_screen.broken_here(): the message (with the fix, `pip install pillow`) if the feeder's Haiku page screen
    would run here but cannot (Pillow missing), else None. 2026-12-10: on one volunteer's machines every page failed
    with "No module named 'PIL'" for a day; empty issues were closed on the OCR alone and the rest read unscreened."""
    if os.environ.get("LANES_SKIP_SCREEN_CHECK") == "1":      # tests with a fake feeder
        return None
    try:
        import haiku_screen
    except Exception as e:
        return (f"HAIKU SCREEN BROKEN HERE: scripts/markets/haiku_screen.py cannot be loaded ({type(e).__name__}: {e}). "
                f"Fix: `pip install pillow` if the error names PIL, else run `python3 scripts/doctor.py --who ...`.")
    return haiku_screen.broken_here()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", required=True, help='your name, e.g. "Jane Doe" (Codex too: the queue records it with the model this run reads with, e.g. "Jane Doe (GPT-6.1 Terra, xhigh)")')
    ap.add_argument("--stop", action="store_true", help="stop the lanes.py running for this --who gently (readers "
                    "finish their issue, unread issues are released) and wait for it to exit")
    ap.add_argument("--engine", choices=["claude", "codex"])
    ap.add_argument("--lanes", type=int, default=40, help="readers running at once")
    ap.add_argument("--issues-per-run", type=int, default=6, help="issues a lane reads before restarting fresh")
    ap.add_argument("--reader", choices=["single", "lean"], default=None,
                    help="single = single-shot reader (scripts/markets/single_reader.py: Claude Sonnet, Codex "
                         "GPT-6.1 Terra), lean = the agent lane (Claude: Opus; Codex: the old codex exec agent; reads "
                         "every issue itself). Default: the central setting in scripts/reader_settings.json, which "
                         "overrides this flag unless --pin")
    ap.add_argument("--model", default=None, help="default: the central setting (scripts/reader_settings.json), "
                    "which overrides this flag unless --pin")
    ap.add_argument("--effort", default=None, help="default: the central setting (scripts/reader_settings.json)")
    ap.add_argument("--pin", action="store_true", help="keep your --reader/--model/--effort even when the project's "
                    "central reader settings (scripts/reader_settings.json) say otherwise")
    ap.add_argument("--until", default=None, help="local time to stop, e.g. 07:30")
    ap.add_argument("--stop-at", type=float, default=None, help="optional, Claude only: use each 5-hour window up to "
                    "this percent, then let running readers finish, sleep until the window resets and go on (default: "
                    "no 5-hour limit; at the plan's own limit readers fail fast and lanes.py waits and retries)")
    ap.add_argument("--week-stop-at", type=float, default=97.0, help="stop for good when the weekly meter reaches this "
                    "percent: running readers finish, unread issues are released (default 97)")
    ap.add_argument("--auto", action="store_true", help="choose the lane count itself: start at --lanes and every 30 "
                    "min move it towards the pace that uses the weekly allowance (up to --week-stop-at) exactly by the "
                    "weekly reset, never above --max-lanes or what the feed keeps busy; fewer lanes on errors. Also "
                    "implies --wait-for-work 30 and keeps going after a feeder crash")
    ap.add_argument("--sprint", action="store_true", help="the last hours before the weekly reset (implies --auto): "
                    "start at the most lanes this computer's memory allows (with room for a bigger Haiku screen), "
                    "double them every 10 min while the weekly meter is behind the pace that reaches --week-stop-at "
                    "by the reset and the lanes (not the feed) are the limit, never fewer for pace; the feeder runs "
                    "more page-screen calls and claim rounds. Still stops at --week-stop-at and at the 5-hour limit. "
                    "The log says how many sessions (same --who) the pace needs when the feed is the limit")
    ap.add_argument("--max-lanes", type=int, default=None, help="--auto: never more lanes than this (default: what "
                    "this computer's memory and cores allow, see machine_max_lanes)")
    ap.add_argument("--min-lanes", type=int, default=4, help="--auto: never fewer lanes than this (default 4)")
    ap.add_argument("--wait-for-work", type=float, default=None, help="when no market_local work is open, wait this "
                    "many minutes and look again instead of exiting (default 0: exit; 30 with --auto)")
    ap.add_argument("--every-week", action="store_true", help="at --week-stop-at, sleep until the weekly meter resets "
                    "and go on, instead of exiting")
    ap.add_argument("--cmd", default=None, help="path of the claude or codex command")
    ap.add_argument("--codex-args", default=None, help="replace the default Codex sandbox flags of the agent lane "
                    "and of the single-shot reader's agent fallback (quoted string)")
    ap.add_argument("--max-issues", type=int, default=None, help="read at most this many issues, then stop (empty "
                    "issues finished automatically don't count)")
    ap.add_argument("--hours", type=float, default=None, help="stop after this many hours")
    ap.add_argument("--no-meter", action="store_true", help="run although the plan usage meter can't be read; needs "
                    "a budget: --max-issues N, --hours H or --until HH:MM (without it, a run whose meter stays "
                    "unreadable for 30 min stops)")
    ap.add_argument("--meter", action="store_true", help="Codex: read the Codex plan meter and stop at "
                    "--week-stop-at as before (same as QUEUE_CODEX_METER=1). Default for Codex: unmetered, it runs "
                    "until Codex's own usage limit, then waits and retries")
    ap.add_argument("--keep-cache", action="store_true", help="never delete cached page images, OCR or lane logs "
                    "under work/ (same as MARKET_KEEP_CACHE=1); the disk then fills, so watch its free space")
    a = ap.parse_args()
    if a.sprint:
        a.auto = True
    if a.meter:
        os.environ["QUEUE_CODEX_METER"] = "1"           # inherited by the feeder and the readers
    # Codex is unmetered by default (queue.CODEX_UNMETERED): no meter reads, no percentage stops, no budget needed
    a._metered = not (a.engine == "codex" and (os.environ.get("QUEUE_CODEX_METER") or "").strip().lower()
                      not in ("1", "true", "yes", "on"))
    if a.no_meter and a._metered and a.max_issues is None and a.hours is None and not a.until and not a.stop:
        ap.error("--no-meter needs a budget: --max-issues N, --hours H or --until HH:MM (it stops there by itself)")
    for k in ("max_issues", "hours"):
        if getattr(a, k) is not None and getattr(a, k) <= 0:
            ap.error(f"--{k.replace('_', '-')} must be more than 0")
    if a.engine == "codex":
        a.stop_at = None      # Codex plans may have no 5-hour window (or report it oddly): only the weekly limit applies
    if a.wait_for_work is None:
        a.wait_for_work = 30.0 if a.auto else 0.0
    LOGS.mkdir(parents=True, exist_ok=True)
    if a.stop:
        request_stop(a.who)
        return
    if not a.engine:
        ap.error("--engine claude or --engine codex is required")
    _lock = single_instance(a.who)  # noqa: F841
    t_run0 = time.time()
    reader_auth.clear_marker()          # a login failure of an earlier run is not this run's
    # the lanes print this after LOGIN EXPIRED: the exact command to start again with
    os.environ.setdefault("LANES_RESTART_CMD", reader_auth.restart_command())
    cmd0 = a.cmd or a.engine
    if not shutil.which(cmd0) and not Path(cmd0).exists():
        sys.exit(f"{cmd0} not found: install it and log in first")
    if a.engine == "codex":
        os.environ["QUEUE_METER"] = "codex"
    else:
        # each `done` would otherwise start a tiny claude call to read the meter, one per issue, under the queue lock
        os.environ["QUEUE_NO_LIMITS"] = "1"
    q = queue_mod()
    if a.engine == "codex":
        # the central reader setting (or --pin's) decides the model; the queue's --who records it
        c0 = reader_conf(a)
        a._codex_fixed = (c0["model"], c0["effort"])
        a.qwho = self_update.who_label(a.who, c0["model"], c0["effort"])
        if a.qwho != a.who:
            log(f"Codex: issues are recorded in the queue as {a.qwho!r} (the model and setting this run reads with)")
    g = q.model_gate(qwho(a), "market_local")
    if g:
        sys.exit(g)
    bh = screen_broken_here()
    if bh:
        # never run on a broken screen: give back what an earlier run still holds, and say exactly what to do
        st = feeder_state(qwho(a))
        if st.get("ready") or st.get("handed") or st.get("unreleased"):
            subprocess.run([PY, str(FEEDER), "release-left", "--who", qwho(a), "--why", "haiku screen broken on this "
                            "machine (no Pillow)"], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=1200)
        log(bh)
        print("\n" + bh + "\nlanes.py stopped: nothing was claimed. After the fix, start the same command again.",
              flush=True)
        sys.exit(SCREEN_BROKEN_EXIT)
    if a.keep_cache:
        os.environ["MARKET_KEEP_CACHE"] = "1"           # the feeder (and disk_guard) it starts delete nothing
    # the budget counts from the first start of this run: a self-update restart (same command line) keeps it
    if not os.environ.get("LANES_BUDGET_T0"):
        os.environ["LANES_BUDGET_T0"] = str(time.time())
        os.environ["LANES_BUDGET_N0"] = str(len(feeder_state(qwho(a)).get("finished", [])))
    a._t0, a._n0 = float(os.environ["LANES_BUDGET_T0"]), int(os.environ.get("LANES_BUDGET_N0") or 0)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)    # survive the terminal closing (also for the lanes it starts)
    stop = until_dt(a.until)
    lanes = {}            # lane -> (Popen, start time)
    fd = {"p": None}      # the running feeder
    # the feeder's screen settings, chosen once from this machine's memory and cores (logged below); the lanes'
    # memory cap leaves room for its screen processes
    fenv, fscr = feeder_env(a.sprint)
    if a.sprint:
        # never over memory: the most lanes memory allows with the sprint's Haiku screen processes, or --max-lanes
        # if lower
        hi = min(a.max_lanes or 10 ** 6, sprint_max_lanes(screen_calls=fscr["calls"]))
    else:
        hi = (a.max_lanes or machine_max_lanes(screen_calls=fscr["calls"])) if a.auto else a.lanes      # lane numbers 1..hi
    au = {"cap": hi if a.sprint else min(a.lanes, hi), "changed": time.time(), "peak": 0, "hist": [], "crashes": [],
          "reads": []}

    def set_width():
        """Tell the feeder how many lanes may run (it keeps 2x that many issues pre-located ahead)."""
        f = feed_dir(qwho(a)) / "lanes_width.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(str(au["cap"]), encoding="utf-8")

    def read_so_far():
        return max(0, len(feeder_state(qwho(a)).get("finished", [])) - a._n0)

    def start_feeder():
        set_width()
        extra = []
        if a.max_issues is not None:       # the feeder hands out no more than the budget has room for
            extra += ["--max-issues", str(max(1, a.max_issues - read_so_far()))]
        if a.hours is not None:
            extra += ["--hours", f"{max(0.01, (a._t0 + a.hours * 3600 - time.time()) / 3600):.3f}"]
        fd["p"] = subprocess.Popen([PY, str(FEEDER), "run", "--who", qwho(a), "--budget",
                                    "fixed", "--fixed-width", str(au["cap"]), "--notes",
                                    f"lanes.py {a.engine} x{au['cap']}" + (" sprint" if a.sprint else " auto" if a.auto else "")] + extra,
                                   cwd=ROOT, env=fenv, stdin=subprocess.DEVNULL, stdout=open(LOGS / "feeder.log", "a", encoding="utf-8"),
                                   stderr=subprocess.STDOUT)

    def stop_feeder():
        feeder = fd["p"]
        if not feeder:
            return
        subprocess.run([PY, str(FEEDER), "stop", "--who", qwho(a)], cwd=ROOT,
                       stdin=subprocess.DEVNULL, capture_output=True)
        # the feeder finishes the batch it is pre-locating (it can take minutes when loc.gov is slow), releases every
        # unread issue, then waits for readers; once it is only waiting (idle_stop), the readers are gone: end it
        t_end = time.time() + 900
        while feeder.poll() is None and time.time() < t_end and not feeder_state(qwho(a)).get("idle_stop"):
            time.sleep(5)
        if feeder.poll() is None:
            feeder.terminate()
        fd["p"] = None

    def release_left(why):
        """Release every issue the feeder still holds for readers (all lanes are stopped by now): unread, handed out
        to a lane that was ended, or whose release failed before. Returns the number not released."""
        st = feeder_state(qwho(a))
        if not (st.get("ready") or st.get("handed") or st.get("unreleased") or st.get("submit_pending")
                or st.get("empties_pending") or st.get("preparing")):    # (release-left also submits finished issues still waiting)
            return 0
        try:
            r = subprocess.run([PY, str(FEEDER), "release-left", "--who", qwho(a), "--why", why], cwd=ROOT,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=1200)
            log("queue cleanup: " + ((r.stdout + r.stderr).strip().splitlines() or ["?"])[-1])
        except (subprocess.TimeoutExpired, OSError) as e:
            log(f"queue cleanup: release did not finish ({e.__class__.__name__})")
        st = feeder_state(qwho(a))
        return len(st.get("unreleased", [])) + len(st.get("handed", {})) + len(st.get("ready", []))

    def shutdown(why="readers stopped before reading"):
        """Stop now: end the lanes, release every claimed issue no reader will finish (unread, and those the ended
        lanes were reading), then end the feeder. The cleanup completes before this returns, or says what is left."""
        for p, _ in lanes.values():
            if p.poll() is None:
                p.terminate()
        for p, _ in lanes.values():
            try:
                p.wait(30)
            except subprocess.TimeoutExpired:
                p.kill()
        lanes.clear()
        if fd["p"] or feeder_state(qwho(a)).get("handed"):
            release_left(why)      # before stop_feeder: otherwise it waits up to 15 min for readers that are gone
        stop_feeder()
        left = release_left(why)   # anything the feeder still held (e.g. a release it could not push)
        if left:
            log(f"queue cleanup: {left} claimed issues could not be released (the queue branch stayed busy): run "
                f"`{reader_auth.restart_command([str(FEEDER), 'release-left', '--who', qwho(a)])}` later; claims not "
                "released expire by themselves after 48 hours")
        else:
            log("queue cleanup: done (no claimed issue left unread)")

    def login_check():
        """A lane's reader CLI could not log in (marker from single_reader.py, or an agent lane's log): every lane
        would fail the same way. Stop them all, release the claims, print the one command to sign in, exit 10."""
        m = reader_auth.expired_since(t_run0)
        if not m:
            for p, _ in lanes.values():
                if p.poll() is not None and getattr(p, "log_path", None):
                    err = reader_auth.log_auth_error(p.log_path)
                    if err:
                        reader_auth.mark_expired(a.engine, err)
                        m = {"engine": a.engine, "error": err}
                        break
        if not m:
            return
        log(f"a reader's {a.engine} login failed ({(m.get('error') or '?')[:200]}): stopping every lane and "
            "releasing the claimed issues (not retried: every lane would fail the same way)")
        shutdown(f"{a.engine} login expired")
        log(reader_auth.expired_line(a.engine, os.environ["LANES_RESTART_CMD"]))
        sys.exit(10)

    def drain(why):
        """Stop gently: start no more lanes, have the feeder release unread issues and hand out nothing more (lanes then
        get WAIT or FINISHED after their current issue and exit), wait for the running lanes, then end the feeder."""
        log(f"{why}: no new lanes; running readers finish their issue; unread issues are released")
        subprocess.run([PY, str(FEEDER), "stop", "--who", qwho(a)], cwd=ROOT,
                       stdin=subprocess.DEVNULL, capture_output=True)
        t_end = time.time() + 1800
        while any(p.poll() is None for p, _ in lanes.values()) and time.time() < t_end:
            if stop and dt.datetime.now() >= stop:
                break
            time.sleep(10)
        shutdown()

    def handoff(why):
        """Restart on new code without draining (feeder.py HANDOFF): the feeder keeps its claimed and prepared issues
        for the restarted run instead of releasing them; running lanes finish their issue (`next` tells them FINISHED)
        for up to HANDOFF_WAIT seconds, then any still running are ended (the restarted run hands their issues out
        again). Falls back to drain() (release) if the feeder cannot hand off. Returns True if it handed off."""
        r = subprocess.run([PY, str(FEEDER), "stop", "--who", qwho(a), "--handoff"], cwd=ROOT,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not (r.stdout or "").startswith("HANDOFF"):
            drain(why)
            return False
        log(f"{why}: restarting without draining; running readers finish their issue (up to {HANDOFF_WAIT} s); the "
            "claimed and prepared issues are kept for the restarted run")
        t_end = time.time() + HANDOFF_WAIT
        while any(p.poll() is None for p, _ in lanes.values()) and time.time() < t_end:
            time.sleep(3)
        left = [p for p, _ in lanes.values() if p.poll() is None]
        for p in left:
            p.terminate()
        for p in left:
            try:
                p.wait(30)
            except subprocess.TimeoutExpired:
                p.kill()
        if left:
            log(f"ended {len(left)} lanes still reading after {HANDOFF_WAIT} s; the restarted run reads their issues again")
        lanes.clear()
        feeder = fd["p"]
        if feeder:
            # it records a claim in progress and lets issues being prepared finish (MARKET_HANDOFF_PREP_WAIT), then exits
            t_end = time.time() + HANDOFF_FEEDER_WAIT
            while feeder.poll() is None and time.time() < t_end and not feeder_state(qwho(a)).get("idle_stop"):
                time.sleep(2)       # (idle_stop: it was stopping anyway, released and waits only for readers)
            if feeder.poll() is None:
                log(f"the feeder did not hand off within {HANDOFF_FEEDER_WAIT} s: ending it (its state is kept)")
                feeder.terminate()
                try:
                    feeder.wait(30)
                except subprocess.TimeoutExpired:
                    feeder.kill()
            fd["p"] = None
        st = feeder_state(qwho(a))
        log(f"handed off: {len(st.get('ready') or [])} prepared issues, {len(st.get('preparing') or [])} to prepare, "
            f"{len(st.get('handed') or {})} to read again, {len(st.get('submit_pending') or [])} to submit")
        return True

    def on_signal(sig, frm):
        log("interrupted (Ctrl-C or kill): stopping lanes and releasing unread issues")
        shutdown()
        sys.exit(0)
    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)

    def sleep_until(t, why):
        """Sleep until POSIX time t (or --until). Returns False if --until comes first."""
        if stop and t >= stop.timestamp():
            log(f"{why}; the window resets after --until {stop:%H:%M}: done")
            return False
        log(f"{why}: sleeping until {dt.datetime.fromtimestamp(t):%Y-%m-%d %H:%M}")
        while time.time() < t:
            if stop_path(a.who).exists():
                return False
            if fd["p"] is None and not any(p.poll() is None for p, _ in lanes.values()):
                new = self_update.pending(upd, do_pull=True)
                if new:
                    self_update.reexec(new, log)     # nothing running: restart on main's new code at once
            time.sleep(min(15, max(1, t - time.time())))
        return True

    upd = {"start": self_update.START, "checked": time.time()}
    self_update.announce(log)
    rc = reader_conf(a)
    log(f"lanes started: {a.engine}" + f" ({rc['structure']} reader)" + ", " +
        (f"--sprint from {au['cap']} lanes (the most this computer's memory allows; at least {a.min_lanes})"
         if a.sprint else
         f"--auto from {au['cap']} lanes (between {a.min_lanes} and {hi})" if a.auto else f"{a.lanes} lanes") +
        f", for {qwho(a)}" + (f", until {stop:%H:%M}" if stop else "") +
        (f"; stops at {a.stop_at:g}% of each 5-hour window, " if a.stop_at is not None else "; ") +
        f"stops for good at {a.week_stop_at:g}% of the week"
        + (f"; budget: " + ", ".join(x for x in (f"{a.max_issues} issues" if a.max_issues is not None else "",
                                                  f"{a.hours:g} h" if a.hours is not None else "",
                                                  f"until {stop:%H:%M}" if stop else "") if x) if
           (a.max_issues is not None or a.hours is not None) else ""))
    log("feeder " + screen_scale.note(fscr))
    if not a._metered:
        log("Codex runs unmetered: no usage meter is read and nothing stops at a usage percentage (or "
            "--week-stop-at); when Codex's own usage limit is hit, readers release their issue and lanes.py pauses "
            "new lanes and retries. --max-issues / --hours / --until still cap the run. --meter (or "
            "QUEUE_CODEX_METER=1) turns the old meter back on.")
    elif a.no_meter:
        log("--no-meter: running without requiring a plan usage meter; it stops at the budget above. Readings are "
            "still honoured if the meter becomes readable. Watch your plan's usage page yourself.")
    if disk_guard_keep():
        log(disk_guard_warning())
    meter_lost = None     # since when the meter has been unreadable
    quick = []            # times of lanes that exited within 90 s
    quick_logs = []       # (time, log path) of those lanes: an unmetered run looks in them for a usage-limit error
    limit_pauses = 0      # unmetered: usage-limit pauses in a row (each waits longer, up to an hour)
    pause_until = 0.0
    last_meter = 0.0
    while True:
        login_check()
        if stop and dt.datetime.now() >= stop:
            log("reached --until: stopping")
            shutdown()
            break
        new = self_update.pending(upd, do_pull=True)
        if new:
            # main has new pipeline code: hand the claimed and prepared issues to the restarted run (handoff; lanes
            # finish the issue they are reading), then restart with the same command line on the new code
            if fd["p"] or lanes:
                if HANDOFF and qwho_after_update(a) == qwho(a):
                    handoff(f"main updated to {new[:10]}")
                else:
                    drain(f"main updated to {new[:10]}")
            self_update.reexec(new, log)
        if stop_path(a.who).exists():
            if fd["p"]:
                drain("stop requested (--stop)")
            stop_path(a.who).unlink(missing_ok=True)
            log("stopped on request")
            break
        why = budget_state(a, read_so_far())
        if why:
            if fd["p"] or lanes:
                drain(why)
            log(f"{why}: done")
            break
        if time.time() - last_meter >= METER_EVERY or (quick and len(quick) >= max(5, au["cap"] // 4)):
            lim = read_meters(a.engine, q) if a._metered else {}
            last_meter = time.time()
            if not a._metered:
                pass              # Codex unmetered: no reading, so no grace stop and no percentage stop
            elif meter_known(lim):
                if meter_lost is not None:
                    log(f"plan meter readable again ({meter_note(lim)})")
                meter_lost = None
            elif meter_lost is None:
                meter_lost = time.time()
                if not a.no_meter:
                    log(f"plan meter not readable ({q.meter_unavailable_reason(a.engine)}): lanes.py stops if it stays "
                        f"unreadable for {METER_GRACE // 60} min; to run without it, restart with --no-meter and "
                        "--max-issues N or --hours H")
            elif not a.no_meter and time.time() - meter_lost >= METER_GRACE:
                if fd["p"] or lanes:
                    drain(f"METER UNAVAILABLE for {METER_GRACE // 60} min")
                log(f"METER UNAVAILABLE for {METER_GRACE // 60} min: stopped rather than run without a usage limit. "
                    f"Why: {q.meter_unavailable_reason(a.engine)} To run without it, give an explicit budget: "
                    f"lanes.py --who \"{a.who}\" --engine {a.engine} --no-meter --max-issues N (or --hours H)")
                break
            v, t = meter_verdict(lim, a.stop_at, a.week_stop_at)
            wk = (lim or {}).get("seven_day") or {}
            if wk.get("used_pct") is not None:
                au["hist"] = [h for h in au["hist"] if time.time() - h[0] <= AUTO_SPAN and same_reset(h[2], wk.get("resets_at"))]
                au["hist"].append((time.time(), wk["used_pct"], wk.get("resets_at")))
            if v == "week":
                if fd["p"]:
                    drain(f"weekly meter at {meter_note(lim)} (limit {a.week_stop_at:g}%)")
                if a.every_week:
                    try:
                        t = dt.datetime.fromisoformat(wk["resets_at"]).timestamp() + 120
                    except Exception:
                        t = time.time() + 6 * 3600
                    quick, au["hist"] = [], []
                    if not sleep_until(max(t, time.time() + 600), f"weekly limit reached ({meter_note(lim)})"):
                        break
                    last_meter = 0.0
                    continue
                log(f"weekly limit reached ({meter_note(lim)}): done for this week")
                break
            if v == "pause":
                if fd["p"]:
                    drain(f"5-hour window used up to {meter_note(lim)} (limit {a.stop_at:g}%)")
                quick = []
                if not sleep_until(t, f"5-hour limit reached ({meter_note(lim)})"):
                    break
                last_meter = 0.0          # read again before starting anything
                continue
            if len(quick) >= max(5, au["cap"] // 4):
                quick = [] if time.time() < pause_until else quick     # already paused for them
            if quick and len(quick) >= max(5, au["cap"] // 4):
                quick = []        # acted on here; fewer quick exits than that are kept (they age out after 5 min)
                five = (lim or {}).get("five_hour") or {}
                limit_msg = None
                if not a._metered:
                    limit_msg = next((m for m in (reader_auth.log_limit_error(lp) for _, lp in reversed(quick_logs))
                                      if m), None)
                    quick_logs = []
                if limit_msg:
                    # Codex's own usage limit: the readers released their issues (nothing failed); wait and retry,
                    # longer each time it is still hit (15, 30, 60 min), and keep the lane count
                    wait = min(3600, 900 * 2 ** limit_pauses)
                    limit_pauses += 1
                    pause_until = time.time() + wait
                    log(f"CODEX USAGE LIMIT reached ({limit_msg[:200]}): the readers released their issues; no new "
                        f"lanes until {dt.datetime.fromtimestamp(pause_until):%H:%M}, then lanes.py tries again "
                        "(Ctrl-C or --stop to end the run)")
                elif five.get("used_pct") is not None and five["used_pct"] >= 98 and five.get("resets_at"):
                    # the plan's short (5-hour) window is full: lanes fail at once until it resets; wait for that
                    try:
                        pause_until = max(time.time() + 120, dt.datetime.fromisoformat(five["resets_at"]).timestamp() + 60)
                    except ValueError:
                        pause_until = time.time() + 900
                    log(f"lanes keep exiting at once and the 5-hour window is full ({meter_note(lim)}): no new lanes "
                        f"until {dt.datetime.fromtimestamp(pause_until):%H:%M}")
                else:
                    # lanes keep exiting at once but the meters look fine: some other error; don't spin
                    pause_until = time.time() + 900
                    log(f"lanes keep exiting at once ({meter_note(lim)}): pausing new lanes for 15 min; see the newest "
                        f"work/lanes/{a.engine}-*.log for why")
                    if a.auto and au["cap"] > a.min_lanes:
                        au.update(cap=max(a.min_lanes, int(au["cap"] * 0.7)), changed=time.time(), peak=0)
                        set_width()
                        log(f"--auto: {au['cap']} lanes after errors")
            if a.auto and not a._metered and time.time() - au["changed"] >= AUTO_EVERY:
                log(f"--auto: Codex unmetered: {au['cap']} lanes kept (up to {au['peak']} ran); the count changes "
                    "only on errors")
                au.update(changed=time.time(), peak=0)
            elif a.auto:
                want, got = week_pace(au["hist"], a.week_stop_at)
                sp = sprinting(a, au["hist"], want, got)
                if sp:          # a sprint measures the burn rate over a shorter span and steps every 10 minutes
                    want, got = week_pace(au["hist"], a.week_stop_at, min_span=SPRINT_MIN_SPAN)
                if time.time() - au["changed"] >= (SPRINT_EVERY if sp else AUTO_EVERY):
                    busy = au["peak"] >= 0.8 * au["cap"]
                    new = (sprint_lanes if sp else auto_lanes)(au["cap"], want, got, busy, a.min_lanes, hi)
                    tag = "--sprint" if a.sprint else "--auto (sprint: the reset is near and the week behind)" if sp else "--auto"
                    rd = read_so_far()
                    au["reads"] = [r for r in au["reads"] if time.time() - r[0] <= 3600] + [(time.time(), rd)]
                    r0 = au["reads"][0]
                    rate_h = (rd - r0[1]) / max((time.time() - r0[0]) / 3600, 1e-6) if len(au["reads"]) > 1 else 0.0
                    log(f"{tag}: weekly {wk.get('used_pct', '?')}%, want {want if want is None else round(want, 2)}%/h, "
                        f"got {got if got is None else round(got, 2)}%/h, up to {au['peak']} of {au['cap']} lanes ran"
                        + (f", {rate_h:.0f} issues read an hour" if len(au["reads"]) > 1 else "")
                        + (f": {new} lanes" if new != au["cap"] else ": lanes kept" +
                           ("" if busy or got is None or want is None or got >= want else
                            " (the feed of ready issues, not the lane count, is the limit)")))
                    adv = sprint_advice(want, got, rate_h, lim) if sp and not busy else None
                    if adv:
                        log(f"{tag}: {adv}")
                    au.update(cap=new, changed=time.time(), peak=0)
                    set_width()
        if fd["p"] is None:
            start_feeder()
            time.sleep(20)        # let the feeder queue its first issues
        feeder = fd["p"]
        st = feeder_state(qwho(a))
        if feeder.poll() not in (None, 0):
            au["crashes"] = [t for t in au["crashes"] if time.time() - t < 3600] + [time.time()]
            if feeder.returncode != 9 and (a.auto or a.wait_for_work) and len(au["crashes"]) <= 5:
                # unattended: a crash (network, a full queue branch) is retried; exit 9 (model or code check) is not
                log(f"the feeder stopped with an error (exit {feeder.returncode}): see work/lanes/feeder.log; "
                    f"starting it again in 2 minutes ({len(au['crashes'])} in the last hour)")
                fd["p"] = None
                if not sleep_until(time.time() + 120, "feeder restart"):
                    break
                continue
            log(f"the feeder stopped with an error (exit {feeder.returncode}): see work/lanes/feeder.log. Stopping.")
            shutdown()
            bh = feeder_state(qwho(a)).get("screen_broken")
            if bh:          # the feeder found this machine's screen broken mid-run (no Pillow): say so, do not restart
                log(bh)
                print("\n" + bh + "\nlanes.py stopped. After the fix, start the same command again.", flush=True)
                sys.exit(SCREEN_BROKEN_EXIT)
            break
        if st.get("done") or feeder.poll() is not None:
            login_check()      # a lane's login failure ends the feeder too: not "no work open"
            if not any(p.poll() is None for p, _ in lanes.values()):
                log(f"feeder finished and every lane is done: {len(st.get('finished', []))} issues read, "
                    f"{st.get('empty_done', 0)} empty issues finished")
                if feeder.poll() is None:
                    feeder.terminate()
                fd["p"] = None
                if a.wait_for_work > 0:
                    # no market_local work was open (the feeder waits 15 min for it first): more opens as paper-decade
                    # samples are read and issues are prepared; look again later instead of ending the week's run
                    if not sleep_until(time.time() + a.wait_for_work * 60, "no market_local work open"):
                        break
                    last_meter = 0.0
                    continue
                break
        login_check()          # before a lane that exited is forgotten (its log says why)
        for lane, (p, t0) in list(lanes.items()):
            if p.poll() is not None:
                took = time.time() - t0
                del lanes[lane]
                if took < 90:
                    quick.append(time.time())
                    if getattr(p, "log_path", None):
                        quick_logs.append((time.time(), p.log_path))
                else:
                    limit_pauses = 0      # a lane worked normally: the usage limit (if any) has passed
        quick = [t for t in quick if time.time() - t < 300]
        quick_logs = [x for x in quick_logs if time.time() - x[0] < 300]
        if time.time() >= pause_until and not st.get("done") and not st.get("stopping"):
            # start only as many lanes as the feed keeps busy: a lane with nothing to read stops (WAIT) instead of
            # polling, and every poll re-sends the lane's whole context. Lanes alive but not holding an issue
            # (starting up, or between issues in `finish --next`) will take ready issues first.
            alive = sum(1 for p, _ in lanes.values() if p.poll() is None)
            idle = max(0, alive - len(st.get("handed", {})))
            want = min(au["cap"] - len(lanes), len(st.get("ready", [])) - idle)
            why = machine_busy() if want > 0 else None
            if why:
                if int(time.time()) % 300 < 15:
                    log(f"no new lanes for now: {why}")
                want = 0
            for lane in range(1, hi + 1):
                if want <= 0:
                    break
                if lane in lanes:
                    continue
                f = open(LOGS / f"{a.engine}-{lane:02d}-{dt.datetime.now():%H%M%S}.log", "w", encoding="utf-8")
                lp = subprocess.Popen(lane_cmd(a, lane), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=f,
                                      stderr=subprocess.STDOUT, env=lane_env(a))
                lp.log_path = f.name
                lanes[lane] = (lp, time.time())
                want -= 1
                time.sleep(2)     # stagger the starts
        time.sleep(15)
        running = sum(1 for p, _ in lanes.values() if p.poll() is None)
        au["peak"] = max(au["peak"], running)
        if int(time.time()) % 300 < 15:
            log(f"{running} lanes running; read {len(st.get('finished', []))}, empty {st.get('empty_done', 0)}, "
                f"ready {len(st.get('ready', []))}, reading {len(st.get('handed', {}))}")
    if stop_path(a.who).exists():
        stop_path(a.who).unlink(missing_ok=True)
        log("stopped on request")


if __name__ == "__main__":
    main()
