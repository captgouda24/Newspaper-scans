"""Tests of self-updating volunteer machines (scripts/self_update.py, scripts/lanes.py, scripts/markets/feeder.py) and the
central reader settings (scripts/reader_settings.json). No network, no model calls, no queue: a throwaway "GitHub"
(a local bare repository) holds a copy of this checkout's scripts/; a fake feeder and a fake reader stand in for the
real ones. About 2 minutes.

  python3 scripts/tests/test_self_update.py

1. reader settings: the central setting wins over --model/--effort (with a notice); --pin keeps the volunteer's;
   a Codex --who naming another model gets the central one (with a notice; lanes.py records it).
2. pending(): a data-only change on main moves the start commit on (no restart); a change under scripts/ is an
   update; never while the checkout has local pipeline changes.
3. lanes.py live: main gets a data-only commit (no restart), then a scripts/reader_settings.json change (model
   "sonnet"): lanes.py pulls it, hands off (feeder told `stop --handoff`, the running lane finishes, nothing is
   released and the restarted feeder adopts the ready list), restarts once with the same
   command line, logs "updated to <sha>", and its next lane runs --model sonnet. A later commit while the checkout has a
   local edit to a script: no restart.
4. feeder.py run (standalone, not under lanes.py): stops cleanly and restarts on a pipeline change.
"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
TMP = Path(tempfile.mkdtemp(prefix="self_update_"))
GENV = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "T",
        "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def git(*a, cwd):
    r = subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=dict(os.environ, **GENV))
    assert r.returncode == 0, (a, r.stderr)
    return r.stdout.strip()


def wait_for(cond, secs, what):
    t = time.time() + secs
    while time.time() < t:
        if cond():
            return
        time.sleep(1)
    raise AssertionError(f"timed out waiting for: {what}")


def make_repos(name):
    """origin.git (bare, branch main), dev (a clone that pushes new main commits), vol (the volunteer's clone)."""
    base = TMP / name
    seed = base / "seed"
    seed.mkdir(parents=True)
    shutil.copytree(ROOT / "scripts", seed / "scripts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (seed / ".claude").mkdir()
    (seed / ".claude" / "headless-settings.json").write_text("{}")
    (seed / "scripts" / "reader_settings.json").write_text(json.dumps(
        {"claude": {"structure": "lean", "model": "opus", "effort": "medium"}}))   # agent lanes: the fake reader
    (seed / "data").mkdir()
    (seed / "data" / "x.txt").write_text("0\n")
    git("init", "-q", "-b", "main", cwd=seed)
    git("add", "-A", cwd=seed)
    git("commit", "-q", "-m", "seed", cwd=seed)
    git("clone", "-q", "--bare", str(seed), str(base / "origin.git"), cwd=base)
    git("clone", "-q", str(base / "origin.git"), str(base / "dev"), cwd=base)
    git("clone", "-q", str(base / "origin.git"), str(base / "vol"), cwd=base)
    return base


def push(base, rel, text, msg):
    f = base / "dev" / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    git("add", "-A", cwd=base / "dev")
    git("commit", "-q", "-m", msg, cwd=base / "dev")
    git("push", "-q", "origin", "HEAD:main", cwd=base / "dev")
    return git("rev-parse", "HEAD", cwd=base / "dev")


# ---------------------------------------------------------------- 1
def test_settings():
    f = TMP / "rs.json"
    f.write_text(json.dumps({"claude": {"structure": "single", "model": "sonnet", "effort": "high", "lean_model": "opus"},
                             "codex": {"model": "gpt-7", "effort": "medium"}}))
    os.environ["READER_SETTINGS"] = str(f)
    import importlib.util
    spec = importlib.util.spec_from_file_location("self_update", ROOT / "scripts" / "self_update.py")
    su = importlib.util.module_from_spec(spec); spec.loader.exec_module(su)
    os.environ["LANES_LOG_DIR"] = str(TMP / "logs"); (TMP / "logs").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("lanes_t", ROOT / "scripts" / "lanes.py")
    lanes = importlib.util.module_from_spec(spec); spec.loader.exec_module(lanes)
    dflt = lanes.reader_defaults("claude")
    none = {"structure": None, "model": None, "effort": None}
    c, n = su.effective("claude", none, False, defaults=dflt)
    assert (c["structure"], c["model"], c["effort"], n) == ("single", "sonnet", "high", []), (c, n)
    c, n = su.effective("claude", {"structure": "lean", "model": "opus", "effort": "medium"}, False, defaults=dflt)
    assert (c["structure"], c["model"], c["effort"]) == ("single", "sonnet", "high") and len(n) == 3, (c, n)
    assert all("--pin" in x for x in n), n
    c, n = su.effective("claude", {"structure": "lean", "model": None, "effort": None}, True, defaults=dflt)
    assert (c["structure"], c["model"], c["effort"], n) == ("lean", "opus", "medium", []), (c, n)
    c, n = su.effective("claude", {"structure": None, "model": "haiku", "effort": None}, True, defaults=dflt)
    assert (c["structure"], c["model"], c["effort"]) == ("single", "haiku", "high"), c
    c, n = su.effective("codex", none, False, "GPT-6.1 Sol, medium", lanes.reader_defaults("codex"))
    assert c["model"] == "gpt-7" and "--who" in n[0], (c, n)      # the central setting wins (lanes.py records it)
    c, n = su.effective("codex", none, False, "GPT-7, medium", lanes.reader_defaults("codex"))
    assert c["model"] == "gpt-7" and not n, (c, n)
    f.write_text("not json")
    c, n = su.effective("claude", none, False, defaults=dflt)
    assert (c["structure"], c["model"], c["effort"]) == (None, "sonnet", "medium"), c
    os.environ.pop("READER_SETTINGS")
    import argparse
    a = argparse.Namespace(engine="claude", who="X", reader=None, model=None, effort=None, pin=False, cmd="claude",
                           issues_per_run=6, lanes=1)
    cmd = lanes.lane_cmd(a, 1)       # the repository's own reader_settings.json: production values
    assert cmd[1].endswith("single_reader.py") and cmd[cmd.index("--model") + 1] == "sonnet", cmd
    print("1. reader settings: central wins (notice), --pin keeps the flags, Codex: the central model beats the --who's; "
          "repository settings = Sonnet single-shot: ok")


# ---------------------------------------------------------------- 2
def test_pending():
    base = make_repos("pending")
    vol = base / "vol"
    script = r'''
import json, sys, time
import importlib.util
spec = importlib.util.spec_from_file_location("self_update", sys.argv[1] + "/scripts/self_update.py")
su = importlib.util.module_from_spec(spec); spec.loader.exec_module(su)
st = {"start": sys.argv[2], "checked": 0}
r = su.pending(st, do_pull=True)
print(json.dumps({"new": r, "start": st["start"], "head": su.head()}))
'''
    env = dict(os.environ, SELF_UPDATE_EVERY="0", QUEUE_WORKTREE=str(base / "q"), **GENV)

    def check(start):
        r = subprocess.run([PY, "-c", script, str(vol), start], capture_output=True, text=True, env=env, cwd=vol)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout.strip().splitlines()[-1])

    s0 = git("rev-parse", "HEAD", cwd=vol)
    d1 = push(base, "data/x.txt", "1\n", "data only")
    r = check(s0)
    assert r["new"] is None and r["start"] == d1 == r["head"], r
    p1 = push(base, "scripts/reader_settings.json", json.dumps({"claude": {"model": "sonnet"}}), "pipeline")
    r = check(d1)
    assert r["new"] == p1, r
    (vol / "scripts" / "lanes.py").write_text((vol / "scripts" / "lanes.py").read_text() + "\n# local edit\n")
    push(base, "scripts/reader_settings.json", json.dumps({"claude": {"model": "haiku"}}), "pipeline 2")
    r = check(p1)
    assert r["new"] is None and r["head"] == p1, r       # local edit: no pull, no restart
    print("2. pending(): data-only change no restart, pipeline change restarts, local edits never: ok")


# ---------------------------------------------------------------- 3
FAKE_FEEDER = r'''
import json, os, sys, time, re
from pathlib import Path
cmd, who = sys.argv[1], sys.argv[sys.argv.index("--who") + 1]
d = Path(os.environ["MARKET_FEED_DIR"]) / re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
d.mkdir(parents=True, exist_ok=True)
ev = open(os.environ["EVENTS"], "a")
if cmd == "stop" and "--handoff" in sys.argv:
    st = json.loads((d / "state.json").read_text())
    st["handoff"] = {"at": time.time(), "keep_handed": False}; (d / "state.json").write_text(json.dumps(st))
    (d / "HANDOFF").write_text("x"); ev.write("feeder-handoff\n"); print("HANDOFF requested"); sys.exit(0)
if cmd == "stop":
    (d / "STOP").write_text("x"); ev.write("feeder-stop\n"); sys.exit(0)
if cmd == "release-left":
    st = json.loads((d / "state.json").read_text()) if (d / "state.json").exists() else {}
    st.update(ready=[], handed={}, stopping=True); (d / "state.json").write_text(json.dumps(st))
    (d / "STOP").write_text("x"); ev.write("feeder-release-left\n"); print("RELEASED"); sys.exit(0)
(d / "STOP").unlink(missing_ok=True)
(d / "HANDOFF").unlink(missing_ok=True)
ev.write("feeder-run\n"); ev.flush()
old = json.loads((d / "state.json").read_text()) if (d / "state.json").exists() else {}
if old.pop("handoff", None):                     # a restart's handoff: adopt the ready list as it is
    st = old; ev.write(f"feeder-adopted:{len(st['ready'])}\n"); ev.flush()
else:
    st = {"ready": [{"task_id": f"T{i}"} for i in range(50)], "handed": {}, "finished": [], "done": False}
(d / "state.json").write_text(json.dumps(st))
while True:
    time.sleep(1)
    if (d / "HANDOFF").exists():
        st = json.loads((d / "state.json").read_text()); st["handoff"]["done"] = time.time()
        (d / "state.json").write_text(json.dumps(st)); ev.write("feeder-handed-off\n"); ev.flush()
        sys.exit(0)
    if (d / "STOP").exists():
        st.update(ready=[], stopping=True, idle_stop=True)
        (d / "state.json").write_text(json.dumps(st)); ev.write("feeder-released\n"); ev.flush()
        time.sleep(3600)
'''

FAKE_READER = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
m = sys.argv[sys.argv.index("--model") + 1]
open(os.environ["EVENTS"], "a").write(f"lane-start:{m}\n")
d = Path(os.environ["MARKET_FEED_DIR"])
for _ in range(600):
    time.sleep(1)
    try:
        if any(json.loads(f.read_text()).get("stopping") or json.loads(f.read_text()).get("handoff")
               for f in d.glob("*/state.json")):
            break
    except ValueError:
        pass
open(os.environ["EVENTS"], "a").write("lane-exit\n")
'''


def test_lanes_live():
    base = make_repos("lanes")
    vol, tmp = base / "vol", base
    (tmp / "fake_feeder.py").write_text(FAKE_FEEDER)
    reader = tmp / "fake_reader.py"; reader.write_text(FAKE_READER); reader.chmod(0o755)
    ev = tmp / "events.txt"; ev.write_text("")
    (tmp / "meters.json").write_text(json.dumps({"seven_day": {"used_pct": 10}}))
    env = dict(os.environ, LANES_FEEDER=str(tmp / "fake_feeder.py"), LANES_METER_FILE=str(tmp / "meters.json"),
               LANES_METER_EVERY="3", MARKET_FEED_DIR=str(tmp / "feed"), EVENTS=str(ev),
               LANES_LOG_DIR=str(tmp / "lanes"), SELF_UPDATE_EVERY="3", QUEUE_WORKTREE=str(tmp / "q"), **GENV)
    env.pop("SELF_UPDATED_TO", None)
    log = tmp / "run.log"
    out = open(log, "w")
    p = subprocess.Popen([PY, str(vol / "scripts" / "lanes.py"), "--who", "Upd Test (Claude test)", "--engine",
                          "claude", "--cmd", str(reader), "--lanes", "1", "--model", "opus"], cwd=vol, env=env,
                         stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    evs = lambda: ev.read_text().split()
    txt = lambda: log.read_text()
    try:
        wait_for(lambda: "lane-start:opus" in evs(), 90, "a lane on opus")
        push(base, "data/x.txt", "1\n", "data only")
        time.sleep(15)
        assert "restarting" not in txt() and p.poll() is None, txt()
        new = push(base, "scripts/reader_settings.json",
                   json.dumps({"claude": {"model": "sonnet", "effort": "medium", "structure": "lean"}}), "to sonnet")
        wait_for(lambda: f"main updated to {new[:10]}" in txt(), 60, "update noticed")
        wait_for(lambda: "feeder-handoff" in evs() and "lane-exit" in evs() and "feeder-handed-off" in evs(), 90,
                 "handed off (no drain)")
        wait_for(lambda: f"updated to {new[:10]}" in txt().split("restarting on main", 1)[-1], 90, "restarted")
        wait_for(lambda: "lane-start:sonnet" in evs(), 90, "a lane on the central model")
        assert p.poll() is None, "same process id, re-executed"
        assert "NOTICE: --model opus overridden by the central setting sonnet" in txt(), txt()
        assert evs().index("lane-exit") < evs().index("lane-start:sonnet"), evs()
        assert evs().count("feeder-run") == 2, evs()
        # nothing released: the restarted feeder adopted the 50 prepared issues of the first one
        assert "feeder-adopted:50" in evs() and "feeder-stop" not in evs() and "feeder-release-left" not in evs() \
            and "feeder-released" not in evs(), evs()
        # local edit: no further restart
        (vol / "scripts" / "queue.py").write_text((vol / "scripts" / "queue.py").read_text() + "\n# local\n")
        push(base, "scripts/reader_settings.json", json.dumps({"claude": {"model": "haiku", "structure": "lean"}}),
             "to haiku")
        time.sleep(20)
        assert txt().count("restarting on main") == 1 and p.poll() is None, txt()
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()
        out.close()
        subprocess.run(["pkill", "-f", str(tmp / "fake_")], capture_output=True)
    print("3. lanes.py: data-only commit ignored; pipeline commit -> handoff (no release), one restart, central model; "
          "local edits -> no restart: ok")


# ---------------------------------------------------------------- 4
def test_feeder_standalone():
    """feeder.py run (no --fixed-width): restarts itself after a clean stop. cmd_run's loop is driven with stubs."""
    base = make_repos("feeder")
    vol = base / "vol"
    script = r'''
import os, sys, json, time
sys.argv = ["feeder.py", "run", "--who", "F Test", "--budget", "window", "--no-meter", "--hours", "1"]   # no meter here
sys.path.insert(0, os.environ["VOL"] + "/scripts/markets")
os.environ["MARKET_AUTO_CALIBRATE"] = "0"     # never a real calibration run (it would push to the queue)
import feeder
feeder.meter = lambda: None
feeder.pace = lambda s, lim: s.update(pace_note="stub", width=1)
feeder.fill = lambda *a, **k: (time.sleep(1), 0)[1]
feeder.claim_tasks = lambda *a, **k: (time.sleep(1), 0)[1]
feeder.submit_empties = lambda *a, **k: False
feeder.submit_readings = lambda *a, **k: False
feeder.release_many = lambda who, items, notes, tries=6: []
feeder.q = lambda *a, **k: None
feeder.disk_guard.housekeeping = lambda: ""
feeder.self_update.reexec = lambda new, log: (log(f"REEXEC {new}"), print("REEXEC", new, flush=True))
feeder.main()
'''
    env = dict(os.environ, VOL=str(vol), MARKET_FEED_DIR=str(base / "feed"), SELF_UPDATE_EVERY="2",
               QUEUE_WORKTREE=str(base / "q"), QUEUE_NO_LIMITS="1", **GENV)
    env.pop("SELF_UPDATED_TO", None)
    out = open(base / "feeder.out", "w")
    p = subprocess.Popen([PY, "-c", script], cwd=vol, env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        time.sleep(6)
        new = push(base, "scripts/markets/x.py", "# new\n", "pipeline")
        git("pull", "-q", "--ff-only", "origin", "main", cwd=vol)       # as a claim's update_main would
        wait_for(lambda: p.poll() is not None, 90, "feeder stops")
    finally:
        if p.poll() is None:
            p.kill()
        out.close()
    o = (base / "feeder.out").read_text()
    assert f"REEXEC {new}" in o, o
    print("4. feeder.py run (standalone): stops cleanly, then restarts on the new main: ok")


if __name__ == "__main__":
    try:
        test_settings()
        test_pending()
        test_feeder_standalone()
        test_lanes_live()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("all ok")
