"""Tests for scripts/portal/stage_new.sh (staging of new portal shards for the reading queue at the end of a scrape job)
and its call from scripts/nebraska/unl_gha.sh. A fake reading_stage.py records its arguments; nothing touches HF.
  python3 scripts/tests/test_portal_stage_new.py"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SH = os.path.join(ROOT, "scripts", "portal", "stage_new.sh")
FAKE = """import json, sys, os, time
open(os.environ["STAGE_TEST_OUT"], "a").write(json.dumps(sys.argv[1:]) + "\\n")
if os.environ.get("STAGE_TEST_SLEEP"):
    time.sleep(float(os.environ["STAGE_TEST_SLEEP"]))
sys.exit(int(os.environ.get("STAGE_TEST_RC", "0")))
"""


def run(args, **env):
    with tempfile.TemporaryDirectory() as td:
        code = os.path.join(td, "code")
        os.makedirs(os.path.join(code, "scripts", "portal"))
        open(os.path.join(code, "scripts", "portal", "reading_stage.py"), "w").write(FAKE)
        out = os.path.join(td, "calls.jsonl")
        e = {**os.environ, "STAGE_CODE_DIR": code, "STAGE_TEST_OUT": out, **env}
        r = subprocess.run(["bash", SH, *args], capture_output=True, text=True, env=e, timeout=60)
        calls = [json.loads(l) for l in open(out)] if os.path.exists(out) else []
        return r, calls


def test_stages_new_shards_only():
    r, calls = run(["900", "unl", "adv"])
    assert r.returncode == 0, r.stderr
    assert len(calls) == 1
    a = calls[0]
    assert a[:5] == ["stage", "--sites", "unl", "adv", "--upload"], a
    assert "--force" not in a                 # only shards not staged yet
    assert "--work" in a


def test_never_fails_the_job():
    r, calls = run(["900", "adv"], STAGE_TEST_RC="3")
    assert r.returncode == 0 and len(calls) == 1
    assert "exited 3" in r.stdout


def test_minimum_budget_runs():
    r, calls = run(["120", "adv"])
    assert r.returncode == 0 and len(calls) == 1


def test_skips():
    for args, env in ((["100", "adv"], {}), (["-50", "adv"], {}), (["abc", "adv"], {}),
                      (["900"], {}), (["900", "adv"], {"STAGE_PORTAL": "0"})):
        r, calls = run(args, **env)
        assert r.returncode == 0, (args, r.stderr)
        assert calls == [], (args, calls)
        assert "skipped" in r.stdout, (args, r.stdout)


def test_timeout_kills_and_exits_0():
    # bash `timeout` with a budget of >= 120 s is too slow for a test; check the timeout path with a stub `timeout`
    with tempfile.TemporaryDirectory() as td:
        stub = os.path.join(td, "timeout")
        open(stub, "w").write("#!/bin/bash\nexit 124\n")
        os.chmod(stub, 0o755)
        r, calls = run(["600", "adv"], PATH=td + os.pathsep + os.environ["PATH"])
        assert r.returncode == 0 and calls == []
        assert "budget of 600s used up" in r.stdout


def test_unl_gha_calls_staging_and_keeps_rc():
    p = os.path.join(ROOT, "scripts", "nebraska", "unl_gha.sh")
    if not os.path.exists(p):           # main has no UNL job script (branch claude/nebraska-sources)
        print("skip test_unl_gha_calls_staging_and_keeps_rc: scripts/nebraska/unl_gha.sh is on "
              "claude/nebraska-sources only")
        return
    s = open(p).read()
    assert "exec python3" not in s                       # the scrape no longer replaces the shell
    i, j = s.index("unl_scrape.py fetch"), s.index("scripts/portal/stage_new.sh")
    assert i < j and "rc=$?" in s[i:j]
    assert s.rstrip().endswith("exit $rc")               # 75 (refused) still reaches the workflow


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            print("ok", k)
