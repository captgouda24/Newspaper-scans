"""Tests of task types the main queue no longer hands out (queue.py NOT_OFFERED; owner, 2026-12-11: the Dun Reference
Books are read by a collaborator with local OCR models on GPUs, not in the main workflow). On a small fake queue
worktree, no network.

  python3 scripts/tests/test_not_offered.py

1. dun_refbook_pages is not offered; market_local is.
2. A batch claim's pool (_claim_pool), with or without --type, holds no Dun task even when Dun tasks sort first
   (priority 0) and are calibrated; the market_local candidates are unchanged.
3. `claim --type dun_refbook_pages` prints NOT OFFERED and exits 3 before touching the queue.
4. Dun tasks, claims and done records are kept: STATUS.md lists the type as not offered with its counts, status.json
   carries not_offered and dun.offered false, progress.json by_type marks it.
5. An unattended resume does not hand back the person's own unfinished Dun claim (the claim file stays).
"""
import contextlib, datetime as dt, io, json, os, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_ALLOW_LOCAL_CHANGES"] = "1"
from test_screen_runs import make_wt, load_queue  # noqa: E402

DUN = [("Dtest_0001", "ready"), ("Dtest_0003", "ready"), ("Dtest_0005", "ready")]


def setup(t):
    wt = make_wt(Path(t))
    params = json.dumps({"loc_id": "test", "images": [1, 2], "edition_date": "1901-01"})
    lines = ["task_id,type,status,priority,est_minutes,params"]
    for tid, st in DUN:
        lines.append(f'{tid},dun_refbook_pages,{st},0,120,"{params.replace(chr(34), chr(34) * 2)}"')
    (wt / "tasks/tasks.csv").write_text("\n".join(lines) + "\n")
    (wt / "calibration").mkdir()
    (wt / "calibration" / "ann__dun_refbook_pages.json").write_text(json.dumps({"who": "Ann", "pass": True}))
    # Ann holds Dtest_0003 (unfinished), Dtest_0005 is done
    (wt / "claims" / "Dtest_0003.json").write_text(json.dumps(
        {"task_id": "Dtest_0003", "type": "dun_refbook_pages", "who": "Ann",
         "claimed_at": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).isoformat()}))
    (wt / "done" / "Dtest_0005.json").write_text(json.dumps(
        {"task_id": "Dtest_0005", "type": "dun_refbook_pages", "who": "Ann", "done_at": "2026-12-02T00:00:00+00:00"}))
    q = load_queue(wt)
    return wt, q


def args(**kw):
    d = dict(who="Ann", type=None, pilot=False, prefer=None, batch=5, no_rereads=False, unattended=False)
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_offered():
    with tempfile.TemporaryDirectory() as t:
        _, q = setup(t)
        assert not q.offered("dun_refbook_pages") and q.offered("market_local")


def test_pool():
    with tempfile.TemporaryDirectory() as t:
        wt, q = setup(t)
        ids = lambda pool: [x[1]["task_id"] if x[1] else x[2][2][0] for x in pool]
        untyped = ids(q._claim_pool(args(), 5, 200))
        assert untyped and not any(i.startswith("Dtest_") for i in untyped), untyped[:5]
        typed = ids(q._claim_pool(args(type="market_local"), 5, 200))
        assert typed == untyped
        assert q._claim_pool(args(type="dun_refbook_pages"), 5, 200) == []
        # the same pool with the type offered again would start with the Dun tasks (they are first in priority)
        saved = dict(q.NOT_OFFERED)
        q.NOT_OFFERED.clear()
        try:
            with_dun = ids(q._claim_pool(args(), 5, 200))
        finally:
            q.NOT_OFFERED.update(saved)
        assert with_dun[0].startswith("Dtest_") and [i for i in with_dun if not i.startswith("Dtest_")] == untyped


def test_claim_type():
    with tempfile.TemporaryDirectory() as t:
        wt, q = setup(t)
        q.ensure_worktree = lambda: (_ for _ in ()).throw(AssertionError("must not touch the queue"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                q.cmd_claim(args(type="dun_refbook_pages"))
            except SystemExit as e:
                assert e.code == 3, e.code
            else:
                raise AssertionError("no exit")
        assert out.getvalue().startswith("NOT OFFERED: dun_refbook_pages"), out.getvalue()
        assert (wt / "claims" / "Dtest_0003.json").exists()


def test_status():
    with tempfile.TemporaryDirectory() as t:
        wt, q = setup(t)
        q.write_status()
        md = (wt / "STATUS.md").read_text()
        line = next(l for l in md.splitlines() if l.startswith("| dun_refbook_pages"))
        assert "not offered" in line and line.rstrip(" |").endswith("1"), line      # one done
        j = json.loads((wt / "status.json").read_text())
        assert "dun_refbook_pages" in j["not_offered"] and j["dun"]["offered"] is False
        assert j["by_type"]["dun_refbook_pages"]["ready"] == 1 and j["by_type"]["dun_refbook_pages"]["done"] == 1
        p = json.loads((wt / "progress.json").read_text())
        assert p["by_type"]["dun_refbook_pages"]["offered"] is False and "offered" not in p["by_type"]["market_local"]
        assert (wt / "done" / "Dtest_0005.json").exists() and (wt / "claims" / "Dtest_0003.json").exists()


def test_resume():
    with tempfile.TemporaryDirectory() as t:
        wt, q = setup(t)
        assert [c["task_id"] for c, _ in q.own_open_claims("Ann")] == ["Dtest_0003"]    # an open claim of hers
        got = q.resume_own(args(unattended=True), 5)
        assert got == [], got
        assert (wt / "claims" / "Dtest_0003.json").exists()


if __name__ == "__main__":
    for f in (test_offered, test_pool, test_claim_type, test_status, test_resume):
        f()
        print("ok", f.__name__)
