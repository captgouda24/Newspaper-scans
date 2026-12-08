#!/usr/bin/env python3
"""Run the project unattended (overnight, weekends): start it, go to bed, and it uses every bit of your usage.

    python3 scripts/overnight.py --who "Your Name" --until 07:30

What it does, in a loop, until --until (local time) or Ctrl-C:
  1. Reads your usage meters. If the 5-hour limit is used up, it sleeps until that limit resets (plus a minute); if the
     weekly limit is used up, until the weekly reset (or --until, whichever comes first).
  2. Starts the local-markets feeder (claims issues, checks them against the OCR, finishes empty ones, sets how many
     readers to run from your meter) set to use this 5-hour window up to --stop-at percent.
  3. Starts Claude Code headless (`claude -p`) with work/overnight_prompt.md. Permission prompts are off
     (--permission-mode dontAsk): only the actions allowed in .claude/headless-settings.json can run, anything else is refused
     instead of waiting for you. So it never stalls on a question.
  4. When Claude stops (window used up, limit hit, or any error), it stops the feeder and goes back to 1. Readers that
     were cut off are handed out again on the next round; nothing is lost.
It keeps the computer awake while it runs (macOS: caffeinate; Windows: the system's keep-awake flag; Linux:
systemd-inhibit if present). Leave the computer plugged in, with the lid open on a laptop unless it is set to stay
awake with the lid closed. Logs go to work/overnight/.
Ctrl-C stops cleanly: the feeder releases issues it had not handed out.
"""
import argparse, datetime as dt, os, shutil, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def log(f, msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(f, "a") as fh:
        fh.write(line + "\n")


def meters():
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.limits_probe() or {}


def keep_awake():
    """Returns a process to kill at the end (or None)."""
    if sys.platform == "darwin" and shutil.which("caffeinate"):
        return subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000040)
        except Exception:
            pass
        return None
    if shutil.which("systemd-inhibit"):
        try:
            return subprocess.Popen(["systemd-inhibit", "--what=sleep:idle", "--who=newspaper-scans",
                                     "--why=overnight run", "--mode=block", "sleep", "infinity"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            return None
    return None


def until_dt(s):
    if not s:
        return None
    h, m = map(int, s.split(":"))
    now = dt.datetime.now()
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now else t + dt.timedelta(days=1)


def sleep_until(target, stop, logf, why):
    end = min(target, stop) if stop else target
    secs = (end - dt.datetime.now().astimezone()).total_seconds()
    if secs > 0:
        log(logf, f"{why}: sleeping until {end.astimezone():%a %H:%M} ({secs / 60:.0f} min)")
        time.sleep(secs)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", required=True, help="your name, exactly as on the dashboard")
    ap.add_argument("--until", default=None, help="local time to stop, e.g. 07:30 (default: run until Ctrl-C)")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--stop-at", type=float, default=95.0, help="use each 5-hour window up to this percent (default 95, as lanes.py)")
    ap.add_argument("--week-stop-at", type=float, default=97.0, help="stop for the week at this percent of the weekly limit (default 97, as lanes.py)")
    ap.add_argument("--max-width", type=int, default=24, help="most readers at once")
    ap.add_argument("--max-runs", type=int, default=0, help="stop after this many Claude runs (0 = no limit; for tests)")
    ap.add_argument("--claude", default=os.environ.get("OVERNIGHT_CLAUDE", "claude"), help="the claude command")
    a = ap.parse_args()

    (ROOT / "work" / "overnight").mkdir(parents=True, exist_ok=True)
    logf = ROOT / "work" / "overnight" / f"{dt.date.today():%Y-%m-%d}.log"
    stop = until_dt(a.until)
    stop = stop.astimezone() if stop else None
    if not shutil.which(a.claude) and not Path(a.claude).exists():
        sys.exit(f"The claude command was not found ({a.claude}). Install Claude Code and log in first.")
    prompt = (ROOT / "work" / "overnight_prompt.md").read_text().replace("WHO", a.who)
    prompt += f'\n\nWho: {a.who}\n'
    awake = keep_awake()
    feeder = claude = None
    runs = fails = 0

    def stop_children(release):
        for p in (claude, feeder):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(30)
                except subprocess.TimeoutExpired:
                    p.kill()
        if release:
            subprocess.run([PY, str(ROOT / "scripts/markets/feeder.py"), "stop", "--who", a.who], cwd=ROOT)

    def on_int(sig, frm):
        log(logf, "Ctrl-C: stopping (unread issues are released)")
        stop_children(release=True)
        if awake:
            awake.terminate()
        sys.exit(0)
    signal.signal(signal.SIGINT, on_int)

    log(logf, f"overnight run for {a.who} started; stops {('at ' + stop.strftime('%a %H:%M')) if stop else 'on Ctrl-C'}")
    while True:
        now = dt.datetime.now().astimezone()
        if stop and now >= stop:
            log(logf, "reached --until: done")
            break
        if a.max_runs and runs >= a.max_runs:
            log(logf, f"--max-runs {a.max_runs} reached: done")
            break
        lim = meters()
        five, week = lim.get("five_hour") or {}, lim.get("seven_day") or {}
        log(logf, f"meters: 5-hour {five.get('used_pct', '?')}%, weekly {week.get('used_pct', '?')}%")
        if (week.get("used_pct") or 0) >= a.week_stop_at:
            r = week.get("resets_at")
            if not r:
                log(logf, "weekly limit used up and no reset time known: done"); break
            sleep_until(dt.datetime.fromisoformat(r) + dt.timedelta(minutes=2), stop, logf, "weekly limit used up")
            continue
        if (five.get("used_pct") or 0) >= a.stop_at:
            r = five.get("resets_at")
            target = dt.datetime.fromisoformat(r) + dt.timedelta(minutes=1) if r else now + dt.timedelta(minutes=30)
            sleep_until(target, stop, logf, "5-hour limit used up")
            continue
        runs += 1
        feeder = None if os.environ.get("OVERNIGHT_NO_FEEDER") else subprocess.Popen([PY, str(ROOT / "scripts/markets/feeder.py"), "run", "--who", a.who, "--budget", "window",
                                   "--stop-at", str(a.stop_at), "--week-stop-at", str(a.week_stop_at),
                                   "--max-width", str(a.max_width), "--notes", "overnight run"],
                                  cwd=ROOT, stdout=open(ROOT / "work" / "overnight" / "feeder.log", "a"), stderr=subprocess.STDOUT)
        time.sleep(5)
        # --settings loads the allow list even where the folder was never "trusted" in an interactive session
        # (project settings are otherwise ignored by `claude -p` there, and every tool call would be refused)
        cmd = [a.claude, "-p", prompt, "--permission-mode", "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"),
               "--model", a.model, "--effort", a.effort,
               "--output-format", "stream-json", "--verbose"]
        log(logf, f"run {runs}: starting Claude ({a.model}, effort {a.effort})")
        t0 = time.time()
        with open(ROOT / "work" / "overnight" / f"run-{dt.datetime.now():%Y%m%d-%H%M%S}.jsonl", "w") as out:
            # 5-minute prompt cache: cache writes cost 1.25x input instead of the 1-hour cache's 2x (Claude Code's
            # default); a turn more than 5 minutes after the last one re-writes the cache, still cheaper on the whole
            claude = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, FORCE_PROMPT_CACHING_5M="1"))
            while claude.poll() is None:
                if stop and dt.datetime.now().astimezone() >= stop:
                    log(logf, "reached --until during a run: stopping it")
                    break
                time.sleep(15)
        rc = claude.poll()
        log(logf, f"run {runs}: Claude stopped after {(time.time() - t0) / 60:.0f} min (exit {rc})")
        stop_children(release=False)   # keep claimed issues: the next round's feeder reuses them
        quick = time.time() - t0 < 120
        fails = fails + 1 if quick else 0
        wait = min(1800, 30 * 2 ** fails) if quick else 30
        if quick:
            log(logf, f"run {runs} ended within 2 minutes ({fails} in a row): waiting {wait // 60} min before the next "
                      f"(see the newest work/overnight/run-*.jsonl for why)")
        time.sleep(wait)
    stop_children(release=True)
    if awake:
        awake.terminate()


if __name__ == "__main__":
    main()
