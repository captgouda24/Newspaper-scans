"""Tests of scripts/markets/ilin_stage.py (staging page images for Illinois / Indiana ahead of reading, without changing
the queue). Fake queue worktree from test_weekly_fill (sn1 Ohio, focus, with --weekly layers; sn2 Iowa stands in for a
non-focus state). No network.

  python3 scripts/tests/test_ilin_stage.py      # or: python3 -m pytest scripts/tests/test_ilin_stage.py

1. The fill set is exactly what scope_order.py --weekly would put in layers 4 / 5 for that state; rank 0 = the monthly
   sample; nothing of other states; the queue index is not changed (bytes) and the queue's candidates stay the same.
2. Shards: no fill shard in a batch that carries focus-state fill (name clash); after rebatching, rank-0 shards first,
   then fill4, then fill5; read issues and closed decades left out; write_index sets layer only for the plan's fill.
3. run: claims and stages the shards in order through the paced child (per-min passed, --issues = the plan's ids),
   skips shards on HF or held elsewhere, pre-locates a batch first when it has no bulk_regions, stops on a block.
4. The child sets loc_rate's storage/image gaps to 60/per_min (never faster than loc_rate's own).
"""
import gzip, hashlib, json, os, shutil, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import read, index_rows  # noqa: E402
from test_weekly_fill import setup, load, scope, cands  # noqa: E402
import ilin_stage as IS  # noqa: E402
import loc_prep  # noqa: E402

STATES = ("Iowa",)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def plan(wt, name):
    q = load(wt, ROOT / "scripts/queue.py", name)
    return q, IS.compute(q, wt, STATES)


def rebatch(wt):
    p = wt / "tasks/sources/idx.tsv.gz"
    rows = index_rows(wt)
    hdr = gzip.open(p, "rt").readline().rstrip("\n").split("\t")
    with gzip.open(p, "wt") as fh:
        fh.write("\t".join(hdr) + "\n")
        for r in rows:
            r["batch"] = {"sn1": "ohio_b_ver01", "sn2": "iowa_b_ver01"}[r["lccn"]]
            fh.write("\t".join(r[h] for h in hdr) + "\n")


def test_fill_matches_scope_order():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        idx = wt / src["index"]
        before = sha(idx)
        q, (issues, sh, rows, hdr) = plan(wt, "q_il_a")
        assert sha(idx) == before, "the queue index is not touched"
        assert {d["lccn"] for d in issues} == {"sn2"}
        sid = lambda r: q._source_tid(r, 1, src)
        r0 = {sid(r) for r in index_rows(wt) if r["lccn"] == "sn2" and (r["month_rank"] == "0" or r["screen"] == "1")}
        assert {d["tid"] for d in issues if d["group"] == "0"} == r0
        # what scope_order.py --weekly would do with Iowa as a focus state
        wt2 = Path(t) / "wt2"
        shutil.copytree(wt, wt2)
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "scripts/markets/scope_order.py"), "--states", "Iowa", "--weekly",
                        "--wt", str(wt2)], check=True, capture_output=True)
        want = {(sid(r), r["layer"]) for r in index_rows(wt2) if r["layer"] in ("4", "5")}
        got = {(d["tid"], d["group"]) for d in issues if d["group"] in ("4", "5")}
        assert got == want and got, (len(got), len(want))
        assert {g for _, g in got} == {"4", "5"}
        # the queue hands out the same candidates as before (nothing written to queue-state)
        q2 = load(wt, ROOT / "scripts/queue.py", "q_il_b")
        assert cands(q2, src) == cands(load(wt, ROOT / "scripts/queue.py", "q_il_c"), src)
        # one batch "b" holds Ohio's fill layers: no fill shard (name clash), only the rank-0 shard
        assert [x[:3] for x in sh] == [("b", "b", "0")]


def test_shards_and_index():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        rebatch(wt)
        q, (issues, sh, rows, hdr) = plan(wt, "q_il_d")
        assert [x[0] for x in sh] == ["iowa_b_ver01", "iowa_b_ver01.fill4", "iowa_b_ver01.fill5"]
        f4 = sh[1][3]
        assert set(f4) == {d["tid"] for d in issues if d["group"] == "4"}
        assert all(r["batch"] == "iowa_b_ver01" for r in rows)
        # a read fill issue and a closed decade drop out
        read(wt, f4[0])
        _, (iss2, sh2, _, _) = plan(wt, "q_il_e")
        assert f4[0] not in sh2[1][3] and len(sh2[1][3]) == len(f4) - 1
        closed = [dict(d, era_state="closed") if d["group"] == "5" else d for d in iss2]
        assert [x[0] for x in IS.shards(closed)] == ["iowa_b_ver01", "iowa_b_ver01.fill4"]
        assert IS.shards(iss2, fill_min=10 ** 6) == sh2[:1]
        out = Path(t) / "ix.tsv.gz"
        IS.write_index(out, rows, hdr, issues)
        with gzip.open(out, "rt") as fh:
            h = fh.readline().rstrip("\n").split("\t")
            got = [dict(zip(h, ln.rstrip("\n").split("\t"))) for ln in fh]
        lay = {f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}": r["layer"] for r in got if r["layer"]}
        assert lay == {d["tid"]: d["group"] for d in issues if d["group"] in ("4", "5")}
        import bulk_images
        _, fill = bulk_images.read_index(str(out), {0, 4, 5})
        assert set(fill[4]["iowa_b_ver01"]) == set(f4)


def test_market_pages():
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "bx.jsonl.gz"
        with gzip.open(p, "wt") as f:
            f.write(json.dumps({"issue": "A", "regions": [{"page_seq": 3, "box": []}, {"page_seq": 3, "box": []}]}) + "\n")
            f.write(json.dumps({"issue": "B", "regions": [], "pages_without_ocr": [1, 2]}) + "\n")
            f.write(json.dumps({"issue": "C", "regions": [{"page_seq": 1, "box": []}]}) + "\n")
        assert IS.market_pages("bx", ["A", "B"], t) == (2, 3)
        assert IS.market_pages("nope", ["A"], t) is None


def test_run(monkeypatch=None):
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        rebatch(wt)
        q = load(wt, ROOT / "scripts/queue.py", "q_il_f")
        calls, claims, pre = [], [], []
        saved = {k: getattr(loc_prep, k) for k in ("claim", "release", "blocked", "claims_read", "git", "W", "push_main",
                                                    "block_set", "step_log")}
        saved_is = {k: getattr(IS, k) for k in ("load_queue", "hf_listing")}
        import bulk_prelocate, subprocess
        saved_bp = (bulk_prelocate.process, bulk_prelocate.on_hf, subprocess.run)
        try:
            loc_prep.W = Path(t) / "w"
            loc_prep.claim = lambda kind, b: claims.append((kind, b)) or b != "iowa_b_ver01.fill5"
            loc_prep.release = lambda kind, b, st, note="": claims.append(("rel", b, st))
            loc_prep.blocked = lambda: 0
            loc_prep.block_set = lambda *a, **k: calls.append("BLOCK")
            loc_prep.step_log = lambda *a: None
            loc_prep.claims_read = lambda: ({"images": {}, "prelocate": {}, "legacy": {}}, None)
            loc_prep.git = lambda *a, **k: ""
            loc_prep.push_main = lambda b: pre.append(("push", b)) or True
            IS.load_queue = lambda wt_=None: (q, wt)
            IS.hf_listing = lambda: (set(), set())
            bulk_prelocate.process = lambda b, rows, max_time=0: pre.append(("pre", b, len(rows))) or 1
            bulk_prelocate.on_hf = lambda name: False

            def fake_run(cmd, **kw):
                ids = None
                if "--issues" in cmd:
                    ids = Path(cmd[cmd.index("--issues") + 1]).read_text().split()
                calls.append((cmd[3], cmd[4], cmd[cmd.index("--ranks") + 1], ids))
                return types.SimpleNamespace(returncode=0)
            subprocess.run = fake_run
            a = types.SimpleNamespace(wt=None, states="Iowa", hours=5.0, reserve_min=30, per_min=15.0, max_shards=0,
                                      status=None)
            assert IS.cmd_run(a) == 0
            assert pre[0][:2] == ("pre", "iowa_b_ver01") and pre[1] == ("push", "iowa_b_ver01")
            assert [c[:3] for c in calls] == [("_images", "15.0", "0"), ("_images", "15.0", "4")], calls
            issues, sh, _, _ = IS.compute(q, wt, STATES)
            assert calls[1][3] == sh[1][3]
            assert ("rel", "iowa_b_ver01.fill4", "done") in claims
            assert not any(c[0] == "rel" and c[1].endswith("fill5") for c in claims), "not ours: not released"
            # a block from the child: block.json set, run ends
            calls.clear()
            IS.hf_listing = lambda: (set(), {"iowa_b_ver01"})
            subprocess.run = lambda cmd, **kw: types.SimpleNamespace(returncode=75)
            assert IS.cmd_run(a) == 0 and calls == ["BLOCK"]
            # everything on HF: nothing to do
            IS.hf_listing = lambda: ({x[0] for x in sh}, {"iowa_b_ver01"})
            a.status = str(Path(t) / "st.json")
            IS.cmd_run(a)
            assert json.loads(Path(a.status).read_text())["left"] == 0
        finally:
            for k, v in saved.items():
                setattr(loc_prep, k, v)
            for k, v in saved_is.items():
                setattr(IS, k, v)
            bulk_prelocate.process, bulk_prelocate.on_hf, subprocess.run = saved_bp


def test_paced_child():
    import loc_rate, bulk_images
    seen = {}
    old = (bulk_images.main, dict(loc_rate.GAP), list(sys.argv))
    try:
        bulk_images.main = lambda: seen.update(gap=dict(loc_rate.GAP), argv=list(sys.argv))
        IS.paced_images(15, ["--batches", "x"])
        assert seen["gap"]["storage"] == 4.0 and seen["gap"]["image"] == 4.0 and seen["gap"]["json"] == old[1]["json"]
        assert seen["argv"][1:] == ["--batches", "x"]
        loc_rate.GAP.update(old[1])
        IS.paced_images(1000, [])
        assert seen["gap"]["storage"] == old[1]["storage"], "never faster than loc_rate"
    finally:
        bulk_images.main, sys.argv = old[0], old[2]
        loc_rate.GAP.clear(); loc_rate.GAP.update(old[1])


def test_state_archive_titles():
    import state_archive_titles as SA
    assert SA.overlap("1860", "1875") == 6 and SA.overlap("1923", "1930") == 0 and SA.overlap("", "") == ""
    assert SA.overlap("1900", "") == 1
    assert SA.norm("Mt. Carmel") == SA.norm("Mount Carmel") == "mountcarmel" and SA.norm("De Kalb") == "dekalb"
    assert round(SA.miles(SA.CHICAGO, (39.7684, -86.1581))) in range(160, 170)      # Indianapolis
    gaz = {("IL", "naperville"): (41.7508, -88.1535), ("IL", "chicago"): SA.CHICAGO, ("IL", "galena"): (42.4167, -90.43)}
    rows = [{"town": "Naperville", "title": "Clarion", "first_year": "1870", "last_year": "1969"},
            {"town": "Chicago", "title": "Day Book", "first_year": "1911", "last_year": "1917"},
            {"town": "Galena", "title": "Gazette", "first_year": "1834", "last_year": "1845"},
            {"town": "Nowhere", "title": "X", "first_year": "", "last_year": ""}]
    out = SA.annotate(rows, "Illinois", "IL", set(), {"galena"}, {"chicago"}, gaz)
    assert [r["new_town"] for r in out] == [1, 0, 0, 0]
    assert out[0]["miles_chicago"] == 28 and out[1]["market_city"] == 1 and out[3]["lat"] == ""
    s = SA.summary(out)
    assert s["new_towns"] == 1 and s["new_towns_within_75mi_chicago"] == 1 and s["titles_1870_1922"] == 2


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
