"""Tests of the Pillow guard (2026-12-10): on one volunteer's machines Pillow was not installed, so the Haiku page
screen failed on every page ("No module named 'PIL'") for a day; the feeder went on, closing issues the OCR alone
found empty as EMPTY and sending the rest to readers unscreened (~16,000 issues). Now:
1. haiku_screen tells a local import error (fails every page, every issue) from a passing failure, and broken_here()
   says so, with the fix `pip install pillow`;
2. the feeder claims nothing on such a machine, and an issue whose screen failed with a local import error is
   released: never finished as empty, never handed to a reader; the feeder stops (exit 9, which lanes.py does not
   restart);
3. lanes.py exits with the message before claiming anything;
4. the doctor makes a missing Pillow a BLOCKER (after trying to install it itself unless --no-fix), and a self-test
   that fails with a local import error is a blocker too (other self-test failures stay warnings).
No network, no model calls, a few seconds.

  python3 scripts/tests/test_pillow_guard.py      # or: python3 -m pytest scripts/tests/test_pillow_guard.py
"""
import argparse, contextlib, importlib.util, json, os, stat, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="pilguard-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
os.environ["MARKET_AUTO_CALIBRATE"] = "0"     # never a real calibration run (it would push to the queue)
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import feeder  # noqa: E402
import haiku_screen  # noqa: E402

PIL_ERR = "ModuleNotFoundError: No module named 'PIL'"


class _NoPIL:
    """a meta-path finder that makes `import PIL` fail as it does where Pillow is not installed"""
    def find_spec(self, name, path=None, target=None):
        if name == "PIL" or name.startswith("PIL."):
            raise ModuleNotFoundError("No module named 'PIL'", name="PIL")
        return None


@contextlib.contextmanager
def no_pillow():
    saved = {k: v for k, v in sys.modules.items() if k == "PIL" or k.startswith("PIL.")}
    for k in saved:
        del sys.modules[k]
    f = _NoPIL()
    sys.meta_path.insert(0, f)
    try:
        yield
    finally:
        sys.meta_path.remove(f)
        sys.modules.update(saved)


@contextlib.contextmanager
def fake_claude_on_path():
    d = tempfile.mkdtemp(prefix="fakebin-", dir=_TMP)
    p = Path(d) / "claude"
    p.write_text("#!/bin/sh\nexit 0\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    old, oldenv = os.environ["PATH"], os.environ.get("MARKET_HAIKU_SCREEN")
    os.environ["PATH"] = d + os.pathsep + old
    os.environ.pop("MARKET_HAIKU_SCREEN", None)
    try:
        yield
    finally:
        os.environ["PATH"] = old
        if oldenv is not None:
            os.environ["MARKET_HAIKU_SCREEN"] = oldenv


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------ 1. haiku_screen
def test_local_failure_classes():
    assert haiku_screen.local_failure(PIL_ERR)
    assert haiku_screen.local_failure("ImportError: cannot import name 'ImageDraw' from 'PIL'")
    assert haiku_screen.local_failure(PIL_ERR + " (and 2 other)")
    for passing in (None, "", "timeout: no answer from `claude --model haiku` in 240 s",
                    "page image not fetched (Hugging Face and loc.gov)", "claude exited 1 without a result: boom",
                    "no reason recorded (an older screen)"):
        assert not haiku_screen.local_failure(passing), passing


def test_pillow_problem_and_broken_here():
    assert haiku_screen.pillow_problem() is None          # Pillow is installed where the tests run
    with fake_claude_on_path():
        assert haiku_screen.broken_here() is None
        with no_pillow():
            why = haiku_screen.pillow_problem()
            assert why and "No module named 'PIL'" in why, why
            msg = haiku_screen.broken_here()
            assert msg.startswith("HAIKU SCREEN BROKEN HERE") and "`pip install pillow`" in msg, msg
            os.environ["MARKET_HAIKU_SCREEN"] = "0"       # the screen is off: nothing is broken
            try:
                assert haiku_screen.broken_here() is None
            finally:
                del os.environ["MARKET_HAIKU_SCREEN"]
    assert haiku_screen.pillow_problem() is None          # restored


def test_screen_issue_without_pillow_records_the_import_error():
    W = tempfile.mkdtemp(dir=_TMP)
    P = os.path.join(W, "params.json")
    json.dump({"pages": [{"page_seq": s, "page_id": f"p{s}"} for s in (1, 2)]}, open(P, "w"))
    with no_pillow():
        scr = haiku_screen.screen_issue(P, W)
        ok, why = haiku_screen.self_test(exe="/bin/false")
    assert not ok and "`pip install pillow`" in why and "No module named 'PIL'" in why, why
    assert set(scr["errors"].values()) == {PIL_ERR}, scr
    hs = haiku_screen.merge({"regions": [], "pages_without_ocr": []}, scr,
                            {"pages": [{"page_seq": s, "page_id": f"p{s}"} for s in (1, 2)]})["haiku_screen"]
    assert hs["failed"] == [1, 2] and hs["fail_reason"] == PIL_ERR
    assert feeder.local_screen_failure(hs) == PIL_ERR


# ------------------------------------------------------------------ 2. the feeder
def test_local_screen_failure():
    assert feeder.local_screen_failure(None) is None
    assert feeder.local_screen_failure({"screened": [1, 2], "failed": []}) is None
    assert feeder.local_screen_failure({"screened": [], "failed": [1], "fail_reason": "timeout: no answer"}) is None
    assert feeder.local_screen_failure({"screened": [1], "failed": [2], "fail_reason": PIL_ERR}) == PIL_ERR


@contextlib.contextmanager
def patched(mod, **kw):
    old = {k: getattr(mod, k) for k in kw}
    for k, v in kw.items():
        setattr(mod, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(mod, k, v)


def _feed_dir():
    d = Path(tempfile.mkdtemp(dir=_TMP))
    feeder.save(d, {"ready": [], "handed": {}, "finished": [], "empty_done": 0, "width": 4})
    return d


def test_fill_claims_nothing_when_pillow_is_missing():
    d = _feed_dir()
    claims = []
    with patched(feeder, q=lambda *a, **k: claims.append(a)), \
            patched(haiku_screen, broken_here=lambda: "HAIKU SCREEN BROKEN HERE: no Pillow. Fix: `pip install pillow`"):
        assert feeder.fill("Tester", "", d, []) == -1
    assert not claims, claims
    s = feeder.load(d)
    assert "pip install pillow" in s["screen_broken"] and (d / "STOP").exists()
    assert "HAIKU SCREEN BROKEN HERE" in (d / "log.txt").read_text()


def test_fill_releases_issues_whose_screen_failed_locally():
    """an issue the OCR alone found empty and one with OCR regions, both screened with "No module named 'PIL'": neither
    is finished as empty nor made ready for a reader; both are released and the feeder stops"""
    d = _feed_dir()
    tasks = []
    for i, regions in enumerate(([], [{"page_seq": 1, "page_id": "p1", "box": [0, 0, 1, 1]}])):
        W = tempfile.mkdtemp(dir=_TMP)
        P = os.path.join(W, "params.json")
        json.dump({"pages": [{"page_seq": 1, "page_id": "p1", "batch": "b"}]}, open(P, "w"))
        tasks.append({"claimed": f"ML_sn0000000{i}_19000101e1", "params": {"params_file": P, "workdir": W}})
    rec = lambda tid, batch: {"pages": [{"page_seq": 1}], "regions": [] if tid.endswith("0_19000101e1") else
                              [{"page_seq": 1, "page_id": "p1", "box": [0, 0, 1, 1]}], "pages_without_ocr": []}

    def screen(tid, reg, P, W):
        return {**reg, "haiku_screen": {"screened": [], "failed": [1], "fail_reason": PIL_ERR, "cost_usd": 0}}
    released, submitted = [], []
    claim_out = subprocess.CompletedProcess([], 0, json.dumps({"tasks": tasks}), "")
    ident = lambda tid, reg, *a: reg
    with patched(feeder, q=lambda *a, **k: claim_out, prefer_file=lambda d: None, bulk_record=rec,
                 page_filter=lambda tid, reg: reg, spot_filter=ident, distant_filter=ident, screen_filter=screen,
                 release_many=lambda who, items, why, **k: released.append((why, [i["task_id"] for i in items])) or [],
                 submit_empties=lambda who, d, new=(), **k: submitted.extend(new)), \
            patched(feeder.prefetch_zooms, prefetch=lambda P, W: []), \
            patched(haiku_screen, broken_here=lambda: None):
        feeder._SCREEN_RUN.update(fails=0, said=0.0)
        assert feeder.fill("Tester", "", d, []) == 2
    assert not submitted, submitted                                  # nothing closed as EMPTY
    s = feeder.load(d)
    assert s["ready"] == [], s["ready"]                              # nothing handed to a reader
    assert len(released) == 1 and sorted(released[0][1]) == sorted(t["claimed"] for t in tasks), released
    assert "local import error" in released[0][0]
    assert s.get("screen_broken") and (d / "STOP").exists()


def test_feeder_run_exits_9_after_a_broken_screen():
    """`run` returns after its stop; main() then exits EXIT_SCREEN_BROKEN (9: lanes.py does not restart it)"""
    assert feeder.EXIT_SCREEN_BROKEN == 9
    d = feeder.sdir("Pil Tester")
    d.mkdir(parents=True, exist_ok=True)
    feeder.save(d, {"ready": [], "handed": {}, "finished": [], "empty_done": 0, "width": 4, "screen_broken": "X: `pip install pillow`"})
    old = sys.argv
    sys.argv = ["feeder.py", "run", "--who", "Pil Tester", "--budget", "fixed", "--fixed-width", "2"]
    try:
        with patched(feeder, cmd_run=lambda a: feeder.save(d, {**feeder.load(d), "screen_broken": "X: `pip install pillow`"})):
            try:
                feeder.main()
                raise AssertionError("no exit")
            except SystemExit as e:
                assert e.code == 9, e.code
    finally:
        sys.argv = old


def test_solo_refuses_without_pillow():
    with patched(haiku_screen, broken_here=lambda: "HAIKU SCREEN BROKEN HERE: `pip install pillow`"), \
            patched(feeder, queue_mod=lambda: argparse.Namespace(model_gate=lambda who, typ: None)):
        try:
            feeder.cmd_solo(argparse.Namespace(who="Pil Tester"))
            raise AssertionError("no exit")
        except SystemExit as e:
            assert e.code == feeder.EXIT_SCREEN_BROKEN


# ------------------------------------------------------------------ 3. lanes.py
def test_lanes_exits_with_the_message():
    """lanes.py without Pillow: the message with `pip install pillow`, exit 11, no feeder started"""
    logs = tempfile.mkdtemp(dir=_TMP)
    shim = Path(tempfile.mkdtemp(dir=_TMP)) / "nopil.py"
    shim.write_text("import runpy, sys\n"
                    "class F:\n"
                    "    def find_spec(self, n, p=None, t=None):\n"
                    "        if n == 'PIL' or n.startswith('PIL.'): raise ModuleNotFoundError(\"No module named 'PIL'\", name='PIL')\n"
                    "sys.meta_path.insert(0, F())\n"
                    f"sys.argv = [{str(ROOT / 'scripts' / 'lanes.py')!r}] + sys.argv[1:]\n"
                    "runpy.run_path(sys.argv[0], run_name='__main__')\n")
    fake_feeder = Path(logs) / "fake_feeder.py"
    fake_feeder.write_text("import sys; open(sys.argv[0] + '.ran', 'w').write(' '.join(sys.argv)); sys.exit(0)\n")
    with fake_claude_on_path():
        env = dict(os.environ, LANES_LOG_DIR=logs, LANES_FEEDER=str(fake_feeder), QUEUE_NO_LIMITS="1")
        env.pop("LANES_SKIP_SCREEN_CHECK", None)
        r = subprocess.run([sys.executable, str(shim), "--who", "Pil Tester", "--engine", "claude", "--lanes", "1",
                            "--cmd", "claude", "--no-meter", "--max-issues", "1"],
                           capture_output=True, text=True, timeout=120, env=env, cwd=str(ROOT))
    out = r.stdout + r.stderr
    assert r.returncode == 11, (r.returncode, out[-2000:])
    assert "HAIKU SCREEN BROKEN HERE" in out and "`pip install pillow`" in out, out[-2000:]
    assert not (Path(str(fake_feeder) + ".ran")).exists()


# ------------------------------------------------------------------ 4. the doctor
def _doctor():
    doc = _load(f"doctor_pil_{len(os.listdir(_TMP))}", "scripts/doctor.py")
    doc.FAILS.clear(); doc.WARNS.clear()
    return doc


def test_doctor_missing_pillow_is_a_blocker():
    doc = _doctor()
    with fake_claude_on_path():
        doc.pillow_import_error = lambda py=None: PIL_ERR
        installs = []
        doc.install_pillow = lambda: installs.append(1) or (False, "error: externally-managed-environment")
        assert doc.check_pillow(argparse.Namespace(no_fix=False, skip_network=False)) is False
        assert installs == [1]                              # it tried to install it itself first
        assert doc.FAILS and "Pillow" in doc.FAILS[-1], doc.FAILS
        # --no-fix: no install attempt, still a blocker
        doc.FAILS.clear()
        assert doc.check_pillow(argparse.Namespace(no_fix=True, skip_network=False)) is False
        assert installs == [1] and doc.FAILS
        # the install works: ok, no blocker
        doc.FAILS.clear()
        doc.install_pillow = lambda: (True, "install --user pillow")
        assert doc.check_pillow(argparse.Namespace(no_fix=False, skip_network=False)) is True and not doc.FAILS
    # no claude CLI (the screen does not run here): nothing to check
    doc.FAILS.clear()
    old = os.environ["PATH"]
    os.environ["PATH"] = tempfile.mkdtemp(dir=_TMP)
    try:
        assert doc.check_pillow(argparse.Namespace(no_fix=False, skip_network=False)) is True and not doc.FAILS
    finally:
        os.environ["PATH"] = old


def test_doctor_blocker_says_pip_install_pillow(capsys=None):
    doc = _doctor()
    import io
    buf, old = io.StringIO(), sys.stdout
    sys.stdout = buf
    try:
        with fake_claude_on_path():
            doc.pillow_import_error = lambda py=None: PIL_ERR
            doc.check_pillow(argparse.Namespace(no_fix=True, skip_network=False))
    finally:
        sys.stdout = old
    line = [l for l in buf.getvalue().splitlines() if l.startswith("FAILED")][0]
    assert "`pip install pillow`" in line, line


def test_doctor_real_pillow_check_passes_here():
    doc = _doctor()
    assert doc.pillow_import_error() is None and doc.pillow_import_error(sys.executable) is None


def test_doctor_self_test_import_error_is_a_blocker():
    doc = _doctor()
    d = tempfile.mkdtemp(dir=_TMP)
    doc.ROOT = Path(d)
    (Path(d) / "scripts" / "markets").mkdir(parents=True)
    # a screen module whose self-test fails with a local import error, and one with a passing failure
    (Path(d) / "scripts" / "markets" / "haiku_screen.py").write_text(
        "def self_test(exe=None):\n    return False, \"cannot cut the page views: ModuleNotFoundError: No module named 'PIL'\"\n")
    os.symlink(ROOT / "scripts" / "markets" / "reader_auth.py", Path(d) / "scripts" / "markets" / "reader_auth.py")
    with fake_claude_on_path():
        doc.check_haiku_screen(argparse.Namespace(skip_network=False))
        assert doc.FAILS and "local import error" in doc.FAILS[-1] and not doc.WARNS, (doc.FAILS, doc.WARNS)
        doc.FAILS.clear()
        (Path(d) / "scripts" / "markets" / "haiku_screen.py").write_text(
            "def self_test(exe=None):\n    return False, 'timeout: no answer from `claude --model haiku` in 180 s'\n")
        doc.check_haiku_screen(argparse.Namespace(skip_network=False))
        assert not doc.FAILS and doc.WARNS, (doc.FAILS, doc.WARNS)


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if fails else 0)
