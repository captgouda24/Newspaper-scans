"""Tests of scripts/lanes.py --sprint (the last hours before the weekly reset) and of one person running several
machines under the same --who. Mocked meters, a fake feeder and a fake reader: no Claude usage, no queue claims, no
Library of Congress requests. About 1 minute.

  python3 scripts/tests/test_sprint.py

1. sprint_max_lanes / sprint_lanes / sprinting / sprint_advice / week_pace(min_span): the arithmetic. The sprint cap
   leaves memory for the feeder's Haiku screen processes (scaled to the machine by screen_scale); it doubles
   while the lanes are the limit and the week is
   behind; it never steps down for pace; --auto sprints by itself within 24 h of the reset when behind.
2. queue.resume_own (an unattended Dun/ads run): never resumes, or waits BUSY for, market_local claims, which belong
   to a feeder on whichever machine of that person claimed them.
3. lanes.py --sprint live: starts at the most lanes allowed (not --lanes), runs the feeder with more screen calls and
   claim rounds, and still stops for good at --week-stop-at.
"""
import argparse, datetime as dt, importlib.util, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
import test_codex_scale as CS  # noqa: E402  its fake feeder / reader and helpers


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def test_math():
    L = load("lanes_sprint", ROOT / "scripts" / "lanes.py")
    # 4 pages a Haiku call (the default since 2026-12-12): 235 MB a screen process, so (16384 - 3072 - 24 * 235) // 250
    assert L.SCREEN_MB == 235 or os.environ.get("MARKET_SCREEN_PAGES_PER_CALL") or os.environ.get("MARKET_SCREEN_MB")
    L.SCREEN_MB = 235
    assert L.sprint_max_lanes(16 * 1024, 4, 24) == 30 and L.machine_max_lanes(16 * 1024, 4) == 53
    L.SCREEN_MB = 160       # the arithmetic at one page a call:
    # 16 GB, 4 cores: (16384 - 3072 - 24 * 160) // 250 = 37; the plain cap would be 53
    assert L.sprint_max_lanes(16 * 1024, 4, 24) == 37 and L.machine_max_lanes(16 * 1024, 4) == 53
    assert L.sprint_max_lanes(8 * 1024, 4, 24) == 5 and L.sprint_max_lanes(4 * 1024, 4, 24) == 4   # floor 4
    assert L.sprint_max_lanes(64 * 1024, 2, 24) == 50                                             # 25 a core
    assert L.sprint_lanes(10, 6.0, 2.0, True, 4, 37) == 20          # behind and the lanes busy: x2
    assert L.sprint_lanes(20, 6.0, 2.0, True, 4, 37) == 37          # up to the memory cap
    assert L.sprint_lanes(10, 6.0, None, True, 4, 37) == 20         # rate not known yet: up
    assert L.sprint_lanes(10, 6.0, 2.0, False, 4, 37) == 10         # the feed is the limit: kept
    assert L.sprint_lanes(30, 1.0, 5.0, True, 4, 37) == 30          # ahead of pace: kept, never fewer for pace
    assert L.sprint_lanes(50, 6.0, 2.0, True, 4, 37) == 37          # never above the cap
    now = time.time()
    hist = [(now - 1500, 20.0, iso(now + 10 * 3600)), (now, 22.0, iso(now + 10 * 3600))]
    want, got = L.week_pace(hist, 97, now)
    assert got is None and abs(want - 7.5) < 0.01                     # 25 min: too short for --auto's 45 min
    want, got = L.week_pace(hist, 97, now, min_span=1200)
    assert abs(got - 4.8) < 0.01                                      # 2 points in 25 min
    a = argparse.Namespace(sprint=False, auto=True)
    assert L.sprinting(a, hist, want, got, now)                       # 10 h to the reset and behind: sprint
    assert not L.sprinting(a, hist, want, 8.0, now)                   # on pace: plain --auto
    far = [(now, 22.0, iso(now + 48 * 3600))]
    assert not L.sprinting(a, far, 2.0, 1.0, now)                     # 48 h away: plain --auto
    assert not L.sprinting(argparse.Namespace(sprint=False, auto=False), hist, want, got, now)
    assert L.sprinting(argparse.Namespace(sprint=True, auto=True), far, None, None, now)
    adv = L.sprint_advice(6.0, 2.0, 300, {"five_hour": {"used_pct": 40}})
    assert "about 3 sessions" in adv and "5-hour window" in adv, adv
    assert L.sprint_advice(2.0, 6.0, 300) is None and L.sprint_advice(6.0, None, 300) is None
    old = {k: os.environ.pop(k, None) for k in ("MARKET_SCREEN_CALLS", "MARKET_FILLERS", "MARKET_PRE_POOL",
                                               "MARKET_SCREEN_AUTO")}
    SS = L.screen_scale
    old_mb = (SS.SCREEN_MB, L.SCREEN_MB)
    try:
        SS.SCREEN_MB = L.SCREEN_MB = 160                                # the rule at one page a call
        SS.cpus = lambda: 4
        SS.memory_mb = lambda: (16000, 14000)                           # 12,500 MB spare / 320 = 39; 8 a core: 32
        e = L.sprint_feeder_env()
        assert e["MARKET_SCREEN_CALLS"] == "32" and e["MARKET_FILLERS"] == "3" and e["MARKET_PRE_POOL"] == "40", e
        SS.memory_mb = lambda: (16000, 10000)                           # 26 by memory: at least the sprint's 24
        assert L.sprint_feeder_env()["MARKET_SCREEN_CALLS"] == "26"
        SS.memory_mb = lambda: (16000, 8000)                            # 20 by memory: not up to 24 for a sprint
        e, c = L.feeder_env(True)
        assert e["MARKET_SCREEN_CALLS"] == "20" and e["MARKET_PRE_POOL"] == "32" and e["MARKET_FILLERS"] == "3", e
        SS.memory_mb = lambda: (16000, 4000)                            # memory short: the usual 12 screen calls
        assert L.sprint_feeder_env()["MARKET_SCREEN_CALLS"] == "12"
        e, c = L.feeder_env(False)                                      # not a sprint: the old defaults
        assert (e["MARKET_SCREEN_CALLS"], e["MARKET_FILLERS"], e["MARKET_PRE_POOL"]) == ("12", "2", "24"), e
        SS.memory_mb = lambda: (16000, 14000)
        assert L.feeder_env(False)[1]["calls"] == 32                    # every run, not only a sprint, scales up
        # the lanes' memory cap leaves room for the screen processes above the usual 12
        assert L.machine_max_lanes(16 * 1024, 4, 32) == (16384 - 3072 - 20 * 160) // 250 == 40
        # 4 pages a call (the default since 2026-12-12): 235 MB a process, fewer processes doing 4 pages each
        SS.SCREEN_MB = L.SCREEN_MB = 160 + 25 * 3
        assert SS.SCREEN_MB == 235 and L.feeder_env(False)[1]["calls"] == 26          # 12,500 / 470
        SS.memory_mb = lambda: (16000, 10000)                           # 18 by memory: not up to 24 for a sprint
        assert L.sprint_feeder_env()["MARKET_SCREEN_CALLS"] == "18"
        assert L.machine_max_lanes(16 * 1024, 4, 26) == (16384 - 3072 - 14 * 235) // 250 == 40
        os.environ["MARKET_SCREEN_CALLS"] = "16"
        assert L.sprint_feeder_env()["MARKET_SCREEN_CALLS"] == "16"     # the volunteer's own setting wins
    finally:
        SS.SCREEN_MB, L.SCREEN_MB = old_mb
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    print("1. sprint arithmetic: ok")


def test_resume_skips_market_local():
    Q = load("queue_sprint", ROOT / "scripts" / "queue.py")
    recent = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=2)).isoformat()
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).isoformat()
    claims = [({"task_id": "ML_a", "who": "Jane", "claimed_at": recent}, {"task_id": "ML_a", "type": "market_local"}),
              ({"task_id": "ML_b", "who": "Jane", "claimed_at": old}, {"task_id": "ML_b", "type": "market_local"}),
              ({"task_id": "DUN_c", "who": "Jane", "claimed_at": old}, {"task_id": "DUN_c", "type": "dun_pages"})]
    Q.own_open_claims = lambda who: list(claims)
    Q.resume_one = lambda a, c, t: {"resumed": t["task_id"]}
    got = Q.resume_own(argparse.Namespace(who="Jane"), 5)    # a feeder's fresh claim on another machine: no BUSY exit
    assert got == [{"resumed": "DUN_c"}], got                  # and its market_local claims are not taken over
    print("2. unattended resume leaves other machines' market_local claims alone: ok")


def test_sprint_live(tmp):
    env, reader = CS.setup(tmp)
    # a feeder that records the environment lanes.py gave it, then behaves as the fake feeder
    (tmp / "env_feeder.py").write_text(
        "import os, sys\nopen(os.environ['EVENTS'], 'a').write('screen-calls=%s fillers=%s\\n' % ("
        "os.environ.get('MARKET_SCREEN_CALLS'), os.environ.get('MARKET_FILLERS')))\n"
        f"exec(open({str(tmp / 'fake_feeder.py')!r}).read())\n")
    env["LANES_FEEDER"] = str(tmp / "env_feeder.py")
    for k in ("MARKET_SCREEN_CALLS", "MARKET_FILLERS", "MARKET_PRE_POOL"):
        env.pop(k, None)
    CS.meters(tmp, 60)
    who = "Sprint Test (Claude test)"
    out, p = CS.run(tmp, env, reader, who, "--sprint", "--lanes", "2", "--max-lanes", "5", "--min-lanes", "1")
    try:
        CS.wait_for(lambda: CS.width(tmp, who) == 5, 90, "--sprint starts at the most lanes allowed")
        CS.wait_for(lambda: CS.events(tmp).count("lane-start") >= 5, 120, "5 lanes started")
        ev = CS.events(tmp)          # 24 or more screen calls, or 12 where this machine's free memory is short
        calls = int(" ".join(ev).split("screen-calls=")[1].split()[0])
        assert (calls >= 24 or calls == 12) and "fillers=3" in ev, ev
        CS.meters(tmp, 98)
        CS.wait_for(lambda: p.poll() is not None, 150, "exit at the weekly stop line")
    finally:
        if p.poll() is None:
            p.terminate()
        out.close()
    log = (tmp / "run.log").read_text()
    assert p.returncode == 0 and "--sprint from 5 lanes" in log and "weekly limit reached" in log, log
    assert CS.events(tmp).count("lane-start") <= 5 + 1, CS.events(tmp)
    print("3. lanes.py --sprint live: starts at the cap, bigger feeder, stops at the weekly line: ok")


if __name__ == "__main__":
    try:
        test_math()
        test_resume_skips_market_local()
        with tempfile.TemporaryDirectory() as t:
            test_sprint_live(Path(t))
    finally:
        shutil.rmtree(CS.TMP, ignore_errors=True)
    print("all ok")
