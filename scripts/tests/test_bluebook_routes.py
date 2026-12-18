"""bluebook_routes tasks (2026-12-14, work/types/bluebook_routes.md): the validator and gold scorer, the shard index and
queue seed files, the queue's "pages" source with params_json and done-time check, LoC health (loc_rate.loc_down), the
feeder's fallback claim (no market_local work / LoC failing / nothing ready), hand-out and finish, and the single-shot
reader. No network, no real queue, no model.

  python3 scripts/tests/test_bluebook_routes.py
"""
import argparse, contextlib, csv, gzip, io, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "maps"))
sys.path.insert(0, str(ROOT / "scripts"))
import bluebook_tasks as BB  # noqa: E402
import bluebook_seed_queue as SQ  # noqa: E402
from test_queue_speed import load_feeder, feeder_state  # noqa: E402

GOLD = ROOT / "work" / "gold" / "bluebook_routes"
GP = json.load(open(GOLD / "params.json"))["tasks"]
P1 = GP[0]
A1 = json.load(open(GOLD / "answers" / f"{P1['task_id']}.json"))


def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        r = f(*a, **k)
    return r, out.getvalue()


def test_validate():
    assert BB.validate(P1, A1) == [], BB.validate(P1, A1)[:3]
    assert BB.validate(P1, {"routes": [], "none_found": True}) == []
    bad = json.loads(json.dumps(A1))
    r = bad["routes"][0]
    r["places"][1]["mi"] = r["places"][0]["mi"] - 1          # miles go down
    assert any("mi" in e for e in BB.validate(P1, bad))
    bad = json.loads(json.dumps(A1))
    bad["routes"][0]["places"][0]["page"] = 99                # no such page
    assert BB.validate(P1, bad)
    bad = json.loads(json.dumps(A1))
    bad["routes"][0]["total_mi"] = "about 40"
    assert BB.validate(P1, bad)
    bad = json.loads(json.dumps(A1))
    bad["routes"].append(dict(bad["routes"][0]))              # the same route twice
    assert BB.validate(P1, bad)
    print("ok   validate: gold passes; falling miles, bad pages, text totals, duplicate routes refused")


def test_score():
    with tempfile.TemporaryDirectory() as t:
        for P in GP:
            d = Path(t) / P["task_id"]
            d.mkdir()
            (d / "routes.json").write_text((GOLD / "answers" / f"{P['task_id']}.json").read_text())
        ok, out = quiet(BB.score_dirs, str(GOLD), t)
        assert ok and '"pass": true' in out, out
        # one task missing: fails
        os.remove(Path(t) / GP[1]["task_id"] / "routes.json")
        ok, _ = quiet(BB.score_dirs, str(GOLD), t)
        assert not ok
    assert (GOLD / "score_cmd.txt").read_text().strip().startswith("python3 scripts/maps/bluebook_tasks.py score")
    print("ok   score: the gold set scored against itself passes; a missing task fails")


def test_finalize_and_check(tmp):
    W = tmp / "w0"
    pf = tmp / "p0.json"
    pf.write_text(json.dumps(P1))
    BB.write(str(W), P1, A1)
    errs, n = BB.check_out(str(pf), str(W / "out"))
    assert errs == [] and n == sum(len(r["places"]) for r in A1["routes"])
    d = json.load(open(W / "out" / "routes.json"))
    assert d["task_id"] == P1["task_id"] and d["routes"][0]["places"][0]["leaf"] in P1["leaves"] + P1["extra_leaves"]
    assert BB.check_out(str(pf), str(tmp / "nowhere"))[0]
    print("ok   write/check_out: leaves added to every place; missing file refused")


def test_prepare(tmp):
    from PIL import Image
    src = tmp / "src.jpg"
    Image.new("RGB", (100, 200), "white").save(src)
    P = dict(P1, leaves=[5, 6], extra_leaves=[7], hf_dir="maps/bluebook/pages/x", task_id="BB_x_n5")
    pf = tmp / "pp.json"
    pf.write_text(json.dumps(P))
    got = []
    imgs = BB.prepare(str(pf), str(tmp / "wp"), download=lambda p: (got.append(p), str(src))[1])
    assert got == ["maps/bluebook/pages/x/n5.jpg", "maps/bluebook/pages/x/n6.jpg", "maps/bluebook/pages/x/n7.jpg"]
    assert [z["image"] for z in imgs] == [1, 2, 3, 4, 5, 6] and [z["role"] for z in imgs][-1] == "extra"
    assert Image.open(imgs[0]["path"]).size[1] > 100 and imgs[1]["box"] == "bottom"
    assert "page 3 (extra), bottom half" == BB.image_labels(imgs)[-1]
    print("ok   prepare: each page from its HF folder, cut into overlapping top/bottom halves")


def test_shards_and_seed():
    rows = list(csv.DictReader(open(ROOT / "data" / "maps" / "bluebook_shards.csv")))
    ids = [r["task_id"] for r in rows]
    assert len(ids) == len(set(ids)) and len(rows) > 1000
    for r in rows:
        core = [int(x) for x in r["leaves"].split(";")]
        assert 1 <= len(core) <= 8 and r["tier"] in ("1", "2", "3", "4"), r
    assert {g["task_id"] for g in GP} <= set(ids)
    T = SQ.rows()
    files = SQ.source_files(T, "held")
    src = json.loads(files["tasks/sources/bluebook_routes.json"])
    assert src["kind"] == "pages" and src["status"] == "held" and src["n_tasks"] == len(rows)
    idx = gzip.decompress(files["tasks/sources/index_bluebook_routes.tsv.gz"]).decode().splitlines()
    assert idx[0].split("\t") == list(SQ.COLUMNS) and len(idx) == len(rows) + 1
    print(f"ok   shard index ({len(rows)} shards) and seed files")


def load_queue(wt):
    import importlib.util
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"q_bb_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m.PUSHED = []
    m.push_change = lambda paths, msg, **k: (m.PUSHED.append((list(paths), msg)) or True)
    m.ensure_worktree = lambda: None
    m.main_commit = lambda: "abc"
    m.update_main = m.owner_notice = lambda: None
    m.write_status = lambda *a, **k: None
    m.limits_probe = lambda: None
    m._MACHINE[:] = ["m-test"]
    return m


def test_queue_source(tmp):
    wt = tmp / "wt"
    for d in ("claims", "done", "tasks/sources", "calibration", "checks"):
        (wt / d).mkdir(parents=True)
    os.environ["QUEUE_TASKS_DIR"] = str(tmp / "qt")
    T = SQ.rows()
    pick = [r for r in T if str(r["tier"]) == "1"][:2] + [r for r in T if str(r["tier"]) == "3"][:2]
    for rel, data in SQ.source_files(pick, "ready").items():
        (wt / rel).write_bytes(data)
    q = load_queue(wt)
    name, src = [(n, s) for n, s in q.load_sources() if s["type"] == "bluebook_routes"][0]
    c = q.source_candidates(src, set(), set(), 10)
    assert [x[0] for x in c] == [r["task_id"] for r in pick[:2]]          # tier 1 first
    (wt / "calibration" / "ann__bluebook_routes.json").write_text(json.dumps({"pass": True}))
    got, _ = quiet(q.claim_one, SimpleNamespace(who="Ann", type="bluebook_routes", pilot=False, no_status=True, batch=None))
    tid = got["claimed"]
    P = json.loads(Path(got["params"]["params_file"]).read_text())
    row = next(r for r in pick if r["task_id"] == tid)
    assert P["leaves"] == json.loads(row["params_json"])["leaves"] and P["extra_leaves"] and P["year"]
    assert P["image_url"].startswith("https://archive.org/download/") and P["archive_id"] == row["archive_id"]
    res = tmp / "res"
    (res).mkdir()
    (res / "routes.json").write_text(json.dumps({"routes": [{"route": "1", "origin": "A", "destination": "B",
                                                              "total_mi": 5, "complete": True, "places": []}]}))
    try:
        quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
        raise AssertionError("done accepted an invalid result")
    except SystemExit as e:
        assert e.code == 6
    (res / "routes.json").write_text(json.dumps({"routes": [], "none_found": True, "notes": "index pages"}))
    quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
    assert json.loads((wt / "done" / f"{tid}.json").read_text())["type"] == "bluebook_routes"
    print("ok   queue: pages source in tier order, params_json in the params, routes.json checked at done")


def test_loc_health(tmp):
    import loc_rate as LR
    LR.HEALTH = tmp / "loc-health.json"
    assert not LR.loc_down()
    for _ in range(10):
        LR.note("https://archive.org/x", 503)           # other hosts are not counted
    assert LR.health() == (0, 0)
    for _ in range(3):
        LR.note("https://tile.loc.gov/image-services/x", 200)
    for _ in range(5):
        LR.note("https://tile.loc.gov/image-services/x", 525)
    assert LR.health() == (5, 8) and not LR.loc_down()    # fewer than 6 failures
    LR.note("https://www.loc.gov/item/x", 503)
    LR.note("https://www.loc.gov/item/x", 0)
    assert LR.health() == (7, 10) and LR.loc_down()
    assert not LR.loc_down(now=time.time() + LR.HEALTH_WINDOW + 5)   # old answers age out
    for _ in range(20):
        LR.note("https://tile.loc.gov/image-services/x", 200)
    assert not LR.loc_down()                              # recovered: mostly 200s
    print("ok   loc_rate: LoC is down after repeated 5xx/525/no answer, not for other hosts, recovers")


class Q:
    def __init__(self, tasks_by_type):
        self.t, self.calls = tasks_by_type, []

    def __call__(self, *args, timeout=600):
        self.calls.append(args)
        if args[0] == "claim":
            x = self.t.get(args[args.index("--type") + 1])
            if x is None:
                return subprocess.CompletedProcess(args, 3, "NO WORK OPEN\n", "")
            return subprocess.CompletedProcess(args, 0, json.dumps({"tasks": x, "n": len(x)}), "")
        return subprocess.CompletedProcess(args, 0, "DONE\n", "")


def test_fallback_claim(tmp):
    F = load_feeder(tmp / "feedf")
    F.engine_for = lambda who, qm=None: "claude"
    F.calibrate_side = lambda who, t, d: True
    F.loc_rate.HEALTH = tmp / "lh.json"
    d = feeder_state(F, "Ann", started_at_ts=time.time())
    assert F.fallback_reason(d, 0).startswith("no market_local work")
    assert F.fallback_reason(d, 5) is None                          # LoC fine, just started
    for _ in range(8):
        F.loc_rate.note("https://tile.loc.gov/x", 525)
    assert "LoC is failing" in F.fallback_reason(d, 5)
    F.loc_rate.HEALTH = tmp / "lh2.json"
    s = F.load(d); s["started_at_ts"] = time.time() - F.FALLBACK_IDLE - 5; F.save(d, s)
    assert "no market_local issue became ready" in F.fallback_reason(d, 5)
    s["ready"] = [{"task_id": "ML_a", "kind": None}]; F.save(d, s)
    assert F.fallback_reason(d, 5) is None                          # an issue is waiting: no fallback
    s["ready"] = []; F.save(d, s)
    task = {"claimed": "BB_x_n5", "type": "bluebook_routes", "params": {"params_file": "/p", "workdir": "/w"}}
    fq = Q({"bluebook_routes": [task]})
    F.q = fq
    got = F.claim_fallback("Ann", d, "test")
    assert [t["claimed"] for t in got] == ["BB_x_n5"]
    c = fq.calls[0]
    assert c[c.index("--type") + 1] == "bluebook_routes" and int(c[c.index("--batch") + 1]) <= F.FALLBACK_BATCH
    s = F.load(d); s["ready"] = [{"task_id": f"BB_{i}", "kind": "bluebook_routes"} for i in range(6)]; F.save(d, s)
    n = len(fq.calls)
    assert F.claim_fallback("Ann", d, "test") == [] and len(fq.calls) == n          # cap: width + 1 held
    s["ready"] = []; F.save(d, s)
    fq.t = {}
    assert F.claim_fallback("Ann", d, "test") == []
    assert "bluebook_routes" in F.load(d)["fallback_empty"]
    n = len(fq.calls)
    assert F.claim_fallback("Ann", d, "test") == [] and len(fq.calls) == n          # empty: not asked for 30 min
    s = F.load(d); s["fallback_empty"] = {}; F.save(d, s)
    s["stopping"] = True; F.save(d, s)
    assert F.claim_fallback("Ann", d, "test") == [] and len(fq.calls) == n          # not while stopping
    s["stopping"] = False; F.save(d, s)
    F.engine_for = lambda who, qm=None: "gemini"
    assert F.claim_fallback("Ann (Gemini 3 Pro, high)", d, "test") == [] and len(fq.calls) == n   # no Gemini lanes
    F.engine_for = lambda who, qm=None: "codex"                     # Codex single-shot lanes, once calibrated
    fq.t = {"bluebook_routes": [task]}
    assert [t["claimed"] for t in F.claim_fallback("Ann (GPT-6.1 Terra, xhigh)", d, "test")] == ["BB_x_n5"]
    print("ok   fallback: no work / LoC failing / nothing ready -> bluebook_routes claimed, capped; Claude and Codex")


def test_claim_into_fallback(tmp):
    F = load_feeder(tmp / "feedg")
    F.claim_rail = lambda who, d: []
    F.claim_tasks = lambda who, d, n: 0                  # no market_local work open
    F.claim_fallback = lambda who, d, why: [{"claimed": "BB_a", "type": "bluebook_routes", "why": why}]

    class Feed:
        who, d = "Ann", feeder_state(F, "Ann")

        def __init__(self):
            self.added = []

        def add(self, ts):
            self.added += ts

        def inflight(self):
            return 0
    fd = Feed()
    assert F.claim_into(fd, 8) == 1 and fd.added[0]["claimed"] == "BB_a"
    F.claim_fallback = lambda who, d, why: []
    assert F.claim_into(Feed(), 8) == 0                   # nothing anywhere: the feeder's usual "no work"
    print("ok   claim_into: with no market_local work the round takes fallback tasks instead")


def test_ready_and_finish(tmp):
    F = load_feeder(tmp / "feedh")
    W = tmp / "wh"
    pf = tmp / "ph.json"
    pf.write_text(json.dumps(P1))
    F.bluebook_tasks.prepare = lambda P, W_: [{"path": "/x/p1a.jpg", "image": 1, "page_seq": 1, "page_id": P1["task_id"],
                                               "box": "top", "kind": "bluebook_routes", "role": "core"}]
    t = {"claimed": P1["task_id"], "type": "bluebook_routes", "params": {"params_file": str(pf), "workdir": str(W)}}
    d = feeder_state(F, "Bo", ready=[{"task_id": "ML_a_18900101e1", "params_file": "/p", "workdir": "/w", "regions": 2}])
    t2, pr, _, z = F.pre_one(t)
    assert pr.returncode == 0 and z
    assert F.after_one(d, "", t2, pr, z)[0] == "ready"
    s = F.load(d)
    assert s["ready"][-1]["task_id"] == P1["task_id"] and s["ready"][0]["task_id"] == "ML_a_18900101e1"   # behind issues
    F.q = Q({})
    (W / "out").mkdir(parents=True, exist_ok=True)
    bad = json.loads(json.dumps(A1)); bad["routes"][0]["total_mi"] = "x"
    (W / "out" / "routes.json").write_text(json.dumps(bad))
    s["ready"] = s["ready"][::-1]; F.save(d, s)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_next(argparse.Namespace(who="Bo", wait=0, one=True, brief=True, tsv=True))
    assert f"START {P1['task_id']}" in out.getvalue() and "routes.json" in out.getvalue(), out.getvalue()
    try:
        quiet(F.cmd_finish, argparse.Namespace(who="Bo", id=P1["task_id"], tokens=0, notes="", next=False, brief=False, tsv=True))
        raise AssertionError("no FIX NEEDED")
    except SystemExit as e:
        assert "FIX NEEDED" in str(e)
    (W / "out" / "routes.json").write_text(json.dumps(A1))
    quiet(F.cmd_finish, argparse.Namespace(who="Bo", id=P1["task_id"], tokens=5, notes="", next=False, brief=False, tsv=True))
    e = F.load(d)["submit_pending"][-1]
    assert e["id"] == P1["task_id"] and e["items"] == sum(len(r["places"]) for r in A1["routes"]), e
    print("ok   bluebook task: prepared -> ready behind market issues -> START -> finish checks and queues it")


def test_single_reader(tmp):
    import importlib.util
    spec = importlib.util.spec_from_file_location("sr_bb", ROOT / "scripts" / "markets" / "single_reader.py")
    SR = importlib.util.module_from_spec(spec); spec.loader.exec_module(SR)
    W = tmp / "ws"
    (W / "img").mkdir(parents=True)
    (W / "img" / "p1a.jpg").write_bytes(b"\xff\xd8x")
    pf = tmp / "ps.json"; pf.write_text(json.dumps(P1))
    it = {"task_id": P1["task_id"], "params_file": str(pf), "workdir": str(W), "kind": "bluebook_routes",
          "zooms": [{"path": str(W / "img" / "p1a.jpg"), "image": 1, "page_seq": 1, "box": "top", "role": "core"}]}
    replies = [{"ok": True, "text": "```json\n{\"routes\": [{\"route\": 1}]}\n```", "tokens": 10, "cost": 0.01},
               {"ok": True, "text": json.dumps(A1), "tokens": 12, "cost": 0.01}]
    calls, fin, models = [], [], []
    SR.single_call = lambda c, model, *a, **k: (calls.append(c), models.append(model), replies[len(calls) - 1])[2]
    SR.feeder = lambda *a, **k: (fin.append(a), (0, "DONE"))[1]
    a = argparse.Namespace(who="Di", model="opus", effort="high", cmd="claude", engine="claude", issues=1)
    quiet(SR.one_issue, a, it)
    assert len(calls) == 2 and "failed the format check" in calls[1][-1]["text"]
    assert calls[0][0]["text"].startswith("AUTOMOBILE ROAD GUIDE ROUTES")
    assert models[0] == SR.pages_conf()[0]                # the pages model (reader_settings.json), not the issue model
    assert fin and fin[0][0] == "finish" and fin[0][1] == P1["task_id"]
    assert len(json.load(open(W / "out" / "routes.json"))["routes"]) == len(A1["routes"])
    print("ok   single_reader: bluebook task read in one call with the pages model, retried once, written, finished")


def test_salvage():
    """a reading whose only fault is a complete route ending off its printed total is kept, that route set incomplete
    with total_check; any other fault is still refused (2026-12-18)"""
    i = next(k for k, r in enumerate(A1["routes"]) if r.get("complete") is True and isinstance(r.get("total_mi"), (int, float)))
    bad = json.loads(json.dumps(A1))
    bad["routes"][i]["total_mi"] = round(bad["routes"][i]["total_mi"] + 2.0, 1)
    bad["routes"][i]["places"][-1].pop("note", None)
    errs = BB.validate(P1, bad)
    assert errs and all(BB.TOTAL_MISMATCH in e for e in errs), errs
    out = BB.salvage(P1, bad, errs)
    assert out is not None and BB.validate(P1, out) == []
    r = out["routes"][i]
    assert r["complete"] is False and "header total" in r["total_check"]
    assert bad["routes"][i]["complete"] is True                        # the reply itself is not changed
    assert [x.get("places") for x in out["routes"]] == [x.get("places") for x in bad["routes"]]
    worse = json.loads(json.dumps(bad))
    worse["routes"][0]["places"][0]["page"] = 99                       # another fault too: no salvage
    assert BB.salvage(P1, worse, BB.validate(P1, worse)) is None
    assert BB.salvage(P1, A1, []) is None
    print("ok   salvage: a route-total mismatch alone is kept as incomplete with total_check; other faults refused")


def test_starved(tmp):
    F = load_feeder(tmp / "feeds")
    F.loc_rate.HEALTH = tmp / "lhs.json"
    d = feeder_state(F, "Ann", started_at_ts=time.time())
    s = F.load(d); s["width"] = 4; s["handed"] = {"x": {"kind": None}}; s["ml_ready_at"] = time.time(); F.save(d, s)
    assert F.fallback_reason(d, 5) is None                            # starved, but only just
    F._STARVED_SINCE[str(d)] -= F.FALLBACK_STARVED + 1
    assert F.fallback_reason(d, 5).startswith("lanes starved: 1 of 4 reading")
    s["ready"] = [{"task_id": "ML_a", "kind": None}]; F.save(d, s)
    assert F.fallback_reason(d, 5) is None and str(d) not in F._STARVED_SINCE   # an issue is waiting: clock reset
    s["ready"] = []; s["handed"] = {str(k): {"kind": None} for k in range(4)}; F.save(d, s)
    assert F.fallback_reason(d, 5) is None and str(d) not in F._STARVED_SINCE   # every lane busy
    print("ok   fallback: lanes idle with nothing ready for FALLBACK_STARVED s -> fallback, reset when busy or fed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        test_validate()
        test_salvage()
        test_score()
        test_finalize_and_check(t)
        test_prepare(t)
        test_shards_and_seed()
        test_queue_source(t)
        test_loc_health(t)
        test_fallback_claim(t)
        test_claim_into_fallback(t)
        test_starved(t)
        test_ready_and_finish(t)
        test_single_reader(t)
    print("all ok")
