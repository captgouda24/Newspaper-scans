"""Tests of restarting without draining (scripts/markets/feeder.py HANDOFF, 2026-12-12) and of the feeder's screen
settings (scripts/markets/screen_scale.py). A simulated restart of the real feeder: claims, preparation, the queue
and the self-update check are stubbed; the `stop --handoff`, `next` and `run` commands are the real ones. No network,
no model calls, no queue. About 1 minute.

  python3 scripts/tests/test_restart_handoff.py

1. screen_scale: the rule (memory with a 2x margin, 8 a core, cap 32, never below 12 / 2 / 24), the environment wins.
2. lanes.py's restart (`feeder.py stop --handoff`): the running feeder stops claiming and exits without releasing
   anything; issues ready stay ready, issues not prepared yet stay claimed under "preparing"; meanwhile `next` tells
   lanes FINISHED. The new `run` adopts everything: the issue a lane had been reading is read again, the claimed
   ones are prepared, nothing was released.
3. a standalone feeder's own self-update restart: the same, and its readers go on reading across the restart (the
   issue handed out stays handed out; `next` keeps handing out the ready ones during the handoff).
4. lanes.py hands off only when the restarted run keeps the same queue --who: a Codex run whose central model changed
   (its --who label names the model) releases as before.
"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
FEEDER = ROOT / "scripts" / "markets" / "feeder.py"
WHO = "Handoff Test"

# The feeder `run` under test: stubs for everything that would touch the network or the queue. Every release goes
# to EVENTS (there must be none). PREP_SLOW: issue ids whose preparation takes long (still running at the handoff).
DRIVER = r'''
import json, os, sys, time, threading, subprocess
sys.argv = ["feeder.py"] + json.loads(os.environ["ARGS"])
sys.path.insert(0, os.environ["MARKETS"])
import feeder as F
ev = lambda m: open(os.environ["EVENTS"], "a").write(m + "\n")
F.meter = lambda: None
F.q = lambda *a, **k: None
F.heartbeat_round = lambda *a, **k: None
F.submit_readings = lambda *a, **k: False
F.disk_guard.housekeeping = lambda: ""
F.release_many = lambda who, items, notes, tries=6: (ev("RELEASE %d %s" % (len(items), notes)), [])[1]
N = int(os.environ.get("CLAIMS", "0"))
claimed = []
def claim(who, d, n):
    if claimed:
        return 0                                   # one claim, then "no work open"
    claimed.append(1)
    return [{"claimed": "ML_h%03d" % i, "params": {"params_file": "/x/%d.json" % i, "workdir": "/x/%d" % i}}
            for i in range(N)]
F.claim_tasks = claim
slow = set(os.environ.get("PREP_SLOW", "").split())
def pre(t):
    time.sleep(30 if t["claimed"] in slow else 0.2)
    return t, subprocess.CompletedProcess([], 0, "", ""), 1.0, []
F.pre_one = pre
def after(d, notes, t, pr, zooms):
    with F.locked(d):
        s = F.load(d)
        s["ready"].append({"task_id": t["claimed"], "params_file": "/x/p.json", "workdir": "/x/w", "regions": 1,
                           "ready_at": time.time(), "pages_without_ocr": [], "zooms": None})
        F.save(d, s)
    ev("PREPARED " + t["claimed"])
    return "ready", None, 0.0
F.after_one = after
if os.environ.get("UPDATE_WHEN_HANDED"):         # standalone: main "moves" once a reader holds an issue
    F.self_update.pending = lambda upd: "abc1234567" if (F.load(F.sdir(os.environ["WHO"])) or {}).get("handed") else None
F.self_update.reexec = lambda new, log: (log("REEXEC " + new), ev("REEXEC " + new))
F.main()
ev("EXITED")
os._exit(0)          # as lanes.py ending a feeder that does not exit in time, or the exec of a self-update restart:
                     # preparations still running are cut off (their issues stay under "preparing")
'''


def env_for(tmp, args, **kw):
    e = dict(os.environ, ARGS=json.dumps(args), MARKETS=str(ROOT / "scripts" / "markets"), EVENTS=str(tmp / "ev.txt"),
             MARKET_AUTO_CALIBRATE="0", MARKET_FALLBACK_TYPES="",   # no fallback claims, never a calibration run
             MARKET_FEED_DIR=str(tmp / "feed"), WHO=WHO, MARKET_PRE_POOL="2", MARKET_SCREEN_CALLS="4",
             MARKET_FIRST_CHUNK="8", MARKET_HANDOFF_PREP_WAIT="2", SELF_UPDATE_EVERY="1", MARKET_LOOKAHEAD="0")
    e.pop("SELF_UPDATED_TO", None)
    e.update({k: str(v) for k, v in kw.items()})
    return e


def state(tmp):
    try:
        return json.loads((tmp / "feed" / "handoff-test" / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def events(tmp):
    try:
        return (tmp / "ev.txt").read_text().splitlines()
    except OSError:
        return []


def flog(tmp):
    try:
        return (tmp / "feed" / "handoff-test" / "log.txt").read_text()
    except OSError:
        return ""


def wait_for(cond, secs, what):
    t = time.time() + secs
    while time.time() < t:
        if cond():
            return
        time.sleep(0.3)
    raise AssertionError(f"timed out waiting for: {what}")


def hand_one(tmp, tid=None):
    """a reader takes one ready issue (as `next` would, under the state lock's protocol: the file is replaced)"""
    p = tmp / "feed" / "handoff-test" / "state.json"
    s = json.loads(p.read_text())
    it = s["ready"].pop(0) if tid is None else next(x for x in s["ready"] if x["task_id"] == tid)
    if tid is not None:
        s["ready"].remove(it)
    s["handed"][it["task_id"]] = dict(it, at=__import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).isoformat())
    tmpf = p.with_suffix(".tmp"); tmpf.write_text(json.dumps(s)); tmpf.replace(p)
    return it["task_id"]


def feeder_cmd(tmp, *args):
    return subprocess.run([PY, str(FEEDER), *args, "--who", WHO], capture_output=True, text=True,
                          env=env_for(tmp, []), timeout=120)


def test_scale():
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import screen_scale as S
    # the default: 4 pages a Haiku call (haiku_screen.classify_many), 235 MB a process (measured 199-219 MB)
    assert S.PAGES_PER_CALL == 4 and S.SCREEN_MB == 235 or os.environ.get("MARKET_SCREEN_PAGES_PER_CALL") \
        or os.environ.get("MARKET_SCREEN_MB")
    env = dict(os.environ); env.pop("MARKET_SCREEN_MB", None)
    for k, mb in (("1", 160), ("4", 235), ("8", 335), ("x", 235)):
        env["MARKET_SCREEN_PAGES_PER_CALL"] = k
        got = subprocess.run([PY, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import screen_scale as S; "
                              "print(S.SCREEN_MB)", str(ROOT / "scripts" / "markets")], capture_output=True,
                             text=True, env=env).stdout.strip()
        assert got == str(mb), (k, got)
    old_mb = S.SCREEN_MB
    S.SCREEN_MB = 235
    c = S.choose(13000, 4)                                       # 16 GB / 4 cores, 4 pages a call: 11,500 / 470 = 24
    assert (c["calls"], c["fillers"], c["pool"]) == (24, 3, 32), c
    assert S.choose(4000, 4)["calls"] == 12
    S.SCREEN_MB = 160                                            # the rule at one page a call
    assert S.choose(None, 4) == dict(S.DEFAULT, why=S.choose(None, 4)["why"])            # unknown memory: defaults
    c = S.choose(13000, 4)                                       # a 16 GB / 4-core cloud session with ~13 GB free
    assert (c["calls"], c["fillers"], c["pool"]) == (32, 3, 40), c
    c = S.choose(9000, 4)                                        # 7,500 / 320 = 23
    assert (c["calls"], c["fillers"], c["pool"]) == (23, 3, 31), c
    c = S.choose(4000, 4)                                        # an 8 GB laptop: the old defaults, never fewer
    assert (c["calls"], c["fillers"], c["pool"]) == (12, 2, 24), c
    assert S.choose(64000, 2)["calls"] == 16                     # 8 a core
    assert S.choose(64000, 16)["calls"] == 32                    # cap
    assert S.choose(8000, 4, floor=24)["calls"] == 20            # a sprint's floor only where memory allows it
    assert S.choose(9500, 4, floor=24)["calls"] == 25
    old = S.memory_mb, S.cpus
    try:
        S.memory_mb, S.cpus = (lambda: (16000, 13000)), (lambda: 4)
        e = {}
        c = S.apply(e)
        assert e == {"MARKET_SCREEN_CALLS": "32", "MARKET_FILLERS": "3", "MARKET_PRE_POOL": "40"}, e
        e = {"MARKET_SCREEN_CALLS": "6"}                         # the volunteer's own setting wins
        c = S.apply(e)
        assert e["MARKET_SCREEN_CALLS"] == "6" and c["calls"] == 6 and "set in the environment" in c["why"], c
        assert S.settings({"MARKET_SCREEN_AUTO": "0"})["calls"] == 12
        assert "32 Haiku screen processes" in S.note(S.settings({}))
    finally:
        S.memory_mb, S.cpus = old
        S.SCREEN_MB = old_mb
    print("1. screen_scale: the rule, the floor, the environment wins: ok")


def test_lanes_handoff():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        args = ["run", "--who", WHO, "--budget", "fixed", "--fixed-width", "2", "--no-meter", "--hours", "1"]
        # 8 issues claimed; a pool of 2: four quick ones get ready, ML_h004/005 are slow (still being prepared at
        # the handoff), ML_h006/007 not started yet
        p = subprocess.Popen([PY, "-c", DRIVER], env=env_for(tmp, args, CLAIMS=8, PREP_SLOW="ML_h004 ML_h005"),
                             stdout=subprocess.DEVNULL, stderr=open(tmp / "err1.txt", "w"))
        try:
            wait_for(lambda: len(state(tmp).get("ready") or []) >= 4, 60, "4 issues ready")
            assert "screen settings: 4 Haiku screen processes" in flog(tmp), flog(tmp)
            reading = hand_one(tmp)                              # a lane is reading this one
            r = feeder_cmd(tmp, "stop", "--handoff")
            assert r.returncode == 0 and r.stdout.startswith("HANDOFF requested"), (r.stdout, r.stderr)
            r = feeder_cmd(tmp, "next", "--one")                 # a lane asking for more: stop after your issue
            assert r.stdout.startswith("FINISHED") and "restarting" in r.stdout, r.stdout
            wait_for(lambda: "EXITED" in events(tmp), 60, "the old feeder exits")
        finally:
            if p.poll() is None:
                p.kill()
        s = state(tmp)
        assert not [e for e in events(tmp) if e.startswith("RELEASE")], events(tmp)       # nothing released
        assert s["handoff"]["done"] and not s["handoff"]["keep_handed"], s["handoff"]
        assert len(s["ready"]) == 3 and list(s["handed"]) == [reading], s      # ready kept; the lane's issue too
        prep = sorted(x["claimed"] for x in s["preparing"])
        assert prep == ["ML_h004", "ML_h005", "ML_h006", "ML_h007"], prep       # still claimed, kept for the new run
        assert "handed off" in flog(tmp) and "nothing released" in flog(tmp), flog(tmp)

        # the restarted run (same command line, new process): adopts it all
        (tmp / "ev.txt").write_text("")
        p = subprocess.Popen([PY, "-c", DRIVER], env=env_for(tmp, args, CLAIMS=0),
                             stdout=subprocess.DEVNULL, stderr=open(tmp / "err2.txt", "w"))
        try:
            wait_for(lambda: "adopted from the feeder before the restart" in flog(tmp), 30, "adoption logged")
            line = [l for l in flog(tmp).splitlines() if "adopted from" in l][-1]
            # the lane was ended by lanes.py: its issue is read again (4 ready), the 4 claimed ones get prepared
            assert "4 prepared issues ready, 4 claimed issues to prepare, 0 being read" in line, line
            wait_for(lambda: len(state(tmp).get("ready") or []) == 8, 30, "the adopted claims prepared")
            s = state(tmp)
            assert "handoff" not in s and not s["handed"] and not s.get("preparing"), s
            assert reading in [x["task_id"] for x in s["ready"]]
            r = feeder_cmd(tmp, "next", "--one")         # lanes get issues again
            assert not r.stdout.startswith("FINISHED"), r.stdout
            assert not [e for e in events(tmp) if e.startswith("RELEASE")], events(tmp)
        finally:
            p.kill()
            p.wait()
    print("2. lanes.py restart (stop --handoff): nothing released, lanes told FINISHED, the new run adopts the "
          "ready, claimed and being-read issues: ok")


def test_standalone_self_update():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        args = ["run", "--who", WHO, "--budget", "window", "--no-meter", "--hours", "1"]
        p = subprocess.Popen([PY, "-c", DRIVER], env=env_for(tmp, args, CLAIMS=5, PREP_SLOW="ML_h004",
                                                             UPDATE_WHEN_HANDED=1),
                             stdout=subprocess.DEVNULL, stderr=open(tmp / "err1.txt", "w"))
        try:
            wait_for(lambda: len(state(tmp).get("ready") or []) >= 4, 60, "4 issues ready")
            reading = hand_one(tmp)            # the session's reader holds this one; main then "moves"
            wait_for(lambda: "REEXEC abc1234567" in events(tmp), 60, "restart on the new main")
        finally:
            if p.poll() is None:
                p.kill()
        s = state(tmp)
        assert not [e for e in events(tmp) if e.startswith("RELEASE")], events(tmp)
        assert s["handoff"]["keep_handed"] and list(s["handed"]) == [reading], s
        assert len(s["ready"]) == 3 and [x["claimed"] for x in s["preparing"]] == ["ML_h004"], s
        r = feeder_cmd(tmp, "next", "--one")     # the session's readers keep getting issues across the restart
        assert "START ML_h" in r.stdout, r.stdout
        (tmp / "ev.txt").write_text("")
        p = subprocess.Popen([PY, "-c", DRIVER], env=env_for(tmp, args, CLAIMS=0),
                             stdout=subprocess.DEVNULL, stderr=open(tmp / "err2.txt", "w"))
        try:
            wait_for(lambda: "adopted from the feeder before the restart" in flog(tmp), 30, "adoption logged")
            line = [l for l in flog(tmp).splitlines() if "adopted from" in l][-1]
            assert "2 prepared issues ready, 1 claimed issues to prepare, 2 being read" in line, line
            wait_for(lambda: len(state(tmp).get("ready") or []) == 3, 30, "the adopted claim prepared")
            s = state(tmp)
            assert reading in s["handed"] and not s.get("preparing"), s       # still handed to its reader
            assert not [e for e in events(tmp) if e.startswith("RELEASE")], events(tmp)
        finally:
            p.kill()
            p.wait()
    print("3. standalone self-update restart: nothing released, readers keep their issues across the restart: ok")


def test_codex_label_change():
    import argparse, importlib.util
    spec = importlib.util.spec_from_file_location("lanes_handoff_test", ROOT / "scripts" / "lanes.py")
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    a = argparse.Namespace(engine="claude", who="Jane", qwho=None)
    assert L.qwho_after_update(a) == L.qwho(a) == "Jane"
    a = argparse.Namespace(engine="codex", who="Jane", qwho="Jane (GPT-6.1 Terra, xhigh)", _codex_fixed=("gpt-6.1-terra", "xhigh"))
    L.reader_conf = lambda a_: {"model": "gpt-6.1-terra", "effort": "xhigh"} if a_._codex_fixed is None else {}
    assert L.qwho_after_update(a) == L.qwho(a) and a._codex_fixed == ("gpt-6.1-terra", "xhigh")
    L.reader_conf = lambda a_: {"model": "gpt-6.1-sol", "effort": "high"}       # the central model changed
    assert L.qwho_after_update(a) == "Jane (GPT-6.1 Sol, high)" != L.qwho(a)
    print("4. lanes.py: hands off only under the same queue --who (Codex model change: release as before): ok")


if __name__ == "__main__":
    test_scale()
    test_codex_label_change()
    test_lanes_handoff()
    test_standalone_self_update()
    print("all ok")
