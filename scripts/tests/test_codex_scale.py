"""Tests of the "big Codex plan, all week" changes: no Codex usage, no queue claims, no Library of Congress or
Hugging Face requests (both are mocked). About 3 minutes.

  python3 scripts/tests/test_codex_scale.py

1. queue.codex_probe(): the plan meters come from the newest reading among the newest session logs (with many lanes
   the newest log is often a lane that has no reading yet); a window without window_minutes is named by the CLI's key
   (primary = 5-hour, secondary = weekly), so a full 5-hour window is never read as a full week; resets_in_seconds
   counts from the event's time.
2. lanes.week_pace() / auto_lanes() / machine_max_lanes(): the --auto arithmetic.
3. A dry run of a whole week (offline, simulated meter with whole-percent steps): --auto ends the week at the stop line
   just before the reset whether the plan is small or huge, holds the lane count when the feed is the limit, and
   reports the week as not used up when the feed cannot supply enough issues.
4. feeder: batches listed on Hugging Face are preferred by claims and are looked up again as soon as they appear;
   lanes.py --auto's lane count (lanes_width.txt) sets the feeder's width.
5. fetch_page_tiles --zoom: a second zoom of the same page makes no second info.json request.
6. lanes.py --auto, live with a fake feeder and reader: the lane count rises while the weekly meter does not move and
   the lanes are busy; it exits at the weekly stop line.
7. lanes.py: lanes failing at once while the 5-hour window is full: no new lanes until its reset (no exit).
8. lanes.py --wait-for-work: the feeder ends with no work open -> it waits and starts a new feeder (no exit).
"""
import datetime as dt, importlib.util, json, math, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
TMP = Path(tempfile.mkdtemp(prefix="codex_scale_"))
os.environ.setdefault("QUEUE_WORKTREE", str(TMP / "qwt"))
os.environ["QUEUE_NO_LIMITS"] = "1"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def wait_for(cond, secs, what):
    t = time.time() + secs
    while time.time() < t:
        if cond():
            return
        time.sleep(1)
    raise AssertionError(f"timed out waiting for: {what}")


# ---------------------------------------------------------------- 1
def test_codex_probe():
    q = load("queue_mod", ROOT / "scripts" / "queue.py")
    home = TMP / "codex"
    s = home / "sessions" / "2026" / "12" / "08"
    s.mkdir(parents=True)
    now = time.time()
    ev_t = now - 600

    def ev(rl, tokens=1000, t=ev_t):
        return json.dumps({"timestamp": iso(t), "type": "event_msg", "payload": {
            "type": "token_count", "info": {"total_token_usage": {"total_tokens": tokens}}, "rate_limits": rl}})
    old = s / "rollout-a.jsonl"     # a lane that has read: primary without window_minutes, full
    old.write_text("\n".join([ev({"primary": {"used_percent": 50, "resets_in_seconds": 60}}, t=ev_t - 3000),
                              ev({"primary": {"used_percent": 99.0, "resets_in_seconds": 1800},
                                  "secondary": {"used_percent": 41.0, "resets_in_seconds": 86400}})]) + "\n")
    os.utime(old, (now - 300, now - 300))
    new = s / "rollout-b.jsonl"     # the newest log: a lane just started, no reading yet (rate_limits null)
    new.write_text(json.dumps({"timestamp": iso(now), "type": "session_meta"}) + "\n" +
                   ev(None, tokens=77, t=now) + "\n")
    os.environ["CODEX_HOME"] = str(home)
    try:
        r = q.codex_probe()
    finally:
        os.environ.pop("CODEX_HOME")
    assert r["five_hour"]["used_pct"] == 99.0 and r["seven_day"]["used_pct"] == 41.0, r
    assert r["tokens_total"] == 77, r          # tokens: the newest session only (solo mode's per-issue count)
    rs = dt.datetime.fromisoformat(r["five_hour"]["resets_at"]).timestamp()
    assert abs(rs - (ev_t + 1800)) < 2, (rs, ev_t)
    # window_minutes decides when present; a weekly-only plan
    w = q._codex_windows({"primary": {"used_percent": 7, "window_minutes": 10080, "resets_at": now + 5}}, now)
    assert list(w) == ["seven_day"] and w["seven_day"]["used_pct"] == 7, w
    w = q._codex_windows({"primary": {"used_percent": 7, "window_minutes": 300}, "secondary": {"used_percent": 3,
                          "window_minutes": 10080}}, now)
    assert w["five_hour"]["used_pct"] == 7 and w["seven_day"]["used_pct"] == 3, w
    print("1. codex_probe: ok")


# ---------------------------------------------------------------- 2
def lanes_mod():
    return load("lanes", ROOT / "scripts" / "lanes.py")


def test_auto_math():
    L = lanes_mod()
    now = 1e9
    rs = iso(now + 100 * 3600)
    want, got = L.week_pace([(now - 3600, 40, rs), (now, 41, rs)], 97, now)
    assert abs(want - 0.56) < 1e-9 and abs(got - 1.0) < 1e-9, (want, got)
    assert L.week_pace([(now - 600, 40, rs), (now, 41, rs)], 97, now)[1] is None     # too short a span
    assert L.week_pace([(now - 3600, 40, iso(now + 200)), (now, 41, rs)], 97, now)[1] is None   # the week reset between
    assert L.week_pace([(now, 41, None)], 97, now) == (None, None)
    assert L.auto_lanes(40, 0.56, 1.0, True, 4, 200) == 27                  # ahead of pace: fewer
    assert L.auto_lanes(40, 3.0, 1.0, True, 4, 200) == 60                   # behind and busy: x1.5 at most
    assert L.auto_lanes(40, 3.0, 1.0, False, 4, 200) == 40                  # behind but the feed is the limit: kept
    assert L.auto_lanes(40, 3.0, 0.0, True, 4, 50) == 50                    # meter not moving: up, to --max-lanes
    assert L.auto_lanes(5, 0.0, 1.0, True, 4, 200) == 4                     # --min-lanes
    assert L.auto_lanes(40, None, 1.0, True, 4, 200) == 40
    assert L.machine_max_lanes(16 * 1024, 8) == 53 and L.machine_max_lanes(64 * 1024, 16) == 249
    assert L.machine_max_lanes(8 * 1024, 4) == 20 and L.machine_max_lanes(0, 2) == 40
    assert L.same_reset(iso(now), iso(now + 2)) and not L.same_reset(iso(now), iso(now + 7 * 86400))
    stale = {"seven_day": {"used_pct": 99, "resets_at": iso(now - 60)}}
    assert L.meter_verdict(stale, None, 97, now) == ("go", None)          # read before the weekly reset: stale
    assert L.meter_verdict({"seven_day": {"used_pct": 99, "resets_at": iso(now + 60)}}, None, 97, now)[0] == "week"
    print("2. week_pace / auto_lanes / machine_max_lanes: ok")


# ---------------------------------------------------------------- 3
def simulate(L, per_lane_h, feed_lanes, start_used=0.0, hours=168.0, start=40, hi=200, stop=97.0):
    """One week of --auto, offline: every 5 minutes min(lanes, feed_lanes) lanes burn per_lane_h meter points an hour
    each; the meter is read in whole percent (as Codex reports it); the controller runs every AUTO_EVERY seconds."""
    t0 = 1e9
    reset = iso(t0 + hours * 3600)
    used, cap, hist, changed, peak, t, caps = start_used, start, [], t0, 0, t0, []
    while t < t0 + hours * 3600:
        running = min(cap, feed_lanes)
        peak = max(peak, running)
        used += running * per_lane_h / 12
        if math.floor(used) >= stop:
            return {"end": "stop line", "hours": (t - t0) / 3600, "used": math.floor(used), "caps": caps}
        hist = [h for h in hist if t - h[0] <= L.AUTO_SPAN] + [(t, math.floor(used), reset)]
        if t - changed >= L.AUTO_EVERY:
            want, got = L.week_pace(hist, stop, t)
            cap = L.auto_lanes(cap, want, got, peak >= 0.8 * cap, 4, hi)
            changed, peak = t, 0
            caps.append(cap)
        t += 300
    return {"end": "week over", "hours": hours, "used": math.floor(used), "caps": caps}


def test_week_dry_run():
    L = lanes_mod()
    # per_lane_h: meter points a lane uses an hour. Measured 2026-12-07/08 on one Codex account: 25 lanes, about
    # 2.75 points an hour -> 0.11. A plan 10x / 25x larger: 0.011 / 0.0044.
    for per, feed, label in [(0.11, 999, "measured plan"), (0.011, 999, "10x plan"), (0.0044, 999, "25x plan")]:
        r = simulate(L, per, feed)
        assert r["end"] == "stop line" and 160 <= r["hours"] <= 168, (label, r["hours"], r["caps"][-10:])
        print(f"   {label}: stop line {r['used']}% after {r['hours']:.0f} h of 168; lanes {min(r['caps'])}-{max(r['caps'])}")
    # half the week already used, 100 h left, a small plan and a too-high start (40 lanes): the first hours
    # overshoot while the count comes down (it moves at most x2/3 each 30 min), so the stop line comes ~13 h early
    r = simulate(L, 0.11, 999, start_used=50, hours=100)
    assert r["end"] == "stop line" and r["hours"] >= 80, r["hours"]
    print(f"   measured plan, 50% used, 100 h left, starting at 40 lanes: stop line after {r['hours']:.0f} h")
    # 25x plan but the feed keeps only 60 lanes busy: the week cannot be used up; the count stops rising
    r = simulate(L, 0.0044, 60)
    assert r["end"] == "week over" and r["used"] < 50 and max(r["caps"]) <= 90, (r["used"], max(r["caps"]))
    print(f"   25x plan, feed for 60 lanes: week over at {r['used']}% (feed-bound); lanes held at {r['caps'][-1]}")
    print("3. week dry run: ok")


# ---------------------------------------------------------------- 4
def test_feeder_hf():
    F = load("feeder_t", ROOT / "scripts" / "markets" / "feeder.py")
    calls = []

    class Api:
        def list_repo_files(self, repo, repo_type):
            calls.append(repo)
            return ["README.md", "market_local/bulk_regions/zz_new_ver01.jsonl.gz",
                    "market_local/bulk_regions/zz_two_ver02.jsonl.gz", "market_local/other/x.jsonl.gz"]
    import types
    sys.modules["huggingface_hub"] = types.SimpleNamespace(HfApi=Api)
    try:
        F._BULK["zz_new_ver01"] = (time.time(), None)        # looked up a minute ago: not on HF then
        b = F.hf_bulk_batches()
        assert b == {"zz_new_ver01", "zz_two_ver02"}, b
        assert "zz_new_ver01" not in F._BULK, "a batch that appeared on HF is looked up again at once"
        F.hf_bulk_batches()
        assert len(calls) == 1, "the listing is cached"
        d = TMP / "feed"; d.mkdir(exist_ok=True)
        pf = F.prefer_file(d).read_text().split()
        assert "zz_new_ver01" in pf and "zz_two_ver02" in pf and len(pf) > 2, pf[:5]
    finally:
        del sys.modules["huggingface_hub"]
    assert F.lanes_width(d) is None
    (d / F.WIDTH_FILE).write_text("120")
    assert F.lanes_width(d) == 120
    print("4. feeder: HF batches preferred, lanes width read: ok")


# ---------------------------------------------------------------- 5
def test_zoom_info_cache():
    import io
    T = load("fpt", ROOT / "scripts" / "ads" / "fetch_page_tiles.py")
    urls = []

    def get(url, tries=5, as_json=False):
        urls.append(url)
        if url.endswith("info.json"):
            return {"width": 4000, "height": 6000}
        from PIL import Image
        b = io.BytesIO(); Image.new("RGB", (200, 300), "white").save(b, "JPEG"); return b.getvalue()
    T.get = get
    W = TMP / "zoomw"; W.mkdir()
    P = W / "params.json"
    P.write_text(json.dumps({"pages": [{"page_id": "p1", "page_seq": 1,
                                        "iiif_base": "https://tile.loc.gov/image-services/iiif/service:x"}]}))
    for box in (("0.1", "0.1", "0.3", "0.3"), ("0.5", "0.5", "0.7", "0.9")):
        sys.argv = ["fetch_page_tiles.py", "--zoom", "p1", *box, str(P), str(W / "pages")]
        T.main()
    assert sum(u.endswith("info.json") for u in urls) == 1 and len(urls) == 3, urls
    assert (W / "pages" / "p1" / "zoom2.jpg").exists()
    print("5. zoom: one info.json request per page: ok")


# ---------------------------------------------------------------- 6-8 (live lanes.py, fake feeder and reader)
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
st = {"ready": [{"task_id": f"T{i}"} for i in range(50)], "handed": {}, "finished": [], "done": False}
(d / "state.json").write_text(json.dumps(st))
nowork = Path(os.environ["EVENTS"]).with_name("NOWORK")
while True:
    time.sleep(1)
    if nowork.exists():                       # as the real feeder after 15 min with no work open
        nowork.unlink(); st.update(ready=[], stopping=True, done=True)
        (d / "state.json").write_text(json.dumps(st)); ev.write("feeder-nowork\n"); ev.flush(); sys.exit(0)
    if (d / "STOP").exists():
        st.update(ready=[], stopping=True, idle_stop=True)
        (d / "state.json").write_text(json.dumps(st)); ev.write("feeder-released\n"); ev.flush()
        time.sleep(3600)
'''

FAKE_READER = r'''#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
open(os.environ["EVENTS"], "a").write("lane-start\n")
if os.environ.get("QUICK_FAIL"):
    sys.exit(1)                # a plan limit: the lane fails at once
d = Path(os.environ["MARKET_FEED_DIR"])
for _ in range(600):
    time.sleep(1)
    try:
        if any(json.loads(f.read_text()).get("stopping") for f in d.glob("*/state.json")):
            break
    except ValueError:
        pass
open(os.environ["EVENTS"], "a").write("lane-exit\n")
'''


def setup(tmp, **extra):
    (tmp / "fake_feeder.py").write_text(FAKE_FEEDER)
    reader = tmp / "fake_reader.py"; reader.write_text(FAKE_READER); reader.chmod(0o755)
    (tmp / "events.txt").write_text("")
    env = dict(os.environ, LANES_FEEDER=str(tmp / "fake_feeder.py"), LANES_METER_FILE=str(tmp / "meters.json"),
               LANES_METER_EVERY="3", MARKET_FEED_DIR=str(tmp / "feed"), EVENTS=str(tmp / "events.txt"),
               LANES_LOG_DIR=str(tmp / "lanes"), **extra)
    return env, reader


def meters(tmp, week, five=None, five_reset=3600):
    m = {"seven_day": {"used_pct": week, "resets_at": iso(time.time() + 5 * 86400)}}
    if five is not None:
        m["five_hour"] = {"used_pct": five, "resets_at": iso(time.time() + five_reset)}
    (tmp / "meters.json").write_text(json.dumps(m))


def events(tmp):
    return (tmp / "events.txt").read_text().split()


def run(tmp, env, reader, who, *args):
    out = open(tmp / "run.log", "w")
    return out, subprocess.Popen([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--engine", "claude", "--reader", "lean", "--pin", "--cmd",
                                  str(reader), *args], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL)


def width(tmp, who):
    import re
    try:
        return int((tmp / "feed" / re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") / "lanes_width.txt").read_text())
    except (OSError, ValueError):
        return 0


def test_auto_live(tmp):
    env, reader = setup(tmp, LANES_AUTO_EVERY="20", LANES_AUTO_MIN_SPAN="6")
    meters(tmp, 10)                                 # the meter never moves: far under the week's pace
    who = "Auto Test (Claude test)"
    out, p = run(tmp, env, reader, who, "--auto", "--lanes", "2", "--max-lanes", "6", "--min-lanes", "1")
    try:
        wait_for(lambda: width(tmp, who) == 2 and events(tmp).count("lane-start") >= 2, 90, "2 lanes")
        wait_for(lambda: width(tmp, who) >= 4, 150, "--auto raises the lane count")
        wait_for(lambda: events(tmp).count("lane-start") >= 4, 90, "more lanes started")
        wait_for(lambda: width(tmp, who) == 6, 150, "up to --max-lanes")
        meters(tmp, 98)
        wait_for(lambda: p.poll() is not None, 150, "exit at the weekly stop line")
    finally:
        if p.poll() is None:
            p.terminate()
        out.close()
    log = (tmp / "run.log").read_text()
    assert p.returncode == 0 and "--auto:" in log and "weekly limit reached" in log, log
    assert events(tmp).count("lane-start") <= 6 + 2, events(tmp)
    print("6. lanes.py --auto live: " + ", ".join(l.split("--auto: ", 1)[1].split(", up to")[0] + " -> " +
                                                  l.rsplit(": ", 1)[1] for l in log.splitlines() if "--auto: weekly" in l))


def test_five_hour_stall(tmp):
    env, reader = setup(tmp, QUICK_FAIL="1")
    meters(tmp, 30, five=100, five_reset=100)
    who = "Stall Test (Claude test)"
    out, p = run(tmp, env, reader, who, "--lanes", "2")
    try:
        wait_for(lambda: "5-hour window is full" in (tmp / "run.log").read_text(), 150, "stall detected")
        n = events(tmp).count("lane-start")
        time.sleep(25)
        assert events(tmp).count("lane-start") == n, "no lane starts while the window is full"
        assert p.poll() is None, "lanes.py keeps running"
        meters(tmp, 30, five=0)
        wait_for(lambda: events(tmp).count("lane-start") > n, 240, "lanes again after the reset")
    finally:
        p.terminate(); p.wait(60); out.close()
    print("7. 5-hour window full: paused until its reset, no exit: ok")


def test_wait_for_work(tmp):
    env, reader = setup(tmp)
    meters(tmp, 30)
    who = "Work Test (Claude test)"
    out, p = run(tmp, env, reader, who, "--lanes", "1", "--wait-for-work", "0.5")
    try:
        wait_for(lambda: "lane-start" in events(tmp), 90, "a lane")
        (tmp / "NOWORK").write_text("x")
        wait_for(lambda: "no market_local work open: sleeping" in (tmp / "run.log").read_text(), 90, "waits for work")
        assert p.poll() is None
        wait_for(lambda: events(tmp).count("feeder-run") >= 2, 120, "a new feeder after the wait")
    finally:
        p.terminate(); p.wait(60); out.close()
    print("8. --wait-for-work: waits and starts a new feeder: ok")


if __name__ == "__main__":
    test_codex_probe()
    test_auto_math()
    test_week_dry_run()
    test_feeder_hf()
    test_zoom_info_cache()
    for f in (test_auto_live, test_five_hour_stall, test_wait_for_work):
        with tempfile.TemporaryDirectory() as t:
            f(Path(t))
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print("all ok")
