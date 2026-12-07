"""Run many readers at once for local market prices (market_local): N separate headless agent processes ("lanes"),
each reading issue after issue, fed by one feeder. Works with Claude Code or Codex (OpenAI); no subagents needed.

  python3 scripts/lanes.py --who "Jane Doe (GPT-6.1 Sol, medium)" --engine codex --lanes 40
  python3 scripts/lanes.py --who "Jane Doe" --engine claude --lanes 40 [--until 07:30]

From the repository root, on your own computer, with the tool installed and logged in. It:
  1. starts the feeder (scripts/markets/feeder.py run --fixed-width N): it claims issues, pre-locates them from the OCR
     (several at once, under one machine-wide Library of Congress rate limit), finishes empty issues itself, and
     queues the flagged ones;
  2. keeps N lanes running. Each lane is one headless `codex exec` or `claude -p` process that takes one issue at a
     time (`feeder.py next --one`), reads it itself, submits it (`feeder.py finish`), and after a few issues exits so
     the next lane starts with a fresh, cheap context;
  3. when lanes keep exiting at once (usage limit reached), pauses all of them until the limit resets, then goes on;
  4. stops at --until, when no work is open, or on Ctrl-C (unread issues are released).
Logs: work/lanes/. Each lane's output is in work/lanes/<engine>-<lane>-<time>.log.

The Library of Congress allows about 15 issue lookups a minute from one address, so one machine can pre-locate about
15 issues a minute however many lanes run. Codex readers (several minutes an issue) can use about 40 lanes; Claude
readers (1-2 minutes an issue) are held by that feed at about 20-30 lanes.
"""
import argparse, datetime as dt, importlib.util, json, os, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
LOGS = ROOT / "work" / "lanes"

PROMPT = """You are reader lane {lane} of {n} for the Newspaper-scans project, started by scripts/lanes.py for "{who}". \
Nobody is watching: never ask questions; decide sensibly and put doubts in the issue's `notes`. Work from the \
repository root. Read work/types/market_local.md, sections "Worker rules" and "Output", once.
Then repeat, at most {k} times:
1. Run: {py} scripts/markets/feeder.py next --who "{who}" --one --wait 300
   - `START <task_id>` with a PROMPT: do that PROMPT yourself (you are the worker; no subagents). Fetch only the zooms \
the rules allow, transcribe exactly what is printed, never infer, and write the issue.json it names.
   - `FINISHED`: stop now.   - `WAIT` or `FULL`: run the same command again.
2. Run: {py} scripts/markets/feeder.py finish <task_id> --who "{who}"
   If it prints FIX NEEDED, fix the file as the message says and run finish again.
Then stop with a one-line summary.
Commands: run each one on its own, exactly as shown, from the repository root. No `cd`, no `&&` or `;`, no pipes, no loops, no heredocs, no `python3 -c`: those are refused and waste your turn. Write issue.json with your file-writing tool, not a shell command. Fetch zooms with the fetch command in the rules, one call per zoom. Never run git yourself, never edit files other than the issue's out/issue.json \
(and the zoom images the fetch script writes), and don't change instructions, prompts or schemas."""


def queue_mod():
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOGS / f"{dt.date.today():%Y-%m-%d}.log", "a") as f:
        f.write(line + "\n")


def until_dt(s):
    if not s:
        return None
    h, m = map(int, s.split(":"))
    t = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > dt.datetime.now() else t + dt.timedelta(days=1)


def lane_cmd(a, lane):
    if a.engine == "codex" and a.codex_reader == "managed":
        return [PY, str(ROOT / "scripts/markets/codex_reader.py"), "--who", a.who,
                "--lane", str(lane), "--cmd", a.cmd or "codex",
                "--issues-per-run", str(a.issues_per_run)]
    p = PROMPT.format(lane=lane, n=a.lanes, who=a.who, k=a.issues_per_run, py="python3" if os.name != "nt" else "py")
    if a.engine == "claude":
        return [a.cmd or "claude", "-p", p, "--permission-mode", "dontAsk", "--settings",
                str(ROOT / ".claude" / "settings.json"), "--model", a.model or "opus", "--effort", a.effort,
                "--output-format", "stream-json", "--verbose"]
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
        return json.loads(f.read_text())
    except Exception:
        return {}



def managed_launch_allowed(state, lane, blocked, deferred, now):
    if not state or state.get("done") or lane in blocked or deferred.get(lane, 0) > now:
        return False
    # During a drain, a restarted lane may finish its existing lease but
    # cannot start another issue (take_owned enforces this under the lock).
    return not state.get("stopping") or manages_issue(state, lane)


def manages_issue(state, lane):
    return any(item.get("owner") == str(lane) for item in state.get("handed", {}).values())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", required=True, help='your name; for a non-Claude model add it in brackets, e.g. "Jane (GPT-6.1 Sol, medium)"')
    ap.add_argument("--engine", choices=["claude", "codex"], required=True)
    ap.add_argument("--lanes", type=int, default=40, help="readers running at once")
    ap.add_argument("--issues-per-run", type=int, default=6, help="issues a lane reads before restarting fresh")
    ap.add_argument("--model", default=None, help="default: opus (claude), gpt-6.1-sol (codex)")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--until", default=None, help="local time to stop, e.g. 07:30")
    ap.add_argument("--cmd", default=None, help="path of the claude or codex command")
    ap.add_argument("--codex-args", default=None, help="replace the default Codex sandbox flags (quoted string)")
    ap.add_argument("--codex-reader", choices=["legacy", "managed"], default="legacy",
                    help="managed attaches prefetched evidence and owns submission (experimental)")
    a = ap.parse_args()
    managed = a.engine == "codex" and a.codex_reader == "managed"
    if a.issues_per_run < 1 or a.lanes < 1:
        ap.error("--lanes and --issues-per-run must be positive")
    if a.codex_reader == "managed" and (not managed or a.model not in (None, "gpt-6.1-sol")
                                         or a.effort != "medium" or a.codex_args):
        ap.error("managed reader requires Codex GPT-6.1 Sol / medium and uses its own read-only sandbox")
    LOGS.mkdir(parents=True, exist_ok=True)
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
    if managed:
        # Check the executable/authentication/control surface before claiming any issues.
        sys.path.insert(0, str(ROOT / "scripts/markets"))
        from codex_reader import cli_setup
        try:
            cli_setup(a.cmd or "codex", lean=True, reader=True)
        except (ValueError, OSError, subprocess.TimeoutExpired) as e:
            sys.exit(str(e))
    stop = until_dt(a.until)
    feeder = subprocess.Popen([PY, str(ROOT / "scripts/markets/feeder.py"), "run", "--who", a.who, "--budget", "fixed",
                               "--fixed-width", str(a.lanes), "--notes", f"lanes.py {a.engine} x{a.lanes}",
                               *(["--prefetch"] if managed else [])],
                              cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(LOGS / "feeder.log", "a"), stderr=subprocess.STDOUT)
    lanes = {}            # lane -> (Popen, start time)
    quick = []            # times of lanes that exited within 90 s
    blocked = set()       # only a failed lane is parked, never its healthy siblings
    deferred = {}         # temporary failures keep their lane assignment
    pause_until = 0.0
    log(f"lanes started: {a.engine}, {a.lanes} lanes, for {a.who}" + (f", until {stop:%H:%M}" if stop else ""))

    def shutdown():
        for p, _ in lanes.values():
            if p.poll() is None:
                p.terminate()
        for p, _ in lanes.values():
            try:
                p.wait(30)
            except subprocess.TimeoutExpired:
                p.kill()
        subprocess.run([PY, str(ROOT / "scripts/markets/feeder.py"), "stop", "--who", a.who], cwd=ROOT)
        if feeder.poll() is None:
            try:
                feeder.wait(120)
            except subprocess.TimeoutExpired:
                feeder.terminate()

    def on_int(sig, frm):
        log("Ctrl-C: stopping lanes and releasing unread issues")
        shutdown()
        sys.exit(0)
    signal.signal(signal.SIGINT, on_int)

    time.sleep(20)        # let the feeder queue its first issues
    while True:
        st = feeder_state(a.who)
        if stop and dt.datetime.now() >= stop:
            log("reached --until: stopping")
            shutdown()
            break
        if feeder.poll() not in (None, 0):
            log(f"the feeder stopped with an error (exit {feeder.returncode}): see work/lanes/feeder.log. Stopping.")
            # A duplicate launcher may have failed the run lock. It must not
            # issue a STOP request to the existing supervisor.
            if st.get("pid") == feeder.pid:
                shutdown()
            sys.exit(feeder.returncode)
        if st.get("done") or feeder.poll() is not None:
            if not any(p.poll() is None for p, _ in lanes.values()):
                log(f"feeder finished and every lane is done: {len(st.get('finished', []))} issues read, "
                    f"{st.get('empty_done', 0)} empty issues finished")
                break
        for lane, (p, t0) in list(lanes.items()):
            rc = p.poll()
            if rc is None:
                continue
            took = time.time() - t0
            del lanes[lane]
            if managed and rc == 12:
                blocked.add(lane)
                log(f"lane {lane} parked; its issue and output are retained. See its lane log.")
            elif managed and rc == 13:
                lim = q.codex_probe() or {}
                resets = [v.get("resets_at") for v in (lim.get("five_hour"), lim.get("seven_day"))
                          if isinstance(v, dict) and (v.get("used_pct") or 0) >= 95 and v.get("resets_at")]
                until = min((dt.datetime.fromisoformat(x).timestamp() + 60 for x in resets),
                            default=time.time() + 120)
                deferred[lane] = max(time.time() + 120, until)
                log(f"lane {lane} cooling down, then it will retry its current issue")
            elif took < 90 and (not managed or rc):
                quick.append(time.time())
        can_drain = any(manages_issue(st, n) for n in range(1, a.lanes + 1) if n not in blocked)
        if managed and (len(blocked) == a.lanes or st.get("stopping") and blocked and not lanes and not can_drain):
            log("No healthy lanes remain able to finish. Unfinished issues were retained for restart.")
            shutdown()
            sys.exit(12)
        quick = [t for t in quick if time.time() - t < 300]
        if len(quick) >= max(5, a.lanes // 4) and time.time() >= pause_until:
            lim = (q.codex_probe() if a.engine == "codex" else q.limits_probe()) or {}
            resets = [w.get("resets_at") for w in (lim.get("five_hour"), lim.get("seven_day"))
                      if isinstance(w, dict) and (w.get("used_pct") or 0) >= 95 and w.get("resets_at")]
            wait = (min(dt.datetime.fromisoformat(r).timestamp() for r in resets) - time.time() + 60) if resets else 900
            pause_until = time.time() + max(wait, 120)
            quick = []
            log(f"lanes keep exiting at once (usage limit?): pausing new lanes for {max(wait, 120) / 60:.0f} min; "
                f"see the newest work/lanes/{a.engine}-*.log for why")
        if time.time() >= pause_until and not st.get("done") and feeder.poll() is None:
            for lane in range(1, a.lanes + 1):
                if lane in lanes:
                    continue
                if managed:
                    if not managed_launch_allowed(st, lane, blocked, deferred, time.time()):
                        continue
                elif st.get("stopping"):
                    continue
                f = open(LOGS / f"{a.engine}-{lane:02d}-{dt.datetime.now():%H%M%S}.log", "w")
                lanes[lane] = (subprocess.Popen(lane_cmd(a, lane), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=f,
                                                stderr=subprocess.STDOUT), time.time())
                time.sleep(2)     # stagger the starts
        time.sleep(15)
        running = sum(1 for p, _ in lanes.values() if p.poll() is None)
        if int(time.time()) % 300 < 15:
            log(f"{running} lanes running; read {len(st.get('finished', []))}, empty {st.get('empty_done', 0)}, "
                f"ready {len(st.get('ready', []))}, reading {len(st.get('handed', {}))}")


if __name__ == "__main__":
    main()
