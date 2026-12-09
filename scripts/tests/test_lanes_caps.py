"""Tests of scripts/lanes.py's usage caps, --stop and single-instance lock, with mocked meters, a fake feeder and a fake
reader command: no Claude usage, no queue claims, no Library of Congress requests. About 4 minutes.

  python3 scripts/tests/test_lanes_caps.py

1. meter_verdict(): go / pause until the 5-hour reset / stop for the week, at the --stop-at and --week-stop-at percents.
2. A run with --stop-at 90 --week-stop-at 97: the 5-hour meter reaches 96% mid-run -> lanes.py stops starting lanes, the
   feeder is stopped (unread issues released) once readers finish, it sleeps until the reset, starts a new feeder and
   lanes again; then the weekly meter reaches 98% -> it drains and exits for good.
3. Started detached (setsid/nohup, no terminal): a second lanes.py for the same --who refuses; `--stop` stops it gently.
"""
import datetime as dt, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
sys.path.insert(0, str(ROOT / "scripts" / "markets"))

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
ev.write("feeder-run\n"); ev.flush()
st = {"ready": [{"task_id": f"T{i}"} for i in range(5)], "handed": {}, "finished": [], "done": False}
(d / "state.json").write_text(json.dumps(st))
while True:
    time.sleep(1)
    if (d / "STOP").exists():
        st.update(ready=[], stopping=True, idle_stop=True)
        (d / "state.json").write_text(json.dumps(st)); ev.write("feeder-released\n"); ev.flush()
        time.sleep(3600)
'''

FAKE_READER = r'''#!/usr/bin/env python3
import json, os, sys, time, re
from pathlib import Path
open(os.environ["EVENTS"], "a").write("lane-start\n")
d = Path(os.environ["MARKET_FEED_DIR"])
for _ in range(600):           # like a real lane: reads until the feeder hands out nothing more (WAIT / FINISHED)
    time.sleep(1)
    try:
        if any(json.loads(f.read_text()).get("stopping") for f in d.glob("*/state.json")):
            break
    except ValueError:
        pass                   # the fake feeder was writing the file
open(os.environ["EVENTS"], "a").write("lane-exit\n")
'''


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def meters(f, five, week, reset_in=3600):
    f.write_text(json.dumps({"five_hour": {"used_pct": five, "resets_at": iso(time.time() + reset_in)},
                             "seven_day": {"used_pct": week, "resets_at": iso(time.time() + 5 * 86400)}}))


def wait_for(cond, secs, what):
    t = time.time() + secs
    while time.time() < t:
        if cond():
            return
        time.sleep(1)
    raise AssertionError(f"timed out waiting for: {what}")


def test_verdict():
    import importlib.util
    spec = importlib.util.spec_from_file_location("lanes", ROOT / "scripts" / "lanes.py")
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    now = time.time()
    m = lambda f, w, r=3600: {"five_hour": {"used_pct": f, "resets_at": iso(now + r)},
                              "seven_day": {"used_pct": w, "resets_at": iso(now + 86400)}}
    assert L.meter_verdict(m(50, 50), 95, 97, now) == ("go", None)
    v, t = L.meter_verdict(m(95, 50), 95, 97, now)
    assert v == "pause" and abs(t - (now + 3660)) < 2, (v, t)
    assert L.meter_verdict(m(94.9, 96.9), 95, 97, now) == ("go", None)
    assert L.meter_verdict(m(99, 97), 95, 97, now) == ("week", None)          # weekly wins over 5-hour
    assert L.meter_verdict(m(10, 99), 95, 97, now) == ("week", None)
    assert L.meter_verdict({}, 95, 97, now) == ("go", None)                     # unknown meters never stop anything
    assert L.meter_verdict(m(100, 50), None, 97, now) == ("go", None)          # no 5-hour limit set: never pauses on it
    assert L.meter_verdict(m(100, 97), None, 97, now) == ("week", None)
    v, t = L.meter_verdict(m(96, 1, r=-600), 95, 97, now)                        # stale reading: look again soon
    assert v == "pause" and now + 100 < t < now + 200, t
    v, t = L.meter_verdict({"five_hour": {"used_pct": 99}}, 95, 97, now)          # no reset time: half an hour
    assert v == "pause" and abs(t - (now + 1800)) < 2
    print("1. meter_verdict: ok")


def setup(tmp):
    feeder = tmp / "fake_feeder.py"; feeder.write_text(FAKE_FEEDER)
    reader = tmp / "fake_reader.py"; reader.write_text(FAKE_READER); reader.chmod(0o755)
    env = dict(os.environ, LANES_FEEDER=str(feeder), LANES_METER_FILE=str(tmp / "meters.json"), LANES_METER_EVERY="5",
               MARKET_FEED_DIR=str(tmp / "feed"), EVENTS=str(tmp / "events.txt"), LANES_LOG_DIR=str(tmp / "lanes"))
    (tmp / "events.txt").write_text("")
    return env, reader


def events(tmp):
    return (tmp / "events.txt").read_text().split()


def test_caps(tmp):
    env, reader = setup(tmp)
    mf = tmp / "meters.json"
    meters(mf, 10, 10)
    who = "Cap Test (Claude test)"
    out = open(tmp / "caps.log", "w")
    p = subprocess.Popen([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--engine", "claude", "--reader", "lean", "--pin", "--lanes", "2",
                          "--cmd", str(reader), "--stop-at", "90", "--week-stop-at", "97"], cwd=ROOT, env=env,
                         stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    wait_for(lambda: events(tmp).count("lane-start") >= 2, 90, "two lanes started")
    meters(mf, 96, 50, reset_in=30)                       # 5-hour window used up; it resets in 30 s
    wait_for(lambda: "feeder-released" in events(tmp), 60, "feeder stopped and released at the 5-hour cap")
    wait_for(lambda: events(tmp).count("lane-exit") >= 2, 60, "running lanes finished")
    n_run = events(tmp).count("feeder-run")
    time.sleep(20)
    assert events(tmp).count("lane-start") == 2, "no lane may start while paused"
    meters(mf, 3, 50)                                     # the window reset
    wait_for(lambda: events(tmp).count("feeder-run") > n_run, 150, "a new feeder after the reset")
    wait_for(lambda: events(tmp).count("lane-start") >= 3, 60, "lanes again after the reset")
    meters(mf, 20, 98)                                    # weekly cap
    wait_for(lambda: p.poll() is not None, 120, "lanes.py exits at the weekly cap")
    out.close()
    log = (tmp / "caps.log").read_text()
    assert p.returncode == 0, log
    assert "5-hour limit reached" in log and "sleeping until" in log and "weekly limit reached" in log, log
    ev = events(tmp)
    assert ev.count("feeder-released") >= 2 and ev[-1] in ("lane-exit", "feeder-released", "feeder-stop"), ev
    print("2. caps: ok\n   " + "\n   ".join(l for l in log.splitlines() if "Cap Test" in l or "limit" in l or "meter" in l
                                     or "sleeping" in l or "no new lanes" in l))


def test_detached_stop(tmp):
    env, reader = setup(tmp)
    meters(tmp / "meters.json", 10, 10)
    who = "Stop Test (Claude test)"
    args = [PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--engine", "claude", "--reader", "lean", "--pin", "--lanes", "2", "--cmd", str(reader),
            "--stop-at", "95", "--week-stop-at", "97", "--until", (dt.datetime.now() + dt.timedelta(hours=2)).strftime("%H:%M")]
    # detached, no terminal: new session, stdin/stdout not a tty (as `nohup ... &` or `setsid`)
    p = subprocess.Popen(args, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=open(tmp / "detached.out", "w"),
                         stderr=subprocess.STDOUT, start_new_session=True)
    wait_for(lambda: events(tmp).count("lane-start") >= 1, 90, "detached run started lanes")
    r = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "already running" in (r.stdout + r.stderr), r
    r = subprocess.run([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--stop"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=300)
    assert "stopped." in r.stdout, r.stdout + r.stderr
    assert p.poll() is not None and p.returncode == 0, p.returncode
    ev = events(tmp)
    assert "feeder-released" in ev and ev.count("lane-exit") == ev.count("lane-start"), ev
    r = subprocess.run([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--stop"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=60)
    assert "nothing to stop" in r.stdout, r.stdout
    print("3. detached run, second instance refused, --stop: ok")


if __name__ == "__main__":
    test_verdict()
    with tempfile.TemporaryDirectory() as t:
        test_caps(Path(t))
    with tempfile.TemporaryDirectory() as t:
        test_detached_stop(Path(t))
    print("all ok")
