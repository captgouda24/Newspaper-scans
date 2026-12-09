"""Tests for running without a usage meter, Codex Cloud detection and --keep-cache (notes/codex_cloud.md). Mocked
environments and meters, a fake feeder: no queue claims, no model calls, no network. About a minute.

  python3 scripts/tests/test_codex_cloud.py

1. queue.codex_cloud(): Codex Cloud markers (CODEX_ENV_* variables, /opt/codex/setup_universal.sh), the
   NEWSPAPER_HOST override, never inside Claude Code; the model gate there (solo labels accepted as before).
2. queue.meter_reading / meter_unavailable_reason: null meter in Codex Cloud and for Gemini, a reading from a Codex
   session log.
3. doctor.py: says plainly when the meter can't be read, recommends feeder.py solo with --no-meter and a budget in
   Codex Cloud (no lanes.py), keeps the normal commands when the meter is readable, mentions --keep-cache.
4. feeder.py solo / run: refuse to run without a meter (exit 8) unless --no-meter with --max-issues/--hours; budgets
   stop the session (FINISHED) and are kept between calls; a readable meter at the weekly limit stops it.
5. lanes.py: --no-meter needs a budget; --max-issues drains and stops the run (and is passed on to the feeder); a meter
   that stays unreadable stops a run started without --no-meter.
6. disk_guard: --keep-cache / MARKET_KEEP_CACHE=1 deletes nothing; lanes.py --keep-cache hands it to the feeder.
"""
import datetime as dt, importlib.util, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
STRIP = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "QUEUE_METER", "NEWSPAPER_HOST", "GEMINI_CLI", "MARKET_KEEP_CACHE",
         "LANES_BUDGET_T0", "LANES_BUDGET_N0", "QUEUE_NO_LIMITS", "CODEX_HOME", "QUEUE_CODEX_METER")


def clean_env(tmp, **extra):
    """An environment that looks like no agent at all (this test may itself run inside Claude Code or Codex)."""
    env = {k: v for k, v in os.environ.items()
           if k not in STRIP and not k.startswith(("CODEX_", "ANTIGRAVITY", "SELF_UPDATED"))}
    home = Path(tmp) / "home"
    home.mkdir(parents=True, exist_ok=True)
    env.update(HOME=str(home), MARKET_FEED_DIR=str(Path(tmp) / "feed"), QUEUE_WORKTREE=str(Path(tmp) / "qwt"),
               QUEUE_TASKS_DIR=str(Path(tmp) / "tasks"), PATH=os.path.dirname(PY) + os.pathsep + "/usr/bin:/bin")
    env.update(extra)
    return env


def run_py(code, env, timeout=120):
    r = subprocess.run([PY, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def run(args, env, timeout=120):
    return subprocess.run([PY] + [str(x) for x in args], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=timeout, stdin=subprocess.DEVNULL)


LOADQ = ("import importlib.util, json, os\n"
         "spec = importlib.util.spec_from_file_location('q', 'scripts/queue.py')\n"
         "q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)\n")


def codex_log(home, week, five=10):
    """A Codex session log with a rate-limit reading, as the codex CLI writes it."""
    d = Path(home) / ".codex" / "sessions" / "2026" / "12" / "09"
    d.mkdir(parents=True, exist_ok=True)
    e = {"timestamp": dt.datetime.now(dt.timezone.utc).isoformat(), "type": "event_msg",
         "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 100}},
                     "rate_limits": {"primary": {"used_percent": five, "window_minutes": 300, "resets_in_seconds": 3600},
                                     "secondary": {"used_percent": week, "window_minutes": 10080,
                                                   "resets_in_seconds": 86400}}}}
    (d / "rollout-test.jsonl").write_text(json.dumps(e) + "\n")


# ---------------------------------------------------------------- 1, 2
def test_detection_and_gate(tmp):
    env = clean_env(tmp)
    code = LOADQ + ("print(json.dumps([q.codex_cloud(), q.agent_kind(), q.non_claude('Jane Roe'), "
                    "q.model_gate('Jane Roe (GPT-6.1 Terra, xhigh)', 'market_local'), "
                    "q.model_gate('Jane Roe (GPT-6.1 Sol, medium)', 'market_local'), "
                    "(q.model_gate('Jane Roe', 'market_local') or '')[:40], "
                    "(q.model_gate('Jane Roe (GPT-6.2 Astra, ultra)', 'market_local') or '')[:20]]))")
    plain = json.loads(run_py(code, env))
    assert plain[0] is False and plain[1] is None and plain[2] is False, plain
    cloud = json.loads(run_py(code, dict(env, CODEX_ENV_PYTHON_VERSION="3.12")))
    assert cloud[0] is True and cloud[1] == "codex" and cloud[2] is True, cloud
    assert cloud[3] is None and cloud[4] is None, "the solo labels must stay accepted in Codex Cloud: %r" % cloud
    assert cloud[5].startswith("MODEL NAME NEEDED") and cloud[6].startswith("WRONG MODEL"), cloud
    # the filesystem marker alone (no CODEX_ variables), via a stand-in path
    marker = Path(tmp) / "setup_universal.sh"
    marker.write_text("#!/bin/sh\n")
    code2 = LOADQ + f"q.CODEX_CLOUD_FILES = ({str(marker)!r},)\nprint(json.dumps([q.codex_cloud()]))"
    assert json.loads(run_py(code2, env)) == [True]
    assert json.loads(run_py(code2, dict(env, CLAUDECODE="1"))) == [False], "Claude Code must never count"
    assert json.loads(run_py(code2, dict(env, NEWSPAPER_HOST="local"))) == [False]
    assert json.loads(run_py(LOADQ + "print(json.dumps([q.codex_cloud()]))", dict(env, NEWSPAPER_HOST="codex-cloud"))) == [True]
    print("1. Codex Cloud detection and model gate: ok")

    code3 = LOADQ + ("print(json.dumps([q.meter_reading('codex'), q.meter_unavailable_reason('codex'), "
                     "q.meter_reading('gemini'), q.meter_unavailable_reason('gemini')]))")
    m = json.loads(run_py(code3, dict(env, CODEX_ENV_PYTHON_VERSION="3.12")))
    assert m[0] is None and "Codex Cloud" in m[1] and m[2] is None and "Gemini" in m[3], m
    codex_log(env["HOME"], week=42)
    m = json.loads(run_py(code3, env))
    assert m[0]["seven_day"]["used_pct"] == 42 and m[0]["five_hour"]["used_pct"] == 10, m
    print("2. meter_reading / meter_unavailable_reason: ok")


# ---------------------------------------------------------------- 3
DOCTOR = ("import importlib.util, sys, types, json\n"
          "spec = importlib.util.spec_from_file_location('doc', 'scripts/doctor.py')\n"
          "d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)\n"
          "q = d.load_queue()\n"
          "a = types.SimpleNamespace(who=sys.argv[1], engine=None, no_fix=True, skip_network=True)\n"
          "e = d.guess_engine(q, a)\n"
          "d.check_agent(q, a, e)\n"
          "d.check_meter(q, a, e)\n"
          "d.next_steps(q, a, e)\n"
          "print('ENGINE', e, 'METER', d.METER['known'], 'FAILS', len(d.FAILS))\n")


def doctor(who, env):
    r = subprocess.run([PY, "-c", DOCTOR, who], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def test_doctor(tmp):
    env = clean_env(tmp)
    # Codex (default): unmetered, no meter warning, no --no-meter or budget in the commands
    out = doctor("Jane Roe (GPT-6.1 Terra, xhigh)", dict(env, CODEX_ENV_PYTHON_VERSION="3.12"))
    assert "Codex Cloud" in out and "ENGINE codex METER None FAILS 0" in out, out
    assert "Codex runs unmetered" in out and "NOT AVAILABLE" not in out and "--no-meter" not in out, out
    nxt = out[out.index("NEXT:"):]
    assert 'feeder.py solo --who "Jane Roe (GPT-6.1 Terra, xhigh)"\n' in nxt and "feeder.py stop" in nxt, nxt
    assert "Codex's own usage limit" in out or "usage limit is reached" in nxt, out
    out = doctor("Jane Roe", dict(env, CODEX_THREAD_ID="t"))      # the codex CLI's own machine
    assert "ENGINE codex METER None" in out and "Codex runs unmetered" in out and "--no-meter" not in out, out
    assert "--engine codex --auto --every-week --lanes 40\n" in out, out
    # Codex with the meter turned back on (QUEUE_CODEX_METER=1): the old behaviour
    env = dict(env, QUEUE_CODEX_METER="1")
    out = doctor("Jane Roe (GPT-6.1 Terra, xhigh)", dict(env, CODEX_ENV_PYTHON_VERSION="3.12"))
    assert "Codex Cloud" in out and "ENGINE codex METER False FAILS 0" in out, out
    assert "WARNING USAGE METER NOT AVAILABLE" in out and "What it means" in out, out
    nxt = out[out.index("NEXT:"):]
    assert 'feeder.py solo --who "Jane Roe (GPT-6.1 Terra, xhigh)" --no-meter --max-issues 20' in nxt, nxt
    assert "lanes.py --who" not in nxt and "feeder.py stop" in nxt and "solo deletes no cached files" in nxt, nxt
    # Codex Cloud with only a name: the solo command names the model the queue accepts
    out = doctor("Jane Roe", dict(env, CODEX_ENV_PYTHON_VERSION="3.12"))
    assert 'solo --who "Jane Roe (GPT-6.1 Terra, xhigh)" --no-meter' in out and "ENGINE codex" in out, out
    # Gemini: never a meter, solo with a budget
    out = doctor("Gem Roe (Gemini 3 Pro, high)", dict(env, GEMINI_CLI="1"))
    assert "METER False" in out and 'solo --who "Gem Roe (Gemini 3 Pro, high)" --no-meter --max-issues 20' in out, out
    # Claude with a readable meter (stand-in limits_probe): the normal command, no warning, no --no-meter
    code = DOCTOR.replace("q = d.load_queue()\n", "q = d.load_queue()\nq.limits_probe = lambda: "
                          "{'five_hour': {'used_pct': 12.0}, 'seven_day': {'used_pct': 30.0}}\n")
    r = subprocess.run([PY, "-c", code, "Jane Roe"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    out = r.stdout
    assert r.returncode == 0 and "usage meter readable: 5-hour 12.0%, weekly 30.0%" in out, out + r.stderr
    assert "NOT AVAILABLE" not in out and "--no-meter" not in out and "--engine claude --auto" in out, out
    # Claude with no readable meter: the lanes command carries --no-meter and a budget
    out = doctor("Jane Roe", dict(env, QUEUE_NO_LIMITS="1"))
    assert "NOT AVAILABLE" in out and "--engine claude --auto --every-week --lanes 20 --no-meter --max-issues 20" in out, out
    print("3. doctor: meter detection, Codex Cloud path, budgeted commands: ok")


# ---------------------------------------------------------------- 4
def feed_state(env, who):
    import re
    return Path(env["MARKET_FEED_DIR"]) / re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") / "state.json"


def test_feeder(tmp):
    who = "Jane Roe (GPT-6.1 Terra, xhigh)"
    env = clean_env(tmp, CODEX_ENV_PYTHON_VERSION="3.12", QUEUE_CODEX_METER="1")    # the opt-in metered behaviour
    F = ROOT / "scripts" / "markets" / "feeder.py"
    r = run([F, "solo", "--who", who], env)
    assert r.returncode == 8 and "METER UNAVAILABLE" in r.stdout and "Codex Cloud" in r.stdout, r.stdout + r.stderr
    assert f'solo --who "{who}" --no-meter --max-issues' in r.stdout, r.stdout
    r = run([F, "solo", "--who", who, "--no-meter"], env)
    assert r.returncode == 2 and "needs a budget" in r.stderr, r.stderr
    r = run([F, "solo", "--who", who, "--no-meter", "--max-issues", "0"], env)
    assert r.returncode == 2, r.stderr
    # the wrong model is still refused first (exit 9), before any meter question
    r = run([F, "solo", "--who", "Jane Roe (GPT-6.2 Astra, ultra)"], env)
    assert r.returncode == 9 and "WRONG MODEL" in r.stdout, r.stdout + r.stderr
    # an issue budget already used: FINISHED without touching the queue; the budget is kept between calls
    sf = feed_state(env, who)
    sf.parent.mkdir(parents=True, exist_ok=True)
    base = {"who": who, "budget": "solo", "solo": True, "width": 1, "done": False, "stopping": False, "ready": [],
            "handed": {}, "finished": ["A", "B"], "empty_done": 3, "empties_pending": [], "submit_pending": []}
    sf.write_text(json.dumps(dict(base, no_meter=True, limit={"max_issues": 2, "n0": 0, "until": None})))
    r = run([F, "solo", "--who", who], env)
    assert r.returncode == 0 and "FINISHED: issue budget reached (2 of --max-issues 2 read)" in r.stdout, r.stdout + r.stderr
    assert json.loads(sf.read_text())["done"] is True
    # a time budget that has run out
    past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)).isoformat()
    sf.write_text(json.dumps(dict(base, no_meter=True, limit={"max_issues": None, "n0": 0, "until": past})))
    r = run([F, "solo", "--who", who], env)
    assert r.returncode == 0 and "FINISHED: time budget reached" in r.stdout, r.stdout + r.stderr
    # after a finished session the next one needs its budget again (no meter here)
    r = run([F, "solo", "--who", who], env)
    assert r.returncode == 8 and "METER UNAVAILABLE" in r.stdout, r.stdout + r.stderr
    # a readable meter (codex CLI session log) at the weekly limit the human set: FINISHED
    env2 = clean_env(Path(tmp) / "m", CODEX_THREAD_ID="t", QUEUE_CODEX_METER="1")
    codex_log(env2["HOME"], week=91)
    sf2 = feed_state(env2, who)
    sf2.parent.mkdir(parents=True, exist_ok=True)
    sf2.write_text(json.dumps(dict(base, done=True)))
    r = run([F, "solo", "--who", who, "--week-stop-at", "90"], env2)
    assert r.returncode == 0 and "FINISHED: weekly usage meter at 91% (limit 90%)" in r.stdout, r.stdout + r.stderr
    # budget_left / budget_from_args units
    spec = importlib.util.spec_from_file_location("feeder_t", F)
    os.environ.setdefault("QUEUE_WORKTREE", env["QUEUE_WORKTREE"])
    fm = importlib.util.module_from_spec(spec); spec.loader.exec_module(fm)
    import types
    s = {"finished": ["x"] * 5, "handed": {}}
    s["limit"] = fm.budget_from_args(s, types.SimpleNamespace(max_issues=3, hours=None))
    assert s["limit"]["n0"] == 5 and fm.budget_left(s) == (3, None)
    s["finished"] += ["y"]; s["handed"] = {"z": {}}
    assert fm.budget_left(s) == (1, None)
    s["finished"] += ["z", "w"]; s["handed"] = {}
    assert fm.budget_left(s)[0] == 0 and "issue budget reached (3 of" in fm.budget_left(s)[1]
    s2 = {"finished": [], "handed": {}, "limit": fm.budget_from_args({}, types.SimpleNamespace(max_issues=None, hours=1))}
    assert fm.budget_left(s2) == (None, None)
    # `run` (a chat's own background feeder) without a meter: exit 8 at once; --no-meter needs a budget
    envc = clean_env(Path(tmp) / "c", QUEUE_NO_LIMITS="1", MARKET_METER_RETRY="0")
    r = run([F, "run", "--who", "Run Roe", "--budget", "10"], envc)
    assert r.returncode == 8 and "METER UNAVAILABLE" in r.stdout and "QUEUE_NO_LIMITS" in r.stdout, r.stdout + r.stderr
    r = run([F, "run", "--who", "Run Roe", "--budget", "10", "--no-meter"], envc)
    assert r.returncode == 2 and "needs a budget" in r.stderr, r.stderr
    # --meter turns the meter on for a solo session as QUEUE_CODEX_METER=1 does
    r = run([F, "solo", "--who", who, "--meter"], dict(env, QUEUE_CODEX_METER=""))
    assert r.returncode == 8 and "METER UNAVAILABLE" in r.stdout, r.stdout + r.stderr
    # Codex default (unmetered): a weekly meter at 99% stops nothing, the meter is never even read; no budget needed
    env3 = clean_env(Path(tmp) / "u", CODEX_THREAD_ID="t")
    codex_log(env3["HOME"], week=99)
    sf3 = feed_state(env3, who)
    sf3.parent.mkdir(parents=True, exist_ok=True)
    sf3.write_text(json.dumps(dict(base, limit={"max_issues": 1, "n0": 0, "until": None})))
    r = run([F, "solo", "--who", who], env3)      # its budget (not the meter) ends it
    assert r.returncode == 0 and "FINISHED: issue budget reached" in r.stdout, r.stdout + r.stderr
    code = ("import importlib.util, json, os, sys, types, argparse\n"
            f"spec = importlib.util.spec_from_file_location('fm', {str(F)!r})\n"
            "fm = importlib.util.module_from_spec(spec); spec.loader.exec_module(fm)\n"
            "qm = fm.queue_mod()\n"
            "def boom(*x, **k): raise AssertionError('meter read')\n"
            "qm.meter_reading = boom\n"
            "s = {'meter_at': 0}\n"
            "fm.save = lambda d, s: None\n"
            "a = types.SimpleNamespace(who=sys.argv[1], no_meter=True, max_issues=None, hours=None, meter=False)\n"
            "fm.check_no_meter_args(argparse.ArgumentParser(), a)\n"     # --no-meter without a budget: accepted
            "r = [fm.solo_meter_check(a, None, s, qm, 'codex'), qm.meter_off('codex'), qm.meter_off('claude'), "
            "qm.meter_off('gemini'), fm.engine_for(sys.argv[1], qm)]\n"
            "a.meter = True\n"
            "fm.check_no_meter_args(argparse.ArgumentParser(), types.SimpleNamespace(**dict(vars(a), no_meter=False)))\n"
            "r.append(qm.meter_off('codex'))\n"
            "print(json.dumps(r))\n")
    r = subprocess.run([PY, "-c", code, who], cwd=ROOT, env=env3, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout) == [None, True, False, False, "codex", False], r.stdout
    print("4. feeder solo/run: no-meter refusal, budgets, weekly limit, Codex unmetered: ok")


# ---------------------------------------------------------------- 5, 6
FAKE_FEEDER = r'''
import json, os, sys, time, re
from pathlib import Path
cmd, who = sys.argv[1], sys.argv[sys.argv.index("--who") + 1]
d = Path(os.environ["MARKET_FEED_DIR"]) / re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
d.mkdir(parents=True, exist_ok=True)
ev = open(os.environ["EVENTS"], "a")
if cmd == "stop":
    (d / "STOP").write_text("x"); ev.write("feeder-stop\n"); sys.exit(0)
if cmd == "release-left":
    st = json.loads((d / "state.json").read_text()) if (d / "state.json").exists() else {}
    st.update(ready=[], handed={}, stopping=True); (d / "state.json").write_text(json.dumps(st))
    (d / "STOP").write_text("x"); ev.write("feeder-release-left\n"); print("RELEASED"); sys.exit(0)
(d / "STOP").unlink(missing_ok=True)
ev.write("feeder-run " + " ".join(sys.argv[3:]).replace(" ", "|") + " keep=" + os.environ.get("MARKET_KEEP_CACHE", "")
         + "\n"); ev.flush()
sf = d / "state.json"
st = json.loads(sf.read_text()) if sf.exists() else {}
st.update(ready=[{"task_id": f"T{i}"} for i in range(5)], handed={}, done=False)
st.setdefault("finished", [])
while True:
    time.sleep(1)
    if (d / "STOP").exists():
        st.update(ready=[], stopping=True, idle_stop=True)
        sf.write_text(json.dumps(st)); ev.write("feeder-released\n"); ev.flush()
        time.sleep(3600)
    st["finished"].append(f"R{len(st['finished'])}")      # an issue read every second
    sf.write_text(json.dumps(st))
'''

FAKE_READER = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
d = Path(os.environ["MARKET_FEED_DIR"])
for _ in range(600):
    time.sleep(1)
    try:
        if any(json.loads(f.read_text()).get("stopping") for f in d.glob("*/state.json")):
            break
    except ValueError:
        pass
'''


def lanes_env(tmp, meters):
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "fake_feeder.py").write_text(FAKE_FEEDER)
    reader = tmp / "fake_reader.py"
    reader.write_text(FAKE_READER); reader.chmod(0o755)
    (tmp / "meters.json").write_text(json.dumps(meters))
    (tmp / "events.txt").write_text("")
    env = clean_env(tmp, LANES_FEEDER=str(tmp / "fake_feeder.py"), LANES_METER_FILE=str(tmp / "meters.json"),
                    LANES_METER_EVERY="2", EVENTS=str(tmp / "events.txt"), LANES_LOG_DIR=str(tmp / "lanes"),
                    LANES_METER_GRACE="8", SELF_UPDATE_PULL="0")
    return env, reader


def lanes_log(tmp):
    return "\n".join(f.read_text() for f in sorted((Path(tmp) / "lanes").glob("20*.log")))


def test_lanes(tmp):
    L = ROOT / "scripts" / "lanes.py"
    env, reader = lanes_env(Path(tmp) / "a", {})
    r = run([L, "--who", "Lane Roe", "--engine", "claude", "--no-meter", "--cmd", reader], env)
    assert r.returncode == 2 and "needs a budget" in r.stderr, r.stderr
    # --max-issues with --no-meter: the feeder gets the budget, lanes.py drains and stops when it is read
    base = ["--who", "Lane Roe", "--engine", "claude", "--reader", "lean", "--pin", "--lanes", "2", "--cmd", reader]
    r = run([L] + base + ["--no-meter", "--max-issues", "4", "--keep-cache"], env, timeout=300)
    log = lanes_log(Path(tmp) / "a")
    ev = (Path(tmp) / "a" / "events.txt").read_text()
    assert r.returncode == 0, r.stdout + r.stderr + log
    assert "issue budget reached" in log and "--no-meter: running without" in log, log
    assert "--max-issues|4" in ev and "keep=1" in ev and "feeder-released" in ev, ev
    assert "--keep-cache: no cached page images" in log and "METER UNAVAILABLE" not in log, log
    # no --no-meter and a meter that never becomes readable: stops after the grace period instead of running blind
    env, reader = lanes_env(Path(tmp) / "b", {})
    t0 = time.time()
    r = run([L] + base, env, timeout=300)
    log = lanes_log(Path(tmp) / "b")
    assert r.returncode == 0 and "plan meter not readable" in log and "METER UNAVAILABLE for 0 min" in log, r.stderr + log
    assert "--no-meter --max-issues N" in log and time.time() - t0 < 200, log
    # a readable meter: no grace stop (runs until its --hours budget)
    env, reader = lanes_env(Path(tmp) / "c", {"five_hour": {"used_pct": 5, "resets_at": None},
                                              "seven_day": {"used_pct": 5, "resets_at": None}})
    r = run([L] + base + ["--hours", "0.012"], env, timeout=300)
    log = lanes_log(Path(tmp) / "c")
    assert r.returncode == 0 and "time budget reached" in log and "METER UNAVAILABLE" not in log, r.stderr + log
    print("5. lanes.py: --no-meter budget, issue/time budgets, stop on an unreadable meter: ok")
    test_lanes_codex_unmetered(tmp)


LIMIT_READER = r'''#!/usr/bin/env python3
import json
print(json.dumps({"type": "error", "message": "You've hit your usage limit. Upgrade to Pro or try again later."}))
'''


def wait_log(tmp, text, secs):
    t_end = time.time() + secs
    while time.time() < t_end:
        if text in lanes_log(tmp):
            return True
        time.sleep(2)
    return False


def test_lanes_codex_unmetered(tmp):
    """Codex (default): no meter read, no budget needed, a full weekly meter stops nothing, an unreadable meter stops
    nothing; Codex's own usage-limit error pauses new lanes (lane count kept) instead of failing or spinning."""
    L = ROOT / "scripts" / "lanes.py"
    base = ["--who", "Lane Roe", "--engine", "codex", "--reader", "lean", "--pin", "--lanes", "2"]
    # the weekly meter at 99% (a metered run would stop at once) and no budget at all: it keeps running
    env, reader = lanes_env(Path(tmp) / "d", {"seven_day": {"used_pct": 99, "resets_at": None}})
    p = subprocess.Popen([PY, str(L)] + base + ["--cmd", str(reader)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert wait_log(Path(tmp) / "d", "Codex runs unmetered", 60), lanes_log(Path(tmp) / "d")
        time.sleep(20)          # several meter intervals (2 s) and past the grace (8 s)
        log = lanes_log(Path(tmp) / "d")
        assert p.poll() is None, log
        for bad in ("weekly limit reached", "plan meter not readable", "METER UNAVAILABLE", "needs a budget"):
            assert bad not in log, (bad, log)
        r = run([L, "--who", "Lane Roe", "--stop"], env, timeout=300)
        assert r.returncode == 0 and p.wait(120) == 0, r.stdout + r.stderr
    finally:
        if p.poll() is None:
            p.kill()
    # Codex's own usage limit: lanes exit at once with the error; lanes.py pauses new lanes and says so clearly
    env, _ = lanes_env(Path(tmp) / "e", {})
    lim = Path(tmp) / "e" / "limit_reader.py"
    lim.write_text(LIMIT_READER); lim.chmod(0o755)
    p = subprocess.Popen([PY, str(L)] + base + ["--auto", "--min-lanes", "1", "--cmd", str(lim)], cwd=ROOT, env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert wait_log(Path(tmp) / "e", "CODEX USAGE LIMIT reached", 240), lanes_log(Path(tmp) / "e")
        log = lanes_log(Path(tmp) / "e")
        assert "hit your usage limit" in log and "tries again" in log and "lanes after errors" not in log, log
        n = len(list((Path(tmp) / "e" / "lanes").glob("codex-*.log")))
        time.sleep(35)
        assert len(list((Path(tmp) / "e" / "lanes").glob("codex-*.log"))) == n, "no new lanes during the pause"
        assert p.poll() is None, lanes_log(Path(tmp) / "e")
        r = run([L, "--who", "Lane Roe", "--stop"], env, timeout=300)
        assert r.returncode == 0 and p.wait(120) == 0, r.stdout + r.stderr
    finally:
        if p.poll() is None:
            p.kill()
    import sys as _s
    _s.path.insert(0, str(ROOT / "scripts" / "markets"))
    import reader_auth as ra
    f = Path(tmp) / "x.log"
    f.write_text('{"type": "item.completed", "item": {"text": "rate limit"}}\nrun `codex login`\n')
    assert ra.log_limit_error(f) is None
    f.write_text('{"type": "turn.failed", "error": {"message": "Rate limit reached for requests"}}\n')
    assert "Rate limit" in ra.log_limit_error(f)
    print("6. lanes.py Codex unmetered: no meter stop, no budget needed, usage-limit pause: ok")


def test_keep_cache(tmp):
    spec = importlib.util.spec_from_file_location("dg_t", ROOT / "scripts" / "disk_guard.py")
    DG = importlib.util.module_from_spec(spec); spec.loader.exec_module(DG)
    t = Path(tmp)
    DG.TASKS, DG.LANES = t / "tasks", t / "lanes"
    res = t / "results"
    (res / "market_local" / "ML_a").mkdir(parents=True)
    (DG.TASKS / "ML_a").mkdir(parents=True)
    img = DG.TASKS / "ML_a" / "p1.jpg"
    img.write_bytes(b"x" * 1000)
    DG.LANES.mkdir()
    old = DG.LANES / "claude-01-010101.log"
    old.write_text("x")
    past = time.time() - 5 * 86400
    os.utime(old, (past, past))
    saved = os.environ.get("MARKET_KEEP_CACHE")
    os.environ["MARKET_KEEP_CACHE"] = "1"
    try:
        assert DG.keep_cache() and DG.prune_task_caches(results=res) == (0, 0) and DG.prune_lane_logs(days=2) == (0, 0)
        assert DG.housekeeping() == "" and img.exists() and old.exists()
        assert "--keep-cache" in DG.keep_cache_warning() and "GB free" in DG.keep_cache_warning()
        os.environ["MARKET_KEEP_CACHE"] = "0"
        assert not DG.keep_cache()
        assert DG.prune_task_caches(results=res)[0] == 1 and not img.exists()
    finally:
        if saved is None:
            os.environ.pop("MARKET_KEEP_CACHE", None)
        else:
            os.environ["MARKET_KEEP_CACHE"] = saved
    r = run([ROOT / "scripts" / "disk_guard.py", "--keep-cache", "--dry-run"], clean_env(tmp))
    assert r.returncode == 0 and "nothing deleted" in r.stdout, r.stdout + r.stderr
    print("6. --keep-cache: ok")


if __name__ == "__main__":
    for f in (test_detection_and_gate, test_doctor, test_feeder, test_lanes, test_keep_cache):
        with tempfile.TemporaryDirectory() as t:
            f(Path(t))
    print("all ok")
