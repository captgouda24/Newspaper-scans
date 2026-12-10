"""Tests of the setup problems a collaborator hit in Codex Cloud (2026-12-10): a filesystem with 524,288 inodes, a
queue clone that died half-way with 4.3 GB free, a doctor that crashed on "No usable temporary directory found", and
Codex Cloud not recognised. No network; a few seconds.

  python3 scripts/tests/test_setup_inodes.py

1. doctor check_inodes: with no queue folder yet, too few free inodes is a BLOCKER that names inodes; enough for a
   sparse folder is ok (and says it will be sparse); QUEUE_FULL_CHECKOUT=1 with room for sparse but not full is a
   blocker that says to unset it; an existing full folder with few inodes left is made sparse (queue.py sparse); a
   half-made folder is announced for re-cloning; a filesystem without an inode count is skipped.
2. doctor check_queue: a sync that failed for lack of inodes (or bytes) is a FAILED line saying OUT OF INODES (OUT OF
   DISK SPACE) and what to do, not the raw git error.
3. reader_auth.probe with no usable temporary folder returns status "env" instead of raising; the doctor turns it
   into a FAILED line (NOT READY), and check_tempdir fails cleanly.
4. queue.codex_cloud(): the current Codex Cloud layout (/workspace/<repo> + /home/agent) counts; the old markers
   still count; Gitpod (/workspace + /home/gitpod), Codespaces (/workspaces) and a Claude Code session do not.
"""
import contextlib, importlib.util, io, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["DOCTOR_FAST"] = "1"
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NEWSPAPER_HOST", "QUEUE_FULL_CHECKOUT"):
    os.environ.pop(k, None)


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fresh_doctor(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    d = load(f"doctor_inodes_{len(sys.modules)}", "scripts/doctor.py")
    q = d.load_queue()
    return d, q


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a)
    return r, buf.getvalue()


def test_check_inodes(tmp):
    d, q = fresh_doctor(tmp / "none" / ".newspaper-queue")
    q.free_inodes = lambda p: 20_000
    r, out = quiet(d.check_inodes, q)
    assert r is False and "FAILED" in out and "inodes" in out and "NUMBER of files" in out, out
    d, q = fresh_doctor(tmp / "none" / ".newspaper-queue")
    q.free_inodes = lambda p: 524_288 - 100_000
    r, out = quiet(d.check_inodes, q)
    assert r is True and "sparse" in out and not d.FAILS, out
    os.environ["QUEUE_FULL_CHECKOUT"] = "1"
    try:
        d, q = fresh_doctor(tmp / "none" / ".newspaper-queue")
        q.free_inodes = lambda p: 524_288 - 100_000
        r, out = quiet(d.check_inodes, q)
        assert r is False and "FULL queue folder" in out and "unset QUEUE_FULL_CHECKOUT" in out, out
    finally:
        os.environ.pop("QUEUE_FULL_CHECKOUT")
    d, q = fresh_doctor(tmp / "none" / ".newspaper-queue")
    q.free_inodes = lambda p: None
    r, out = quiet(d.check_inodes, q)
    assert r is True and out == "", out
    # an existing full folder, few inodes left: made sparse in place
    bare = tmp / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    seed = tmp / "seed"
    subprocess.run(["git", "clone", "-q", str(bare), str(seed)], check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-q", "-b", "queue-state"], cwd=seed, check=True)
    for i in range(50):
        (seed / "done").mkdir(exist_ok=True)
        (seed / "done" / f"T{i}.json").write_text("{}")
    (seed / "STATUS.md").write_text("s\n")
    subprocess.run(["git", "add", "-A"], cwd=seed, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "s"], cwd=seed, check=True)
    subprocess.run(["git", "push", "-q", "origin", "queue-state"], cwd=seed, check=True, capture_output=True)
    wt = tmp / "full"
    subprocess.run(["git", "clone", "-q", "--branch", "queue-state", str(bare), str(wt)], check=True, capture_output=True)
    os.environ["QUEUE_REPO_URL"] = str(bare)
    d, q = fresh_doctor(wt)
    q.free_inodes = lambda p: 90_000
    r, out = quiet(d.check_inodes, q)
    assert r is True and "made sparse" in out, out
    assert not (wt / "done").exists() and (wt / "STATUS.md").exists()
    assert subprocess.run(["git", "config", "core.sparseCheckout"], cwd=wt, capture_output=True,
                          text=True).stdout.strip() == "true"
    d, q = fresh_doctor(wt)
    q.free_inodes = lambda p: 90_000
    r, out = quiet(d.check_inodes, q)
    assert r is True and "queue folder is sparse" in out, out
    # a half-made folder (no index): announced, not a blocker
    half = tmp / "half"
    subprocess.run(["git", "clone", "-q", "--no-checkout", "--branch", "queue-state", str(bare), str(half)], check=True,
                   capture_output=True)
    d, q = fresh_doctor(half)
    q.free_inodes = lambda p: 3_000
    r, out = quiet(d.check_inodes, q)
    assert r is True and "never finished" in out, out
    print("ok   doctor check_inodes: blocker naming inodes, sparse by default, full folder made sparse when tight")


def test_check_queue_space_messages(tmp):
    d, q = fresh_doctor(tmp / "q2" / ".newspaper-queue")
    out_inodes = ("FAILED  " + q.space_advice("inodes", tmp / "q2" / ".newspaper-queue")).replace("\n", " ")
    d.run = lambda *a, **k: (11, out_inodes)
    q.push_permission = lambda *a, **k: (True, "")

    class A:
        who = "Jane Roe"
    r, out = quiet(d.check_queue, q, A())
    assert r is False and "FAILED  OUT OF INODES" in out and "delete the partial folder" in out, out
    d, q = fresh_doctor(tmp / "q3" / ".newspaper-queue")
    d.run = lambda *a, **k: (128, "error: unable to write file done/x.json: No space left on device\nfatal: x")
    q.free_inodes = lambda p: 0
    r, out = quiet(d.check_queue, q, A())
    assert r is False and "OUT OF INODES" in out, out
    d, q = fresh_doctor(tmp / "q4" / ".newspaper-queue")
    d.run = lambda *a, **k: (128, "error: unable to write file done/x.json: No space left on device\nfatal: x")
    q.free_inodes = lambda p: 400_000
    r, out = quiet(d.check_queue, q, A())
    assert r is False and "OUT OF DISK SPACE" in out, out
    print("ok   doctor check_queue: a clone that ran out of inodes / disk says which, and what to do")


def test_tempdir(tmp):
    ra = load("reader_auth_inodes", "scripts/markets/reader_auth.py")
    real = ra.tempfile.mkdtemp

    def boom(*a, **k):
        raise FileNotFoundError(2, "No usable temporary directory found in ['/tmp', '/var/tmp', '/usr/tmp']")
    ra.tempfile.mkdtemp = boom
    try:
        r = ra.probe("claude", "/bin/true", use_cache=False)
        assert r["status"] == "env" and "temporary" in r["detail"], r
        d, q = fresh_doctor(tmp / "q5" / ".newspaper-queue")
        d.load_reader_auth = lambda: ra

        class A:
            skip_network = False
        os.environ.pop("DOCTOR_AUTH_PROBE", None)
        r2, out = quiet(d.check_login_live, A(), "claude", "/bin/true")
        assert r2 is False and "FAILED" in out and "temporary" in out and d.FAILS, out
        d.tempfile_real = real
        import tempfile as tf
        tf.mkdtemp = boom
        try:
            r3, out = quiet(d.check_tempdir)
        finally:
            tf.mkdtemp = real
        assert r3 is False and "no usable temporary folder" in out and "inodes" in out, out
    finally:
        ra.tempfile.mkdtemp = real
    print("ok   no usable temporary folder: reader_auth returns 'env', the doctor says NOT READY with the reason")


def test_codex_cloud():
    q = load("q_codex_layout", "scripts/queue.py")
    assert q._codex_cloud_layout("/workspace/Newspaper-scans", "/home/agent")
    assert not q._codex_cloud_layout("/workspace/Newspaper-scans", "/home/gitpod")      # Gitpod
    assert not q._codex_cloud_layout("/workspaces/Newspaper-scans", "/home/codespace")  # Codespaces
    assert not q._codex_cloud_layout("/workspaces/Newspaper-scans", "/home/agent")
    assert not q._codex_cloud_layout("/home/agent/Newspaper-scans", "/home/agent")  # example: a checkout under home
    assert not q._codex_cloud_layout("/workspace/a/Newspaper-scans", "/home/agent")
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("CODEX_ENV_")}
    try:
        q._codex_cloud_layout = lambda root=None, home=None: True
        q.CODEX_CLOUD_FILES = ()
        assert q.codex_cloud()
        os.environ["CLAUDECODE"] = "1"
        assert not q.codex_cloud()                       # a Claude Code session never counts
        os.environ.pop("CLAUDECODE")
        os.environ["NEWSPAPER_HOST"] = "local"
        assert not q.codex_cloud()
        os.environ.pop("NEWSPAPER_HOST")
        q._codex_cloud_layout = lambda root=None, home=None: False
        assert not q.codex_cloud()
        os.environ["CODEX_ENV_PYTHON_VERSION"] = "3.12"   # the old marker still counts
        assert q.codex_cloud()
        os.environ.pop("CODEX_ENV_PYTHON_VERSION")
    finally:
        os.environ.update(saved)
    assert not load("q_codex_here", "scripts/queue.py")._codex_cloud_layout()   # this machine is not Codex Cloud
    print("ok   codex_cloud(): /workspace/<repo> + /home/agent counts; old markers still count; look-alikes do not")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        test_check_inodes(tmp)
        test_check_queue_space_messages(tmp)
        test_tempdir(tmp)
        test_codex_cloud()
    print("all setup/inode tests passed")


if __name__ == "__main__":
    main()
