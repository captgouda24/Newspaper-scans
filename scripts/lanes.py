"""Run many readers at once for local market prices (market_local): N separate headless agent processes ("lanes"),
each reading issue after issue, fed by one feeder. Works with Claude Code or Codex (OpenAI); no subagents needed.

  python3 scripts/lanes.py --who "Jane Doe (GPT-6.1 Sol, medium)" --engine codex --lanes 40
  python3 scripts/lanes.py --who "Jane Doe" --engine claude --lanes 40 [--until 07:30]

From the repository root, on your own computer, with the tool installed and logged in. It:
  1. starts the feeder (scripts/markets/feeder.py run --fixed-width N): it claims issues, pre-locates them from the OCR
     (several at once, under one machine-wide Library of Congress rate limit), finishes empty issues itself, and
     queues the flagged ones;
  2. keeps N lanes running. Each lane is one headless `codex exec` or `claude -p` process that takes one issue at a
     time (`feeder.py next --one`), opens the zooms the feeder already fetched for it in one turn, writes issue.json,
     and submits it while asking for the next one (`feeder.py finish --next`): about 3 turns an issue. After a few
     issues it exits so the next lane starts with a fresh, cheap context;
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

sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms  # noqa: E402  the reader rules, inline (no instruction file to read)

PROMPT = """You are reader lane {lane} of {n} for the Newspaper-scans project, started by scripts/lanes.py for "{who}". \
Nobody is watching: never ask questions; decide sensibly and put doubts in the issue's `notes`. Work from the \
repository root. You read issues one after another; each START block lists that issue's images, already fetched.

""" + prefetch_zooms.RULES.replace("{", "{{").replace("}", "}}") + """

LOOP (at most {k} issues), one command between issues:
1. First run: {py} scripts/markets/feeder.py next --who "{who}" --one --wait 300 --brief
2. For each `START <task_id>` block: Read ALL its images in one turn (parallel Read calls), then Write its \
out/issue.json with one Write call. (A START block with "no images pre-fetched": follow \
work/types/market_local.md, "Worker rules", for that issue instead.)
3. Then submit it and get the next issue with ONE command:
   {py} scripts/markets/feeder.py finish <task_id> --who "{who}" --next --brief
   For your {k}th issue drop `--next --brief`, then stop. FIX NEEDED: fix the file as it says, run the same finish again.
   `FINISHED`: stop.   `WAIT` or `FULL`: run the command of step 1 again.
Then stop with a one-line summary.
Commands: run each exactly as shown, on its own, from the repository root, in the foreground with the Bash timeout \
set to 400000 (`next` and `finish --next` can wait up to 5 minutes for an issue; never run them in the background). No `cd`, `&&`, `;`, pipes, loops, heredocs \
or `python3 -c`: they are refused. Run no other commands (only the fetch command a START block gives, if a report is \
cut off). Never run git, never edit files other than the issue's out/issue.json, and don't change instructions, \
prompts or schemas."""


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
    p = PROMPT.format(lane=lane, n=a.lanes, who=a.who, k=a.issues_per_run, py="python3" if os.name != "nt" else "py")
    if a.engine == "claude":
        # --agent scan-worker: only the Read, Write and Bash tools (.claude/agents/scan-worker.md), so every turn
        # re-sends about 5k tokens of context instead of about 10k
        return [a.cmd or "claude", "-p", p, "--agent", "scan-worker", "--strict-mcp-config",
                "--permission-mode", "dontAsk", "--settings",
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
    a = ap.parse_args()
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
    stop = until_dt(a.until)
    feeder = subprocess.Popen([PY, str(ROOT / "scripts/markets/feeder.py"), "run", "--who", a.who, "--budget", "fixed",
                               "--fixed-width", str(a.lanes), "--notes", f"lanes.py {a.engine} x{a.lanes}"],
                              cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(LOGS / "feeder.log", "a"), stderr=subprocess.STDOUT)
    lanes = {}            # lane -> (Popen, start time)
    quick = []            # times of lanes that exited within 90 s
    pause_until = 0.0
    log(f"lanes started: {a.engine}, {a.lanes} lanes, for {a.who}" + (f", until {stop:%H:%M}" if stop else ""))

    def shutdown(release=True):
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
            shutdown()
            break
        if st.get("done") or feeder.poll() is not None:
            if not any(p.poll() is None for p, _ in lanes.values()):
                log(f"feeder finished and every lane is done: {len(st.get('finished', []))} issues read, "
                    f"{st.get('empty_done', 0)} empty issues finished")
                break
        for lane, (p, t0) in list(lanes.items()):
            if p.poll() is not None:
                took = time.time() - t0
                del lanes[lane]
                if took < 90:
                    quick.append(time.time())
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
        if time.time() >= pause_until and not st.get("done") and not st.get("stopping"):
            for lane in range(1, a.lanes + 1):
                if lane in lanes:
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
