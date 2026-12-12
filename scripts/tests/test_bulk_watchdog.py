"""Tests of the stall watchdog in scripts/markets/bulk_images.py, the hard step limit in scripts/markets/loc_prep.py and
the rate cap of scripts/loc_rate.py (LOC_RATE_<SERVICE>_PER_MIN). No network, a few seconds.

  python3 scripts/tests/test_bulk_watchdog.py      # or: python3 -m pytest scripts/tests/test_bulk_watchdog.py
"""
import os, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "scripts"))   # appended: scripts/queue.py must not shadow the stdlib
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import loc_rate  # noqa: E402


def run_child(code, env_extra, timeout=60):
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, **env_extra)
        prog = textwrap.dedent(f"""
            import sys, time
            from pathlib import Path
            sys.path.insert(0, {str(ROOT / 'scripts' / 'markets')!r})
            import bulk_images as B
            B.WORK = Path({td!r}); B.IMG = B.WORK / "images"
            """) + textwrap.dedent(code)
        r = subprocess.run([sys.executable, "-c", prog], env=env, capture_output=True, text=True, timeout=timeout)
        log = (Path(td) / "images_log.txt").read_text() if (Path(td) / "images_log.txt").exists() else ""
        return r, log


def test_stalled_logic():
    import bulk_images as B
    old = B.STALL_S
    try:
        B.STALL_S = 60.0
        B._beat[:] = [1000.0, 0.0]
        assert not B.stalled(1059.0)
        assert B.stalled(1061.0)
        B._beat[1] = 2000.0           # a known quiet phase (upload, back-off) until t=2000
        assert not B.stalled(2059.0)
        assert B.stalled(2061.0)
        B.STALL_S = 0.0               # BULK_STALL_MIN=0: never
        assert not B.stalled(10 ** 9)
    finally:
        B.STALL_S = old
        B._beat[:] = [time.time(), 0.0]


def test_hung_process_exits_70_with_stacks():
    t0 = time.time()
    r, log = run_child("""
        B.start_watchdog()
        B.log("start: a shard that will hang")
        def stuck_in_here():
            time.sleep(120)
        stuck_in_here()
        """, {"BULK_STALL_MIN": "0.03"})          # 1.8 s
    assert r.returncode == 70, (r.returncode, r.stderr[-2000:])
    assert time.time() - t0 < 30
    assert "STALLED" in log, log
    assert "stuck_in_here" in log, log            # the stack of the hung thread is in the log


def test_progress_keeps_it_alive_and_quiet_phase_is_allowed():
    r, log = run_child("""
        B.start_watchdog()
        for _ in range(8):                         # 4 s of steady progress, longer than the 1.8 s limit
            time.sleep(0.5); B.alive()
        B.quiet_for(3)                             # an allowed quiet phase (e.g. an upload) of 3 s + the limit
        time.sleep(3.5)
        print("finished")
        """, {"BULK_STALL_MIN": "0.03"})
    assert r.returncode == 0, (r.returncode, r.stderr[-2000:], log)
    assert "finished" in r.stdout and "STALLED" not in log


def test_watchdog_off():
    r, log = run_child("""
        B.start_watchdog()
        time.sleep(2.5)
        print("finished")
        """, {"BULK_STALL_MIN": "0"})
    assert r.returncode == 0 and "finished" in r.stdout


def test_loc_rate_cap_only_lowers():
    saved = {k: os.environ.pop(k, None) for k in ("LOC_RATE_STORAGE_PER_MIN", "LOC_RATE_IMAGE_PER_MIN")}
    try:
        assert loc_rate.gap("storage") == loc_rate.GAP["storage"]
        os.environ["LOC_RATE_STORAGE_PER_MIN"] = "30"
        assert abs(loc_rate.gap("storage") - 2.0) < 1e-9
        assert loc_rate.gap("image") == loc_rate.GAP["image"]        # per service
        os.environ["LOC_RATE_STORAGE_PER_MIN"] = "600"                 # cannot raise past 120 a minute
        assert loc_rate.gap("storage") == loc_rate.GAP["storage"]
        for bad in ("", "x", "0", "-5"):
            os.environ["LOC_RATE_STORAGE_PER_MIN"] = bad
            assert loc_rate.gap("storage") == loc_rate.GAP["storage"]
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_loc_prep_images_step_has_a_hard_limit():
    src = (ROOT / "scripts" / "markets" / "loc_prep.py").read_text()
    i = src.index("def run_images(")
    body = src[i:src.index("def step(", i)]
    assert "timeout=limit" in body and "TimeoutExpired" in body
    wf = (ROOT / ".github" / "workflows" / "loc_prep.yml").read_text()
    img = wf[wf.index("\n  images:"):wf.index("\n  keepalive:")]
    assert "LOC_RATE_STORAGE_PER_MIN: ${{ vars.LOC_PREP_IMAGES_PER_MIN || '30' }}" in img


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")
