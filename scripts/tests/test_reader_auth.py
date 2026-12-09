"""Tests of the reader CLI login checks (scripts/markets/reader_auth.py) and what the doctor, the single-shot reader,
the feeder and lanes.py do with a dead login. Fake `codex` / `claude` binaries and a fake queue: no model calls, no
queue pushes, a few seconds.

  python3 scripts/tests/test_reader_auth.py      # or: python3 -m pytest scripts/tests/test_reader_auth.py

1. classification: the CLIs' real login-failure messages are auth errors; usage limits, timeouts, the network and
   newspaper text are not;
2. the live probe: ok (and cached: a second doctor run makes no call), auth, transient (timeout, usage limit);
3. the doctor: a dead login is a BLOCKER (FAILED, NOT READY) with the exact sign-in command; a timeout is a WARNING;
4. the single-shot reader: an auth error is not retried, not counted toward the agent-lane fallback, reads no further
   issue, leaves the marker for lanes.py and releases the claims (feeder.py release-left); lanes.py ignores a health
   file whose failures were login failures;
5. feeder.py release-left: releases unread, handed-out and earlier-unreleased issues in one release; a release that
   fails is kept (a new run reads them), and `stop` with no feeder running releases at once;
6. lane logs: a CLI's own error event is found; a transcript that quotes "sign in again" is not.
"""
import argparse, importlib.util, io, json, os, stat, subprocess, sys, tempfile, time
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["LANES_LOG_DIR"] = tempfile.mkdtemp(prefix="reader_auth_logs_")   # never the checkout's work/lanes
os.environ["READER_AUTH_CACHE"] = os.path.join(tempfile.mkdtemp(prefix="reader_auth_cache_"), "c.json")
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import reader_auth as ra  # noqa: E402
import single_reader as sr  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


CODEX_AUTH = [
    "Your access token could not be refreshed because your refresh token was already used. Please log out and sign in again.",
    "Your access token could not be refreshed because your refresh token has expired. Please log out and sign in again.",
    "Your access token could not be refreshed. Please log out and sign in again.",
    "unexpected status 401 Unauthorized: {\"detail\":\"Could not parse your authentication token.\"}",
    "Not logged in",
    "Token data is not available.",
]
CLAUDE_AUTH = [
    "Invalid API key · Please run /login",
    "Not logged in · Please run /login",
    "OAuth token has expired. Please obtain a new token or refresh your existing token.",
    "Failed to authenticate. API Error: 401 {\"type\":\"error\",\"error\":{\"type\":\"authentication_error\","
    "\"message\":\"OAuth token has expired.\"}}",
    "OAuth token revoked · Please run /login",
]
NOT_AUTH = [
    "You've hit your usage limit. Upgrade to Pro or try again at 3:05 PM.",
    "Claude AI usage limit reached|1765300000",
    "stream disconnected before completion: error sending request",
    "timeout", "codex exited 2: error: unexpected argument '--foo' found",
    "API Error: 529 Overloaded", "429 Too Many Requests",
    "R\t2\t0.5 0.7 0.9 0.99\tM\tWheat 401 bushels", "no reply", "",
]


def test_classification():
    for m in CODEX_AUTH + CLAUDE_AUTH:
        assert ra.is_auth_error(m), m
    for m in NOT_AUTH:
        assert not ra.is_auth_error(m), m


# a fake CLI for the probe: FAKE_MODE = ok / auth / timeout / limit; counts its calls in FAKE_COUNT
FAKE_CLI = r'''#!/usr/bin/env python3
import json, os, sys, time
open(os.environ["FAKE_COUNT"], "a").write("x\n")
codex = os.path.basename(sys.argv[0]).startswith("codex")
mode = os.environ["FAKE_MODE"]
sys.stdin.read() if not sys.stdin.isatty() else None
if mode == "timeout":
    time.sleep(30)
if codex:
    print(json.dumps({"type": "thread.started", "thread_id": "t"}))
    if mode == "auth":
        print(json.dumps({"type": "error", "message": "Your access token could not be refreshed because your refresh "
                          "token was already used. Please log out and sign in again."}))
        print(json.dumps({"type": "turn.failed", "error": {"message": "Your access token could not be refreshed"}}))
        sys.exit(1)
    if mode == "limit":
        print(json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}))
        sys.exit(1)
    print(json.dumps({"type": "item.completed", "item": {"id": "m", "type": "agent_message", "text": "OK"}}))
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 1}}))
    sys.exit(0)
if mode == "auth":
    print(json.dumps({"type": "result", "is_error": True, "result": "Invalid API key · Please run /login"}))
    sys.exit(1)
if mode == "limit":
    print(json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached|1765300000"}))
    sys.exit(1)
print(json.dumps({"type": "result", "is_error": False, "result": "OK"}))
'''


def _fake(dirpath, name):
    p = Path(dirpath) / name
    p.write_text(FAKE_CLI)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def _count(d):
    f = Path(d) / "count"
    return len(f.read_text().splitlines()) if f.exists() else 0


def test_probe_ok_auth_transient_and_cache():
    d = tempfile.mkdtemp(prefix="reader_auth_probe_")
    os.environ["FAKE_COUNT"] = str(Path(d) / "count")
    for engine in ("codex", "claude"):
        exe = _fake(d, engine)
        Path(ra.cache_file()).unlink(missing_ok=True)
        os.environ["FAKE_MODE"] = "auth"
        r = ra.probe(engine, exe, "gpt-6.1-terra" if engine == "codex" else None)
        assert r["status"] == "auth" and ("refreshed" in r["detail"] or "Invalid API key" in r["detail"]), r
        os.environ["FAKE_MODE"] = "limit"
        assert ra.probe(engine, exe)["status"] == "transient"
        os.environ["FAKE_MODE"] = "timeout"
        r = ra.probe(engine, exe, timeout=2)
        assert r["status"] == "transient" and "timed out" in r["detail"], r
        os.environ["FAKE_MODE"] = "ok"
        n = _count(d)
        assert ra.probe(engine, exe)["status"] == "ok" and _count(d) == n + 1
        r = ra.probe(engine, exe)                       # within 10 minutes: no second call
        assert r["status"] == "ok" and r["cached"] and _count(d) == n + 1, r
    a = ra.probe_argv("codex", "codex", "gpt-6.1-terra")
    assert a[:4] == ["codex", "-a", "never", "exec"] and 'model_reasoning_effort="low"' in a and "read-only" in a, a
    a = ra.probe_argv("claude", "claude")
    assert "haiku" in a and a[a.index("--tools") + 1] == "" and "--max-turns" in a, a


def _doctor_run(engine, mode, timeout=None):
    doc = _load("doctor_ra_" + engine + mode, "scripts/doctor.py")
    d = tempfile.mkdtemp(prefix="reader_auth_doc_")
    os.environ.update(FAKE_COUNT=str(Path(d) / "count"), FAKE_MODE=mode)
    Path(ra.cache_file()).unlink(missing_ok=True)
    exe = _fake(d, engine)
    if timeout:
        os.environ["READER_AUTH_PROBE_TIMEOUT"] = str(timeout)
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            good = doc.check_login_live(argparse.Namespace(skip_network=False), engine, exe)
    finally:
        os.environ.pop("READER_AUTH_PROBE_TIMEOUT", None)
    return doc, good, buf.getvalue()


def test_doctor_blocker_vs_warning():
    doc, good, out = _doctor_run("codex", "auth")
    assert not good and doc.FAILS and not doc.CLI["ok"], out
    assert "FAILED" in out and "codex logout && codex login" in out and "--device-auth" in out, out
    doc, good, out = _doctor_run("claude", "auth")
    assert not good and doc.FAILS and "claude /login" in out and "claude setup-token" in out, out
    doc, good, out = _doctor_run("codex", "limit")
    assert good and not doc.FAILS and doc.WARNS and out.startswith("WARN"), out
    doc, good, out = _doctor_run("codex", "ok")
    assert good and not doc.FAILS and not doc.WARNS and "answered a test call" in out, out
    # --skip-network (and DOCTOR_AUTH_PROBE=0) makes no call
    doc = _load("doctor_ra_skip", "scripts/doctor.py")
    assert doc.check_login_live(argparse.Namespace(skip_network=True), "codex", "/nonexistent/codex")
    # the agents' rule says what to do on LOGIN EXPIRED
    assert "LOGIN EXPIRED" in doc.AGENT_RULE and "codex logout && codex login" in doc.AGENT_RULE


# ---------------------------------------------------------------- the reader
def _tcs():
    return _load("test_codex_single_ra", "scripts/tests/test_codex_single.py")


AUTH_CODEX = r'''#!/usr/bin/env python3
import json, os, sys
open(os.environ["FAKE_LOG"], "a").write(json.dumps({"argv": sys.argv[1:]}) + "\n")
print(json.dumps({"type": "thread.started", "thread_id": "t"}))
sys.stderr.write("ERROR: Your access token could not be refreshed because your refresh token was already used. "
                 "Please log out and sign in again.\n")
sys.exit(1)
'''


def test_codex_auth_error_not_retried_releases_and_stops():
    tcs = _tcs()
    k = tcs.Kit([{"how": "file", "text": tcs.GOOD}])
    k.fake.write_text(AUTH_CODEX)
    sr.health_file().unlink(missing_ok=True)
    ra.clear_marker()
    os.environ["LANES_RESTART_CMD"] = 'python3 scripts/lanes.py --who "Tester" --engine codex --lanes 40'
    try:
        r = sr.codex_call("prompt", [], cmd=str(k.fake))
        assert not r["ok"] and r["auth"] and "refreshed" in r["error"], r
        assert len(k.calls()) == 1, "a login failure must not be retried"
        k.log.unlink()
        buf = io.StringIO()
        with redirect_stdout(buf):
            fl = tcs._lane(k, [tcs.TID, tcs.TID, tcs.TID, tcs.TID])
        out = buf.getvalue()
        # one call, no agent fallback, no finish, the claims released, the lane stops (no second `next`)
        assert len(k.calls()) == 1, k.calls()
        assert fl == ["feeder next --who", "feeder release-left --who"], fl
        assert not sr.health_file().exists(), "a login failure counted toward the agent-lane fallback"
        m = ra.expired_since(time.time() - 60)
        assert m and m["engine"] == "codex" and "refreshed" in m["error"], m
        assert ("LOGIN EXPIRED: run `codex logout && codex login`" in out and
                'start again with: python3 scripts/lanes.py --who "Tester" --engine codex --lanes 40' in out), out
    finally:
        k.close()
        ra.clear_marker()
        os.environ.pop("LANES_RESTART_CMD", None)


def test_health_ignores_login_failures():
    lanes = _load("lanes_ra", "scripts/lanes.py")
    f = sr.health_file()
    f.unlink(missing_ok=True)
    try:
        for _ in range(5):
            assert not sr.record_health(True, CODEX_AUTH[0])
        assert not f.exists() or not json.loads(f.read_text()).get("disabled_at")
        # a health file written by older code from login failures does not switch to agent lanes
        f.write_text(json.dumps({"fails": 3, "disabled_at": time.time(), "last_error": CODEX_AUTH[0]}))
        assert lanes.single_disabled() is None
        f.write_text(json.dumps({"fails": 3, "disabled_at": time.time(), "last_error": "codex exited 2: bad flag"}))
        assert lanes.single_disabled()
    finally:
        f.unlink(missing_ok=True)


AUTH_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
open(os.environ["FAKE_COUNT"], "a").write("x\n")
sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init"}))
print(json.dumps({"type": "result", "is_error": True, "result": "Invalid API key · Please run /login"}))
sys.exit(1)
'''


def test_claude_single_call_auth_not_retried():
    d = tempfile.mkdtemp(prefix="reader_auth_cl_")
    p = Path(d) / "claude"
    p.write_text(AUTH_CLAUDE)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    os.environ["FAKE_COUNT"] = str(Path(d) / "count")
    r = sr.single_call([{"type": "text", "text": "x"}], cmd=str(p))
    assert r["auth"] and not r["ok"] and "Please run /login" in r["error"], r
    assert _count(d) == 1, "a login failure must not be retried"
    r = sr._stream("", "Error: Not logged in · Please run /login\n")      # no result event: the stderr says why
    assert r["auth"] and "Not logged in" in r["error"], r
    r = sr._stream(json.dumps({"type": "result", "is_error": False, "result": "please sign in again"}))
    assert not r["auth"] and r["ok"], "a reply's text is never a login failure"


# ---------------------------------------------------------------- the feeder's release
def _feeder_with_fake_queue(fail_times=0):
    fd = _load("feeder_ra%d" % fail_times, "scripts/markets/feeder.py")
    calls = []

    def q(*args, timeout=600):
        calls.append(args)
        if args[0] == "release" and len([c for c in calls if c[0] == "release"]) <= fail_times:
            return subprocess.CompletedProcess(args, 1, "", "Release push failed; retry in a minute.")
        return subprocess.CompletedProcess(args, 0, "RELEASED", "")
    fd.q = q
    fd.time.sleep = lambda s: None
    return fd, calls


def _state(fd, who, **kw):
    d = fd.sdir(who)
    s = {"ready": [{"task_id": "A"}], "handed": {"B": {"task_id": "B", "at": "2026-12-09T10:00:00"}},
         "unreleased": [{"task_id": "C"}], "finished": [], "empty_done": 0, "pid": 999999999, "done": False}
    s.update(kw)
    fd.save(d, s)
    return d


def test_release_left():
    os.environ["MARKET_FEED_DIR"] = tempfile.mkdtemp(prefix="reader_auth_feed_")
    try:
        fd, calls = _feeder_with_fake_queue()
        d = _state(fd, "Rel Tester")
        n, left = fd.release_left("Rel Tester", "codex login expired")
        rel = [c for c in calls if c[0] == "release"]
        assert n == 3 and not left and len(rel) == 1, (n, left, calls)
        assert set(rel[0][rel[0].index("--id") + 1:rel[0].index("--notes")]) == {"A", "B", "C"}, rel
        s = fd.load(d)
        assert not s["ready"] and not s["handed"] and not s["unreleased"] and s["stopping"] and (d / "STOP").exists()
        # every attempt fails: kept as unreleased, and a new run reads them (still claimed by this person)
        fd, calls = _feeder_with_fake_queue(fail_times=99)
        d = _state(fd, "Rel Tester 2")
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                fd.cmd_release_left(argparse.Namespace(who="Rel Tester 2", why="x", tries=2))
                raise AssertionError("no exit code on a failed release")
            except SystemExit as e:
                assert e.code == 3
        assert "NOT RELEASED 3" in buf.getvalue() and "48 hours" in buf.getvalue(), buf.getvalue()
        assert {it["task_id"] for it in fd.load(d)["unreleased"]} == {"A", "B", "C"}
        # `stop` with no feeder process running (it crashed or was killed): released at once
        fd, calls = _feeder_with_fake_queue()
        d = _state(fd, "Rel Tester 3")
        buf = io.StringIO()
        with redirect_stdout(buf):
            fd.cmd_stop(argparse.Namespace(who="Rel Tester 3"))
        assert "released 3" in buf.getvalue() and [c for c in calls if c[0] == "release"], buf.getvalue()
        # an id no longer claimed by this person ("Nothing released") is not retried as a failure
        fd2 = _load("feeder_ra_nr", "scripts/markets/feeder.py")
        fd2.q = lambda *a, **k: subprocess.CompletedProcess(a, 1, "SKIPPED B (not claimed): nothing to release.\n",
                                                             "Nothing released: B (not claimed).")
        assert fd2.release_many("x", [{"task_id": "B"}], "n", tries=1) == []
    finally:
        os.environ.pop("MARKET_FEED_DIR")


# ---------------------------------------------------------------- lane logs
def test_log_auth_error():
    d = Path(tempfile.mkdtemp(prefix="reader_auth_log_"))
    f = d / "claude-01.log"
    f.write_text("\n".join([
        json.dumps({"type": "user", "message": {"content": [{"type": "tool_result",
                                                             "content": "Please log out and sign in again. 401"}]}}),
        json.dumps({"type": "result", "is_error": False, "result": "done"})]) + "\n")
    assert ra.log_auth_error(f) is None
    f.write_text(json.dumps({"type": "result", "is_error": True, "result": "Invalid API key · Please run /login"}) + "\n")
    assert "Invalid API key" in ra.log_auth_error(f)
    f.write_text(json.dumps({"type": "turn.failed", "error": {"message": CODEX_AUTH[0]}}) + "\n")
    assert "refreshed" in ra.log_auth_error(f)
    f.write_text("ERROR: " + CODEX_AUTH[1] + "\n")
    assert ra.log_auth_error(f)
    f.write_text(json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}) + "\n")
    assert ra.log_auth_error(f) is None


LANE_AUTH = r'''#!/usr/bin/env python3
import json, os
open(os.environ["EVENTS"], "a").write("lane-start\n")
print(json.dumps({"type": "system", "subtype": "init"}))
print(json.dumps({"type": "result", "is_error": True, "result": "Invalid API key · Please run /login"}))
'''


def test_lanes_stops_and_releases_on_login_failure():
    """lanes.py: an agent lane whose CLI login failed -> no more lanes, the claims released (release-left), the
    LOGIN EXPIRED line with the exact command, exit code 10; no health fallback, no waiting for work"""
    caps = _load("test_lanes_caps_ra", "scripts/tests/test_lanes_caps.py")
    t = Path(tempfile.mkdtemp(prefix="reader_auth_lanes_"))
    env, _ = caps.setup(t)
    reader = t / "claude"
    reader.write_text(LANE_AUTH)
    reader.chmod(0o755)
    caps.meters(t / "meters.json", 10, 10)
    r = subprocess.run([sys.executable, str(ROOT / "scripts/lanes.py"), "--who", "Auth Test", "--engine", "claude",
                        "--reader", "lean", "--pin", "--lanes", "2", "--auto", "--cmd", str(reader)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=240)
    out = r.stdout + r.stderr
    ev = caps.events(t)
    assert r.returncode == 10, out
    assert "feeder-release-left" in ev and ev.count("lane-start") <= 2, ev
    assert "LOGIN EXPIRED: run `claude /login`" in out and "start again with: python3 scripts/lanes.py --who " \
        "'Auth Test' --engine claude" in out, out
    assert "queue cleanup: done" in out and "no market_local work open" not in out, out


def test_expired_line_and_restart_command():
    line = ra.expired_line("codex", 'python3 scripts/lanes.py --who "Jane Doe" --engine codex')
    assert line.startswith("LOGIN EXPIRED: run `codex logout && codex login`") and line.endswith(
        'start again with: python3 scripts/lanes.py --who "Jane Doe" --engine codex'), line
    cmd = ra.restart_command([str(ROOT / "scripts" / "lanes.py"), "--who", "Jane Doe", "--engine", "codex"])
    if os.name != "nt":
        assert cmd == "python3 scripts/lanes.py --who 'Jane Doe' --engine codex", cmd


if __name__ == "__main__":
    fails = 0
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", n)
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print("FAIL", n, repr(e))
    sys.exit(1 if fails else 0)
