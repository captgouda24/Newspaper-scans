#!/usr/bin/env python3
"""Rolling, self-pacing pipeline for market_local: keeps the right number of readers busy, no more, no less.

Two limits are balanced at once:
  * usage: spend the person's budget (points of their 5-hour meter) by the deadline, not faster, not slower;
  * wall clock: never leave readers idle for lack of flagged issues, and never start more readers than a
    session runs at once (MAX_WIDTH, measured) or than the Library of Congress feed can supply (one request
    a second, about 10 s per issue, so about 6 issues a minute per person).

How the coordinating Claude session uses it (from the repository root):
  1. Start the feeder in the background (Bash run_in_background):
       python3 scripts/markets/feeder.py run --who "<name>" --budget 10        # spend 10 points of the 5-hour meter
       python3 scripts/markets/feeder.py run --who "<name>" --budget window    # use this 5-hour window (stops at 95%)
     It claims issues in batches (one commit each), pre-locates them from the OCR, finishes the issues with nothing
     to read itself (several per commit), fetches the zooms of each flagged issue's regions (no model cost;
     scripts/markets/prefetch_zooms.py), queues the flagged ones, and re-reads the usage meter every few minutes to
     set WIDTH, the number of readers that should be running.
  2. Loop:
       python3 scripts/markets/feeder.py next     # prints the issues to start readers for now (WIDTH minus running)
     Start one scan-worker per printed issue, all in one turn, in the background. Each time a worker finishes:
       python3 scripts/markets/feeder.py finish <task_id> --tokens <its token count>
     then run `next` again and start whatever it prints. A reader that works issues itself one after another (a
     lanes.py lane) runs `finish <task_id> --next [--brief]` instead: it submits and prints the next issue. `next` prints FINISHED when the budget is spent and every
     reader is done; WAIT <s> when nothing is ready yet.
  3. To stop early: python3 scripts/markets/feeder.py stop   (stops claiming, releases unread issues, keeps running readers).
     `release-left --who NAME` releases every issue held for readers that are gone (unread, or handed out to a reader
     that stopped); scripts/lanes.py runs it when it ends its lanes, and a lane runs it when its CLI's login failed.
State lives in work/market-feed/<name>/ in the repository (state.json, log.txt; not committed).
"""
import argparse, collections, concurrent.futures, contextlib, datetime as dt, json, os, random, re, shutil, subprocess, sys, threading, time
from pathlib import Path
# Hugging Face downloads over plain HTTPS (huggingface.co, then its CDN us.aws.cdn.hf.co), never the Xet protocol:
# with the hf_xet package installed (it comes with recent huggingface_hub), hf_hub_download of a Xet-stored file also
# needs cas-server.xethub.hf.co, and where that host is not allowed it retries for minutes instead of failing
# (measured 2026-12-12: > 150 s; with this, 0.7 s over the two hosts the project's setup lists). Set before any
# import of huggingface_hub, which reads it once.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prefetch_zooms  # noqa: E402  pre-fetched zooms and the compact reader prompt
import compact_tsv  # noqa: E402  compact (TSV) reader output, converted to issue.json by `finish`
import haiku_screen  # noqa: E402  low-res Haiku page screen (notes/screen_test.md); MARKET_HAIKU_SCREEN=0 turns it off
import screen_scale  # noqa: E402  screen processes / claim rounds / pool from this machine's memory and cores
import spots  # noqa: E402  pinned spots: where a paper prints its local report (off unless MARKET_PIN_SPOTS=1)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rail_dates"))
import rail_tasks  # noqa: E402  rail_town / rail_segment tasks: claimed a few at a time ahead of market_local (RAIL_*)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "maps"))
import bluebook_tasks  # noqa: E402  bluebook_routes: road-guide pages from archive.org / HF, the fallback when LoC fails
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stat_tables"))
import table_tasks  # noqa: E402  stat_table / news_items: printed-table and GDJ news pages from archive.org / HF (fallback)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "coops"))
import coop_tasks  # noqa: E402  coop_cards: NARA T947 co-op record cards from HF (fallback; work/types/coop_cards.md)
sys.path.append(str(Path(__file__).resolve().parent.parent))     # appended: scripts/queue.py must not shadow `queue`
import loc_rate  # noqa: E402  LoC health (loc_rate.loc_down): the fallback starts while LoC is failing
# Side tasks: task types handed to the readers among the issues, each with its own module (prepare, rules,
# task_block, parse_reply, validate, write, check_out, agent_prompt, OUT_NAME): rail tasks (claimed a few at a time
# ahead of market_local) and the fallback types (FALLBACK_TYPES, claimed while no market_local issue can be prepared).
SIDE = {**{t: rail_tasks for t in rail_tasks.RAIL_TYPES}, **{t: bluebook_tasks for t in bluebook_tasks.TYPES},
        **{t: table_tasks for t in table_tasks.TYPES}, **{t: coop_tasks for t in coop_tasks.TYPES}}


def side_mod(kind):
    return SIDE.get(kind)
import importlib.util  # noqa: E402
# loaded by path: putting scripts/ on sys.path would shadow the stdlib `queue` with scripts/queue.py
_su_spec = importlib.util.spec_from_file_location("self_update", Path(__file__).resolve().parents[2] / "scripts" / "self_update.py")
self_update = importlib.util.module_from_spec(_su_spec)  # noqa: E402  a standalone `run` restarts itself on main's new code (lanes.py restarts its own feeder)
_su_spec.loader.exec_module(self_update)
import importlib.util as _ilu  # noqa: E402
_spec = _ilu.spec_from_file_location("disk_guard", Path(__file__).resolve().parent.parent / "disk_guard.py")
disk_guard = _ilu.module_from_spec(_spec); _spec.loader.exec_module(disk_guard)  # noqa: E702  prunes caches, low-disk stop

ROOT = Path(__file__).resolve().parent.parent.parent
MAX_WIDTH = 24          # 24 readers ran at once in one session in the 2026-12-06 test (the most tested, not a known limit)
START_WIDTH = 8
READER_MIN = 5.0        # typical minutes a reader takes (updated from measurements)
PACE_EVERY = 240        # seconds between usage-meter readings
STOP_AT_PCT = 95.0      # never push the 5-hour meter past this
WEEK_STOP_PCT = 97.0
CLAIM_TIMEOUT = float(os.environ.get("MARKET_CLAIM_TIMEOUT", "1200"))   # seconds; see fill()
CLAIM_CHUNK = int(os.environ.get("MARKET_CLAIM_CHUNK", "48"))     # issues per claim (24 until claims picked from a
# wide, front-weighted window, 2026-12-08: a bigger batch no longer means more collisions): one push however many
PRE_PARALLEL = int(os.environ.get("MARKET_PRE_PARALLEL", "12"))  # issues pre-located at once by `solo` (the shared loc.gov
# limiter, scripts/loc_rate.py, sets the real pace: more threads only stop one slow issue from holding up the rest)
PRE_POOL = int(os.environ.get("MARKET_PRE_POOL", "24"))   # issues a background `run` pre-locates at once (Feed)
FIRST_CHUNK = int(os.environ.get("MARKET_FIRST_CHUNK", "8"))   # a run's first claim: small, so the first issue is
# ready in about a minute, not after the claim of a whole chunk (the claim's time grows with its size)
FILLERS = int(os.environ.get("MARKET_FILLERS", "2"))   # claim+pre-locate rounds running at once: the next batch is
# claimed and pre-located while the last one finishes, instead of readers waiting through every claim push
# (2026-12-08: one round at a time fed 24 Claude lanes about 1 issue a minute on a busy queue)
SOLO_CHUNK = 12         # issues claimed at a time in solo mode (12 pre-locate at once (PRE_PARALLEL): a `solo` call
# still takes a minute or two; 6 a time cost a claim push and an empties push per 6 issues)
# Finished readings are submitted by the running feeder in batches (one done-many commit), not by each reader's
# `finish` (one commit and one wait for the machine-wide queue lock per issue: 85% of lane time, 2026-12-08).
# Empty issues found by a claim round wait in the same batch (state["empties_pending"]), so one commit carries both.
# 2026-12-09 (queue-state history, last 24 h): finish commits carried a median of 7 issues; 30% carried 1-3, because
# the 30 s timer fired long before 16 were waiting on all but the fastest machine, and every claim round pushed its
# empties separately. Machines finish 1-13 issues a minute, so 48 / 150 s makes every machine push its finishes at
# most every 2.5 minutes (the fastest: ~33 a commit; a 2-a-minute machine: ~5). Waiting readings are kept in the
# feeder's state.json (a restart submits them first; stop, drain and self-update submit them before exiting) and a
# claim lasts STALE_HOURS (48 h; 12 h if never heartbeated: heartbeat_round), so the wait costs nothing but 2.5 minutes
# of dashboard lag.
SUBMIT_BATCH = int(os.environ.get("MARKET_SUBMIT_BATCH", "48"))      # submit at once when this many are waiting
SUBMIT_EVERY = float(os.environ.get("MARKET_SUBMIT_EVERY", "150"))   # else when the oldest has waited this long (s)
# A lane waits at most this long for its next issue: readers run with the 5-minute prompt cache, and a wait past it
# re-writes the lane's whole context (~13k tokens) on the next turn; measured on 2026-12-08, 376 of 449 turns after
# a wait of 300 s or more missed the cache, none after a wait under 300 s. 240 s leaves room for the turn itself.
WAIT_CAP = int(os.environ.get("MARKET_WAIT_CAP", "240"))
LOOKAHEAD = int(os.environ.get("MARKET_LOOKAHEAD", "0"))   # issues kept ready at least (default: read_ahead; profiling)
# Railroad-date tasks (rail_town, rail_segment: notes/rail_dates.md, owner 2026-12-13: small, and they block the
# railroad study, so they go AHEAD of market_local, capped). A queue claim takes one --type, and this feeder claims
# only market_local, so the rail tasks come in through their own small claim: at most RAIL_BATCH of them, at most once
# every RAIL_EVERY seconds, and only while this machine holds fewer than RAIL_HELD unread ones. They are handed to the
# next free reader before any prepared issue (add_ready_rail puts them at the front). Claude readers only (a model
# gate would stop other engines); never in solo mode. At ~1 reading a minute per task, the cap keeps them at a few
# percent of a machine's reading, so market_local (Nebraska portal issues first) is never starved.
RAIL_BATCH = int(os.environ.get("MARKET_RAIL_BATCH", "3"))
RAIL_EVERY = float(os.environ.get("MARKET_RAIL_EVERY", "600"))
RAIL_HELD = int(os.environ.get("MARKET_RAIL_HELD", "4"))
RAIL_EMPTY_WAIT = 3600      # a rail type with no open task is not asked for again for an hour
# Fallback work (owner, 2026-12-14: readers sat idle while LoC was down, 503 from www.loc.gov and Cloudflare 525 from
# tile.loc.gov): when no market_local issue can be prepared, the feeder claims tasks whose images come from
# archive.org / Hugging Face, never LoC, in FALLBACK_TYPES order, and hands them out like rail tasks. It does so when
# (a) the queue has no market_local work for this machine, (b) LoC is failing (loc_rate.loc_down: repeated 5xx/52x
# or no answer), (c) no market_local issue became ready for FALLBACK_IDLE seconds while readers wait, or (d) lanes sit
# idle with nothing ready for FALLBACK_STARVED seconds (FALLBACK_STARVED below). It holds at
# most about one fallback task per lane, so when LoC answers again market_local is first again at once (its issues
# go on the ready list as before; fallback tasks are appended after them). MARKET_FALLBACK_TYPES="" turns it off.
# Types, in claim order (owner 2026-12-14): bluebook_routes, news_items (Grain Dealers' Journal pages, source
# news_items_gdj), stat_table; all read from page images on archive.org / Hugging Face (table_tasks refuses a LoC URL).
# coop_cards (NARA T947 co-op record cards, images on Hugging Face; owner 2026-12-17: high value, first after
# bluebook_routes, which is nearly finished).
# Who: Claude readers, and Codex single-shot lanes (single_reader.py rail_one: `codex exec` with the images attached)
# once their --who (the lane's model and setting) passed the type's calibration (calibrate_side: the gold pages read
# with the lane's own reader, recorded by queue.py calibrate-score; queue.py model_gate lets a calibrated non-Claude
# --who claim CALIBRATED_TYPES). A Codex agent lane (the fallback when single-shot calls fail) is never handed one
# (cmd_next: side tasks go only to readers that ask with --tsv, i.e. single_reader.py, or to Claude). Gemini runs only
# `feeder.py solo` (no lanes engine), where no fallback work is claimed.
FALLBACK_TYPES = tuple(t.strip() for t in os.environ.get("MARKET_FALLBACK_TYPES",
                                                         "bluebook_routes,coop_cards,news_items,stat_table").split(",")
                       if t.strip() in SIDE and t.strip() not in rail_tasks.RAIL_TYPES)
FALLBACK_ENGINES = ("claude", "codex")
FALLBACK_BATCH = int(os.environ.get("MARKET_FALLBACK_BATCH", "4"))
FALLBACK_IDLE = float(os.environ.get("MARKET_FALLBACK_IDLE", "300"))
# (d) lanes starved (2026-12-18: LoC item JSON answered 503/429 for hours; market_local issues trickled in one at a
# time, each reset (c)'s clock and was read at once, so 10-16 of 26 lanes sat idle and (c) never fired): fewer
# readers busy than the width and no market_local issue on the ready list for FALLBACK_STARVED seconds in a row.
FALLBACK_STARVED = float(os.environ.get("MARKET_FALLBACK_STARVED", "90"))
_STARVED_SINCE = {}     # feed dir -> when its lanes were first seen starved (fallback_reason (d))
FALLBACK_EMPTY_WAIT = 1800  # a fallback type with no open task (or a failed calibration) is not asked for for 30 min
MARKET_CLAIMS = os.environ.get("MARKET_LOCAL_CLAIMS", "1") != "0"   # 0: claim only side/fallback work (tests; a long LoC outage)


def read_ahead(width):
    """Issues a background `run` keeps claimed ahead of its readers (ready + being prepared + being claimed): its whole
    pre-locate pool (PRE_POOL) plus one ready issue a reader, and at least 2 x width as before.
    Why (2026-12-12, queue done records 18:40-22:40 UTC): it was max(4, 2 x width), which tied the FEED to the lane
    count. Readers take under a minute an issue and about half the issues prove empty in preparation (no reader at
    all), so machines run with few lanes were starved of prepared issues, not of lanes: lanes.py x6 finished ~112
    issues an hour, x10 ~131, x16 ~200, x24 (sprint) ~490, x32 ~670, i.e. about read-ahead / preparation time. The
    pool (screen_scale: from the machine's memory and cores) is the preparation capacity; keeping it full is what the
    sprint's 2 x 24 = 48 did. MARKET_LOOKAHEAD still sets a floor."""
    return max(4, 2 * width, PRE_POOL + width, LOOKAHEAD)
T0 = time.time()         # when this command started
STATUS_CHECK_EVERY = 60  # seconds between `queue.py status` runs (they rebuild the dashboard when it is 5 minutes old)


def now():
    return dt.datetime.now(dt.timezone.utc)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "anon"


def sdir(who):
    d = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / slug(who)
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(d):
    f = d / "state.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


_LR = {}


def _loc_rate():
    # loaded by path: putting scripts/ on sys.path would let scripts/queue.py shadow Python's own `queue` module
    if "m" not in _LR:
        import importlib.util
        spec = importlib.util.spec_from_file_location("loc_rate", ROOT / "scripts" / "loc_rate.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _LR["m"] = m
    return _LR["m"]


def stat(kind, **kw):
    """one profiling event (feeder `run` with MARKET_PREP_PROFILE=1; scripts/loc_rate.py stat(), prep_profile.py)"""
    _loc_rate().stat(kind, **kw)


def profile_on(d):
    """MARKET_PREP_PROFILE=1: every process of this feeder (run, next/finish, prelocate, zoom fetches) appends its
    profiling events to <feeder dir>/prep_stats.jsonl (scripts/markets/prep_profile.py sums it up)"""
    if os.environ.get("MARKET_PREP_PROFILE") == "1" and not os.environ.get("LOC_RATE_STATS"):
        os.environ["LOC_RATE_STATS"] = str(d / "prep_stats.jsonl")
    return bool(os.environ.get("LOC_RATE_STATS"))


class Stages:
    """Seconds spent in each preparation stage of one issue (profiling): `with st("screen"): ...`, then st.done()."""
    ACTIVE = collections.Counter()      # stage -> issues in it right now (the profiling sampler reads it)
    _L = threading.Lock()

    def __init__(self, tid):
        self.tid, self.t0, self.s = tid, time.time(), {}

    @contextlib.contextmanager
    def __call__(self, name):
        t = time.time()
        with Stages._L:
            Stages.ACTIVE[name] += 1
        try:
            yield
        finally:
            with Stages._L:
                Stages.ACTIVE[name] -= 1
            self.s[name] = round(self.s.get(name, 0.0) + time.time() - t, 2)

    def done(self, **kw):
        stat("issue", issue=self.tid, total=round(time.time() - self.t0, 2), stages=self.s, **kw)


def _lock_file(f):
    _loc_rate()._lock(f)


def pid_alive(pid):
    """True if process `pid` is running. Never signals it (os.kill(pid, 0) would end the process on Windows)."""
    if not pid:
        return False
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259           # STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (OSError, ProcessLookupError, ValueError):
        return False
    return True


@contextlib.contextmanager
def locked(d):
    """Exclusive lock on the feeder's state: many reader processes (scripts/lanes.py) call next/finish at once."""
    with open(d / "state.lock", "a+", encoding="utf-8") as f:
        _lock_file(f)
        try:
            yield
        finally:
            _loc_rate()._unlock(f)


def save(d, s):
    tmp = d / "state.json.tmp"
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    tmp.replace(d / "state.json")


def log(d, msg):
    line = f"{now().strftime('%H:%M:%S')} {msg}"
    with open(d / "log.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


GOOD_IIIF = re.compile(r"service:ndnp:[a-z]+:batch_[a-z0-9_]+:data:[a-z0-9]+:[0-9a-z]+:\d{10}:\d{4}$", re.I)


def _kill_tree(p):
    """End a timed-out queue command AND its git child. Killing only queue.py (subprocess.run's timeout) left its git
    push/rebase running in the queue folder after the machine's queue lock was free again; the next queue command then
    took the lock, removed that git's live index.lock as stale and ran git in the same folder at the same time."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=60)
        else:
            os.killpg(p.pid, 9)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def q(*args, timeout=600):
    """Run a queue command. A command that hangs (a busy queue branch) comes back as a failure with returncode 124
    instead of raising, so the caller retries it as it would any failed queue command. On a timeout the command and
    its git children are all ended (own process group), so no git keeps running in the queue folder unlocked."""
    kw = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True})
    p = subprocess.Popen([sys.executable, str(ROOT / "scripts/queue.py"), *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                         **kw)
    try:
        out, err = p.communicate(timeout=timeout)
        return subprocess.CompletedProcess(p.args, p.returncode, out, err)
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        try:
            out, _ = p.communicate(timeout=30)
        except Exception:
            out = ""
        return subprocess.CompletedProcess(p.args, 124, out or "", f"queue.py {args[0]} timed out after {timeout} s")


def submit_empties(who, d, new=(), force=None):
    """Queue issues with nothing to read (state["empties_pending"]) and submit them with the waiting readings in one
    done-many commit (submit_readings). A running background feeder waits for a full batch or SUBMIT_EVERY like the
    readings; elsewhere (solo, a stopping feeder, force=True) they go at once. Returns the number still waiting."""
    with locked(d):
        s = load(d) or {}
        if new:
            t = time.time()
            s["empties_pending"] = s.get("empties_pending", []) + [{**e, "at": e.get("at", t)} for e in new]
            save(d, s)
        if force is None:
            force = bool(s.get("solo") or s.get("stopping") or s.get("pid") != os.getpid())
    return submit_readings(who, d, force=force)


def submit_readings(who, d, force=False):
    """Submit finished readings (queued by `finish` in state["submit_pending"]) and empty issues (empties_pending) in
    one done-many commit, when SUBMIT_BATCH are waiting, the oldest has waited SUBMIT_EVERY seconds, or with force. A
    failed commit keeps them to retry; an issue the queue refuses for good (NOT_DONE: not this person's claim any
    more) is logged and dropped. Only issues the queue accepted count in submitted / empty_done.
    Returns the number still waiting."""
    with locked(d):
        s = load(d) or {}
        pend, emp = s.get("submit_pending", []), s.get("empties_pending", [])
        if not pend and not emp:
            return 0
        if not force and len(pend) + len(emp) < SUBMIT_BATCH and \
                time.time() - min(e.get("at", 0) for e in pend + emp) < SUBMIT_EVERY:
            return len(pend) + len(emp)
        s["submit_pending"], s["empties_pending"] = [], []
        save(d, s)
    f = d / "readings.json"
    f.write_text(json.dumps([{k: e.get(k, 0 if k in ("items", "tokens") else "") for k in
                              ("id", "results", "items", "tokens", "notes")} for e in pend + emp]), encoding="utf-8")
    r = q("done-many", "--who", who, "--file", str(f))
    refused = dict(re.findall(r"^NOT_DONE (\S+): (.*)$", r.stdout or "", re.M))
    ok = r.returncode == 0 or (r.returncode == 2 and refused)
    if ok:
        for tid, why in refused.items():
            log(d, f"queue refused the reading of {tid} ({why}); its results stay in its workdir")
    else:
        log(d, f"done-many failed for {len(pend)} readings and {len(emp)} empty issues; keeping them to retry: "
               f"{r.stdout[-300:]}{r.stderr[-300:]}")
    with locked(d):
        s = load(d) or {}
        if ok:
            s["submitted"] = s.get("submitted", 0) + sum(1 for e in pend if e["id"] not in refused)
            s["empty_done"] = s.get("empty_done", 0) + sum(1 for e in emp if e["id"] not in refused)
            s.setdefault("refused", []).extend(refused)
        else:
            s["submit_pending"] = pend + s.get("submit_pending", [])
            s["empties_pending"] = emp + s.get("empties_pending", [])
        save(d, s)
        return len(s.get("submit_pending", [])) + len(s.get("empties_pending", []))


def _feeder_alive(s):
    """True when a background `run` feeder is running for this state and will submit queued readings."""
    # submits_pid: only a feeder started from this code submits queued readings. A feeder process started before
    # this change (main is pulled into a running checkout by every claim) would leave them unsubmitted.
    return bool(s and s.get("pid") and s.get("submits_pid") == s["pid"] and not s.get("solo") and not s.get("done")
                and not s.get("idle_stop") and pid_alive(s["pid"]))


# Heartbeats (owner, 2026-12-11): a claim never heartbeated is taken again queue.STALE_UNWORKED_HOURS (12 h) after it
# was claimed, so the feeder heartbeats the claims it holds (preparing, ready, being read, read but not yet submitted)
# in one commit per round: every claim at the feeder's start (it may be an old state's), an issue handed to a reader
# whose claim or last heartbeat is over HB_READ old, anything else over HB_REFRESH old. A claim is fresh when it is
# made (prep starts at once), so a normal issue, read within the hour, never needs one. An id the queue reports LOST
# (not this person's open claim any more: re-claimed after it went stale) is taken out of `ready` and not read.
HB_EVERY = 600       # seconds between heartbeat rounds
HB_READ = 3600       # an issue handed to a reader is heartbeated if its claim/heartbeat is older than this
HB_REFRESH = 2 * 3600


def held_ids(s):
    """Task ids of the claims this feeder state holds: preparing, ready, handed out, finished but not submitted."""
    ids = [x["claimed"] for x in s.get("preparing", [])] + [x["task_id"] for x in s.get("ready", [])] + \
        list(s.get("handed", {})) + [x["task_id"] for x in s.get("unreleased", [])] + \
        [e["id"] for e in s.get("submit_pending", []) + s.get("empties_pending", [])]
    return list(dict.fromkeys(ids))


def hb_due(s, t=None):
    """The held claims that need a heartbeat now (rules above). s["hb"]: {task id: time of its claim or last beat}."""
    t = time.time() if t is None else t
    hb = s.get("hb") or {}
    handed = s.get("handed", {})
    return [x for x in held_ids(s) if x not in hb or t - hb[x] > (HB_READ if x in handed else HB_REFRESH)]


def heartbeat_round(who, d):
    """One heartbeat commit for the claims due (hb_due). Returns (beaten, lost)."""
    with locked(d):
        s = load(d) or {}
        due = hb_due(s)
    if not due:
        return 0, []
    r = q("heartbeat", "--who", who, "--id", *due, timeout=300)
    lost = re.findall(r"^LOST (\S+)$", r.stdout or "", re.M)
    ok = r.returncode == 0
    with locked(d):
        s = load(d) or {}
        hb = s.get("hb") or {}
        held = set(held_ids(s))
        if ok:
            t = time.time()
            for x in due:
                if x not in lost:
                    hb[x] = t
        s["hb"] = {k: v for k, v in hb.items() if k in held and k not in lost}
        if lost:
            gone = set(lost)
            s["ready"] = [x for x in s.get("ready", []) if x["task_id"] not in gone]
            s["preparing"] = [x for x in s.get("preparing", []) if x["claimed"] not in gone]
        save(d, s)
    if lost:
        log(d, f"{len(lost)} claims are no longer ours (taken again after going stale): not read here")
    if not ok:
        log(d, f"heartbeat of {len(due)} claims failed; retrying next round: {(r.stdout + r.stderr).strip()[-200:]}")
    return (len(due) - len(lost) if ok else 0), lost


def note_claimed(d, tasks):
    """A claim is fresh when made: record its time so no heartbeat is sent for it before HB_REFRESH."""
    with locked(d):
        s = load(d) or {}
        hb = s.setdefault("hb", {})
        t = time.time()
        for x in tasks:
            hb[x["claimed"]] = t
        save(d, s)


def readable(it):
    """an item a reader can be handed: prepared (params file, regions). `cancel_pending` gives back bare
    {"task_id"} stubs of issues claimed but never prepared; those are released, never handed out (2026-12-12: a
    restart put 44 stubs in `ready` and every lane died on KeyError: 'regions')."""
    return isinstance(it, dict) and "params_file" in it and "regions" in it and "workdir" in it


def split_readable(items):
    """(items a reader can read, stubs to release)"""
    items = list(items)
    return [x for x in items if readable(x)], [x for x in items if not readable(x)]


def release_many(who, items, notes, tries=6):
    """Release claims in one queue commit, retrying on push contention. Returns the items still not released."""
    ids = [it["task_id"] for it in items]
    for n in range(tries):
        r = q("release", "--who", who, "--id", *ids, "--notes", notes, *(("--no-status",) if _STATUS_LOOP else ()))
        if r.returncode == 0 or "Nothing released:" in (r.stdout or "") + (r.stderr or ""):
            return []         # (an id no longer claimed by this person is skipped: nothing left to release)
        time.sleep(min(120, 15 * (n + 1)))
    return items


DISK_EVERY = 300     # seconds between disk housekeeping rounds (scripts/disk_guard.py)
METER_GRACE = int(os.environ.get("MARKET_METER_GRACE", "1800"))   # a metered run whose meter is gone this long stops
NO_WORK_GRACE = 900   # the queue can run dry for a while (push contention, decades opening): stop only after 15 min of it


def meter():
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts/queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.limits_probe()


def probe_for(who):
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts/queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.other_probe(who) if m.non_claude(who) else None


def queue_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts/queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def engine_for(who, qm=None):
    """Which plan meter belongs to this --who: "gemini", "codex" or "claude" (as doctor.py guesses it)."""
    qm = qm or queue_mod()
    mod = qm.model_in_who(who or "").lower()
    if re.search(r"gemini", mod) or (not mod and qm.agent_kind() == "gemini"):
        return "gemini"
    if qm.non_claude(who):
        return "codex"
    return "claude"


# ---------------------------------------------------------------- run budgets (any mode; required with --no-meter)
EXIT_NO_METER = 8      # the plan meter can't be read and no explicit budget was given (--no-meter --max-issues/--hours)
EXIT_SCREEN_BROKEN = 9  # the Haiku screen can't work on this machine (no Pillow): lanes.py does not restart on 9


def budget_from_args(s, a):
    """The budget {"max_issues", "until", "n0"} that --max-issues / --hours give, counted from now, or None."""
    mx, hours = getattr(a, "max_issues", None), getattr(a, "hours", None)
    if mx is None and hours is None:
        return None
    return {"max_issues": mx, "n0": len(s.get("finished", [])),
            "until": (now() + dt.timedelta(hours=hours)).isoformat() if hours is not None else None,
            "set_at": now().isoformat()}


def budget_left(s):
    """(issues that may still be handed out, or None for no issue cap; why the budget is spent, or None)."""
    b = s.get("limit") or {}
    if b.get("until") and now() >= dt.datetime.fromisoformat(b["until"]):
        return 0, f"time budget reached (--hours, until {dt.datetime.fromisoformat(b['until']).astimezone():%H:%M})"
    if b.get("max_issues") is None:
        return None, None
    read = len(s.get("finished", [])) - int(b.get("n0") or 0)
    if read >= b["max_issues"]:
        return 0, f"issue budget reached ({read} of --max-issues {b['max_issues']} read)"
    return max(0, b["max_issues"] - read - len(s.get("handed") or {})), None


def budget_note(b):
    if not b:
        return ""
    parts = []
    if b.get("max_issues") is not None:
        parts.append(f"at most {b['max_issues']} issues")
    if b.get("until"):
        parts.append(f"until {dt.datetime.fromisoformat(b['until']).astimezone():%Y-%m-%d %H:%M}")
    return " and ".join(parts)


def no_meter_message(who, engine, reason, cmdname):
    w = f'"{who}"'
    return (f"METER UNAVAILABLE: the plan usage meter can't be read here: {reason}\n"
            f"Without it nothing can stop this run at a usage percentage (e.g. 90% of your week), so it does not run "
            f"unmetered by default. Ask the human how much to do, then give that budget explicitly:\n"
            f"  python3 scripts/markets/feeder.py {cmdname} --who {w} --no-meter --max-issues 20   (a number of issues)\n"
            f"  python3 scripts/markets/feeder.py {cmdname} --who {w} --no-meter --hours 2         (a time)\n"
            f"It stops at that budget by itself; watch your plan's usage page yourself meanwhile.")


def check_no_meter_args(ap, a):
    if getattr(a, "meter", False):
        os.environ["QUEUE_CODEX_METER"] = "1"         # opt back in to the Codex plan meter (inherited by readers)
    if (getattr(a, "no_meter", False) and getattr(a, "max_issues", None) is None and getattr(a, "hours", None) is None
            and not queue_mod().meter_off(engine_for(a.who))):
        ap.error("--no-meter needs a budget: --max-issues N or --hours H (the run stops there by itself)")
    for k in ("max_issues", "hours"):
        v = getattr(a, k, None)
        if v is not None and v <= 0:
            ap.error(f"--{k.replace('_', '-')} must be more than 0")


# ---------------------------------------------------------------- pacing
def pace(s, lim):
    """Set s['width'], the number of readers that should run, from the usage meters and the feed.

    Every meter the account reports (5-hour, weekly) is a constraint: for each, the points left (the person's budget
    on that meter, else up to the stop line) divided by the minutes to its deadline give the burn rate that would use
    exactly that much. The measured burn rate over the last readings is compared with each; the tightest meter decides.
    The width moves by that ratio (at most x2 or /2 per reading; x2 when the meter has not moved at all, i.e. far
    under budget), and never above what the session runs at once or the LoC feed can keep busy."""
    t = now()
    wins = {k: v for k, v in (lim or {}).items() if isinstance(v, dict) and v.get("used_pct") is not None}
    if not wins:
        s["pace_note"] = "no meter reading (no plan limits?): width kept"
        return
    lm = s.setdefault("last_meter", {})
    sp = s.setdefault("spent_by", {})
    for k, w in wins.items():
        p = lm.get(k)
        if p and p.get("reset") == w.get("resets_at"):
            sp[k] = sp.get(k, 0.0) + max(0.0, w["used_pct"] - p["u"])
        elif p:                                # that window reset since the last reading
            sp[k] = sp.get(k, 0.0) + w["used_pct"]
        else:
            sp.setdefault(k, 0.0)
        lm[k] = {"u": w["used_pct"], "reset": w.get("resets_at")}
    s["spent"] = sp.get("five_hour", sp.get("seven_day", 0.0))
    hist = s.setdefault("burn", [])
    hist.append({"at": t.isoformat(), "spent_by": dict(sp)})
    del hist[:-4]
    el = (t - dt.datetime.fromisoformat(hist[0]["at"])).total_seconds() / 60
    factor, notes, stop = 2.0, [], False
    if "five_hour" not in wins and s["budget"] != "window" and s.get("week_budget") is None:
        s["week_budget"] = 1.0    # the 5-hour budget cannot be measured without a 5-hour reading: be cautious
        notes.append("no 5-hour reading: holding to 1 point of the weekly meter (give --week-budget to change)")
    user_deadline = dt.datetime.fromisoformat(s["deadline"]) if s.get("deadline") else None
    for k, w in wins.items():
        u = w["used_pct"]
        reset = dt.datetime.fromisoformat(w["resets_at"]) if w.get("resets_at") else t + dt.timedelta(hours=5)
        line = STOP_AT_PCT if k == "five_hour" else WEEK_STOP_PCT
        room = line - u
        if k == "five_hour" and s["budget"] != "window":
            room = min(room, float(s["budget"]) - sp[k])
        if k == "seven_day" and s.get("week_budget") is not None:
            room = min(room, float(s["week_budget"]) - sp[k])
        deadline = min(reset, user_deadline) if user_deadline else reset
        if k == "seven_day" and s.get("week_budget") is not None and not user_deadline:
            # a weekly budget is spent over one working window (5 hours from the start), not the rest of the week
            deadline = min(reset, dt.datetime.fromisoformat(s.get("started") or t.isoformat()) + dt.timedelta(hours=5))
        if k == "seven_day" and s.get("week_budget") is None and "five_hour" in wins:
            deadline = reset                  # weekly is only a ceiling when the 5-hour meter carries the budget
        mins = max((deadline - t).total_seconds() / 60, 1.0)
        if room <= 0.5:
            stop = True
            notes.append(f"{k} {u:.0f}%: budget reached")
            continue
        want = room / mins
        got = (sp[k] - hist[0]["spent_by"].get(k, 0.0)) / el if el >= 3 else None
        f = 1.0 if got is None else (2.0 if got <= 0 else min(2.0, max(0.5, want / got)))
        factor = min(factor, f)
        notes.append(f"{k} {u:.0f}% (spent {sp[k]:.1f}, room {room:.1f} in {mins:.0f} min, want {want:.3f}/min, "
                     f"got {('%.3f' % got) if got is not None else 'n/a'}/min)")
    w0 = s["width"]
    if stop:
        s["stopping"], s["width"] = True, 0
        s["pace_note"] = "; ".join(notes) + ": stopping"
        return
    if el < 3:
        factor = 1.0
    feed_cap = max(2, round(s.get("flag_rate", 3.0) * s.get("reader_min", READER_MIN) * 1.3))
    s["width"] = int(min(MAX_WIDTH, feed_cap, max(1, round(w0 * factor))))
    s["pace_note"] = "; ".join(notes) + f"; width {w0} -> {s['width']} (session cap {MAX_WIDTH}, feed cap {feed_cap})"


def lanes_width(d):
    """The lane count scripts/lanes.py --auto wants now (it writes WIDTH_FILE in the feeder's folder), or None. Sets
    how many issues the feeder keeps claimed and pre-located ahead (2 x width)."""
    try:
        return max(1, int((d / WIDTH_FILE).read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        return None


WIDTH_FILE = "lanes_width.txt"


# ---------------------------------------------------------------- background loop
UPDATE_TO = []      # cmd_run: main moved; main() restarts the feeder once cmd_run has stopped cleanly

# Restart without draining (2026-12-12). Before, a restart on new code (self-update, lanes.py's or the feeder's own)
# stopped the feeder like `stop`: every claimed and already screened issue in the read-ahead was released ("feeder
# stopped before reading", "readers stopped before reading"), the new process claimed and screened others from
# scratch, and the machine waited ~4 minutes for its first ready issue. On 2026-12-12 (5 pushes to scripts/, 157
# machine restarts) that released ~2,990 claimed+screened issues, ~8% of the day's screen work. Now a restart HANDS
# OFF: the state file (work/market-feed/<who>/state.json) already holds everything (ready = prepared issues,
# preparing = claimed, not yet prepared, handed = being read, submit_pending = read, not yet submitted), so the old
# process only stops claiming, lets a claim in progress record its issues and issues being prepared finish if quick
# (HANDOFF_PREP_WAIT), keeps the rest under "preparing", marks the state "handoff" and exits; the new process adopts
# it all (cmd_run). Readers: under lanes.py (`stop --handoff`) `next` tells lanes FINISHED, they finish the issue they
# are reading and exit (lanes.py ends any still running after LANES_HANDOFF_WAIT; the new run hands their issues out
# again); a standalone feeder's own readers (a Claude session's subagents) go on reading across the restart
# (keep_handed). MARKET_HANDOFF=0 restores the old drain-and-release restart.
HANDOFF = os.environ.get("MARKET_HANDOFF", "1") != "0"
HANDOFF_PREP_WAIT = float(os.environ.get("MARKET_HANDOFF_PREP_WAIT", "90"))   # s for issues being prepared to finish
HANDOFF_MAX_AGE = 1800      # s: a handoff no new run took up by then is stale (lanes FINISHED, finish queues) no more


def handoff_live(s):
    """True while a restart's handoff waits for the new process: the state says so and is recent"""
    h = (s or {}).get("handoff")
    return isinstance(h, dict) and time.time() - h.get("at", 0) < HANDOFF_MAX_AGE


def lanes_handoff(s):
    """a handoff whose readers (lanes) stop after their issue (lanes.py's `stop --handoff`)"""
    return handoff_live(s) and not s["handoff"].get("keep_handed")


def begin_handoff(d, keep_handed, why):
    """Mark the state as handing off (`next` then says FINISHED to lanes unless keep_handed) and ask the running
    `run` to hand off (HANDOFF file)."""
    with locked(d):
        s = load(d) or {}
        s["handoff"] = {"at": time.time(), "keep_handed": bool(keep_handed), "why": why}
        save(d, s)
    (d / "HANDOFF").write_text(now().isoformat(), encoding="utf-8")


def hand_off(d, feed, fills):
    """The running `run`'s side of a restart: claim nothing more; wait for a claim in progress (its issues must be in
    the state); issues not started stay claimed under "preparing" for the next process; issues being prepared get
    HANDOFF_PREP_WAIT seconds to reach `ready` (any still running stay under "preparing" and are prepared again);
    releases already decided (broken pages) go out. Nothing else is released."""
    t0 = time.time()
    log(d, "handing off to the restarted feeder: no new claims; claimed and prepared issues are kept for it")
    while any(not f.done() for f in fills) and time.time() - t0 < CLAIM_TIMEOUT + 60:
        time.sleep(2)
    kept = feed.cancel_pending(keep=True)
    t1 = time.time()
    while feed.inflight() and time.time() - t1 < HANDOFF_PREP_WAIT:
        time.sleep(2)
    if feed.to_release:
        feed.flush_releases(force=True)
    feed.book()
    with locked(d):
        s = load(d)
        h = s.get("handoff") or {"at": time.time(), "keep_handed": False}
        h.update(done=time.time(), ready=len(s.get("ready") or []), preparing=len(s.get("preparing") or []),
                 handed=len(s.get("handed") or {}))
        s["handoff"] = h
        save(d, s)
    log(d, f"handed off in {time.time() - t0:.0f} s: {h['ready']} prepared issues ready, {h['preparing']} claimed "
           f"issues to prepare ({len(kept)} not started), {h['handed']} being read; nothing released")


def cmd_run(a):
    d = sdir(a.who)
    s = load(d) or {}
    s.update({"who": a.who, "budget": a.budget, "week_budget": a.week_budget, "deadline": a.deadline, "notes": a.notes, "started": now().isoformat(),
              "stopping": False, "width": s.get("width", START_WIDTH), "spent": s.get("spent", 0.0),
              "ready": s.get("ready", []), "handed": s.get("handed", {}), "finished": s.get("finished", []),
              "empty_done": s.get("empty_done", 0), "empties_pending": s.get("empties_pending", []), "flag_rate": s.get("flag_rate", 3.0),
              "reader_min": s.get("reader_min", READER_MIN), "pid": os.getpid(), "submits_pid": os.getpid()})
    (d / "STOP").unlink(missing_ok=True)
    (d / "HANDOFF").unlink(missing_ok=True)
    # a restart's handoff (hand_off): everything in the state is adopted. Its readers either stopped (lanes.py: their
    # issues are read again, below) or go on reading across the restart (keep_handed: they stay handed out)
    ho = s.pop("handoff", None)
    keep = bool(isinstance(ho, dict) and ho.get("keep_handed") and time.time() - ho.get("at", 0) < HANDOFF_MAX_AGE)
    # a previous run was cut off (usage limit, crash) while these readers ran, or a release failed when it stopped:
    # still claimed by us, so read the prepared ones again; stubs never prepared are released (see readable)
    back, stubs = split_readable(([] if keep else [{k2: v for k2, v in it.items() if k2 not in ("at", "tok0")}
                                                   for it in s["handed"].values()]) + s.pop("unreleased", []) + s["ready"])
    s["ready"] = back
    if not keep:
        s["handed"] = {}
    if stubs:
        left = release_many(a.who, stubs, "feeder restarted: claimed but never prepared")
        if left:
            s["unreleased"] = left
    s["done"] = False
    s["started_at_ts"] = time.time()    # claim_fallback (c): no market_local issue ready since the start
    s.pop("fallback_empty", None)
    s.pop("screen_broken", None)        # set again below if this machine's screen still cannot work
    s["limit"] = budget_from_args(s, a)
    s["no_meter"] = bool(getattr(a, "no_meter", False))
    s.pop("meter_missing_since", None)
    if getattr(a, "keep_cache", False):
        os.environ["MARKET_KEEP_CACHE"] = "1"       # disk_guard.housekeeping() then deletes nothing
    global STOP_AT_PCT, MAX_WIDTH, WEEK_STOP_PCT
    STOP_AT_PCT = a.stop_at
    WEEK_STOP_PCT = a.week_stop_at
    MAX_WIDTH = min(MAX_WIDTH, a.max_width)
    if a.fixed_width:
        s.update({"fixed": True, "width": a.fixed_width, "pace_note": f"fixed width {a.fixed_width} (scripts/lanes.py)"})
        lim = None
    elif getattr(a, "no_meter", False):
        s.update({"fixed": False, "width": min(MAX_WIDTH, START_WIDTH),
                  "pace_note": f"no meter (--no-meter): width {min(MAX_WIDTH, START_WIDTH)}, budget {budget_note(s['limit'])}"})
        lim = None
    elif queue_mod().meter_off(engine_for(a.who)):
        # Codex: unmetered by default (queue.CODEX_UNMETERED); no meter reads, no percentage stops
        s.update({"fixed": False, "no_meter": True, "width": min(MAX_WIDTH, START_WIDTH),
                  "pace_note": f"Codex unmetered: width {min(MAX_WIDTH, START_WIDTH)}; stops at Codex's own usage limit"
                               + (f", budget {budget_note(s['limit'])}" if s.get("limit") else "")})
        lim = None
    else:
        s["fixed"] = False
        qm = queue_mod()
        eng = engine_for(a.who, qm)
        lim = qm.meter_reading(eng, a.who)
        if lim is None:
            time.sleep(float(os.environ.get("MARKET_METER_RETRY", "10")))     # one retry: a probe can fail once
            lim = qm.meter_reading(eng, a.who)
        if lim is None:
            print(no_meter_message(a.who, eng, qm.meter_unavailable_reason(eng), "run --budget fixed"))
            sys.exit(EXIT_NO_METER)
        pace(s, lim)
    s["start_meter"] = lim
    s.pop("idle_stop", None)
    save(d, s)
    if profile_on(d):
        def sampler():      # every 5 s: issues ready / handed out, issues in each stage, Haiku calls running
            while True:
                try:
                    x = load(d) or {}
                    with Stages._L:
                        act = {k: v for k, v in Stages.ACTIVE.items() if v}
                    stat("sample", ready=len(x.get("ready") or []), handed=len(x.get("handed") or {}), stages=act,
                         haiku=int(os.environ.get("MARKET_SCREEN_CALLS", "12")) - haiku_screen.CALLS._value)
                except Exception:
                    pass
                time.sleep(5)
        threading.Thread(target=sampler, daemon=True).start()
    log(d, f"feeder started: budget {a.budget}" + (f"; run budget {budget_note(s['limit'])}" if s.get("limit") else "")
           + f"; {s.get('pace_note')}")
    if SCREEN:
        log(d, screen_scale.note(SCREEN))
    if isinstance(ho, dict):
        log(d, f"adopted from the feeder before the restart: {len(s['ready'])} prepared issues ready, "
               f"{len(s.get('preparing') or [])} claimed issues to prepare, {len(s['handed'])} being read, "
               f"{len(s.get('submit_pending') or [])} read and waiting to be submitted (nothing was released)")
    if disk_guard.keep_cache():
        log(d, disk_guard.keep_cache_warning())
    bh = haiku_screen.broken_here()
    if bh:
        # no Pillow: claim nothing; issues held from an earlier run are released by the stop below, none is closed
        screen_broken(d, bh)
    self_update.announce(lambda m: log(d, m))
    upd = {"start": self_update.START, "checked": time.time()}

    def on_int(sig, frm):
        # Ctrl-C (or lanes.py / timeout signalling the whole process group) arrives mid-batch: dying there would leave
        # the batch's claimed issues neither queued nor released. Stop cleanly instead; a second Ctrl-C quits at once.
        if (d / "STOP").exists():
            raise KeyboardInterrupt
        (d / "STOP").write_text(now().isoformat(), encoding="utf-8")
        log(d, "interrupted: stopping after the current batch (releases unread issues; interrupt again to quit now)")
    import signal
    signal.signal(signal.SIGINT, on_int)
    last_pace = time.time()
    no_work_since = None
    fills, pause_until, claims_made, claiming = [], 0.0, 0, {}
    fill_ex = concurrent.futures.ThreadPoolExecutor(max(1, FILLERS))
    feed = Feed(a.who, a.notes, d)
    _STATUS_LOOP.append(True)
    left = (load(d) or {}).get("preparing") or []
    if left:        # claimed by a run that ended before preparing them (still ours): prepare them now
        log(d, f"preparing {len(left)} issues claimed by the last run")
        feed.add(left)
    status_ex, status_job, last_status = concurrent.futures.ThreadPoolExecutor(1), None, 0.0
    hb_ex, hb_job, last_hb = concurrent.futures.ThreadPoolExecutor(1), None, 0.0
    try:            # claims an earlier run (or a state from before heartbeats) holds: heartbeat them all now
        heartbeat_round(a.who, d)
    except Exception as e:
        log(d, f"heartbeat at start failed: {e!r}")
    last_hb = time.time()
    disk_ex, disk_job, last_disk, low_disk = concurrent.futures.ThreadPoolExecutor(1), None, 0.0, False
    while True:
        s = load(d)
        if not s.get("fixed") and not s.get("stopping") and not UPDATE_TO:
            # standalone run (lanes.py, --fixed-width, restarts its feeder itself): main has new pipeline code ->
            # stop as on STOP (unread issues released, readers finish and are submitted), then restart (main())
            new = self_update.pending(upd)      # claims pull main (queue.update_main): no pull here
            if new:
                UPDATE_TO.append(new)
                if HANDOFF:
                    log(d, f"main updated to {new[:10]}: restarting on it, handing the read-ahead to the new process")
                    begin_handoff(d, keep_handed=True, why=f"main updated to {new[:10]}")
                else:
                    log(d, f"main updated to {new[:10]}: stopping after the running readers, then restarting")
                    (d / "STOP").write_text(now().isoformat(), encoding="utf-8")
        if (d / "STOP").exists():
            s["stopping"] = True
        if not s.get("stopping") and (d / "HANDOFF").exists():
            hand_off(d, feed, fills)
            return
        if s.get("submit_pending") or s.get("empties_pending"):
            submit_readings(a.who, d, force=s["stopping"])
            s = load(d)
            if (d / "STOP").exists():
                s["stopping"] = True
        if time.time() - last_status >= STATUS_CHECK_EVERY and (status_job is None or status_job.done()):
            # keeps the dashboard's status.json (docs/index.html) fresh now that done/done-many don't rebuild it:
            # `status` returns at once without the queue lock while the copy is younger than 5 minutes
            status_job, last_status = status_ex.submit(q, "status", timeout=300), time.time()
        if time.time() - last_hb >= HB_EVERY and (hb_job is None or hb_job.done()):
            hb_job, last_hb = hb_ex.submit(heartbeat_round, a.who, d), time.time()
        if time.time() - last_disk >= DISK_EVERY and (disk_job is None or disk_job.done()):
            # images and OCR of issues the queue has accepted are deleted, old lane logs too (scripts/disk_guard.py):
            # before this a 32-lane run filled the disk in a few hours and its readers stalled
            if disk_job is not None:
                try:
                    msg = disk_job.result()
                    if msg:
                        log(d, msg)
                except Exception as e:
                    log(d, f"disk housekeeping failed: {e!r}")
            disk_job, last_disk = disk_ex.submit(disk_guard.housekeeping), time.time()
        free = disk_guard.free_gb()
        if (free < disk_guard.MIN_FREE_GB) != low_disk:
            low_disk = not low_disk
            log(d, f"DISK LOW: {free:.1f} GB free (< {disk_guard.MIN_FREE_GB} GB): no new claims or pre-fetches until "
                   f"housekeeping frees space; see scripts/disk_guard.py" if low_disk else
                   f"disk ok again ({free:.1f} GB free): claiming resumes")
            if low_disk and (disk_job is None or disk_job.done()):
                disk_job, last_disk = disk_ex.submit(disk_guard.housekeeping), time.time()
        if time.time() - last_pace >= PACE_EVERY and not s["stopping"] and not s.get("fixed") and not s.get("no_meter"):
            lim = meter()
            with locked(d):
                s = load(d)
                pace(s, lim)
                if any(isinstance(v, dict) and v.get("used_pct") is not None for v in (lim or {}).values()):
                    s.pop("meter_missing_since", None)
                else:
                    s.setdefault("meter_missing_since", time.time())
                    if time.time() - s["meter_missing_since"] >= METER_GRACE:
                        # never run on blind: a run that was started metered stops once the meter is gone for good
                        s["stopping"] = True
                        s["pace_note"] = (f"METER UNAVAILABLE for {METER_GRACE // 60} min: stopping (restart with "
                                          "--no-meter and --max-issues N or --hours H to go on without it)")
                save(d, s)
            last_pace = time.time()
            log(d, s["pace_note"])
        if not s["stopping"] and s.get("limit"):
            left, why = budget_left(s)
            if why:
                with locked(d):
                    s = load(d); s["stopping"] = True; s["pace_note"] = why + ": stopping"; save(d, s)
                log(d, why + ": stopping (unread issues are released; readers finish their issue)")
        if s["stopping"]:
            # issues claimed but not started yet go back at once; those being prepared finish (they go to `ready` or
            # the empties) and are released with the rest
            gone = feed.cancel_pending()
            if gone:
                with locked(d):
                    s = load(d); s["unreleased"] = s.get("unreleased", []) + gone; save(d, s)
        if s["stopping"] and (any(not f.done() for f in fills) or feed.inflight()):
            time.sleep(5)       # a claim still running, or issues still pre-locating: release them with the rest
            continue
        if s["stopping"] and feed.to_release:
            feed.flush_releases(force=True)
        if s["stopping"]:
            # take the unread issues out of `ready` under the lock first, so `next` cannot hand one of them to a reader
            # while it is being released (that released issues readers were working on, which were then read twice)
            with locked(d):
                s = load(d)
                items = s.get("unreleased", []) + s["ready"]
                s["ready"], s["unreleased"], s["stopping"] = [], [], True
                save(d, s)
            if items:
                left = release_many(a.who, items, "feeder stopped before reading")
                log(d, f"released {len(items) - len(left)} unread flagged issues" +
                       (f"; {len(left)} failed, retrying" if left else ""))
                if left:
                    with locked(d):
                        s = load(d); s["unreleased"] = left; save(d, s)
                    time.sleep(60)
                    continue
            if submit_readings(a.who, d, force=True):     # finished readings and empty issues not yet submitted
                time.sleep(30)
                continue
            with locked(d):
                s = load(d)
                if not s["handed"] and not s.get("submit_pending") and not s.get("empties_pending"):
                    log(d, "all readers finished: feeder done")
                    s["done"] = True; save(d, s)
                    return
                if not s["handed"] and not s.get("idle_stop"):
                    # nothing left to release or submit: only waiting for readers (lanes.py may stop it now)
                    s["idle_stop"] = True; save(d, s)
            time.sleep(20 if s["handed"] else 1)
            continue
        for f in [f for f in fills if f.done()]:
            fills.remove(f)
            claiming.pop(f, None)
            try:
                got = f.result()
            except Exception as e:
                log(d, f"fill round failed: {e!r}"); got = -1
            if got < 0:
                pause_until = time.time() + 30
            elif not got:
                no_work_since = no_work_since or time.time()
                if time.time() - no_work_since < NO_WORK_GRACE:
                    log(d, "no market_local work open right now: waiting (readers keep going)")
                    pause_until = time.time() + 60
                else:
                    log(d, f"no market_local work open for {NO_WORK_GRACE // 60} minutes: stopping")
                    with locked(d):
                        s = load(d); s["stopping"] = True; save(d, s)
            else:
                no_work_since = None
        if s.get("fixed"):
            w = lanes_width(d)
            if w and w != s["width"]:          # lanes.py --auto changed how many lanes may run
                with locked(d):
                    s = load(d); s["width"] = w; s["pace_note"] = f"width {w} (scripts/lanes.py --auto)"; save(d, s)
        feed.flush_releases()
        feed.book()
        lookahead = read_ahead(s["width"])
        # issues ready plus those still being prepared: claims no longer wait for a round's preparation to end
        pending = len(s["ready"]) + feed.inflight() + sum(claiming.values())
        if pending >= lookahead:
            if s.get("empties_pending") and not fills:
                submit_readings(a.who, d)
            time.sleep(2)
            continue
        if len(fills) < FILLERS and time.time() >= pause_until and not low_disk:
            # the first claim is small (FIRST_CHUNK) so the first issue is ready within about a minute; later ones
            # claim what the lookahead lacks (at least FIRST_CHUNK, at most CLAIM_CHUNK: one commit each)
            n = FIRST_CHUNK if not claims_made else min(CLAIM_CHUNK, max(FIRST_CHUNK, lookahead - pending))
            f = fill_ex.submit(claim_into, feed, n)
            fills.append(f)
            claiming[f] = n
            claims_made += 1
        time.sleep(2)



# ---------------------------------------------------------------- bulk OCR results and usual pages
BULK_REPO = "captgouda24/newspaper-ads-data"
_BULK = {}          # batch -> (time looked up, {issue id: record} or None if that batch had no bulk file then)
_BULK_LOCK = __import__("threading").Lock()
BULK_RETRY = 1800   # seconds before a batch with no bulk file is looked up again (bulk_prelocate.py keeps adding batches)
BULK_KEEP = int(os.environ.get("MARKET_BULK_KEEP", "24"))   # batches' records kept in memory, the last loaded (one
# batch is ~15 MB as Python objects; kept for ever, a feeder grew to 3.5 GB within minutes of claims spread over
# many batches, 2026-12-10 profiling run). A batch dropped is read again from the repo / Hugging Face cache if needed.
_USUAL = {"at": 0, "pages": {}}
USUAL_MIN = 3       # a paper's usual pages are known once this many of its issues had a local report
USUAL_AUDIT = 10    # 1 issue in 10 still keeps every page's regions, to measure what the page filter misses


BULK_TIMEOUT = float(os.environ.get("MARKET_BULK_TIMEOUT", "60"))   # seconds to wait for one batch's download
_BULK_LOCKS = {}    # batch -> lock: threads wait only for their own batch's download, never for another batch's


def _bulk_download(batch):
    """{issue id: record} for one batch, or None. Runs in a daemon thread so a hung download (a blocked CDN host)
    costs BULK_TIMEOUT seconds once, then the batch is marked missing for BULK_RETRY and pre() falls back to live OCR."""
    box = {}

    local = ROOT / "data" / "markets" / "bulk_regions" / f"{batch}.jsonl.gz"   # in the repo: no network needed
    if local.exists():
        import gzip
        return {j["issue"]: j for j in map(json.loads, gzip.open(local, "rt", encoding="utf-8"))}

    def get():          # batches added after the repo copy was made: Hugging Face (needs its CDN host allowed)
        try:
            from huggingface_hub import hf_hub_download
            f = hf_hub_download(BULK_REPO, f"market_local/bulk_regions/{batch}.jsonl.gz", repo_type="dataset")
            import gzip
            box["recs"] = {j["issue"]: j for j in map(json.loads, gzip.open(f, "rt", encoding="utf-8"))}
        except Exception as e:
            box["err"] = e
    t = __import__("threading").Thread(target=get, daemon=True)
    t.start(); t.join(BULK_TIMEOUT)
    if t.is_alive():
        print(f"bulk OCR for {batch}: no download after {BULK_TIMEOUT:.0f} s (blocked host?); using live OCR for "
              f"{BULK_RETRY // 60} min", file=sys.stderr)
    return box.get("recs")


# Batches prepared on Hugging Face (market_local/bulk_regions/, kept up to date by bulk_prelocate.py on another
# machine): listed every BULK_LIST_EVERY seconds, so `claim --prefer` asks for their issues first and a batch that
# appears there is downloaded at once, before the repo copy (data/markets/bulk_regions/) has it.
# Every issue of such a batch pre-locates with no loc.gov request (no issue lookup, no OCR file): the one-machine
# limit of about 15 issue lookups a minute (scripts/loc_rate.py) applies only to issues not prepared yet.
BULK_HF = os.environ.get("MARKET_BULK_HF", "1") != "0"
BULK_LIST_EVERY = float(os.environ.get("MARKET_BULK_LIST_EVERY", "900"))
_HF_LIST = {"at": 0.0, "batches": frozenset(), "staged": frozenset()}


def hf_bulk_batches():
    """The batch names with a bulk_regions file on Hugging Face (cached; empty when the listing fails or is off)."""
    if not BULK_HF:
        return frozenset()
    with _BULK_LOCK:
        if time.time() - _HF_LIST["at"] < BULK_LIST_EVERY:
            return _HF_LIST["batches"]
        _HF_LIST["at"] = time.time()          # one listing at a time; a failed one is retried after BULK_LIST_EVERY
    box = {}

    def get():
        try:
            from huggingface_hub import HfApi
            fs = HfApi().list_repo_files(BULK_REPO, repo_type="dataset")
            box["b"], box["s"] = hf_batch_names(fs)
        except Exception:
            pass
    t = __import__("threading").Thread(target=get, daemon=True)
    t.start(); t.join(BULK_TIMEOUT)
    if "b" in box:
        with _BULK_LOCK:
            new = box["b"] - _HF_LIST["batches"]
            _HF_LIST["batches"], _HF_LIST["staged"] = box["b"], box.get("s", frozenset())
            for b in new:                     # newly prepared: look it up again now, not after BULK_RETRY
                if _BULK.get(b, (0, None))[1] is None:
                    _BULK.pop(b, None)
    return _HF_LIST["batches"]


def staged_images_prefix():
    return prefetch_zooms.staged_images.PREFIX


BULK_PREFIX = "market_local/bulk_regions/"


def hf_batch_names(fs):
    """(batches with a bulk_regions file, batches with staged page images) from a listing of the Hugging Face dataset.
    A batch is named by its path under the folder, so a portal shard is "portal/<site>-<shard>", the name its tasks'
    pages carry (reading_stage.py). Before 2026-12-12 the folder part was cut off (rsplit("/")), so portal batches
    were never listed: never preferred by claims, never marked staged."""
    b = frozenset(f[len(BULK_PREFIX):].removesuffix(".jsonl.gz") for f in fs
                  if f.startswith(BULK_PREFIX) and f.endswith(".jsonl.gz"))
    # batches with page images staged (staged_images.py): their market pages need no LoC image request
    pre = staged_images_prefix()
    s = frozenset(f[len(pre):].removesuffix(".manifest.jsonl").split(".")[0] for f in fs
                  if f.startswith(pre) and f.endswith(".manifest.jsonl") and not f[len(pre):].startswith("_partial/"))
    return b, s


def bulk_record(tid, batch):
    """The issue's pre-located regions from the bulk OCR run (scripts/markets/bulk_prelocate.py), or None."""
    with _BULK_LOCK:
        lock = _BULK_LOCKS.setdefault(batch, __import__("threading").Lock())
    with lock:          # one download per batch, and no thread sees a half-loaded batch
        at, recs = _BULK.get(batch, (0, None))
        if recs is None and time.time() - at > BULK_RETRY:
            recs = _bulk_download(batch)
            _BULK[batch] = (time.time(), recs)
            with _BULK_LOCK:    # at most BULK_KEEP batches in memory (~15 MB each): see BULK_KEEP
                held = [b for b, (_, r) in _BULK.items() if r]
                for b in held[:max(0, len(held) - BULK_KEEP)]:
                    _BULK.pop(b, None)
    return (recs or {}).get(tid)


_USUAL_LOCK = threading.Lock()


def usual_pages(lccn):
    """Pages on which this paper's local market reports have appeared (from finished issues), or None if not known yet.
    One thread rebuilds the table (every 600 s; a scan of every finished market_local issue, about a minute); the
    others keep using the last one meanwhile, and wait for it only the first time. Before (2026-12-10 profiling), all
    24 pre-locate workers ran the same scan at once whenever the table was due: preparation stopped for 6-7 minutes and
    the feeder's memory climbed by gigabytes."""
    if time.time() - _USUAL["at"] > 600:
        if _USUAL_LOCK.acquire(blocking=not _USUAL.get("built")):
            try:
                if time.time() - _USUAL["at"] > 600:
                    _usual_build()
            finally:
                _USUAL_LOCK.release()
    return _USUAL["pages"].get(lccn)


def _usual_build():
    qm = queue_mod()
    wt = qm.WT / "results" / "market_local"     # a QPath: in a sparse queue folder, read from git in one batch
    seen = collections.defaultdict(list)
    fs = [f for f in wt.glob("ML_*/issue.json") if not f.parent.name.endswith("_R")]   # _R: counted already
    for f, txt in zip(fs, qm.QV.read_texts(fs, encoding="utf-8")):
        try:
            j = json.loads(txt)
        except Exception:
            continue
        ps = {r["page_seq"] for r in j.get("reports") or []
              if not r.get("distant") and r.get("report_type") != "securities" and r.get("rows")}
        if ps:
            seen[f.parent.name.split("_")[1]].append(ps)
    _USUAL.update(at=time.time(), built=True,
                  pages={l: set().union(*v) for l, v in seen.items() if len(v) >= USUAL_MIN})


# The page filter on its own (before the Haiku screen) is OFF since 2026-12-08: in the sampling check
# (notes/sampling_check.md) it dropped the page with the local report in 5 of the 21 missed issues, because reports move
# between pages (e.g. when an issue grows from 8 to 10 pages). The usual pages now only decide which pages Haiku looks
# at FIRST (screen_filter): the other pages are dropped only once Haiku has confirmed a local report on a usual page,
# and screened too when it has not. MARKET_PAGE_FILTER=1 turns the old filter back on (development only).
PAGE_FILTER = os.environ.get("MARKET_PAGE_FILTER", "0") == "1"


def page_filter(tid, reg):
    """Drop regions on pages where this paper never prints its local market. Off unless MARKET_PAGE_FILTER=1 (see
    above). 1 in USUAL_AUDIT issues keeps every page."""
    up = usual_pages(tid.split("_")[1]) if PAGE_FILTER else None
    if not up:
        return reg
    if int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % USUAL_AUDIT == 0:
        return {**reg, "page_filter": {"usual_pages": sorted(up), "dropped": 0, "audit": True}}
    kept = [r for r in reg["regions"] if r["page_seq"] in up]
    if len(kept) < len(reg["regions"]):
        reg = {**reg, "regions": kept, "page_filter": {"usual_pages": sorted(up),
                                                      "dropped": len(reg["regions"]) - len(kept)}}
    return reg


# Pinned spots (scripts/markets/spots.py): once >= spots.MIN_AGREE finished issues of a paper (same page count) all had
# their local report in the same place, send only the OCR regions at that place. OFF by default: in the no-leakage
# replay (output/cost_tests/pinned_spots.md) it kept 15 of 16 local reports (target 99.5%) and saved 5 zooms in 876
# issues, because report positions move between issues far more often than expected. Turn on with MARKET_PIN_SPOTS=1.
PIN_SPOTS = os.environ.get("MARKET_PIN_SPOTS", "0") == "1"
_SPOTS = {"at": 0, "table": {}}
_SPOTS_LOCK = __import__("threading").Lock()


def spot_filter(tid, reg, prm):
    """Keep only the regions at the paper's pinned spot (all of them if none is there). 1 in USUAL_AUDIT issues is
    left whole, to keep measuring what pinning would miss."""
    if not PIN_SPOTS or int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % USUAL_AUDIT == 0:
        return reg
    with _SPOTS_LOCK:
        if time.time() - _SPOTS["at"] > 600:
            try:
                _SPOTS["table"] = spots.table(spots.load(spots.queue_dir(), with_regions=False))
            except Exception:
                pass
            _SPOTS["at"] = time.time()
        pg = prm["pages"][0]
        spot = _SPOTS["table"].get(pg["lccn"], {}).get(pg.get("issue_n_pages") or len(prm["pages"]))
    return spots.pin(reg, spot)[0]


# ---------------------------------------------------------------- distant-market filter (scripts/markets/distant_filter.py)
# Drop regions whose OCR heading names a big distant market (Chicago, New York, ...) with no local cue, before a reader
# sees them; never the paper's own city's market. ON (owner's decision, 2026-12-07; replay in
# output/cost_tests/distant_filter.md: 0 of 440 local reports lost, about 7.5% of reader cost saved). What it drops is
# recorded in each issue's regions.json ("distant_filter"). 1 in USUAL_AUDIT issues is left whole, to keep measuring
# what it would drop. MARKET_DISTANT_FILTER=0 turns it off (development only: main's code is what everyone runs).
# Then the local override (2026-12-08) adds back the local sub-blocks of dropped columns and narrows mixed ones.
DISTANT_FILTER = os.environ.get("MARKET_DISTANT_FILTER", "1") != "0"


def distant_filter(tid, reg, prm, W):
    if not DISTANT_FILTER or int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % USUAL_AUDIT == 0:
        return reg
    import distant_filter as DFm
    try:
        reg = DFm.apply(reg, prm, W)
    except Exception:
        return reg      # never lose an issue to the filter
    try:
        # local override: a dropped column's local sub-blocks ("Local Grain Market" under the Chicago tables) come back
        # as narrow crops, and a kept column mixing both is cropped to its local part (fetches a bulk-OCR page's ALTO
        # once per page with a dropped region; distant_filter.override, notes/local_override.md)
        return DFm.override(reg, prm, W, fetch=True)
    except Exception:
        return reg


# ---------------------------------------------------------------- Haiku page screen (scripts/markets/haiku_screen.py)
# Haiku looks at the pages at low resolution: pages it calls none/distant lose their OCR regions, pages it calls local
# but where the OCR found nothing get regions on the quarters it names. Screen test (notes/screen_test.md): Haiku 15/16
# local pages and 0 false alarms on 224 pages, all 4 OCR misses found; about $0.002 a page.
# Which pages (2026-12-08, after the sampling check, notes/sampling_check.md):
#   - foreign-language papers (any language but English in the LoC title record): the OCR keyword screen is skipped
#     (its commodity words are English, and Fraktur OCR is poor: 6 of 21 missed reports); Haiku screens every page and
#     its verdicts alone decide which pages a reader sees;
#   - English papers whose usual pages are known: those pages first; if Haiku finds no local report there, every
#     other page too, so no issue is called empty before Haiku has seen all its pages. If it does find one there,
#     the OCR regions on the unscreened pages are dropped (the old page filter, now only after a confirmed report);
#   - other English papers, and 1 in USUAL_AUDIT issues (audit: nothing dropped): every page.
# haiku_screen.all_pages in regions.json records whether every page got a verdict; scripts/queue.py counts those
# issues before a paper-decade may close as empty (HAIKU_CLOSE_MIN).
# ON by default; MARKET_HAIKU_SCREEN=0 turns it off, and it is skipped where the claude CLI is not installed.
def foreign_language(lccn):
    """True if the paper's LoC title record lists any language other than English (e.g. 'German', 'German,
    English', 'English, Norwegian': LoC lists the languages alphabetically, so the first is not the main one)."""
    import ocr_quality
    langs = [x.strip() for x in (ocr_quality.title_language(lccn) or "").split(",") if x.strip()]
    return any(x != "English" for x in langs)


def _has_local(scr, pages=None):
    return any(v and v["market_report"] in ("local", "both") and (pages is None or int(s) in pages)
               for s, v in (scr.get("pages") or {}).items())


def screen_filter(tid, reg, P, W):
    if not haiku_screen.available():
        return reg
    lccn = tid.split("_")[1]
    foreign = foreign_language(lccn)
    audit = not foreign and int(__import__("hashlib").md5(tid.encode()).hexdigest(), 16) % USUAL_AUDIT == 0
    up = None if (audit or foreign) else usual_pages(lccn)
    try:
        prm = json.load(open(P, encoding="utf-8"))
        seqs = [pg["page_seq"] for pg in prm["pages"]]
        if up and not set(up) & set(seqs):
            up = None
        base = reg
        if foreign:     # skip the keyword screen: no OCR regions; every page stays a candidate until Haiku rules it out
            base = {**reg, "regions": [], "pages_without_ocr": seqs,
                    "keyword_screen": {"skipped": "foreign-language paper", "ocr_regions": len(reg.get("regions") or [])}}
        # pages whose zooms will likely be needed (OCR regions; pages without OCR: their overview) are fetched once
        # at full size, and their screen views and zooms are cut from that one image (haiku_screen.native_page)
        nat = {r["page_seq"] for r in reg.get("regions") or []} | (set() if foreign else
                                                                    set(reg.get("pages_without_ocr") or []))
        scr = haiku_screen.screen_issue(P, W, pages=up, native=nat)
        stage = "all pages"
        if up:
            stage = "usual pages"
            if not _has_local(scr, up):     # nothing on the usual pages: screen every other page before calling it empty
                scr = haiku_screen.screen_issue(P, W, pages=None, native=nat)
                stage = "usual pages, then all pages"
        out = haiku_screen.merge(base, scr, prm, audit=audit)
        if stage == "usual pages":          # local report confirmed on a usual page: the unscreened pages are dropped
            done = {int(s) for s in scr.get("pages") or {}}
            kept = [r for r in out["regions"] if r["page_seq"] in done]
            out = {**out, "regions": kept, "page_filter": {"usual_pages": sorted(up), "dropped": len(out["regions"]) - len(kept),
                                   "after": "haiku confirmed a local report on a usual page"}}
        out["haiku_screen"] = {**out["haiku_screen"], "stage": stage, "foreign_language": foreign}
        return out
    except Exception:
        return reg      # never lose an issue to the screen: the OCR regions stand


def prefer_file(d):
    """A file listing the LoC batches whose bulk OCR is already pre-located (in the repo, or downloaded by this
    feeder), for `claim --prefer`: their issues pre-locate without LoC lookups or ALTO fetches, so they go first."""
    names = {p.name.removesuffix(".jsonl.gz") for p in (ROOT / "data" / "markets" / "bulk_regions").glob("*.jsonl.gz")}
    names |= set(repo_portal_batches())
    names |= {b for b, (_, recs) in list(_BULK.items()) if recs}
    names |= hf_bulk_batches()
    if not names:
        return None
    # staged batches (page images on Hugging Face) first: "!" marks them for claim --prefer (queue.py prefer_batches)
    staged = _HF_LIST["staged"] & names
    f = d / "prefer_batches.txt"
    tmp = d / f"prefer_batches.{os.getpid()}.{__import__('threading').get_ident()}.tmp"
    tmp.write_text("\n".join(sorted("!" + b for b in staged) + sorted(names - staged)) + "\n", encoding="utf-8")
    tmp.replace(f)
    return f


SCREEN_ALARM = int(os.environ.get("MARKET_SCREEN_ALARM", "3"))     # issues in a row with every screen call failed
_SCREEN_RUN = {"fails": 0, "said": 0.0}


def screen_health(d, hs):
    """Count issues in a row whose Haiku screen failed on every page; from SCREEN_ALARM on, log a loud line with the
    reason and the fix (again every 30 min while it lasts). Before 2026-12-09 this failure was silent: on two
    volunteers' machines every issue was screened by OCR alone for a day."""
    if not hs:
        return
    if hs.get("screened"):
        _SCREEN_PAUSE["level"] = 0      # the account works: the next stop waits SCREEN_LIMIT_PAUSE again
    if hs.get("screened") or not hs.get("failed"):
        if _SCREEN_RUN["fails"] >= SCREEN_ALARM:
            log(d, f"Haiku screen works again (after {_SCREEN_RUN['fails']} issues in a row without it)")
        _SCREEN_RUN.update(fails=0, said=0.0)
        return
    _SCREEN_RUN["fails"] += 1
    if _SCREEN_RUN["fails"] >= SCREEN_ALARM and time.time() - _SCREEN_RUN["said"] > 1800:
        _SCREEN_RUN["said"] = time.time()
        msg = (f"WARNING HAIKU SCREEN FAILING: every page failed on {_SCREEN_RUN['fails']} issues in a row "
               f"({hs.get('fail_reason') or 'no reason recorded'}). Issues are screened by the OCR alone (as before "
               f"the screen): readers get more images and empty issues are less safe. Check with "
               f"`python3 scripts/markets/haiku_screen.py --self-test` (doctor.py runs it too).")
        log(d, msg)


BROKEN_RELEASE = "haiku screen broken on this machine (local import error): released"
ACCOUNT_RELEASE = "haiku screen stopped by the account (usage limit or login): released"
SCREEN_LIMIT_PAUSE = float(os.environ.get("MARKET_SCREEN_LIMIT_PAUSE", "900"))   # seconds without claims after one
# An account stop is not over when the pause is: before (2026-12-12), the feeder claimed a full batch (48) the moment
# its 15 min were up, every issue failed the screen again and was released, and it paused again: one machine
# released 138 issues in an hour. Now (screen_gate): no claim until the pause is over AND one screen call on the
# bundled test page (haiku_screen.self_test, one Haiku call) passes; the wait is until the reset time the limit
# message names ("resets 3pm (America/Chicago)"), else SCREEN_LIMIT_PAUSE doubled after each stop or failed probe
# with no screened issue in between (15, 30, 60 min, at most SCREEN_LIMIT_PAUSE_MAX); and the first claim after a
# stop takes SCREEN_PROBE_CHUNK issues, not a full batch.
SCREEN_LIMIT_PAUSE_MAX = float(os.environ.get("MARKET_SCREEN_LIMIT_PAUSE_MAX", "7200"))
SCREEN_RESET_MAX = float(os.environ.get("MARKET_SCREEN_RESET_MAX", str(8 * 86400)))   # longest wait for a named reset
SCREEN_PROBE_CHUNK = max(1, int(os.environ.get("MARKET_SCREEN_PROBE_CHUNK", "2")))
SCREEN_PROBE_TIMEOUT = float(os.environ.get("MARKET_SCREEN_PROBE_TIMEOUT", "180"))
# until: end of the wait (0: no stop pending; past: the probe is due); level: stops and failed probes since the last
# screened issue (the backoff); small: the next claim takes SCREEN_PROBE_CHUNK issues
_SCREEN_PAUSE = {"until": 0.0, "why": "", "level": 0, "small": False}
_PAUSE_LOCK = threading.Lock()

# A second reading (<id>_R, <id>_R_R) whose Haiku screen fails on EVERY page is not finished on the OCR alone: it is
# released for a machine whose screen works (REREAD_FAIL_RELEASE). Some issues fail the screen everywhere (2026-12-12:
# ML_sn89067274_19041229e1_R released 46 times by 9 people, never read). After REREAD_FAIL_MAX such releases (counted
# in the queue's released/log.csv) the next feeder hands it to a reader with every page read whole, unscreened
# (hand_unscreened). Only releases with exactly this note count: an account stop (ACCOUNT_RELEASE, the usage-limit
# pause) has its own note and never counts. Before REREAD_FAIL_SINCE an account stop on a re-read was still released
# with this note (account_screen_failure came in main e04f3b2, 2026-12-12), so those older releases count once per
# person only: one person's usage limit or dead login can explain all of that person's releases, not other people's.
REREAD_FAIL_RELEASE = "haiku screen failed: re-read released"
REREAD_FAIL_MAX = int(os.environ.get("MARKET_REREAD_FAIL_MAX", "3"))
REREAD_FAIL_SINCE = "2026-12-12T04:17:12"


def reread_fail_releases(tid, log_text=None):
    """How many times `tid` was released with REREAD_FAIL_RELEASE (released/log.csv of the queue folder: time, task
    id, who, notes): each release since REREAD_FAIL_SINCE, plus one per person for older ones. 0 if the log cannot
    be read."""
    import csv, io
    if log_text is None:
        try:
            with open(os.fspath(queue_mod().WT / "released" / "log.csv"), encoding="utf-8", newline="") as f:
                log_text = f.read()
        except Exception:
            return 0
    if tid not in log_text:
        return 0
    new, old_who = 0, set()
    for r in csv.reader(io.StringIO(log_text)):
        if len(r) >= 4 and r[1] == tid and r[3] == REREAD_FAIL_RELEASE:
            if r[0] >= REREAD_FAIL_SINCE:
                new += 1
            else:
                old_who.add(r[2])
    return new + len(old_who)


def account_screen_failure(hs):
    """The reason, if the Haiku screen failed on any page of this issue because the claude account hit its usage limit
    or lost its login (haiku_screen.account_failure), else None. Such an issue is released, not closed as empty on
    the OCR alone nor read half-screened, and the feeder claims nothing for SCREEN_LIMIT_PAUSE (2026-12-12: 499 issues
    closed as empty on the OCR alone during usage limits and expired logins, 2026-12-09..12)."""
    if not hs or not hs.get("failed"):
        return None
    why = hs.get("fail_reason") or ""
    return why if haiku_screen.account_failure(why) else None


_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_RESET_RE = re.compile(r"resets?\s+(?:at\s+|on\s+)?(?:(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
                       r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?:at\s+)?)?(?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s*"
                       r"(?P<ap>[ap]\.?m\.?)?(?:\s*\((?P<tz>[^)]+)\))?", re.I)


def limit_reset_at(why, now_=None):
    """When the account's limit lifts, as epoch seconds, from the limit message: "...limit reached|1765555200" or
    "You've hit your 5-hour limit · resets 5am (UTC)" / "resets 3pm (America/Chicago)" / "resets Dec 14, 2pm (UTC)"
    (no zone: this machine's). None if the message names no time (or a zone this machine does not know), or only an
    hour that has just passed."""
    if not why:
        return None
    now_ = time.time() if now_ is None else now_
    m = re.search(r"limit reached\|(\d{10})\b", why, re.I)
    if m:
        return float(m.group(1))
    m = _RESET_RE.search(why)
    if not m or (not m.group("ap") and not m.group("mi")):      # "resets 5" alone is no time
        return None
    h, mi = int(m.group("h")), int(m.group("mi") or 0)
    ap = (m.group("ap") or "").lower().replace(".", "")
    if ap:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ap == "pm" else 0)
    if h > 23 or mi > 59:
        return None
    tzname = (m.group("tz") or "").strip()
    try:
        if not tzname:
            tz = dt.datetime.now().astimezone().tzinfo
        elif tzname.upper() in ("UTC", "GMT", "Z"):
            tz = dt.timezone.utc
        else:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(tzname)
    except Exception:
        return None
    now_l = dt.datetime.fromtimestamp(now_, tz)
    try:
        if m.group("mon"):
            mon, day = _MONTHS.index(m.group("mon").lower()[:3]) + 1, int(m.group("day"))
            t = dt.datetime(now_l.year, mon, day, h, mi, tzinfo=tz)
            if t.timestamp() < now_ - 2 * 86400:     # "resets Jan 2" read in late December
                t = t.replace(year=now_l.year + 1)
        else:
            t = now_l.replace(hour=h, minute=mi, second=0, microsecond=0)
            if t.timestamp() <= now_:
                t += dt.timedelta(days=1)
            if t.timestamp() - now_ > 20 * 3600:    # the hour named has just passed (a probe a minute after the
                return None                         # reset): not tomorrow's, the backoff decides
    except ValueError:
        return None
    return t.timestamp()


def screen_pause_seconds(why, level, now_=None):
    """(seconds to wait, how) after an account stop: until the reset time its message names (plus a minute), else
    SCREEN_LIMIT_PAUSE * 2**level, at most SCREEN_LIMIT_PAUSE_MAX."""
    now_ = time.time() if now_ is None else now_
    r = limit_reset_at(why, now_)
    if r is not None and 0 < r - now_ <= SCREEN_RESET_MAX:
        return r - now_ + 60, "until the limit resets"
    return min(SCREEN_LIMIT_PAUSE * 2 ** min(level, 20), max(SCREEN_LIMIT_PAUSE_MAX, SCREEN_LIMIT_PAUSE)), "backoff"


def screen_pause_clear():
    """Forget any account stop (tests; a fresh feeder starts so)."""
    with _PAUSE_LOCK:
        _SCREEN_PAUSE.update(until=0.0, why="", level=0, small=False)


def screen_pause(d, why):
    """No claims until the account's stop is over (screen_pause_seconds) and a screen probe passes (screen_gate): the
    account's limit or login stops the screen. Issues still being prepared that hit it too do not extend the wait."""
    with _PAUSE_LOCK:
        first = not _SCREEN_PAUSE["until"]
        if first:
            secs, how = screen_pause_seconds(why, _SCREEN_PAUSE["level"])
            _SCREEN_PAUSE.update(until=time.time() + secs, why=why, level=_SCREEN_PAUSE["level"] + 1)
    if first:
        log(d, f"HAIKU SCREEN STOPPED BY THE ACCOUNT ({why[:200]}): issues being prepared are released, none is "
               f"closed as empty; no claims for {secs / 60:.0f} min ({how}), then only once a screen test call "
               f"passes, and the first claim takes {SCREEN_PROBE_CHUNK}")


def screen_gate(d):
    """True if claims may go on: no account stop pending, or its wait is over and one screen call on the test page
    (haiku_screen.self_test) passes; then the next claim is small (SCREEN_PROBE_CHUNK). A probe the account stops
    again waits once more, longer (backoff, or the reset time it names). A probe that fails for another reason (no
    claude CLI, a timeout) lets a small claim go ahead: those issues then show whether the account works."""
    with _PAUSE_LOCK:
        until = _SCREEN_PAUSE["until"]
    if not until:
        return True
    if time.time() < until:
        return False
    if haiku_screen.available():
        ok, detail = haiku_screen.self_test(timeout=SCREEN_PROBE_TIMEOUT)
    else:
        ok, detail = False, "the screen does not run here (MARKET_HAIKU_SCREEN=0 or no claude CLI)"
    stat("screen_probe", ok=ok, why=str(detail)[:200])
    if not ok and haiku_screen.account_failure(detail):
        with _PAUSE_LOCK:
            secs, how = screen_pause_seconds(detail, _SCREEN_PAUSE["level"])
            _SCREEN_PAUSE.update(until=time.time() + secs, why=detail, level=_SCREEN_PAUSE["level"] + 1)
        log(d, f"screen test call still stopped by the account ({str(detail)[:200]}): no claims for another "
               f"{secs / 60:.0f} min ({how})")
        return False
    with _PAUSE_LOCK:
        _SCREEN_PAUSE.update(until=0.0, small=True)
    log(d, (f"screen test call passed ({detail}): " if ok else
            f"screen test call failed, not by the account ({str(detail)[:200]}): ") +
        f"claiming again, {SCREEN_PROBE_CHUNK} issues first")
    return True


def local_screen_failure(hs):
    """The reason, if the Haiku screen failed on any page of this issue because of THIS machine (an import error: no
    Pillow), else None. Such an issue is never finished as empty nor handed to a reader: it is released, and the
    feeder stops (2026-12-10: ~7,150 issues on one volunteer's machines went through with "No module named 'PIL'")."""
    if not hs or not hs.get("failed"):
        return None
    why = hs.get("fail_reason") or ""
    return why if haiku_screen.local_failure(why) else None


def screen_broken(d, why):
    """This machine's screen is broken (local import error): log it loudly, record it in the state (lanes.py reads
    it) and stop the feeder (unread issues are released; nothing more is claimed)."""
    msg = haiku_screen.broken_here() or (f"HAIKU SCREEN BROKEN HERE: the Haiku page screen fails on this machine "
                                         f"({why}). Fix: `{haiku_screen.PILLOW_FIX}` (or install the missing module), "
                                         f"then start again. No issue is claimed or closed until then.")
    with locked(d):
        s = load(d)
        first = not s.get("screen_broken")
        s["screen_broken"] = msg
        save(d, s)
    if first:
        log(d, msg + " Stopping: claimed issues are released, none is closed as empty.")
    (d / "STOP").write_text(now().isoformat(), encoding="utf-8")


_STATUS_LOOP = []      # set by cmd_run: its status loop rebuilds the summaries, claims and releases need not


def claim_tasks(who, d, chunk):
    """Claim `chunk` issues (one commit). Returns the claimed tasks, 0 (no market_local work open) or -1 (retry).
    Issues of batches already pre-located from bulk OCR or staged on Hugging Face are claimed first (claim --prefer)."""
    bh = haiku_screen.broken_here()
    if bh:      # claim nothing on a machine whose screen cannot work (no Pillow)
        screen_broken(d, bh)
        return -1
    if not screen_gate(d):      # the account's usage limit or login stopped the screen: wait, then probe
        return -1
    small = _SCREEN_PAUSE["small"]
    if small:                   # the first claim after an account stop: a few issues, not a full batch
        chunk = min(chunk, SCREEN_PROBE_CHUNK)
    pf = prefer_file(d)
    # timeout: a claim waits for the machine's queue lock (another fill round's claim, up to QUEUE_CLAIM_SECONDS) before
    # its own 420 s start; killing it at 600 s cut queued claims off mid-git (2026-12-08 report)
    # while this machine's Haiku screen keeps failing, take no second readings: many are re-reads of issues called empty
    # on the OCR alone (queue.py reopened_hits), and here they would get the same OCR-only verdict again
    nrr = ("--no-rereads",) if _SCREEN_RUN["fails"] >= SCREEN_ALARM else ()
    t_claim = time.time()
    # --no-status: a background run refreshes the summaries itself every minute (status_job in cmd_run), so a claim
    # does not rebuild them on its way (a rebuild reads every task, claim and done file: about 30 s on a busy queue)
    nst = ("--no-status",) if _STATUS_LOOP else ()
    # no portal issues while this machine cannot read their page images from Hugging Face (portal_ok): before,
    # such machines claimed them and released every one at once ("prelocate failed", 2026-12-12)
    npo = () if portal_ok(d) else ("--no-portal",)
    st = load(d) or {}
    lanes = lanes_width(d) or st.get("width")          # the queue caps this machine's open claims at max(50, 4 x lanes)
    # (and the person's at the sum of their active machines' caps: queue.py capped_batch, person_cap)
    if lanes and not st.get("solo"):
        # room in that cap for the read-ahead (read_ahead: the pre-locate pool, not only 2 x lanes) and as much again
        # being read or waiting to be submitted
        lanes = max(int(lanes), -(-read_ahead(int(lanes)) // 2))
    r = q("claim", "--who", who, "--type", "market_local", "--batch", str(chunk), *(("--prefer", str(pf)) if pf else ()),
          *nrr, *nst, *npo, *(("--lanes", str(lanes)) if lanes else ()), timeout=CLAIM_TIMEOUT)
    stat("claim", s=round(time.time() - t_claim, 1), asked=chunk, rc=r.returncode,
         got=len(re.findall(r'"claimed":', r.stdout or "")))
    for line in (r.stderr or "").splitlines():
        if line.startswith("SKIP-SCREEN WARNING"):      # queue.py: too many skip-screen reads find no local prices
            log(d, line.strip())
    try:
        txt = r.stdout
        tasks = json.loads(txt[txt.index("{"):]).get("tasks") or []
    except ValueError:
        tasks = []
    if not tasks:
        if any(m in r.stdout for m in ("MODEL TEST NEEDED", "MODEL NAME NEEDED", "WRONG MODEL", "LOCAL CODE CHANGES",
                                     "QUEUE ARCHIVE FORMAT")):
            print(r.stdout.strip())
            sys.exit(9)
        if "NO WORK OPEN" in r.stdout:
            return 0
        if "CLAIM CAP" in r.stdout:
            log(d, next(l for l in r.stdout.splitlines() if "CLAIM CAP" in l).strip())
            return -1
        log(d, f"claim got nothing (push contention or a network error?), retrying: {(r.stdout + r.stderr).strip()[-200:]}")
        return -1
    if small:
        _SCREEN_PAUSE["small"] = False
    note_claimed(d, tasks)
    return tasks


def issue_root(tid):
    """<id> for <id>, <id>_R and <id>_R_R (a third reading; queue.issue_root)"""
    while tid.endswith("_R"):
        tid = tid[:-2]
    return tid


def pre_one(t):
    """Pre-locate one claimed issue: bulk or live OCR, filters, Haiku screen, zooms. Returns (t, pr, seconds, zooms).
    A rail task (rail_town / rail_segment) only gets its images (rail_pre)."""
    if side_mod(t.get("type")):
        return rail_pre(t)
    t0 = time.time()
    threading.current_thread().prep_tag = t["claimed"]     # profiling: LoC requests are counted per issue
    st = Stages(t["claimed"])
    P, W = t["params"]["params_file"], t["params"]["workdir"]
    try:
        prm = json.load(open(P, encoding="utf-8"))
        with st("bulk"):
            rec = bulk_record(issue_root(t["claimed"]), prm["pages"][0].get("batch", ""))
    except Exception:
        prm, rec = None, None
    why, here = portal_check(prm, rec)
    if why:     # a portal issue whose regions or page images are not reachable here: never live OCR or loc.gov
        # this machine's access, not the issue (every one of the 32 portal issues released for this on 2026-12-12
        # prepared fine elsewhere): no portal claims here for a while, whether some or all of its pages failed
        portal_failed(why)
        try:
            st.done(source="portal", ok=False, zooms=0, flagged=False, pages=len((prm or {}).get("pages") or []))
        except Exception:
            pass
        return t, subprocess.CompletedProcess([], 1, "", why), time.time() - t0, None
    if rec:      # pre-located from the bulk OCR: no loc.gov request at all; zooms use the IIIF address directly
        # Bulk OCR files from most batches carry a producer's internal path in the ALTO <fileName>, which makes an
        # IIIF address that 404s (e.g. "...:data::mnt:...:ocr:0605"). Use only well-formed addresses; otherwise
        # the page keeps its own address from the index and is resolved as usual. Files made that way are repaired
        # by scripts/markets/fix_bulk_iiif.py (rerun it when new ones arrive); bulk_prelocate.py now writes good ones.
        bases = {pg["page_seq"]: pg.get("iiif_base") for pg in rec["pages"] if GOOD_IIIF.search(pg.get("iiif_base") or "")}
        for pg in prm["pages"]:
            if bases.get(pg["page_seq"]):
                pg["iiif_base"], pg["resolve"] = bases[pg["page_seq"]], False
        json.dump(prm, open(P, "w", encoding="utf-8"), indent=1)
        os.makedirs(os.path.join(W, "out"), exist_ok=True)
        json.dump({"issue": t["claimed"], "pages": rec["pages"], "regions": rec["regions"],
                   "pages_without_ocr": rec["pages_without_ocr"], "source": "bulk OCR",
                   **({"portal": rec["portal"]} if rec.get("portal") else {})},     # where a portal issue comes from
                  open(os.path.join(W, "regions.json"), "w", encoding="utf-8"), indent=1)
        out = os.path.join(W, "out", "issue.json")
        if not os.path.exists(out):
            json.dump({"schema": compact_tsv.SCHEMA, "issue": t["claimed"], "pages_checked": [], "reports": [],
                       "screen": {"regions": len(rec["regions"]), "pages_without_ocr": rec["pages_without_ocr"],
                                  "source": "bulk OCR"}, "notes": None}, open(out, "w", encoding="utf-8"), indent=1)
        pr = subprocess.CompletedProcess([], 0, "bulk", "")
    else:
        with st("live_ocr"):
            pr = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), P, W],
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                env=dict(os.environ, LOC_RATE_TAG=t["claimed"]))
    zooms = None
    if pr.returncode == 0:
        with st("filters"):
            reg = page_filter(t["claimed"], json.load(open(os.path.join(W, "regions.json"), encoding="utf-8")))
            reg = spot_filter(t["claimed"], reg, json.load(open(P, encoding="utf-8")))
            reg = distant_filter(t["claimed"], reg, json.load(open(P, encoding="utf-8")), W)
        with st("screen"):
            reg = screen_filter(t["claimed"], reg, P, W)
        json.dump(reg, open(os.path.join(W, "regions.json"), "w", encoding="utf-8"), indent=1)
        if reg["regions"] or reg.get("pages_without_ocr"):
            # every zoom the reader needs, fetched now at no model cost; None: the reader fetches its own
            with st("zooms"):
                try:
                    zooms = prefetch_zooms.prefetch(P, W)
                except Exception:
                    zooms = None
    prefetch_zooms.drop_native(W)       # the full-size pages, once their screen views and zooms are cut
    try:
        st.done(source="bulk" if rec else "live", ok=pr.returncode == 0, zooms=len(zooms or []),
                flagged=bool(pr.returncode == 0 and (reg["regions"] or reg.get("pages_without_ocr"))),
                pages=len(prm["pages"]))
    except Exception:
        pass
    return t, pr, time.time() - t0, zooms


def portal_unready(prm, rec):
    """Why a portal issue (pages marked "portal": scripts/portal/reading_stage.py) cannot be prepared on this machine,
    or None (also None for every Chronicling America issue). Its OCR regions and page images exist only on Hugging
    Face (market_local/bulk_regions/portal/, market_local/page_images/portal/): with either unreachable it is given
    back (released) for another machine, instead of falling back to live OCR or loc.gov as a CA issue does."""
    return portal_check(prm, rec)[0]


def portal_check(prm, rec):
    """(portal_unready's reason or None, True if the fault is this machine's: no regions, or no page image readable)."""
    pages = (prm or {}).get("pages") or []
    if not any(pg.get("portal") for pg in pages):
        return None, False
    if not rec:
        return ("portal issue: its regions (data/markets/bulk_regions/portal/ in the repo, else Hugging Face "
                "market_local/bulk_regions/portal/) could not be read here"), True
    miss = [pg["page_seq"] for pg in pages if prefetch_zooms.staged_images.page_image(pg) is None]
    if miss:
        return (f"portal issue: page image(s) {miss} not readable from Hugging Face here (market_local/page_images/"
                f"portal/; MARKET_STAGED_IMAGES=0, huggingface_hub missing, or hosts {PORTAL_HOSTS} not allowed?)"),\
            len(miss) == len(pages)
    return None, False


def portal_issue(P):
    try:
        return any(pg.get("portal") for pg in json.load(open(P, encoding="utf-8"))["pages"])
    except Exception:
        return False


# ---------------------------------------------------------------- can this machine prepare portal issues?
# A portal issue's page images exist only on Hugging Face (its regions are in the repo too: data/markets/bulk_regions/
# portal/). A machine whose network does not allow huggingface.co and us.aws.cdn.hf.co, or whose Python lacks
# huggingface_hub, cannot prepare one; on 2026-12-12 five of six machines that claimed portal issues released every
# one at once ("prelocate failed"), over and over. So the feeder reads one real portal page image (the same code as a
# preparation: staged_images.page_image) in the background when it starts, and its claims ask for no portal issue
# (`claim --no-portal`) until that worked. A failed probe is tried again every PORTAL_PROBE_EVERY seconds; a portal
# issue that cannot be prepared (portal_unready) stops portal claims again until the next probe, which runs at once.
# MARKET_PORTAL=0: never claim portal issues; MARKET_PORTAL=1: always (no probe). Chronicling America issues are not
# affected in any case.
# Since 2026-12-12 evening a portal issue that fails to prepare here (any page unreadable, or its zooms) stops portal
# claims for PORTAL_PROBE_EVERY, not until the next claim's probe: the probe read the same, by then cached, page and
# passed at once, so two machines kept claiming portal issues and releasing them ("prelocate failed": 32 issues
# released 49 times in 3.5 hours, the same ones 3-4 times; each of them prepares fine on a machine that can read them).
# The probe now reads a page of a batch picked at random, its manifest fetched afresh. The machine's verdict is kept in
# PORTAL_STATE (work/market-feed/_portal.json), so every feeder process on it (a `solo` call, a restarted `run`,
# another name) and every `queue.py claim` made here (an agent's own workflow) follows it.
PORTAL_MODE = os.environ.get("MARKET_PORTAL", "auto")
PORTAL_PROBE_EVERY = float(os.environ.get("MARKET_PORTAL_PROBE_EVERY", "3600"))
PORTAL_PROBE_TIMEOUT = float(os.environ.get("MARKET_PORTAL_PROBE_TIMEOUT", "120"))
PORTAL_HOSTS = "huggingface.co and us.aws.cdn.hf.co"
_PORTAL = {"ok": None, "at": 0.0, "why": "not probed yet", "running": False, "said": None, "loaded": False}
PORTAL_STATE = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / "_portal.json"


def _portal_save():
    """Write the machine's portal verdict (PORTAL_STATE: queue.py portal_blocked_here reads it). Call with the lock."""
    try:
        PORTAL_STATE.parent.mkdir(parents=True, exist_ok=True)
        st = {"ok": bool(_PORTAL["ok"]), "at": _PORTAL["at"], "why": _PORTAL["why"],
              "until": (_PORTAL["at"] + PORTAL_PROBE_EVERY) if not _PORTAL["ok"] else None}
        tmp = PORTAL_STATE.with_name(PORTAL_STATE.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(st), encoding="utf-8")
        os.replace(tmp, PORTAL_STATE)
    except OSError:
        pass


def _portal_load():
    """Once per process: take up the machine's last verdict (PORTAL_STATE) if it is younger than PORTAL_PROBE_EVERY: a
    failure keeps portal claims off until it runs out, a working probe lets them in without waiting for a new one.
    Call with the lock."""
    if _PORTAL["loaded"]:
        return
    _PORTAL["loaded"] = True
    try:
        st = json.loads(PORTAL_STATE.read_text(encoding="utf-8"))
        at = float(st.get("at") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        return
    if _PORTAL["ok"] is None and 0 <= time.time() - at < PORTAL_PROBE_EVERY:
        _PORTAL.update(ok=bool(st.get("ok")), at=at, why=st.get("why") or "", said=bool(st.get("ok")))
_PORTAL_LOCK = threading.Lock()


def repo_portal_batches():
    """The portal batches ("portal/<site>-<shard>") whose regions are in the repo (data/markets/bulk_regions/portal/)."""
    return sorted("portal/" + p.name.removesuffix(".jsonl.gz")
                  for p in (ROOT / "data" / "markets" / "bulk_regions" / "portal").glob("*.jsonl.gz"))


def portal_probe(batches=None):
    """(True, how) if one portal page image can be read here from Hugging Face, else (False, why). Reads the first
    issue of up to two portal batches (repo copies; else those listed on Hugging Face), as a preparation would."""
    try:
        import huggingface_hub  # noqa: F401
    except Exception as e:
        return False, f"Python package huggingface_hub missing ({type(e).__name__}); fix: pip install huggingface_hub"
    SI = prefetch_zooms.staged_images
    if not SI.ON:
        return False, "MARKET_STAGED_IMAGES=0 (staged page images turned off)"
    if batches is None:
        batches = repo_portal_batches() or sorted(b for b in hf_bulk_batches() if b.startswith("portal/"))
        # two batches at random, their manifests fetched afresh: a page read (and cached) earlier proves nothing now
        batches = random.sample(batches, min(2, len(batches)))
        with SI._LOCK:
            for b in batches:
                SI._BATCH.pop(b, None)
    if not batches:
        return False, "no portal batch known here (data/markets/bulk_regions/portal/ is empty and Hugging Face unlisted)"
    why = "no page tried"
    for b in batches[:2]:
        try:
            recs = _bulk_download(b) or {}
        except Exception as e:
            recs, why = {}, f"regions of {b} unreadable ({type(e).__name__})"
        if not recs:
            why = f"regions of {b} not readable here"
            continue
        tid, rec = next(iter(recs.items()))
        m = re.match(r"ML_([^_]+)_(\d{4})(\d\d)(\d\d)e(\d+)$", tid)
        seqs = (rec.get("portal") or {}).get("pages") or [p.get("page_seq") for p in rec.get("pages") or []]
        if not m or not seqs:
            why = f"{b}: unexpected record {tid}"
            continue
        pg = {"batch": b, "lccn": m.group(1), "pub_date": f"{m.group(2)}-{m.group(3)}-{m.group(4)}",
              "edition": int(m.group(5)), "page_seq": int(seqs[0])}
        try:
            im = SI.page_image(pg)
        except Exception as e:
            im, why = None, f"{type(e).__name__}: {e}"[:200]
        if im is not None:
            return True, f"read {tid} page {pg['page_seq']} from Hugging Face"
        why = (f"page image of {tid} not readable from Hugging Face (market_local/page_images/{b}); "
               f"are hosts {PORTAL_HOSTS} allowed?")
    return False, why


def _portal_probe_run(d):
    t0, box = time.time(), {}
    t = threading.Thread(target=lambda: box.update(r=portal_probe()), daemon=True)
    t.start(); t.join(PORTAL_PROBE_TIMEOUT)
    ok, why = box.get("r") or (False, f"no answer from Hugging Face within {PORTAL_PROBE_TIMEOUT:.0f} s "
                                      f"(hosts {PORTAL_HOSTS} not allowed?)")
    with _PORTAL_LOCK:
        if _PORTAL.get("failed_at", 0) >= t0:     # an issue failed to prepare while this probe ran: that counts
            _PORTAL["running"] = False
            return
        _PORTAL.update(ok=ok, why=why, at=time.time(), running=False)
        said, _PORTAL["said"] = _PORTAL["said"], ok
        _portal_save()
    if d is not None and said != ok:
        try:
            if ok:
                log(d, f"portal issues (Nebraska sites outside Chronicling America): claimed here ({why})")
            else:
                log(d, f"PORTAL ISSUES NOT CLAIMED on this machine: {why}. Their page images are only on Hugging "
                       f"Face: allow hosts {PORTAL_HOSTS} (and `pip install huggingface_hub`); tried again every "
                       f"{PORTAL_PROBE_EVERY / 60:.0f} min. Chronicling America issues are claimed as usual.")
        except Exception:
            pass


def portal_ok(d=None):
    """True if this feeder's claims may include portal issues. Never waits: the first call starts the probe in the
    background and answers False until it has worked; a failed probe is retried after PORTAL_PROBE_EVERY."""
    if PORTAL_MODE == "0":
        return False
    if PORTAL_MODE == "1":
        return True
    with _PORTAL_LOCK:
        _portal_load()
        ans = bool(_PORTAL["ok"])       # this claim's answer: a probe started now counts from the next claim on
        due = not _PORTAL["running"] and not ans and time.time() - _PORTAL["at"] >= PORTAL_PROBE_EVERY
        if due:
            _PORTAL["running"] = True
    if due:
        threading.Thread(target=_portal_probe_run, args=(d,), daemon=True).start()
    return ans


def portal_failed(why, d=None):
    """A claimed portal issue could not be prepared here (a page image or its zooms unreadable): claim no more portal
    issues for PORTAL_PROBE_EVERY, then until a probe has read a portal page again. Kept in PORTAL_STATE for every
    process on this machine. MARKET_PORTAL=1 (always claim) is not overridden."""
    with _PORTAL_LOCK:
        _portal_load()
        was = _PORTAL["ok"]
        _PORTAL.update(ok=False, at=time.time(), failed_at=time.time(), said=False,
                       why=f"a portal issue failed to prepare here: {why}"[:300])
        _portal_save()
    if d is not None and was is not False:
        try:
            log(d, f"PORTAL ISSUES NOT CLAIMED on this machine for {PORTAL_PROBE_EVERY / 60:.0f} min, then until a "
                   f"probe reads a portal page again: {why}")
        except Exception:
            pass


def after_one(d, notes, t, pr, zooms):
    """What becomes of a pre-located issue: ("ready", None, cost) once added to the ready list; ("empty", done-many
    entry, cost) for an issue with nothing to read; ("release", why, cost) for one to give back; ("broken", why, cost)
    when this machine's screen cannot work (no Pillow: release it and stop). cost: its Haiku
    screen's USD."""
    tid, P, W = t["claimed"], t["params"]["params_file"], t["params"]["workdir"]
    if side_mod(t.get("type")):
        if pr.returncode != 0 or not zooms:
            log(d, f"{tid}: {pr.stderr.strip()[-300:] or 'no images'}; releasing")
            return "release", f"{t.get('type')} images not readable here", 0.0
        add_ready_rail(d, t, zooms, front=t.get("type") in rail_tasks.RAIL_TYPES)
        return "ready", None, 0.0
    if pr.returncode != 0:
        log(d, f"prelocate failed for {tid}; releasing: {pr.stderr.strip()[-300:]}")
        return "release", "prelocate failed", 0.0
    reg = json.load(open(os.path.join(W, "regions.json"), encoding="utf-8"))     # page_filter already applied in pre()
    scost = (reg.get("haiku_screen") or {}).get("cost_usd") or 0.0
    screen_health(d, reg.get("haiku_screen"))
    lf = local_screen_failure(reg.get("haiku_screen"))
    if lf:
        # not an OCR-only empty verdict, not an unscreened reading: give it back for a machine whose screen works
        return "broken", lf, scost
    af = account_screen_failure(reg.get("haiku_screen"))
    if af:
        # the account's usage limit or a dead login: neither an OCR-only empty verdict nor a half-screened reading
        screen_pause(d, af)
        return "release", ACCOUNT_RELEASE, scost
    if reg["regions"] or reg.get("pages_without_ocr"):
        if zooms is None and portal_issue(P):
            # a portal page's zooms come only from its staged image: a reader could not fetch its own from loc.gov
            log(d, f"zoom pre-fetch failed for portal issue {tid}; releasing")
            portal_failed(f"zooms of {tid} could not be cut from its staged page images", d)
            return "release", "portal zooms failed", scost
        if zooms is None:
            log(d, f"zoom pre-fetch failed for {tid}: its reader fetches its own zooms")
        add_ready(d, tid, P, W, reg, zooms)
        return "ready", None, scost
    else:
        hs = reg.get("haiku_screen")
        if hs and hs.get("failed") and not hs.get("screened") and tid.endswith("_R"):
            # a second reading whose screen failed on every page would repeat an OCR-only verdict: give it back,
            # unless it was given back for this REREAD_FAIL_MAX times already: then a reader reads every page whole
            n = reread_fail_releases(tid)
            if n >= REREAD_FAIL_MAX:
                return hand_unscreened(d, t, reg, n) + (scost,)
            log(d, f"{tid}: Haiku screen failed on every page ({hs.get('fail_reason')}); a re-read is not finished "
                   f"on the OCR alone: releasing ({n} such releases before)")
            return "release", REREAD_FAIL_RELEASE, scost
        out = os.path.join(W, "out")
        shutil.copy(os.path.join(W, "regions.json"), out)
        v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), P, out],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if v.returncode == 0:
            why = (f"0 regions after the Haiku screen ({len(hs['screened'])} pages screened"
                   f"{', all pages' if hs.get('all_pages') else ''}, ${hs['cost_usd']})"
                   if hs else "0 regions") + ": nothing to read (feeder)"
            if hs and hs.get("failed"):
                # the screen failed on some or all pages: this empty verdict rests on the OCR alone there (as
                # before the screen existed); say so, with why (2026-12-09: unseen for a day on some machines)
                why += (f"; OCR ONLY on {len(hs['failed'])} pages: Haiku screen failed "
                        f"({hs.get('fail_reason') or 'no reason recorded'})")
            return "empty", {"id": tid, "results": out, "items": 0, "tokens": 0,
                             "notes": why + (f"; {notes}" if notes else "")}, scost
        else:
            log(d, f"validate failed for empty {tid}; releasing")
            return "release", "validate failed", scost


def add_ready(d, tid, P, W, reg, zooms):
    """Put a prepared issue on the ready list (handed to the next free reader)."""
    with locked(d):
        s = load(d)
        s["ready"].append({"task_id": tid, "params_file": P, "workdir": W, "regions": len(reg["regions"]),
                           "ready_at": round(time.time(), 1),
                           "pages_without_ocr": reg.get("pages_without_ocr") or [],
                           "zooms": [{k: z[k] for k in ("path", "page_seq", "page_id", "box", "kind")}
                                     for z in zooms] if zooms else None})
        s["ml_ready_at"] = time.time()      # the last market_local issue made ready (claim_fallback (c))
        save(d, s)


def hand_unscreened(d, t, reg, n):
    """A re-read whose Haiku screen failed on every page REREAD_FAIL_MAX times: hand it to a reader with EVERY page
    read whole (pages_without_ocr: the reader gets each page's overview, as for a page without OCR), unscreened,
    instead of releasing it again. regions.json records it ("unscreened_handoff"). Returns (kind, why)."""
    tid, P, W = t["claimed"], t["params"]["params_file"], t["params"]["workdir"]
    try:
        seqs = [pg["page_seq"] for pg in json.load(open(P, encoding="utf-8"))["pages"]]
    except Exception as e:
        log(d, f"{tid}: cannot list its pages for an unscreened reading ({type(e).__name__}: {e}); releasing")
        return "release", REREAD_FAIL_RELEASE
    hs = reg.get("haiku_screen") or {}
    reg = {**reg, "pages_without_ocr": sorted(set(seqs) | set(reg.get("pages_without_ocr") or [])),
           "unscreened_handoff": {"releases": n, "fail_reason": hs.get("fail_reason"),
                                  "why": f"Haiku screen failed on every page in {n} earlier preparations: every "
                                         f"page read whole"}}
    json.dump(reg, open(os.path.join(W, "regions.json"), "w", encoding="utf-8"), indent=1)
    try:
        zooms = prefetch_zooms.prefetch(P, W)
    except Exception:
        zooms = None
    prefetch_zooms.drop_native(W)
    if zooms is None and portal_issue(P):
        log(d, f"page overviews failed for portal issue {tid} (unscreened reading); releasing")
        return "release", "portal zooms failed"
    log(d, f"{tid}: Haiku screen failed on every page again ({hs.get('fail_reason')}) after {n} releases for it: "
           f"handed to a reader with all {len(seqs)} pages read whole, unscreened")
    add_ready(d, tid, P, W, reg, zooms)
    return "ready", None


def queue_empty(d, entry):
    """Add an issue with nothing to read to the next done-many commit (the run loop submits them: submit_readings)."""
    with locked(d):
        s = load(d) or {}
        s["empties_pending"] = s.get("empties_pending", []) + [{**entry, "at": entry.get("at", time.time())}]
        save(d, s)


class Feed:
    """The background `run`'s preparation, issue by issue (2026-12-10). Claims add their issues to one pool of
    PRE_POOL pre-locate workers and return at once; each issue goes to the ready list (or the empties' next done-many
    commit) the moment it is prepared. Before this, a claim round held its slot until its last issue was prepared
    (a slow Haiku screen kept a round open for minutes), the next claim waited for a free round, and the pool of each
    round ran down to its last few issues: the feeder had nothing ready 60% of the time with 32 lanes."""

    def __init__(self, who, notes, d, workers=None):
        self.who, self.notes, self.d = who, notes, d
        self.workers = workers or PRE_POOL
        self.ex = concurrent.futures.ThreadPoolExecutor(self.workers)
        self.rel_ex = concurrent.futures.ThreadPoolExecutor(1)      # release commits off the run loop
        self.rel_job = None
        self.lock = threading.Lock()
        self.jobs = {}              # task id -> (future, task) while queued or being prepared
        self.to_release = []        # (item, why, since)
        self.recent = collections.deque(maxlen=60)     # (seconds, flagged) of the last issues prepared
        self.scost = 0.0

    def inflight(self):
        with self.lock:
            return len(self.jobs)

    def add(self, tasks):
        # kept in the state too ("preparing"): if this process dies (lanes.py ends a feeder that does not stop in
        # time), release-left gives them back and the next run prepares them again (they are still claimed)
        with locked(self.d):
            s = load(self.d)
            have = {x["claimed"] for x in s.get("preparing", [])}
            s["preparing"] = s.get("preparing", []) + [{"claimed": t["claimed"], "params": t["params"],
                                                        **({"type": t["type"]} if t.get("type") else {})}
                                                       for t in tasks if t["claimed"] not in have]
            save(self.d, s)
        with self.lock:
            for t in tasks:
                self.jobs[t["claimed"]] = (self.ex.submit(self._one, t), t)

    def _forget(self, tids):
        with locked(self.d):
            s = load(self.d)
            s["preparing"] = [x for x in s.get("preparing", []) if x["claimed"] not in tids]
            save(self.d, s)

    def _one(self, t):
        # the issue's outcome is recorded before it leaves `jobs`, so a stopping run (which waits for inflight() == 0)
        # never misses an issue given back or a broken screen
        try:
            t, pr, secs, zooms = pre_one(t)
            kind, x, c = after_one(self.d, self.notes, t, pr, zooms)
            if kind == "empty":
                queue_empty(self.d, x)
            elif kind in ("release", "broken"):
                with self.lock:
                    self.to_release.append(({"task_id": t["claimed"]}, x if kind == "release" else BROKEN_RELEASE,
                                            time.time()))
                if kind == "broken":
                    screen_broken(self.d, x)
            with self.lock:
                self.scost += c
                self.recent.append((secs, kind == "ready"))
        except Exception as e:
            log(self.d, f"pre-locate crashed ({type(e).__name__}: {e}); its issue stays claimed until the claim expires")
        finally:
            with self.lock:
                self.jobs.pop(t["claimed"], None)
            self._forget({t["claimed"]})

    def cancel_pending(self, keep=False):
        """Take back the issues not started yet (stopping): returns them, for release. keep (a restart's handoff):
        they stay in the state's "preparing", still claimed, for the next process to prepare."""
        out = []
        with self.lock:
            for tid, (fut, t) in list(self.jobs.items()):
                if fut.cancel():
                    out.append({"task_id": tid})
                    del self.jobs[tid]
        if out and not keep:
            self._forget({x["task_id"] for x in out})
        return out

    def flush_releases(self, force=False):
        """Release the issues given back (one commit per reason), in the background unless force; waits 60 s to
        gather several into one commit."""
        if self.rel_job is not None and not self.rel_job.done():
            if not force:
                return
            self.rel_job.result()
        with self.lock:
            if not self.to_release or (not force and time.time() - min(x[2] for x in self.to_release) < 60):
                return
            rel, self.to_release = self.to_release, []

        def go():
            for why in dict.fromkeys(w for _, w, _ in rel):
                left = release_many(self.who, [it for it, w, _ in rel if w == why], why)
                if left:
                    with self.lock:
                        self.to_release += [(it, why, time.time()) for it in left]
        self.rel_job = self.rel_ex.submit(go)
        if force:
            self.rel_job.result()

    def book(self):
        """Screen cost and the flagged-issue rate (pace()'s feed cap) into the state."""
        with self.lock:
            c, self.scost = self.scost, 0.0
            rec = list(self.recent)
        if not rec and not c:
            return
        with locked(self.d):
            s = load(self.d)
            s["screen_cost_usd"] = round(s.get("screen_cost_usd", 0.0) + c, 4)
            if rec:
                per_issue = sum(x[0] for x in rec) / len(rec) / self.workers    # wall seconds per issue, pool full
                fr = sum(1 for x in rec if x[1]) / len(rec) * 60.0 / max(per_issue, 1.0)
                s["flag_rate"] = round(0.7 * s.get("flag_rate", fr) + 0.3 * fr, 2)
            save(self.d, s)


def rail_held(s):
    """rail tasks this feeder state holds unread (preparing, ready or handed out)"""
    return sum(1 for x in s.get("preparing", []) if x.get("type") in rail_tasks.RAIL_TYPES) + \
        sum(1 for x in s.get("ready", []) if x.get("kind") in rail_tasks.RAIL_TYPES) + \
        sum(1 for x in s.get("handed", {}).values() if x.get("kind") in rail_tasks.RAIL_TYPES)


def claim_rail(who, d):
    """A few rail tasks (RAIL_* above), or []. Never exits: whatever the queue answers, market_local goes on."""
    if RAIL_BATCH <= 0:
        return []
    with locked(d):
        s = load(d) or {}
        if s.get("solo") or time.time() - s.get("rail_claim_at", 0) < RAIL_EVERY:
            return []
        n = min(RAIL_BATCH, RAIL_HELD - rail_held(s))
        if n <= 0:
            return []
        empty = s.get("rail_empty") or {}
        types = [t for t in rail_tasks.RAIL_TYPES if time.time() - empty.get(t, 0) >= RAIL_EMPTY_WAIT]
        s["rail_claim_at"] = time.time()
        save(d, s)
    try:
        if engine_for(who) != "claude":
            return []
    except Exception:
        return []
    for t in types:
        r = q("claim", "--who", who, "--type", t, "--batch", str(n), *(("--no-status",) if _STATUS_LOOP else ()),
              timeout=CLAIM_TIMEOUT)
        try:
            txt = r.stdout or ""
            tasks = json.loads(txt[txt.index("{"):]).get("tasks") or []
        except ValueError:
            tasks = []
        if tasks:
            for x in tasks:
                x.setdefault("type", t)
            note_claimed(d, tasks)
            log(d, f"claimed {len(tasks)} {t} tasks (ahead of market_local)")
            return tasks
        if "NO WORK OPEN" in (r.stdout or ""):
            with locked(d):
                s = load(d) or {}
                s.setdefault("rail_empty", {})[t] = time.time()
                save(d, s)
        elif r.returncode:
            log(d, f"{t} claim got nothing: {((r.stdout or '') + (r.stderr or '')).strip()[-200:]}")
    return []


def rail_pre(t):
    """Prepare a claimed rail task: its images from Hugging Face into its work dir. Returns pre_one's tuple."""
    t0 = time.time()
    P, W = t["params"]["params_file"], t["params"]["workdir"]
    try:
        imgs = side_mod(t.get("type")).prepare(P, W)
        return t, subprocess.CompletedProcess([], 0, "rail", ""), time.time() - t0, imgs
    except Exception as e:
        return t, subprocess.CompletedProcess([], 1, "", f"{t.get('type')} images not readable here: {e!r}"[:300]), \
            time.time() - t0, None


def add_ready_rail(d, t, imgs, front=True):
    """a prepared side task goes on the ready list: a rail task to the FRONT (ahead of market_local issues), a
    fallback task (front=False) to the end, after any market_local issue"""
    with locked(d):
        s = load(d)
        s["ready"].insert(0 if front else len(s["ready"]), {"task_id": t["claimed"], "params_file": t["params"]["params_file"],
                              "workdir": t["params"]["workdir"], "regions": len(imgs), "kind": t.get("type"),
                              "ready_at": round(time.time(), 1), "pages_without_ocr": [],
                              "zooms": [{k: z.get(k) for k in ("path", "image", "page_seq", "page_id", "box", "kind")} for z in imgs]})
        save(d, s)


def side_held(s, types):
    """side tasks of these types this machine holds unread (being prepared, ready or handed out)"""
    return sum(1 for x in s.get("preparing", []) if x.get("type") in types) + \
        sum(1 for x in s.get("ready", []) if x.get("kind") in types) + \
        sum(1 for x in s.get("handed", {}).values() if x.get("kind") in types)


_CAL = {}       # type -> thread running its automatic calibration (calibrate_side)
# MARKET_AUTO_CALIBRATE=0: never start a calibration run (a real model call whose result queue.py calibrate-score
# pushes to the queue branch); the tests set it, so a test feeder can never record a calibration for its test --who
AUTO_CALIBRATE = os.environ.get("MARKET_AUTO_CALIBRATE", "1") != "0"


def calibrate_side(who, ttype, d):
    """Pass the type's calibration (work/gold/<type>/) for this --who in the background, with the same single-shot
    reader the lanes use (single_reader.py calibrate). Returns True if the --who may claim the type now."""
    qm = queue_mod()
    if qm.calibrated(who, ttype):
        return True
    if not AUTO_CALIBRATE:
        return False
    th = _CAL.get(ttype)
    if th is not None and th.is_alive():
        return False
    if th is not None:          # finished and still not calibrated: failed; try again after FALLBACK_EMPTY_WAIT
        _CAL.pop(ttype, None)
        with locked(d):
            s = load(d)
            s.setdefault("fallback_empty", {})[ttype] = time.time()
            save(d, s)
        log(d, f"{ttype}: calibration not passed for {who}; not claimed for {FALLBACK_EMPTY_WAIT // 60} min "
               f"(see work/lanes/calibrate-{ttype}.log)")
        return False

    eng = "codex" if engine_for(who, qm) == "codex" else "claude"

    def run():
        try:
            lp = Path(os.environ.get("LANES_LOG_DIR", str(ROOT / "work" / "lanes")))
            lp.mkdir(parents=True, exist_ok=True)
            with open(lp / f"calibrate-{ttype}.log", "w", encoding="utf-8") as fh:
                subprocess.run([sys.executable, str(ROOT / "scripts" / "markets" / "single_reader.py"), "calibrate",
                                "--who", who, "--type", ttype, "--engine", eng], cwd=ROOT, stdout=fh,
                               stderr=subprocess.STDOUT, timeout=3600)
        except Exception as e:
            log(d, f"{ttype}: calibration run failed: {e!r}")
    th = threading.Thread(target=run, daemon=True)
    _CAL[ttype] = th
    th.start()
    log(d, f"{ttype}: calibrating {who} on the gold pages first (work/gold/{ttype}/, a few minutes)")
    return False


def fallback_reason(d, market_got):
    """Why this machine's readers need fallback work now (claim_fallback), or None."""
    if market_got == 0:
        return "no market_local work open"
    if loc_rate.loc_down():
        f, n = loc_rate.health()
        return f"LoC is failing ({f} of its last {n} answers were 5xx or none)"
    s = load(d) or {}
    started = s.get("started_at_ts") or 0
    last = max(s.get("ml_ready_at") or 0, started)
    if last and time.time() - last >= FALLBACK_IDLE and not any(
            not side_mod(x.get("kind")) for x in s.get("ready", [])):
        return f"no market_local issue became ready for {int(time.time() - last) // 60} min"
    width = int(s.get("width") or 0)
    if width and len(s.get("handed") or {}) < width and not any(
            not side_mod(x.get("kind")) for x in s.get("ready", [])):
        since = _STARVED_SINCE.setdefault(str(d), time.time())
        if time.time() - since >= FALLBACK_STARVED:
            return (f"lanes starved: {len(s.get('handed') or {})} of {width} reading and no market_local issue ready "
                    f"for {int(time.time() - since)} s")
    else:
        _STARVED_SINCE.pop(str(d), None)
    return None


def claim_fallback(who, d, why):
    """Fallback tasks (FALLBACK_TYPES, in order) for this machine's readers, or []: at most FALLBACK_BATCH a claim
    and about one per lane held. Never exits."""
    if not FALLBACK_TYPES:
        return []
    try:
        if engine_for(who) not in FALLBACK_ENGINES:
            return []
    except Exception:
        return []
    with locked(d):
        s = load(d) or {}
        if s.get("solo") or s.get("stopping"):
            return []
        held = side_held(s, FALLBACK_TYPES)
        cap = max(2, int(s.get("width") or 2) + 1)
        n = min(FALLBACK_BATCH, cap - held)
        empty = s.get("fallback_empty") or {}
    if n <= 0:
        return []
    for t in FALLBACK_TYPES:
        if time.time() - empty.get(t, 0) < FALLBACK_EMPTY_WAIT:
            continue
        if not calibrate_side(who, t, d):
            continue
        r = q("claim", "--who", who, "--type", t, "--batch", str(n), *(("--no-status",) if _STATUS_LOOP else ()),
              timeout=CLAIM_TIMEOUT)
        try:
            txt = r.stdout or ""
            tasks = json.loads(txt[txt.index("{"):]).get("tasks") or []
        except ValueError:
            tasks = []
        if tasks:
            for x in tasks:
                x.setdefault("type", t)
            note_claimed(d, tasks)
            log(d, f"claimed {len(tasks)} {t} tasks ({why})")
            return tasks
        if "NO WORK OPEN" in (r.stdout or "") or "CALIBRATION NEEDED" in (r.stdout or ""):
            with locked(d):
                s = load(d)
                s.setdefault("fallback_empty", {})[t] = time.time()
                save(d, s)
        elif r.returncode:
            log(d, f"{t} claim got nothing: {((r.stdout or '') + (r.stderr or '')).strip()[-200:]}")
    return []


def claim_into(feed, chunk):
    """One claim for the streaming feed: its issues go to the pre-locate pool at once. Returns the number claimed
    (0: no work open, -1: retry). A few rail tasks are claimed first (claim_rail); fallback tasks when no
    market_local issue can be prepared (claim_fallback: no work, LoC failing, or nothing ready for a while)."""
    try:
        rail = claim_rail(feed.who, feed.d)
    except Exception as e:
        log(feed.d, f"rail claim failed ({e!r}); market_local goes on")
        rail = []
    if rail:
        feed.add(rail)
    tasks = claim_tasks(feed.who, feed.d, chunk) if MARKET_CLAIMS else 0
    fb = []
    try:
        why = fallback_reason(feed.d, len(tasks) if isinstance(tasks, list) else tasks)
        if why:
            fb = claim_fallback(feed.who, feed.d, why)
    except Exception as e:
        log(feed.d, f"fallback claim failed ({e!r})")
    if fb:
        feed.add(fb)
    if not isinstance(tasks, list):
        return len(fb) if fb else tasks
    feed.add(tasks)
    log(feed.d, f"claimed {len(tasks)}: pre-locating {feed.inflight()} issues")
    return len(tasks) + len(fb)


def fill(who, notes, d, pre_times, chunk=CLAIM_CHUNK):
    """Claim `chunk` issues (one commit), pre-locate them from the OCR, finish the empty ones (one commit) and
    add the flagged ones to the ready list. Returns the number claimed (0: no market_local work open).
    Used by `solo`; a background `run` streams issues through Feed instead (claims and pre-locating overlap)."""
    tasks = claim_tasks(who, d, chunk)
    if not isinstance(tasks, list):
        return tasks
    empties, to_release, scost = [], [], 0.0
    # several issues at once: the shared limiter (scripts/loc_rate.py) keeps the whole machine under loc.gov's limits
    t_batch = time.time()
    # each issue goes to "ready" the moment its own pre-locate ends
    broken = []         # local screen failures (no Pillow): the feeder stops after this round
    ex = concurrent.futures.ThreadPoolExecutor(PRE_PARALLEL)
    for fut in concurrent.futures.as_completed([ex.submit(pre_one, t) for t in tasks]):
        try:
            t, pr, _, zooms = fut.result()
            kind, x, c = after_one(d, notes, t, pr, zooms)
        except Exception as e:
            log(d, f"pre-locate crashed ({type(e).__name__}: {e}); its issue stays claimed until the claim expires")
            continue
        scost += c
        if kind == "empty":
            empties.append(x)
        elif kind == "broken":
            to_release.append(({"task_id": t["claimed"]}, BROKEN_RELEASE))
            broken.append(x)
        elif kind == "release":
            to_release.append(({"task_id": t["claimed"]}, x))
    ex.shutdown()
    if broken:
        screen_broken(d, broken[0])
    # one release commit per reason for the whole round (each used to be a queue command, lock wait and push of its own)
    for why in dict.fromkeys(w for _, w in to_release):
        release_many(who, [it for it, w in to_release if w == why], why)
    pre_times.append((time.time() - t_batch) / max(len(tasks), 1)); del pre_times[:-30]
    submit_empties(who, d, empties)
    with locked(d):
        s = load(d)
        s["screen_cost_usd"] = round(s.get("screen_cost_usd", 0.0) + scost, 4)
        flagged = len(tasks) - len(empties) - len(to_release)
        per_issue = sum(pre_times) / max(len(pre_times), 1)
        # flagged issues produced per minute by the feed (smoothed)
        fr = (flagged / max(len(tasks), 1)) * (60.0 / max(per_issue, 1.0))
        s["flag_rate"] = round(0.7 * s.get("flag_rate", fr) + 0.3 * fr, 2)
        save(d, s)
    log(d, f"batch of {len(tasks)}: {len(empties)} empty finished, {flagged} flagged; ready {len(s['ready'])}, "
           f"running {len(s['handed'])}, width {s['width']}; {per_issue:.0f} s/issue")
    return len(tasks)


# ---------------------------------------------------------------- coordinator commands
PROMPT = ("Transcribe the market prices in one newspaper issue. Read {root}/work/types/market_local.md, section "
          "\"Worker rules\", and follow it exactly. Params: {P}. Regions: {W}/regions.json. Work dir: {W}. Write "
          "{W}/out/issue.json (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, `issue` "
          "and `screen`). Reply with one line: market reports, price rows, wire reports noted.")


def reader_text(it, brief=False, out="json"):
    """The reader prompt for a handed-out issue: the compact one when its zooms were pre-fetched (rules, image list,
    steps; with brief, only the issue part, for lanes whose own prompt carries the rules), else the old one.
    out="tsv" (`--tsv`, Claude lanes): the reader writes the compact WORKDIR/issue.tsv, which `finish` converts.
    A rail task gets its own self-contained prompt (it writes WORKDIR/out/rail.json)."""
    if side_mod(it.get("kind")):
        m = side_mod(it["kind"])
        return m.agent_prompt(m.load_params(it["params_file"]), it["zooms"], it["workdir"])
    if it.get("zooms"):
        if brief:
            return prefetch_zooms.issue_block(it["task_id"], it["params_file"], it["workdir"], it["zooms"], out)
        return prefetch_zooms.reader_prompt(it["task_id"], it["params_file"], it["workdir"], it["zooms"], out=out)
    return PROMPT.format(root=ROOT, P=it["params_file"], W=it["workdir"])


def side_ok(a):
    """May this reader get side tasks (rail and fallback page tasks)? Claude readers, and the single-shot reader
    (single_reader.py asks with --tsv, whatever its engine, and reads them in rail_one). Not a Codex agent lane."""
    if getattr(a, "tsv", False):
        return True
    try:
        return engine_for(a.who) == "claude"
    except Exception:
        return False


def cmd_next(a):
    d = sdir(a.who)
    # never past WAIT_CAP from the start of this command (`finish --next` included): see WAIT_CAP
    t_end = min(time.time() + max(0, getattr(a, "wait", 0)), T0 + WAIT_CAP)
    while True:
        s = load(d)
        full = len(s["handed"]) >= s["width"] and not getattr(a, "one", False) if s else False
        if not s or s.get("done") or s["ready"] or full or s["stopping"] or lanes_handoff(s) or time.time() >= t_end:
            break
        time.sleep(10)
    if not s:
        sys.exit("feeder not started: run `feeder.py run` first")
    if lanes_handoff(s):
        # lanes.py restarts on new code: this lane stops after its issue; the restarted run hands out the rest
        print(f"FINISHED: the feeder is restarting on new code; {len(s['ready'])} prepared issues are kept for the "
              "restarted run (this reader stops here)")
        return
    running = len(s["handed"])
    if s.get("done") or (s["stopping"] and not s["ready"] and running == 0):
        print(f"FINISHED: {len(s['finished'])} issues read, {s['empty_done']} empty issues finished; {s.get('pace_note', '')}")
        return
    with locked(d):
        s = load(d)
        running = len(s["handed"])
        k = max(0, s["width"] - running)
        if getattr(a, "one", False):
            k = 1     # one reader process asks for one issue: the number of processes (lanes) is the limit
        left, _why = budget_left(s)
        if left is not None:
            k = min(k, left)      # --max-issues / --hours: hand out no more than the budget has room for
        # an issue handed out more than 30 minutes ago whose reader died goes back to the front of the queue
        for tid, it in list(s["handed"].items()):
            if (now() - dt.datetime.fromisoformat(it["at"])).total_seconds() > 1800:
                back = {k2: v for k2, v in it.items() if k2 not in ("at", "tok0")}
                if readable(back):
                    s["ready"].insert(0, back)
                else:
                    s["unreleased"] = s.get("unreleased", []) + [back]
                del s["handed"][tid]
        s["ready"], stubs = split_readable(s["ready"])
        if stubs:       # released when the feeder stops (or restarts); never handed to a reader
            s["unreleased"] = s.get("unreleased", []) + stubs
        if side_ok(a):
            give, s["ready"] = s["ready"][:k], s["ready"][k:]
        else:       # a non-Claude agent lane: market_local issues only (it cannot be trusted to view page images)
            give = [x for x in s["ready"] if not side_mod(x.get("kind"))][:k]
            s["ready"] = [x for x in s["ready"] if not any(x is g for g in give)]
        for it in give:
            s["handed"][it["task_id"]] = {**it, "at": now().isoformat()}
        save(d, s)
    if profile_on(d):
        for it in give:      # how long the issue waited for a lane; how long this lane waited for an issue
            stat("handoff", issue=it["task_id"], ready_wait=round(time.time() - it.get("ready_at", time.time()), 1),
                 lane_wait=round(time.time() - T0, 1))
        if not give:
            stat("handoff", issue=None, lane_wait=round(time.time() - T0, 1))
    print(f"WIDTH {s['width']} | running {running} | starting {len(give)} | ready {len(s['ready'])} | "
          f"read {len(s['finished'])} | empty {s['empty_done']} | {s.get('pace_note', '')}")
    for it in give:
        z = f", {len(it['zooms'])} images pre-fetched" if it.get("zooms") else ", no images pre-fetched"
        print(f"\nSTART {it['task_id']}  ({it['regions']} regions{z})\nPROMPT: " +
              reader_text(it, getattr(a, "brief", False), "tsv" if getattr(a, "tsv", False) else "json"))
    if not give:
        print(f"WAIT: nothing ready yet; run `next --wait {WAIT_CAP}`" if running < s["width"] else "FULL: wait for a worker to finish, then `finish` and `next`")


SOLO = ("READ {tid}  ({n} regions)\n"
        "Read this issue yourself (no subagents needed). {body}\n"
        "Then run:  python3 scripts/markets/feeder.py finish {tid} --who \"{who}\" --tokens <tokens this issue took, or 0 "
        "if your tool doesn't show them>\n"
        "Then run `feeder.py solo --who \"{who}\"` again for the next issue.")
SOLO_OLD = ("Follow {root}/work/types/market_local.md, sections \"Worker rules\" and \"Output\", exactly. Params: {P}. "
            "Regions: {W}/regions.json. Work dir: {W}. Write {W}/out/issue.json (it already exists: replace `reports`, "
            "`pages_checked` and `notes`; keep `schema`, `issue` and `screen`).")


def solo_text(it, who):
    body = (prefetch_zooms.reader_prompt(it["task_id"], it["params_file"], it["workdir"], it["zooms"], reply=False)
            if it.get("zooms") else SOLO_OLD.format(root=ROOT, P=it["params_file"], W=it["workdir"]))
    return SOLO.format(tid=it["task_id"], n=it["regions"], body=body, who=who)


def solo_end(a, d, s, why):
    """Solo budget or meter limit reached: release the issues claimed but not handed out, and say FINISHED."""
    items = s["ready"]
    left = release_many(a.who, items, f"solo session stopped: {why}") if items else []
    s["ready"], s["done"] = left, True
    save(d, s)
    b = s.get("limit") or {}
    print(f"FINISHED: {why}. {len(s['finished']) - int(b.get('n0') or 0)} issues read in this session, "
          f"{s['empty_done']} empty issues finished in all; released {len(items) - len(left)} unread issues."
          + (f" NOT released (run `feeder.py stop --who \"{a.who}\"`): {len(left)}" if left else "") + " Stop now.")


def solo_meter_check(a, d, s, qm, eng):
    """None if the meters allow another issue (or --no-meter was given); else why not. Exits EXIT_NO_METER when the
    meter can't be read and the session has no explicit budget. Reads the meter at most every 5 minutes."""
    if s.get("no_meter") or qm.meter_off(eng):
        return None                       # --no-meter, or Codex (unmetered unless QUEUE_CODEX_METER=1)
    if time.time() - s.get("meter_at", 0) >= 300 or not s.get("meter_at"):
        lim = qm.meter_reading(eng, a.who)
        s["meter_at"] = time.time()
        if lim is not None:
            s["meter"], s["meter_ok_at"] = lim, time.time()
        save(d, s)
    lim = s.get("meter") if s.get("meter_ok_at") and time.time() - s["meter_ok_at"] < METER_GRACE else None
    if lim is None:
        print(no_meter_message(a.who, eng, qm.meter_unavailable_reason(eng), "solo"))
        sys.exit(EXIT_NO_METER)
    five, week = lim.get("five_hour") or {}, lim.get("seven_day") or {}
    wstop = s.get("week_stop_at") or WEEK_STOP_PCT
    fstop = s.get("stop_at") or STOP_AT_PCT
    if week.get("used_pct") is not None and week["used_pct"] >= wstop:
        return f"weekly usage meter at {week['used_pct']:g}% (limit {wstop:g}%)"
    if five.get("used_pct") is not None and five["used_pct"] >= fstop:
        return f"5-hour usage meter at {five['used_pct']:g}% (limit {fstop:g}%)"
    return None


def cmd_solo(a):
    """One issue at a time, for a single agent that reads issues itself (Codex, Gemini, or any tool without Claude
    subagents). Runs in the foreground and returns within a few minutes: no background process.
    Limits: the plan meter where it can be read (--week-stop-at, default 97%; --stop-at for the 5-hour window, default
    95%), and --max-issues / --hours. Codex is unmetered by default (no meter read, no budget needed; it stops at
    Codex's own usage limit; --meter or QUEUE_CODEX_METER=1 turns the meter back on). Where the meter can't be read
    otherwise (Gemini, Claude without a reading) it refuses to start (EXIT_NO_METER) unless --no-meter is given with
    --max-issues or --hours. The first call of a session sets the
    budget; later calls (`solo --who ...` alone) keep it."""
    qm = queue_mod()
    g = qm.model_gate(a.who, "market_local")
    if g:
        print(g)
        sys.exit(9)
    bh = haiku_screen.broken_here()
    if bh:
        print(bh)
        sys.exit(EXIT_SCREEN_BROKEN)
    eng = engine_for(a.who, qm)
    d = sdir(a.who)
    s = load(d)
    if s and s.get("pid") and not s.get("solo") and not s.get("done"):
        if pid_alive(s["pid"]):
            sys.exit("a background feeder (`run`) is running for this name: use `next`/`finish`, or `stop` it first")
    if not s or not s.get("solo"):
        s = {"who": a.who, "budget": "solo", "solo": True, "width": 1, "spent": 0.0, "notes": a.notes,
             "started": now().isoformat(), "stopping": False, "done": True,
             "ready": (s or {}).get("ready", []) + list(((s or {}).get("handed") or {}).values()), "handed": {},
             "finished": (s or {}).get("finished", []), "empty_done": (s or {}).get("empty_done", 0),
             "empties_pending": (s or {}).get("empties_pending", []),
             "submit_pending": (s or {}).get("submit_pending", []),
             "flag_rate": 3.0, "reader_min": READER_MIN, "pace_note": "solo: one issue at a time"}
    if s.get("done"):                     # a new solo session: its budget and limits come from this call
        s.update({"done": False, "started": now().isoformat(), "limit": None, "no_meter": False, "week_stop_at": None,
                  "stop_at": None, "meter_at": 0, "meter_ok_at": 0, "meter": None, "codex_meter": False})
    if getattr(a, "meter", False):
        s["codex_meter"] = True           # --meter: this session reads the Codex plan meter (kept between calls)
    if s.get("codex_meter"):
        os.environ["QUEUE_CODEX_METER"] = "1"
    if getattr(a, "max_issues", None) is not None or getattr(a, "hours", None) is not None:
        s["limit"] = budget_from_args(s, a)
    if getattr(a, "no_meter", False):
        s["no_meter"] = True
    if getattr(a, "week_stop_at", None) is not None:
        s["week_stop_at"] = a.week_stop_at
    if getattr(a, "stop_at", None) is not None:
        s["stop_at"] = a.stop_at
    save(d, s)
    (d / "STOP").unlink(missing_ok=True)
    try:                                  # keep held claims from going stale (a commit only when one is due)
        heartbeat_round(a.who, d)
    except Exception as e:
        log(d, f"heartbeat failed: {e!r}")
    s = load(d)
    if s["handed"]:                       # the last issue handed out was never finished: give it again
        it = next(iter(s["handed"].values()))
        print("RESUME: this issue was handed out but not finished.\n" +
              solo_text(it, a.who))
        return
    if s.get("submit_pending") or s.get("empties_pending"):     # readings a background feeder had not submitted yet
        submit_readings(a.who, d, force=True)
        s = load(d)
    left, why = budget_left(s)
    why = why or ("budget used" if left == 0 else None) or solo_meter_check(a, d, s, qm, eng)
    if why:
        solo_end(a, d, load(d), why)
        return
    with locked(d):     # an earlier call's broken screen (fixed since: broken_here() passed above)
        s = load(d)
        if s.pop("screen_broken", None):
            save(d, s)
    t_end = time.time() + a.max_seconds
    pre_times = []
    while True:
        s = load(d)
        if s["ready"]:
            it = s["ready"].pop(0)
            if not readable(it):        # a stub (see readable): release it with the rest, read the next one
                s["unreleased"] = s.get("unreleased", []) + [it]
                save(d, s)
                continue
            lim = probe_for(a.who) or {}
            s["handed"][it["task_id"]] = {**it, "at": now().isoformat(), "tok0": lim.get("tokens_total")}
            save(d, s)
            b = s.get("limit")
            print(f"read {len(s['finished'])} | empty issues finished {s['empty_done']} | ready {len(s['ready'])}"
                  + (f" | budget: {budget_note(b)} ({len(s['finished']) - int(b.get('n0') or 0)} read so far)" if b else "")
                  + (" | Codex unmetered: stop when Codex says its usage limit is reached" if qm.meter_off(eng) else
                     " | NO METER: watch your plan's usage yourself" if s.get("no_meter") else "") + "\n")
            print(solo_text(it, a.who))
            return
        if time.time() >= t_end:
            print(f"AGAIN: no issue to read yet ({s['empty_done']} empty issues finished so far); run `feeder.py solo "
                  f"--who \"{a.who}\"` again")
            return
        print("claiming and pre-locating issues (about 10 s each; empty ones are finished automatically)...", flush=True)
        left, _ = budget_left(s)
        got = fill(a.who, a.notes, d, pre_times, chunk=SOLO_CHUNK if left is None else max(1, min(SOLO_CHUNK, left)))
        if load(d).get("screen_broken"):
            # fill() released the issues it claimed; the STOP marker is only for `run`
            (d / "STOP").unlink(missing_ok=True)
            print(load(d)["screen_broken"])
            sys.exit(EXIT_SCREEN_BROKEN)
        if got < 0:
            time.sleep(20)
            continue
        if not got:
            s = load(d); s["done"] = True; save(d, s)
            print(f"FINISHED: no market_local work open. {len(s['finished'])} issues read, {s['empty_done']} empty finished.")
            return


def place_and_repair(f, tid):
    """Before validation (market_local/v2, notes/all_markets.md): deterministic format repairs (compact_tsv.repair: a
    bbox written as four fields, swapped corners, percentages; a page_seq that is the image number), and each report's resolved market place, distance from
    the paper and tier (market_place_lookup.annotate), so the stored reading keeps them. Never fails the finish."""
    try:
        d = json.load(open(f, encoding="utf-8"))
    except Exception:
        return
    try:
        try:
            zooms = json.load(open(os.path.join(os.path.dirname(os.path.dirname(f)), "zooms.json"), encoding="utf-8"))
        except Exception:
            zooms = None
        compact_tsv.repair(d, zooms)        # bbox slips; page numbers that are image numbers (Sonnet)
        import market_place_lookup
        market_place_lookup.annotate(d, tid.split("_")[1])
        tmp = f + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        os.replace(tmp, f)
    except Exception:
        pass


def cmd_finish(a):
    d = sdir(a.who)
    s = load(d)
    it = s["handed"].get(a.id)
    if not it:
        sys.exit(f"{a.id} was not handed out by this feeder")
    if side_mod(it.get("kind")):
        return finish_rail(a, d, s, it)
    P, W = it["params_file"], it["workdir"]
    tsv = compact_tsv.pending(W)       # the reader wrote the compact issue.tsv (newer than issue.json): convert it
    fix = "send the worker back with the validator's message, then run finish again"
    if tsv:
        fix = f"fix {os.path.join(W, compact_tsv.TSV_NAME)} (report N = its Nth R line), then run the same finish again"
        try:
            compact_tsv.to_json(W)
        except Exception as e:
            print(f"cannot convert {os.path.join(W, compact_tsv.TSV_NAME)}: {e}")
            sys.exit(f"FIX NEEDED: {fix}")
    if compact_tsv.no_reading(W):
        # nobody read it (every model call failed, or the reader wrote nothing): never submit the untouched
        # placeholder as a read, empty issue; give the issue back so it is read later
        left = release_many(a.who, [it], "no reading: the reader produced nothing (model calls failed?)")
        with locked(d):
            s = load(d)
            s["handed"].pop(a.id, None)
            if left:        # the queue branch was busy: it stays ours and is handed out again later
                s["ready"].extend({k: v for k, v in x.items() if k not in ("at", "tok0")} for x in left)
            save(d, s)
        print(f"NO READING {a.id}: no issue.tsv was written and out/issue.json is untouched, so nothing was submitted; "
              + ("the issue is released (open for others again)." if not left else "the release failed (the queue "
                 "branch was busy): it goes back to this feeder's ready list."))
        sys.exit(4)
    shutil.copy(os.path.join(W, "regions.json"), os.path.join(W, "out"))
    place_and_repair(os.path.join(W, "out", "issue.json"), a.id)
    v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), P, os.path.join(W, "out")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(v.stdout.strip())
    if v.returncode != 0:
        print(v.stderr.strip())
        sys.exit(f"FIX NEEDED: {fix}")
    if not a.tokens and it.get("tok0") is not None:      # solo under Codex: tokens from its session log
        t1 = (probe_for(a.who) or {}).get("tokens_total")
        if t1 is not None and t1 >= it["tok0"]:
            a.tokens = t1 - it["tok0"]
    rows = sum(len(r.get("rows") or []) for r in json.load(open(os.path.join(W, "out", "issue.json"), encoding="utf-8")).get("reports", [])
               if not r.get("distant") and r.get("report_type") != "securities")
    took = (now() - dt.datetime.fromisoformat(it["at"])).total_seconds() / 60
    extra = []
    try:        # the Haiku screen's outcome for this issue (regions.json), so cost maps can measure it
        so = haiku_screen.outcome(json.load(open(os.path.join(W, "regions.json"), encoding="utf-8")).get("haiku_screen"))
    except Exception:
        so = None
    extra.append(so or "no screen")
    if not a.tokens and "tokens=0" not in (a.notes or ""):
        extra.append("tokens=0 (not reported: a reader that runs finish itself, e.g. an agent lane or solo, counts none)")
    notes = (f"{it['regions']} regions; reader {took:.0f} min; width {s['width']}; feeder"
             + (f"; {a.notes}" if a.notes else "") + "".join(f"; {x}" for x in extra)
             + (f"; {s['notes']}" if s.get("notes") else ""))
    entry = {"id": a.id, "results": os.path.join(W, "out"), "items": rows, "tokens": a.tokens, "notes": notes}
    queued = False
    with locked(d):
        s = load(d)
        if (_feeder_alive(s) or handoff_live(s)) and os.environ.get("MARKET_SYNC_FINISH") != "1":
            # (during a restart's handoff the restarted feeder submits it, first thing)
            # the running feeder submits it with others in one commit (submit_readings): no queue command here
            s.setdefault("submit_pending", []).append({**entry, "at": time.time()})
            s["handed"].pop(a.id, None)
            s["finished"].append(a.id)
            s["reader_min"] = round(0.7 * s.get("reader_min", READER_MIN) + 0.3 * took, 1)
            save(d, s)
            queued = True
    if not queued:
        for attempt in range(4):
            r = q("done", "--who", a.who, "--id", a.id, "--results", entry["results"], "--items", str(rows),
                  "--tokens", str(a.tokens), "--notes", notes)
            if r.returncode == 0 or ("Push failed" not in (r.stdout or "") + (r.stderr or "") and r.returncode != 124):
                break
            # the queue branch was busy (others kept pushing first): contention, not an error; wait and retry
            time.sleep(random.uniform(10, 30) * (attempt + 1))
        if r.returncode != 0:
            sys.exit(f"done failed:\n{r.stdout[-500:]}{r.stderr[-500:]}")
        with locked(d):
            s = load(d)
            s["handed"].pop(a.id, None)
            s["finished"].append(a.id)
            s["reader_min"] = round(0.7 * s.get("reader_min", READER_MIN) + 0.3 * took, 1)
            save(d, s)
    if getattr(a, "next", False) and not s.get("solo"):
        print(f"DONE {a.id}: {rows} prices. Next issue:", flush=True)
        # the wait counts from the start of this command: the whole command stays under WAIT_CAP (prompt cache)
        cmd_next(argparse.Namespace(who=a.who, wait=WAIT_CAP, one=True,
                                    brief=a.brief, tsv=a.tsv))
        return
    nxt = f'solo --who "{a.who}"' if s.get("solo") else "next"
    print(f"DONE {a.id}: {rows} prices. Now run `feeder.py {nxt}`.")


def finish_rail(a, d, s, it):
    """`finish` of a rail task: check WORKDIR/out/rail.json (rail_tasks.validate), store it with each row's source,
    and submit it like a reading (with the next done-many commit). No file: released (NO READING)."""
    P, W = it["params_file"], it["workdir"]
    m = side_mod(it["kind"])
    out = os.path.join(W, "out")
    f = os.path.join(out, m.OUT_NAME)
    if not os.path.exists(f):
        left = release_many(a.who, [it], f"no reading: the reader wrote no {m.OUT_NAME}")
        with locked(d):
            s = load(d)
            s["handed"].pop(a.id, None)
            if left:
                s["ready"].extend({k: v for k, v in x.items() if k not in ("at", "tok0")} for x in left)
            save(d, s)
        print(f"NO READING {a.id}: {f} was not written; the task is " + ("released." if not left else "kept to retry."))
        sys.exit(4)
    errs, rows = m.check_out(P, out)
    if errs:
        print("\n".join(errs[:20]))
        sys.exit(f"FIX NEEDED: fix {f} (the JSON object of work/types/{it['kind']}.md), then run the same finish again")
    Pd = m.load_params(P)
    m.write(W, Pd, json.load(open(f, encoding="utf-8")))
    took = (now() - dt.datetime.fromisoformat(it["at"])).total_seconds() / 60
    notes = f"{it['kind']}; {it['regions']} images; reader {took:.0f} min; feeder" + (f"; {a.notes}" if a.notes else "")
    entry = {"id": a.id, "results": out, "items": rows, "tokens": a.tokens, "notes": notes}
    queued = False
    with locked(d):
        s = load(d)
        if (_feeder_alive(s) or handoff_live(s)) and os.environ.get("MARKET_SYNC_FINISH") != "1":
            s.setdefault("submit_pending", []).append({**entry, "at": time.time()})
            s["handed"].pop(a.id, None)
            s["finished"].append(a.id)
            save(d, s)
            queued = True
    if not queued:
        r = q("done", "--who", a.who, "--id", a.id, "--results", out, "--items", str(rows), "--tokens", str(a.tokens),
              "--notes", notes)
        if r.returncode != 0:
            sys.exit(f"done failed:\n{r.stdout[-500:]}{r.stderr[-500:]}")
        with locked(d):
            s = load(d)
            s["handed"].pop(a.id, None)
            s["finished"].append(a.id)
            save(d, s)
    if getattr(a, "next", False) and not s.get("solo"):
        print(f"DONE {a.id}: {rows} rows. Next issue:", flush=True)
        cmd_next(argparse.Namespace(who=a.who, wait=WAIT_CAP, one=True, brief=a.brief, tsv=a.tsv))
        return
    print(f"DONE {a.id}: {rows} rows. Now run `feeder.py next`.")


def stale_hours():
    try:
        return queue_mod().STALE_HOURS
    except Exception:
        return 48


def release_left(who, why, tries=6):
    """Release every issue this feeder state holds that no reader will finish: unread (`ready`), handed out to
    readers that are gone (`handed`), and any whose release failed before (`unreleased`). Used when the readers have
    stopped (scripts/lanes.py after ending its lanes; a lane whose CLI login failed, when no lane can read; `stop`
    with no feeder running). The feeder stops claiming. Returns (released, items not released)."""
    d = sdir(who)
    with locked(d):
        s = load(d)
        if not s:
            return 0, []
        seen, items = set(), []
        for it in s.get("unreleased", []) + s.get("ready", []) + list(s.get("handed", {}).values()) + \
                [{"task_id": x["claimed"]} for x in s.get("preparing", [])]:
            if it["task_id"] not in seen:
                seen.add(it["task_id"])
                items.append({k: v for k, v in it.items() if k not in ("at", "tok0")})
        s["ready"], s["handed"], s["unreleased"], s["preparing"] = [], {}, [], []
        s.pop("handoff", None)
        if not s.get("solo"):
            s["stopping"] = True
        save(d, s)
    if not s.get("solo"):
        (d / "STOP").write_text(now().isoformat(), encoding="utf-8")
    if not items:
        return 0, []
    left = release_many(who, items, why, tries=tries)
    if left:
        with locked(d):
            s = load(d)
            s["unreleased"] = left + s.get("unreleased", [])     # a running feeder retries them; a new run reads them
            save(d, s)
        log(d, f"release of {len(left)} issues failed ({why}); kept to retry")
    else:
        log(d, f"released {len(items)} issues ({why})")
    return len(items) - len(left), left


def flush_left(who):
    """Submit finished readings and empty issues still waiting in the batch (state.json) when no feeder is running to
    do it (it was ended, crashed, or stopped before its last submit went through): finished work is never released.
    Returns the number still waiting."""
    s = load(sdir(who)) or {}
    if not (s.get("submit_pending") or s.get("empties_pending")) or _feeder_alive(s):
        return 0
    return submit_readings(who, sdir(who), force=True)


def cmd_release_left(a):
    waiting = flush_left(a.who)
    if waiting:
        print(f"NOT SUBMITTED {waiting} finished issues (the queue branch was busy): they stay in the feeder's state "
              f"and the next feeder run submits them first")
    n, left = release_left(a.who, a.why or "readers stopped before reading", tries=a.tries)
    if left:
        print(f"NOT RELEASED {len(left)} issues (the queue branch was busy): run `feeder.py release-left --who "
              f"\"{a.who}\"` again later (a running feeder retries them by itself); claims not released expire by "
              f"themselves after {stale_hours()} hours. Released {n}.")
        sys.exit(3)
    print(f"RELEASED {n} unread issues; they are open for others again." if n else "nothing to release")


def cmd_stop(a):
    d = sdir(a.who)
    s = load(d)
    if getattr(a, "handoff", False):
        # lanes.py restarts on new code: keep every claim for the restarted run (see HANDOFF)
        if not s or s.get("solo") or s.get("done"):
            print("HANDOFF: nothing held (no feeder state, a solo session, or a finished run)")
            return
        begin_handoff(d, keep_handed=False, why="restart (stop --handoff)")
        if not (s.get("pid") and pid_alive(s["pid"])):
            (d / "HANDOFF").unlink(missing_ok=True)
            print("HANDOFF: no feeder running; its state (ready, preparing, being read) is kept for the next run")
            return
        print("HANDOFF requested: the feeder stops claiming, keeps its claimed and prepared issues for the restarted "
              "run, and exits; readers get FINISHED after their issue.")
        return
    if s and not s.get("solo") and not s.get("done") and not (s.get("pid") and pid_alive(s["pid"])):
        # no feeder is running to act on STOP (it crashed or was killed): submit its finished issues and release the
        # unread ones here, now
        flush_left(a.who)
        n, left = release_left(a.who, "feeder stopped before reading")
        print(f"STOPPED (no feeder running): released {n} unread issues." +
              (f" NOT released, the queue branch was busy (run this again later; they expire by themselves after "
               f"{stale_hours()} hours): {len(left)}" if left else ""))
        return
    if s and s.get("solo"):
        items = s["ready"] + list(s["handed"].values())
        left = release_many(a.who, items, "solo session stopped before reading") if items else []
        s["ready"], s["handed"], s["done"] = [], {}, True
        save(d, s)
        print(f"STOPPED: released {len(items) - len(left)} unread issues." +
              (f" NOT released (run this again): {' '.join(it['task_id'] for it in left)}" if left else ""))
        return
    (d / "STOP").write_text(now().isoformat(), encoding="utf-8")
    print("STOP requested: the feeder stops claiming, releases unread issues, and exits when running readers are finished.")


def cmd_status(a):
    s = load(sdir(a.who)) or {}
    print(json.dumps({k: s.get(k) for k in ("width", "pace_note", "spent", "budget", "stopping", "empty_done",
                                            "flag_rate", "reader_min")} |
                     {"ready": len(s.get("ready", [])), "running": len(s.get("handed", {})),
                      "read": len(s.get("finished", []))}, indent=1))


ARENAS = int(os.environ.get("MARKET_MALLOC_ARENAS", "2"))


def few_arenas():
    """Cap glibc's malloc arenas (Linux) before the pre-locate threads start. With one arena per thread (up to 8 per
    core), the freed buffers of page images decoded on ~30 threads stayed in 64 MB arenas: a feeder sat at 5 GB RSS
    (9.5 GB before the bulk record cache was bounded), 2026-12-10 profiling runs; a synthetic test of the same pattern
    went from 2.0 GB to 0.6 GB with 2 arenas. No effect elsewhere (macOS, Windows, musl)."""
    if ARENAS > 0 and sys.platform.startswith("linux"):
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").mallopt(-8, ARENAS)     # M_ARENA_MAX
        except Exception:
            pass


SCREEN = {}         # run / solo: the screen settings chosen for this machine (scale_screen)


def scale_screen():
    """Set the Haiku screen processes, claim rounds and pre-locate pool for this machine (screen_scale: from its
    memory and cores, never below 12 / 2 / 24; MARKET_SCREEN_CALLS / MARKET_FILLERS / MARKET_PRE_POOL win), before
    any issue is prepared. The values go into the environment too, for the processes this one starts."""
    global PRE_POOL, FILLERS
    c = screen_scale.apply()
    haiku_screen.CALLS = threading.Semaphore(c["calls"])
    PRE_POOL, FILLERS = c["pool"], c["fillers"]
    SCREEN.clear(); SCREEN.update(c)
    return c


def main():
    few_arenas()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("run", "next", "finish", "stop", "status", "solo", "release-left"):
        p = sp.add_parser(n)
        p.add_argument("--who", required=True)
        if n == "stop":
            p.add_argument("--handoff", action="store_true", help="a restart on new code (lanes.py): keep the claimed, "
                           "prepared issues for the restarted run instead of releasing them; readers stop after their "
                           "issue")
        if n == "release-left":
            p.add_argument("--why", default="", help="the release note")
            p.add_argument("--tries", type=int, default=6, help="release attempts (busy queue branch)")
        if n == "run":
            p.add_argument("--budget", required=True, help='points of the 5-hour usage meter to spend, or "window"')
            p.add_argument("--week-budget", type=float, default=None, help="points of the weekly meter to spend at most")
            p.add_argument("--deadline", default=None, help="ISO time to spend the budget by (default: the 5-hour reset)")
            p.add_argument("--notes", default="")
            p.add_argument("--stop-at", type=float, default=95.0, help="stop when the 5-hour meter reaches this percent")
            p.add_argument("--max-width", type=int, default=MAX_WIDTH, help="never run more readers than this")
            p.add_argument("--week-stop-at", type=float, default=97.0, help="stop when the weekly meter reaches this percent")
            p.add_argument("--fixed-width", type=int, default=0, help="keep this many readers, no meter pacing (lanes.py)")
        if n == "solo":
            p.add_argument("--notes", default="", help="added to each task's notes (e.g. the model and setting)")
            p.add_argument("--max-seconds", type=int, default=240, help="return AGAIN after this long with nothing to read")
            p.add_argument("--week-stop-at", type=float, default=None, help="stop when the weekly meter reaches this "
                           "percent (default 97; kept for the session)")
            p.add_argument("--stop-at", type=float, default=None, help="stop when the 5-hour meter reaches this percent "
                           "(default 95; kept for the session)")
        if n in ("run", "solo"):
            p.add_argument("--max-issues", type=int, default=None, help="read at most this many issues, then stop "
                           "(empty issues finished automatically don't count)")
            p.add_argument("--hours", type=float, default=None, help="stop handing out issues after this many hours")
            p.add_argument("--no-meter", action="store_true", help="run without a readable plan usage meter "
                           "(Gemini, Claude without a reading); needs --max-issues or --hours. Codex runs unmetered "
                           "anyway and needs neither")
            p.add_argument("--meter", action="store_true", help="Codex: read the Codex plan meter and stop at "
                           "--week-stop-at / --stop-at as before (same as QUEUE_CODEX_METER=1; default: unmetered)")
        if n == "run":
            p.add_argument("--keep-cache", action="store_true", help="never delete cached page images, OCR or lane "
                           "logs under work/ (same as MARKET_KEEP_CACHE=1); watch the free disk space yourself")
        if n == "next":
            p.add_argument("--wait", type=int, default=0, help="if nothing is ready, wait up to this many seconds for it")
            p.add_argument("--one", action="store_true", help="hand out at most one issue (one reader process per call)")
        if n in ("next", "finish"):
            p.add_argument("--brief", action="store_true", help="print only the issue part of the reader prompt (lanes)")
            p.add_argument("--tsv", action="store_true", help="readers write the compact WORKDIR/issue.tsv instead of "
                           "issue.json (Claude lanes); `finish` converts it (finish always converts a newer issue.tsv)")
        if n == "finish":
            p.add_argument("id")
            p.add_argument("--tokens", type=int, default=0)
            p.add_argument("--notes", default="")
            p.add_argument("--next", action="store_true", help="after submitting, hand out the next issue at once "
                           "(as `next --one --wait`, the wait capped so the whole command takes at most MARKET_WAIT_CAP s): one "
                           "command per issue for a lane")
    a = ap.parse_args()
    if a.cmd in ("run", "solo"):
        check_no_meter_args(ap, a)
        scale_screen()
    {"run": cmd_run, "next": cmd_next, "finish": cmd_finish, "stop": cmd_stop, "status": cmd_status, "solo": cmd_solo,
     "release-left": cmd_release_left}[a.cmd](a)
    if a.cmd == "run" and (load(sdir(a.who)) or {}).get("screen_broken"):
        print(load(sdir(a.who))["screen_broken"], flush=True)
        sys.exit(EXIT_SCREEN_BROKEN)
    if a.cmd == "run" and UPDATE_TO:
        self_update.reexec(UPDATE_TO[0], lambda m: log(sdir(a.who), m))


if __name__ == "__main__":
    main()
