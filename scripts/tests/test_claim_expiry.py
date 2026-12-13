"""Tests of claim expiry and the claim cap (owner, 2026-12-11: "I agree with those two changes"; per machine and
person since 2026-12-13: test_claim_cap_machines.py):
queue.py claim_state (12 h for a claim never heartbeated, 48 h after a heartbeat), claim_cap / capped_batch /
open_claims_of, cmd_heartbeat; feeder.py hb_due / heartbeat_round / note_claimed. Fake worktree, no network.

  python3 scripts/tests/test_claim_expiry.py

1. claim_state: unworked claims go stale after 12 h; heartbeated ones keep the 48 h rule.
2. The cap: max(50, 4 x lanes) with --lanes, else 200; stale, finished, other people's and other types' claims do
   not count; a full cap claims nothing (CLAIM CAP), a near-full one claims only what is left.
3. queue heartbeat: refreshes this person's open claims; LOST for claims finished, released or held by someone else.
4. feeder: hb_due (every claim at the start of a state that never beat; an issue handed to a reader once its claim is
   over an hour old; anything held over 2 h); heartbeat_round records beats and drops LOST issues from `ready`.
5. No double reading in normal operation: an issue held by a running feeder for a day (rounds every 10 minutes) never
   goes stale, so nobody else can claim it; an orphan (state lost, no rounds) goes stale after 12 h.
"""
import datetime as dt, importlib.util, io, json, os, subprocess, sys, tempfile, contextlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"
# CLAIM CAP hits (queue.note_cap_hit) go to a scratch file, not this checkout's work/claim_cap_hits.json
os.environ["QUEUE_CAP_HITS_FILE"] = os.path.join(tempfile.mkdtemp(), "cap_hits.json")


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"q_exp_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    return m


def load_feeder():
    spec = importlib.util.spec_from_file_location("feeder_exp", ROOT / "scripts" / "markets" / "feeder.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iso(q, hours_ago):
    return (q.now() - dt.timedelta(hours=hours_ago)).isoformat()


def claim(wt, q, tid, who="Ann", hours=1.0, hb=None, type_="market_local"):
    c = {"task_id": tid, "type": type_, "who": who, "claimed_at": iso(q, hours)}
    if hb is not None:
        c["heartbeat"] = iso(q, hb)
    (wt / "claims" / f"{tid}.json").write_text(json.dumps(c))
    return c


def mkwt(t):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks"):
        (wt / d).mkdir(parents=True)
    return wt


def test_claim_state():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        st = lambda **k: q.claim_state({"claimed_at": iso(q, k["c"]), **({"heartbeat": iso(q, k["h"])} if "h" in k else {})})
        assert st(c=11.5) == "claimed" and st(c=12.5) == "stale"
        assert st(c=30, h=13) == "claimed" and st(c=60, h=47) == "claimed" and st(c=60, h=49) == "stale"
        assert q.STALE_HOURS == 48 and q.STALE_UNWORKED_HOURS == 12
        claim(wt, q, "ML_a_18800101e1", hours=13)
        assert q.task_state({"task_id": "ML_a_18800101e1", "status": "ready"}) == "stale"


def test_cap():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        os.environ.pop("QUEUE_CLAIM_CAP", None)
        A = lambda **k: SimpleNamespace(**{"who": "Ann", "type": "market_local", "pilot": False, "lanes": None, **k})
        assert q.claim_cap(A()) == 200 and q.claim_cap(A(lanes=10)) == 50 and q.claim_cap(A(lanes=30)) == 120
        for i in range(45):
            claim(wt, q, f"ML_a_1880{i:04d}e1")
        claim(wt, q, "ML_b_18800101e1", hours=13)                  # stale: not counted
        claim(wt, q, "ML_b_18800102e1"); (wt / "done" / "ML_b_18800102e1.json").write_text("{}")   # finished
        claim(wt, q, "ML_b_18800103e1", who="Bob")                 # someone else
        claim(wt, q, "AP_b_18800104e1_p01", type_="ads_page")       # another type
        claim(wt, q, "ML_b_18800105e1", hours=30, hb=1)            # heartbeated: counted
        assert q.open_claims_of("Ann") == 46
        assert q.capped_batch(A(lanes=10), 24) == 4
        assert q.capped_batch(A(), 24) == 24
        assert q.capped_batch(A(type="ads_page", lanes=1), 24) == 24
        for i in range(10):
            claim(wt, q, f"ML_c_1880{i:04d}e1")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert q.capped_batch(A(lanes=10), 24) == 0
        assert "CLAIM CAP" in out.getvalue() and '"tasks": []' in out.getvalue()


def test_queue_heartbeat():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        q.ensure_worktree = lambda: None
        pushed = []
        q.push_change = lambda paths, msg, **k: pushed.append(msg) or True
        claim(wt, q, "ML_a_1", hours=11)
        claim(wt, q, "ML_a_2", who="Bob", hours=11)
        claim(wt, q, "ML_a_3", hours=11); (wt / "done" / "ML_a_3.json").write_text("{}")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            q.cmd_heartbeat(SimpleNamespace(who="Ann", id=["ML_a_1", "ML_a_2", "ML_a_3", "ML_a_4"]))
        o = out.getvalue()
        assert "HEARTBEAT 1" in o and all(f"LOST ML_a_{i}" in o for i in (2, 3, 4)) and "LOST ML_a_1" not in o
        c = json.loads((wt / "claims" / "ML_a_1.json").read_text())
        assert q.claim_state(c) == "claimed" and "heartbeat" in c and len(pushed) == 1
        assert "heartbeat" not in json.loads((wt / "claims" / "ML_a_2.json").read_text())


def test_feeder_rounds():
    f = load_feeder()
    T = 1_000_000.0
    s = {"preparing": [{"claimed": "p1"}], "ready": [{"task_id": "r1"}, {"task_id": "r2"}], "handed": {"h1": {}},
         "submit_pending": [{"id": "s1"}], "empties_pending": []}
    assert set(f.held_ids(s)) == {"p1", "r1", "r2", "h1", "s1"}
    assert set(f.hb_due(s, T)) == {"p1", "r1", "r2", "h1", "s1"}, "a state that never beat: every claim"
    s["hb"] = {x: T for x in f.held_ids(s)}
    assert f.hb_due(s, T + 1800) == []
    assert f.hb_due(s, T + f.HB_READ + 1) == ["h1"], "handed out: beat once over an hour old"
    assert set(f.hb_due(s, T + f.HB_REFRESH + 1)) == {"p1", "r1", "r2", "h1", "s1"}
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        f.save(d, {k: v for k, v in s.items() if k != "hb"})
        calls = []
        f.q = lambda *a, **k: calls.append(a) or subprocess.CompletedProcess(a, 0, "LOST r2\nHEARTBEAT 4\n", "")
        f.log = lambda d, m: None
        n, lost = f.heartbeat_round("Ann", d)
        assert lost == ["r2"] and n == 4 and calls and calls[0][:3] == ("heartbeat", "--who", "Ann")
        s2 = f.load(d)
        assert [x["task_id"] for x in s2["ready"]] == ["r1"] and set(s2["hb"]) == {"p1", "r1", "h1", "s1"}
        calls.clear()
        assert f.heartbeat_round("Ann", d) == (0, []) and not calls, "nothing due: no commit"
        f.note_claimed(d, [{"claimed": "n1"}])
        assert "n1" in f.load(d)["hb"]


def test_no_double_read():
    """A running feeder's held claim never goes stale; an orphan's does after 12 h."""
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        f = load_feeder()
        start = q.now()
        c = {"task_id": "ML_a_1", "type": "market_local", "who": "Ann", "claimed_at": start.isoformat()}
        s = {"ready": [{"task_id": "ML_a_1"}], "handed": {}, "hb": {"ML_a_1": 0.0}}
        orphan = dict(c)
        for step in range(1, 6 * 24 + 1):                 # one round every 10 minutes for 24 hours
            tnow = step * f.HB_EVERY
            if step == 6 * 15:                            # handed to a reader after 15 hours
                s["handed"]["ML_a_1"] = s["ready"].pop()
            if "ML_a_1" in f.hb_due(s, tnow):
                c["heartbeat"] = (start + dt.timedelta(seconds=tnow)).isoformat()
                s["hb"]["ML_a_1"] = tnow
            q.now = lambda: start + dt.timedelta(seconds=tnow)
            assert q.claim_state(c) == "claimed", (step, c)
            if tnow >= 12 * 3600 + 60:
                assert q.claim_state(orphan) == "stale"


if __name__ == "__main__":
    for fn in (test_claim_state, test_cap, test_queue_heartbeat, test_feeder_rounds, test_no_double_read):
        fn()
        print("ok", fn.__name__)
