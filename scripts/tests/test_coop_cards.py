"""coop_cards tasks (2026-12-17, work/types/coop_cards.md): the validator and gold scorer, the task list and queue seed
files, the queue's "pages" source with params_json and the done-time check, the feeder's hand-out and finish, and the
single-shot reader. No network, no real queue, no model.

  python3 scripts/tests/test_coop_cards.py
"""
import argparse, contextlib, csv, gzip, io, json, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "coops"))
sys.path.insert(0, str(ROOT / "scripts"))
import coop_tasks as CT  # noqa: E402
import coop_seed_queue as SQ  # noqa: E402
from test_queue_speed import load_feeder, feeder_state  # noqa: E402
from test_bluebook_routes import load_queue, Q  # noqa: E402

GOLD = ROOT / "work" / "gold" / "coop_cards"
GP = json.load(open(GOLD / "params.json"))["tasks"]
P1 = GP[0]
A1 = json.load(open(GOLD / "answers" / f"{P1['task_id']}.json"))


def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        r = f(*a, **k)
    return r, out.getvalue()


def cp(x):
    return json.loads(json.dumps(x))


def test_validate():
    for P in GP:
        A = json.load(open(GOLD / "answers" / f"{P['task_id']}.json"))
        assert CT.validate(P, A) == [], (P["task_id"], CT.validate(P, A)[:3])
    bad = cp(A1)
    bad["cards"][1]["images"] = bad["cards"][0]["images"][:1]          # an image twice, another in nothing
    e = CT.validate(P1, bad)
    assert any("more than one place" in x for x in e) and any("no card" in x for x in e), e
    bad = cp(A1)
    c = next(c for c in bad["cards"] if c["organized_year"])
    c["organized_year"] += 3                                           # a year not written on the card
    assert any("organized_year" in x for x in CT.validate(P1, bad))
    bad = cp(A1)
    bad["cards"][0]["state"] = "Iowa"
    assert any("two-letter" in x for x in CT.validate(P1, bad))
    bad = cp(A1)
    bad["cards"][0]["business"] = ["elevator"]
    assert any("business" in x for x in CT.validate(P1, bad))
    bad = cp(A1)
    c = next(c for c in bad["cards"] if c["ceased_year"])
    c["ceased_between"] = [c["ceased_year"] - 1, c["ceased_year"]]     # one year and a range
    assert any("not both" in x for x in CT.validate(P1, bad))
    bad = cp(A1)
    bad["skipped"] = [99]
    assert any("does not exist" in x for x in CT.validate(P1, bad))
    print("ok   validate: gold passes; doubled/missing images, unwritten years, state names, unknown lines refused")


def test_score():
    with tempfile.TemporaryDirectory() as t:
        for P in GP:
            d = Path(t) / P["task_id"]
            d.mkdir()
            (d / "cards.json").write_text((GOLD / "answers" / f"{P['task_id']}.json").read_text())
        ok, out = quiet(CT.score_dirs, str(GOLD), t)
        assert ok and '"pass": true' in out, out
        f = Path(t) / GP[0]["task_id"] / "cards.json"
        d = json.loads(f.read_text())
        for c in d["cards"]:                                           # every organized year off by one
            if c.get("organized_year"):
                c["organized_year"] += 1
                c["organized"] = str(c["organized_year"])
        f.write_text(json.dumps(d))
        ok, out = quiet(CT.score_dirs, str(GOLD), t)
        assert not ok and '"pass": false' in out
        os.remove(f)
        ok, _ = quiet(CT.score_dirs, str(GOLD), t)
        assert not ok
    g = {"cards": [{"frames": ["a"], "name": "Farmers Elevator Co.", "town": "X", "state": "IA", "business": ["grain"],
                    "organized_year": 1910, "ceased_year": None, "unsure": ["ceased_year"],
                    "alt": {"name": ["Farmers Cooperative Elevator Company"]}}]}
    r = {"cards": [{"frames": ["a"], "name": "Farmers Cooperative Elevator Company", "town": "X", "state": "IA",
                    "business": ["purchasing", "grain"], "organized_year": 1910, "ceased_year": 1920}]}
    s = CT.score(g, r)
    assert s["name_ok"] == s["business_ok"] == s["organized_year_ok"] == 1 and s["ceased_year_n"] == 0, s
    g2 = {"cards": [{"frames": ["a", "b", "c"], "name": "X", "state": "IA", "business": ["grain"]}]}
    r2 = {"cards": [{"frames": ["a", "b"], "name": "X", "state": "IA", "business": ["grain"]},
                    {"frames": ["c"], "name": "X", "state": "IA", "business": ["grain"]}]}
    s = CT.score(g2, r2)
    assert s["cards_read"] == 1 and s["cards_split"] == 1, s                  # a "Card 2" split is not an extra card
    assert (GOLD / "score_cmd.txt").read_text().strip().startswith("python3 scripts/coops/coop_tasks.py score")
    n = sum(len(json.load(open(GOLD / "answers" / f"{P['task_id']}.json"))["cards"]) for P in GP)
    assert len(GP) >= 3 and n >= 30, n
    print(f"ok   score: {len(GP)} gold tasks, {n} cards; scored against itself passes, wrong years / a missing task "
          "fail; unsure fields skipped, alt names and any shared line accepted")


def test_finalize_and_check(tmp):
    W = tmp / "w0"
    pf = tmp / "p0.json"
    pf.write_text(json.dumps(P1))
    raw = cp(A1)
    for c in raw["cards"]:
        c.pop("frames", None)
    CT.write(str(W), P1, raw)
    errs, n = CT.check_out(str(pf), str(W / "out"))
    assert errs == [] and n == len(A1["cards"]), errs
    d = json.load(open(W / "out" / "cards.json"))
    assert d["task_id"] == P1["task_id"] and d["cards"][0]["frames"] == A1["cards"][0]["frames"]
    assert all(f.startswith("T947-") for c in d["cards"] for f in c["frames"])
    assert CT.check_out(str(pf), str(tmp / "nowhere"))[0]
    sk = cp(raw)                                                       # a skipped frame (a state's title target)
    last = sk["cards"].pop()
    sk["skipped"] = last["images"]
    CT.write(str(W), P1, sk)
    errs, n = CT.check_out(str(pf), str(W / "out"))
    d = json.load(open(W / "out" / "cards.json"))
    assert errs == [] and d["skipped"] == last["images"] and d["skipped_frames"] == A1["cards"][-1]["frames"], errs
    print("ok   write/check_out: frame ids added to every card and skipped image; the written file passes check_out; "
          "missing file refused")


def test_prepare(tmp):
    from PIL import Image
    src = tmp / "src.jpg"
    Image.new("L", (300, 160), "white").save(src)
    P = dict(P1, task_id="CC_x", cards=[["T947-0021-00001", "T947-0021-00002"], ["T947-0021-00003"]])
    pf = tmp / "pp.json"
    pf.write_text(json.dumps(P))
    got = []
    imgs = CT.prepare(str(pf), str(tmp / "wp"), download=lambda p: (got.append(p), str(src))[1])
    assert got == [f"coops/t947/images/reel21/T947-0021-0000{i}.jpg" for i in (1, 2, 3)], got
    assert [(z["image"], z["page_seq"]) for z in imgs] == [(1, 1), (2, 1), (3, 2)]
    assert CT.image_labels(imgs)[2] == "group 2, frame T947-0021-00003"
    text = CT.rules() + "\n\n" + CT.task_block(P, imgs)
    assert "- group 1: image 1 (T947-0021-00001), image 2 (T947-0021-00002)" in text
    assert CT.parse_reply("```json\n" + json.dumps(A1) + "\n```")["cards"]
    print("ok   prepare: each frame from its HF reel folder; groups and image numbers in the prompt")


def test_tasks_and_seed():
    rows = list(csv.DictReader(open(ROOT / "data" / "coops" / "t947_tasks.csv", encoding="utf-8")))
    ids = [r["task_id"] for r in rows]
    assert len(ids) == len(set(ids)) and len(rows) > 2000
    seen = set()
    for r in rows:
        cards = json.loads(r["cards"])
        fr = [f for g in cards for f in g]
        assert 1 <= len(cards) <= 12 and r["tier"] in "12345" and len(fr) == int(r["n_frames"]), r["task_id"]
        assert not seen & set(fr), r["task_id"]                         # no frame in two tasks
        seen |= set(fr)
    assert {g["task_id"] for g in GP} <= set(ids)
    T = SQ.rows()
    assert {str(t["tier"]) for t in T} == {"1", "2", "3", "4"}
    files = SQ.source_files(T, "held")
    src = json.loads(files["tasks/sources/coop_cards.json"])
    assert src["kind"] == "pages" and src["status"] == "held" and src["n_tasks"] == len(T) and src["id_prefix"] == "CC"
    idx = gzip.decompress(files["tasks/sources/index_coop_cards.tsv.gz"]).decode().splitlines()
    assert idx[0].split("\t") == list(SQ.COLUMNS) and len(idx) == len(T) + 1
    print(f"ok   task list ({len(rows)} tasks, {len(seen)} frames, none twice) and seed files ({len(T)} tasks, tiers 1-4)")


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
    assert "coop_cards" in q.CALIBRATED_TYPES and q.gold_dir("coop_cards")
    name, src = [(n, s) for n, s in q.load_sources() if s["type"] == "coop_cards"][0]
    c = q.source_candidates(src, set(), set(), 10)
    assert [x[0] for x in c] == [r["task_id"] for r in pick[:2]]          # tier 1 first
    (wt / "calibration" / "ann__coop_cards.json").write_text(json.dumps({"pass": True}))
    got, _ = quiet(q.claim_one, SimpleNamespace(who="Ann", type="coop_cards", pilot=False, no_status=True, batch=None))
    tid = got["claimed"]
    P = json.loads(Path(got["params"]["params_file"]).read_text())
    row = next(r for r in pick if r["task_id"] == tid)
    assert P["cards"] == json.loads(row["params_json"])["cards"] and P["reel"] and P["hf_dir"] == CT.HF_DIR
    res = tmp / "res"
    res.mkdir()
    (res / "cards.json").write_text(json.dumps({"cards": [{"images": [1], "name": "X", "state": "Iowa",
                                                           "business": ["grain"]}]}))
    try:
        quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
        raise AssertionError("done accepted an invalid result")
    except SystemExit as e:
        assert e.code == 6
    n = len(CT.frames_of(P))
    (res / "cards.json").write_text(json.dumps({"cards": [], "skipped": list(range(1, n + 1)), "notes": "blank frames"}))
    quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
    assert json.loads((wt / "done" / f"{tid}.json").read_text())["type"] == "coop_cards"
    print("ok   queue: coop_cards pages source in tier order, params_json in the params, cards.json checked at done")


def test_fallback_order(tmp):
    F = load_feeder(tmp / "feedc")
    assert F.FALLBACK_TYPES[:2] == ("bluebook_routes", "coop_cards"), F.FALLBACK_TYPES
    F.engine_for = lambda who, qm=None: "claude"
    F.calibrate_side = lambda who, t, d: True
    d = feeder_state(F, "Ann")
    fq = Q({"coop_cards": [{"claimed": "CC_0021_00001", "type": "coop_cards", "params": {}}]})
    F.q = fq
    got = F.claim_fallback("Ann", d, "test")
    types = [c[c.index("--type") + 1] for c in fq.calls if c[0] == "claim"]
    assert types[:2] == ["bluebook_routes", "coop_cards"] and [t["claimed"] for t in got] == ["CC_0021_00001"], types
    print("ok   feeder: coop_cards claimed when bluebook_routes has no work")


def test_ready_and_finish(tmp):
    F = load_feeder(tmp / "feedh")
    W = tmp / "wh"
    pf = tmp / "ph.json"
    pf.write_text(json.dumps(P1))
    F.coop_tasks.prepare = lambda P, W_: [{"path": f"/x/{fid}.jpg", "image": n, "page_seq": g, "page_id": fid,
                                           "box": "card", "kind": "coop_cards"} for n, g, fid in CT.frames_of(P1)]
    t = {"claimed": P1["task_id"], "type": "coop_cards", "params": {"params_file": str(pf), "workdir": str(W)}}
    d = feeder_state(F, "Bo", ready=[])
    t2, pr, _, z = F.pre_one(t)
    assert pr.returncode == 0 and z
    assert F.after_one(d, "", t2, pr, z)[0] == "ready"
    F.q = Q({})
    (W / "out").mkdir(parents=True, exist_ok=True)
    bad = cp(A1); bad["cards"][0]["state"] = "Iowa"
    (W / "out" / "cards.json").write_text(json.dumps(bad))
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_next(argparse.Namespace(who="Bo", wait=0, one=True, brief=True, tsv=True))
    assert f"START {P1['task_id']}" in out.getvalue() and "cards.json" in out.getvalue(), out.getvalue()
    try:
        quiet(F.cmd_finish, argparse.Namespace(who="Bo", id=P1["task_id"], tokens=0, notes="", next=False, brief=False, tsv=True))
        raise AssertionError("no FIX NEEDED")
    except SystemExit as e:
        assert "FIX NEEDED" in str(e)
    (W / "out" / "cards.json").write_text(json.dumps(A1))
    quiet(F.cmd_finish, argparse.Namespace(who="Bo", id=P1["task_id"], tokens=5, notes="", next=False, brief=False, tsv=True))
    e = F.load(d)["submit_pending"][-1]
    assert e["id"] == P1["task_id"] and e["items"] == len(A1["cards"]), e
    print("ok   coop_cards task: prepared -> ready -> START -> finish checks and queues it")


def test_single_reader(tmp):
    import importlib.util
    spec = importlib.util.spec_from_file_location("sr_cc", ROOT / "scripts" / "markets" / "single_reader.py")
    SR = importlib.util.module_from_spec(spec); spec.loader.exec_module(SR)
    W = tmp / "ws"
    (W / "img").mkdir(parents=True)
    zs = []
    for n, g, fid in CT.frames_of(P1):
        (W / "img" / f"{fid}.jpg").write_bytes(b"\xff\xd8x")
        zs.append({"path": str(W / "img" / f"{fid}.jpg"), "image": n, "page_seq": g, "page_id": fid, "box": "card"})
    pf = tmp / "ps.json"; pf.write_text(json.dumps(P1))
    it = {"task_id": P1["task_id"], "params_file": str(pf), "workdir": str(W), "kind": "coop_cards", "zooms": zs}
    replies = [{"ok": True, "text": "```json\n{\"cards\": [{\"images\": [1], \"name\": \"X\"}]}\n```", "tokens": 10, "cost": 0.01},
               {"ok": True, "text": json.dumps(A1), "tokens": 12, "cost": 0.01}]
    calls, fin, models = [], [], []
    SR.single_call = lambda c, model, *a, **k: (calls.append(c), models.append(model), replies[len(calls) - 1])[2]
    SR.feeder = lambda *a, **k: (fin.append(a), (0, "DONE"))[1]
    a = argparse.Namespace(who="Di", model="opus", effort="high", cmd="claude", engine="claude", issues=1)
    quiet(SR.one_issue, a, it)
    assert len(calls) == 2 and "failed the format check" in calls[1][-1]["text"]
    assert calls[0][0]["text"].startswith("FARMERS' CO-OPERATIVE RECORD CARDS")
    assert models[0] == SR.pages_conf()[0]
    assert fin and fin[0][0] == "finish" and fin[0][1] == P1["task_id"]
    assert len(json.load(open(W / "out" / "cards.json"))["cards"]) == len(A1["cards"])
    print("ok   single_reader: coop_cards task read in one call with the pages model, retried once, written, finished")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        test_validate()
        test_score()
        test_finalize_and_check(t)
        test_prepare(t)
        test_tasks_and_seed()
        test_queue_source(t)
        test_fallback_order(t)
        test_ready_and_finish(t)
        test_single_reader(t)
    print("all ok")
