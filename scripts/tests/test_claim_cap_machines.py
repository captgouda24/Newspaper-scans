"""Tests of the per-machine claim cap, central CLAIM CAP counts and the student papers held last (2026-12-13).

  python3 scripts/tests/test_claim_cap_machines.py

1. The cap is per MACHINE (claim_cap: max(50, 4 x lanes)) and per PERSON the sum of the caps of their machines that
   claimed or heartbeated in the last 30 minutes (person_cap), at most CLAIM_CAP_PERSON_MAX: a person's 4 x6
   machines get 4 x 60, not 60 between them; a machine gone quiet still counts its claims but adds no cap; one
   machine alone has exactly its own cap, as before; a machine full on its own cap claims nothing.
2. Claim records carry the machine and its cap; a heartbeat stamps the machine on a claim made before.
3. CLAIM CAP hits are counted on the machine and recorded with its next finished task (done / done-many record
   "claim_cap"), then cleared; activity() sums them per person (claim_cap_hits_24h).
4. hold_last: the UNL student papers (HOLD_LAST_LCCNS, the same set as portal_titles_fix.py STUDENT_LCCNS) are
   out of the claim pool, candidates and released open tasks alike, while other portal or preferred work is in it.
"""
import contextlib, datetime as dt, importlib.util, io, json, os, re, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ.pop("QUEUE_CLAIM_CAP", None)


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_CAP_HITS_FILE"] = str(Path(wt).parent / "cap_hits.json")
    spec = importlib.util.spec_from_file_location(f"q_cap_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m._MACHINE[:] = ["m-me"]
    return m


def mkwt(t):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks"):
        (wt / d).mkdir(parents=True)
    return wt


def claim(wt, q, tid, machine=None, mins=5.0, cap=None, who="Ann", hb_mins=None, session=None):
    c = {"task_id": tid, "type": "market_local", "who": who,
         "claimed_at": (q.now() - dt.timedelta(minutes=mins)).isoformat()}
    if machine:
        c["machine"] = machine
    if cap:
        c["cap"] = cap
    if session:
        c["session"] = session
    if hb_mins is not None:
        c["heartbeat"] = (q.now() - dt.timedelta(minutes=hb_mins)).isoformat()
    (wt / "claims" / f"{tid}.json").write_text(json.dumps(c))


A = lambda **k: SimpleNamespace(**{"who": "Ann", "type": "market_local", "pilot": False, "lanes": 15, **k})


def quiet(f, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = f(*a)
    return r, out.getvalue()


def test_per_machine_cap():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        assert q.claim_cap(A(lanes=15)) == 60 and q.claim_cap(A(lanes=17)) == 68
        # one machine alone: its own cap, as before (orphans of no machine count against it)
        for i in range(50):
            claim(wt, q, f"ML_a_1880{i:04d}e1", machine="m-me", cap=60)
        assert q.capped_batch(A(), 24) == 10
        # three more active x6 machines of the same person, 50 claims each: person cap 4 x 60 = 240
        for m in ("m-b", "m-c", "m-d"):
            for i in range(50):
                claim(wt, q, f"ML_{m[-1]}_1880{i:04d}e1", machine=m, cap=60)
        by = q.open_claims_by_machine("Ann")
        assert {k: v["n"] for k, v in by.items()} == {"m-me": 50, "m-b": 50, "m-c": 50, "m-d": 50}
        assert q.person_cap(60, by, "m-me") == 240
        assert q.capped_batch(A(), 24) == 10, "room = this machine's own 60 - 50"
        # this machine full: CLAIM CAP (machine), whatever the person has left
        for i in range(10):
            claim(wt, q, f"ML_e_1880{i:04d}e1", machine="m-me", cap=60)
        n, out = quiet(q.capped_batch, A(), 24)
        assert n == 0 and "CLAIM CAP" in out and "machine cap 60" in out
        # a new machine of the same person (nothing claimed yet): gets its own room, up to the person cap
        q._MACHINE[:] = ["m-new"]
        assert q.capped_batch(A(), 24) == 24
        assert q.person_cap(60, q.open_claims_by_machine("Ann"), "m-new") == 256, "4 x 60 + 60, at most 256"
        # machines gone quiet (last claim 2 h ago, no heartbeat since): their claims count, their caps do not
        for f in (wt / "claims").glob("ML_[bcd]_*.json"):
            c = json.loads(f.read_text())
            c["claimed_at"] = (q.now() - dt.timedelta(hours=2)).isoformat()
            f.write_text(json.dumps(c))
        by = q.open_claims_by_machine("Ann")
        assert q.person_cap(60, by, "m-new") == 120     # m-new + m-me (active)
        n, out = quiet(q.capped_batch, A(), 24)
        assert n == 0 and "person cap 120" in out and "on 4 machine(s)" in out, out
        # a heartbeat within the window makes a machine active again
        f = next((wt / "claims").glob("ML_b_*.json"))
        c = json.loads(f.read_text()); c["heartbeat"] = q.now().isoformat(); f.write_text(json.dumps(c))
        assert q.person_cap(60, q.open_claims_by_machine("Ann"), "m-new") == 180


def test_person_ceiling_and_legacy():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        # 6 active sprint machines (cap 128): the person stops at CLAIM_CAP_PERSON_MAX
        for k in range(6):
            for i in range(45):
                claim(wt, q, f"ML_{k}x_1880{i:04d}e1", machine=f"m-{k}", cap=128)
        assert q.CLAIM_CAP_PERSON_MAX == 256
        n, out = quiet(q.capped_batch, A(lanes=32), 24)
        assert n == 0 and "person cap 256" in out
        # claims of no machine (before 2026-12-13): one pseudo-machine per session, cap CLAIM_CAP_MIN when active
        with tempfile.TemporaryDirectory() as t2:
            wt2 = mkwt(t2)
            q2 = load_queue(wt2)
            for i in range(30):
                claim(wt2, q2, f"ML_s_1880{i:04d}e1", session="sess-1")
            by = q2.open_claims_by_machine("Ann")
            assert list(by) == ["s:sess-1"] and q2.person_cap(60, by, "m-me") == 110
            assert q2.capped_batch(A(), 100) == 60


def test_records_machine():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        a = A(lanes=17)
        assert q.capped_batch(a, 5) == 5
        assert q.claim_where(a) == {"machine": "m-me", "cap": 68}
        assert q.claim_where(A(type="ads_page")) == {"machine": "m-me", "cap": 60}
        q.ensure_worktree = lambda: None
        q.push_change = lambda paths, msg, **k: True
        claim(wt, q, "ML_h_18800101e1", session="old")
        quiet(q.cmd_heartbeat, SimpleNamespace(who="Ann", id=["ML_h_18800101e1"]))
        c = json.loads((wt / "claims" / "ML_h_18800101e1.json").read_text())
        assert c["machine"] == "m-me" and q.claim_machine(c) == "m-me"
        assert q.claim_machine({"session": "x"}) == "s:x"


def test_cap_hits_recorded():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        for i in range(60):
            claim(wt, q, f"ML_a_1880{i:04d}e1", machine="m-me", cap=60)
        for _ in range(3):
            assert quiet(q.capped_batch, A(), 24)[0] == 0
        h = q.pending_cap_hits()
        assert h["hits"] == 3 and h["scope"] == "machine" and h["cap"] == 60 and h["held"] == 60
        # done-many: the first record of the batch carries the hits; then they are cleared
        q.ensure_worktree = lambda: None
        q.push_change = lambda paths, msg, **k: True
        q.code_changes = lambda: []
        q.main_commit = lambda: "abc"
        q.limits_probe = lambda: None
        q.trial_check = lambda *a: []
        res = Path(t) / "res"
        res.mkdir()
        (res / "issue.json").write_text("{}")
        ents = [{"id": f"ML_a_1880{i:04d}e1", "results": str(res), "items": 0, "tokens": 0, "notes": "x"}
                for i in range(2)]
        (Path(t) / "e.json").write_text(json.dumps(ents))
        quiet(q.cmd_done_many, SimpleNamespace(who="Ann", file=str(Path(t) / "e.json")))
        d0 = json.loads((wt / "done" / "ML_a_18800000e1.json").read_text())
        d1 = json.loads((wt / "done" / "ML_a_18800001e1.json").read_text())
        assert d0["claim_cap"]["hits"] == 3 and "claim_cap" not in d1 and d0["machine"] == "m-me"
        assert q.pending_cap_hits() is None
        # a hit counted while the batch was being committed survives the clear
        q.note_cap_hit("person", 60, 10, 120, 120)
        h = q.pending_cap_hits()
        q.note_cap_hit("person", 60, 10, 120, 120)
        q.clear_cap_hits(h)
        assert q.pending_cap_hits()["hits"] == 1
        # activity(): per person, the hits of the last 24 h
        recs = [d0, d1, {**d1, "task_id": "x", "claim_cap": {"hits": 4},
                         "done_at": (q.now() - dt.timedelta(hours=30)).isoformat()}]
        A_ = q.activity(recs, [], {}, {}, {})
        p = next(p for p in A_["people"] if p["who"] == "Ann")
        assert p["claim_cap_hits_24h"] == 3, p


def test_hold_last():
    q = load_queue(Path(tempfile.gettempdir()) / "nonexistent-wt")
    src = re.search(r"STUDENT_LCCNS = frozenset\(\{([^}]*)\}\)",
                    (ROOT / ".github" / "scripts" / "portal_titles_fix.py").read_text()).group(1)
    assert q.HOLD_LAST_LCCNS == frozenset(re.findall(r'"([^"]+)"', src)), "keep in step with STUDENT_LCCNS"
    assert q._lccn_of("ML_unlsn96080316_18960101e1") == "unlsn96080316"
    assert q._lccn_of("ML_unlsn96080316_18960101e1_R") == "unlsn96080316" and q._lccn_of("x") == ""
    sources = [("markets_local", {"type": "market_local"}), ("markets_portal", {"type": "market_local", "portal": True})]
    P = q.LATER_PRIORITY

    def cand(src, lccn, i, pref=False, later=False):
        k = q._later_key((-1, 1, "", i - (10 ** 6 if pref else 0)), later)
        return (k, None, (src, {}, (f"ML_{lccn}_1896{i:04d}e1", {"lccn": lccn}, [1])))
    stud = [cand("markets_portal", "unlsn96080316", 100 + i) for i in range(5)]
    released = ((-1, 0, "ML_unlsn96080313_18970101e1", 0), {"task_id": "ML_unlsn96080313_18970101e1",
                                                            "source": "markets_portal"}, None)
    ca = [cand("markets_local", "sn1", i) for i in range(50)]
    portal = [cand("markets_portal", "adv1", 60 + i) for i in range(3)]
    ids = lambda pool: {x[1]["task_id"] if x[1] else x[2][2][0] for x in pool}
    pool = sorted([released] + ca + portal + stud, key=lambda x: x[0])
    out = q.hold_last(pool, sources)
    assert not any("unlsn" in i for i in ids(out)) and len(out) == 53, "other portal work left: students held"
    # no portal left but preferred CA candidates: still held
    pool = sorted([released] + ca + [cand("markets_local", "sn2", 5, pref=True)] + stud, key=lambda x: x[0])
    assert not any("unlsn" in i for i in ids(q.hold_last(pool, sources)))
    # only plain CA work (and deprioritised portal work) left: students are offered
    pool = sorted([released] + ca + [cand("markets_portal", "adv1", 7, later=True)] + stud, key=lambda x: x[0])
    assert len(q.hold_last(pool, sources)) == len(pool)
    assert q.hold_last(ca, sources) is ca
    # a source may name more papers to hold
    s2 = [("markets_local", {"type": "market_local", "last_lccns": ["sn1"]}), sources[1]]
    assert not any("_sn1_" in i for i in ids(q.hold_last(sorted(ca + portal, key=lambda x: x[0]), s2)))


if __name__ == "__main__":
    for fn in (test_per_machine_cap, test_person_ceiling_and_legacy, test_records_machine, test_cap_hits_recorded,
               test_hold_last):
        fn()
        print("ok", fn.__name__)
