"""rail_town / rail_segment tasks (2026-12-13, notes/rail_dates.md): validator, prompt, reply parsing, the feeder's
rail claim (ahead of market_local, capped), preparation, hand-out at the front, finish, the single-shot reader, crop
geometry and the town-date matching. No network, no real queue, no model.

  python3 scripts/tests/test_rail_tasks.py
"""
import argparse, contextlib, datetime as dt, io, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "rail_dates"))
import rail_tasks as RT  # noqa: E402
import rail_sources as RS  # noqa: E402
import match_segments as MS  # noqa: E402
from test_queue_speed import load_feeder, feeder_state  # noqa: E402

TOWN_P = {"task_id": "RT_toledo_IA", "type": "rail_town", "schema": "rail_town/v1", "town_key": "toledo_IA",
          "town": "Toledo", "state": "Iowa", "gnis_id": "462271", "names_searched": ["Toledo"], "rail_lo": 1872,
          "rail_hi": 1877, "hf_dir": "rail_sources/rail_town/toledo_IA",
          "crops": [{"image": 1, "file": "01.jpg", "label": "Poor's Manual of the Railroads, 1880 edition",
                     "ia_identifier": "poorsmanualofr1880newyuoft", "leaf": 993, "box": [0, 0, 1, 0.2],
                     "page_url": "https://archive.org/details/poorsmanualofr1880newyuoft/page/n993",
                     "ocr_text": "TOLEDO AND NORTH-WESTERN RAILWAY. Line of Road.- Toledo, la., to Tama, la 3 miles. "
                                 "Opened January 1, 1872, and operated as a branch"},
                    {"image": 2, "file": "02.jpg", "label": "Railroad Gazette, 1873-01-18",
                     "ia_identifier": "sim_railway-age_1873-01-18_5", "leaf": 7, "box": [0, 0, 1, 0.2],
                     "ocr_text": "nothing here"}]}
SEG_P = {"task_id": "RS_x_n5", "type": "rail_segment", "schema": "rail_segment/v1", "page_key": "x_n5",
         "label": "Railroad Gazette, 1880-01-16", "record_year": 1879, "ia_identifier": "sim_railway-age_1880-01-16_12",
         "leaf": 5, "page_url": "u", "hf_dir": "rail_sources/rail_segment/x_n5",
         "crops": [{"image": 1, "file": "01.jpg", "column": 1}, {"image": 2, "file": "02.jpg", "column": 1}]}
GOOD = {"rows": [{"image": 1, "road": "Toledo and North-Western Railway", "from": "Toledo", "to": "Tama",
                  "town_named": True, "reaches_town": True, "event": "opened", "date": "1872-01-01", "quote": "Opened January 1, 1872"}],
        "none_found": False, "notes": None}


def test_validate():
    assert RT.validate(TOWN_P, GOOD) == []
    assert RT.validate(TOWN_P, {"rows": [], "none_found": True}) == []
    bad = json.loads(json.dumps(GOOD))
    bad["rows"][0].update(date="Jan 1872", event="opening", image=3, town_named="yes")
    e = " ".join(RT.validate(TOWN_P, bad))
    assert "date" in e and "event" in e and "image" in e and "town_named" in e, e
    assert RT.validate(TOWN_P, {"rows": [], "none_found": False})
    assert RT.validate(TOWN_P, {"rows": GOOD["rows"], "none_found": True})
    for d, ok in (("1877/1878", True), ("1885-06/1886-05", True), ("1878/1877", False), ("1872-13", False),
                  ("1700", False), ("1872-01-32", False)):
        x = json.loads(json.dumps(GOOD)); x["rows"][0]["date"] = d
        assert (RT.validate(TOWN_P, x) == []) == ok, (d, RT.validate(TOWN_P, x))
    seg = {"rows": [{"image": 2, "state": "Iowa", "company": "B., C. R. & N.", "from": "Iowa Falls",
                     "to": "Estherville", "miles": 112.0, "date": "", "event": ""}], "none_found": False}
    assert RT.validate(SEG_P, seg) == []
    seg["rows"][0]["miles"] = "112"
    assert RT.validate(SEG_P, seg)
    print("ok   validate: rail_town and rail_segment rules (dates, events, images, none_found)")


def test_parse_and_finalize():
    d = RT.parse_reply("Here it is:\n```json\n" + json.dumps(GOOD) + "\n```")
    assert d == GOOD
    try:
        RT.parse_reply("no json")
        raise AssertionError("parsed")
    except ValueError:
        pass
    f = RT.finalize(TOWN_P, GOOD)
    r = f["rows"][0]
    assert r["ia_identifier"] == "poorsmanualofr1880newyuoft" and r["page_leaf"] == 993 and r["quote_ocr"] == 1.0
    assert f["town_key"] == "toledo_IA" and f["schema"] == "rail_town/v1"
    assert RT.validate(TOWN_P, f) == []         # a finalized file validates again (finish after a single-shot write)
    assert RT.quote_match("opened in 1899 to Nowhere", "nothing at all") == 0.0
    print("ok   parse_reply (fences, commentary), finalize adds the source and quote_ocr")


def test_prompt():
    imgs = [{"path": "/w/img/01.jpg", "image": 1}, {"path": "/w/img/02.jpg", "image": 2}]
    p = RT.agent_prompt(TOWN_P, imgs, "/w")
    assert "NOT A NEWSPAPER ISSUE" in p and "/w/out/rail.json" in p and "/w/img/02.jpg" in p and "Toledo, Iowa" in p
    assert "OCR:" in RT.task_block(TOWN_P, imgs)
    assert "record of 1879" in RT.task_block(SEG_P, imgs)
    print("ok   prompts: agent prompt names the images and out/rail.json; task blocks")


def test_prepare(tmp):
    src = tmp / "hf"
    src.mkdir()
    (src / "a.jpg").write_bytes(b"jpg")
    pf = tmp / "p.json"
    pf.write_text(json.dumps(TOWN_P))
    got = []
    imgs = RT.prepare(str(pf), str(tmp / "w"), download=lambda p: (got.append(p), str(src / "a.jpg"))[1])
    assert got == ["rail_sources/rail_town/toledo_IA/01.jpg", "rail_sources/rail_town/toledo_IA/02.jpg"]
    assert [z["image"] for z in imgs] == [1, 2] and os.path.exists(imgs[0]["path"])
    print("ok   prepare downloads each crop from its HF folder into the work dir")


class Q:
    """fake queue: claim answers per type; records calls"""
    def __init__(self, tasks_by_type):
        self.t, self.calls = tasks_by_type, []

    def __call__(self, *args, timeout=600):
        self.calls.append(args)
        if args[0] == "claim":
            t = args[args.index("--type") + 1]
            x = self.t.get(t)
            if x is None:
                return subprocess.CompletedProcess(args, 3, "NO WORK OPEN\n", "")
            return subprocess.CompletedProcess(args, 0, json.dumps({"tasks": x, "n": len(x)}), "")
        return subprocess.CompletedProcess(args, 0, "DONE\n", "")


def test_claim_rail(tmp):
    F = load_feeder(tmp / "feed")
    F.engine_for = lambda who, qm=None: "claude"
    task = {"claimed": "RT_toledo_IA", "type": "rail_town", "params": {"params_file": "/p", "workdir": "/w"}}
    fq = Q({"rail_town": [task]})
    F.q = fq
    d = feeder_state(F, "Ann")
    got = F.claim_rail("Ann", d)
    assert [t["claimed"] for t in got] == ["RT_toledo_IA"], got
    c = fq.calls[0]
    assert c[c.index("--type") + 1] == "rail_town" and c[c.index("--batch") + 1] == str(F.RAIL_BATCH)
    assert F.claim_rail("Ann", d) == []          # throttled: RAIL_EVERY
    s = F.load(d); s["rail_claim_at"] = 0; F.save(d, s)
    fq.t = {}                                    # nothing open: both types tried, then not asked for an hour
    assert F.claim_rail("Ann", d) == []
    s = F.load(d)
    assert set(s["rail_empty"]) == {"rail_town", "rail_segment"}, s
    s["rail_claim_at"] = 0; s["rail_empty"] = {}; F.save(d, s)
    s["ready"] = [{"task_id": f"RT_{i}", "kind": "rail_town"} for i in range(F.RAIL_HELD)]; F.save(d, s)
    n = len(fq.calls)
    assert F.claim_rail("Ann", d) == [] and len(fq.calls) == n      # cap: RAIL_HELD unread rail tasks held
    s["ready"], s["rail_claim_at"], s["solo"] = [], 0, True; F.save(d, s)
    assert F.claim_rail("Ann", d) == [] and len(fq.calls) == n      # never in solo mode
    s["solo"] = False; F.save(d, s)
    F.engine_for = lambda who, qm=None: "codex"
    assert F.claim_rail("Ann (GPT-6.1 Terra, xhigh)", d) == [] and len(fq.calls) == n   # Claude readers only
    print("ok   claim_rail: own --type claim, throttled, capped, skips empty types, Claude only, not solo")


def test_claim_into_rail_first(tmp):
    F = load_feeder(tmp / "feed2")
    order = []
    F.claim_rail = lambda who, d: (order.append("rail"), [{"claimed": "RT_a", "type": "rail_town",
                                                          "params": {"params_file": "/p", "workdir": "/w"}}])[1]
    F.claim_tasks = lambda who, d, n: (order.append("ml"), [])[1]

    class Feed:
        who, d = "Ann", tmp

        def __init__(self):
            self.added = []

        def add(self, ts):
            self.added += ts

        def inflight(self):
            return 0
    fd = Feed()
    F.claim_into(fd, 8)
    assert order == ["rail", "ml"] and [t["claimed"] for t in fd.added] == ["RT_a"]
    print("ok   claim_into: rail tasks are claimed before the round's market_local issues")


def test_prepare_ready_finish(tmp):
    F = load_feeder(tmp / "feed3")
    W = tmp / "w3"
    pf = tmp / "p3.json"
    pf.write_text(json.dumps(TOWN_P))
    F.rail_tasks.prepare = lambda P, W_: [{"path": "/x/01.jpg", "image": 1, "page_seq": 1, "page_id": "RT", "box": None,
                                           "kind": "rail_town"}]
    t = {"claimed": "RT_toledo_IA", "type": "rail_town", "params": {"params_file": str(pf), "workdir": str(W)}}
    d = feeder_state(F, "Bo", ready=[{"task_id": "ML_a_18900101e1", "params_file": "/p", "workdir": "/w", "regions": 2}])
    t2, pr, _, z = F.pre_one(t)
    assert pr.returncode == 0 and z
    assert F.after_one(d, "", t2, pr, z)[0] == "ready"
    s = F.load(d)
    assert s["ready"][0]["task_id"] == "RT_toledo_IA" and s["ready"][0]["kind"] == "rail_town", s["ready"]
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_next(argparse.Namespace(who="Bo", wait=0, one=True, brief=True, tsv=True))
    assert "START RT_toledo_IA" in out.getvalue() and "out/rail.json" in out.getvalue(), out.getvalue()
    F.q = Q({})
    # finish: invalid file -> FIX NEEDED; valid -> queued for the next done-many with its rows
    (W / "out").mkdir(parents=True, exist_ok=True)
    bad = json.loads(json.dumps(GOOD)); bad["rows"][0]["date"] = "about 1872"
    (W / "out" / "rail.json").write_text(json.dumps(bad))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            F.cmd_finish(argparse.Namespace(who="Bo", id="RT_toledo_IA", tokens=0, notes="", next=False, brief=False, tsv=True))
        raise AssertionError("no FIX NEEDED")
    except SystemExit as e:
        assert "FIX NEEDED" in str(e)
    (W / "out" / "rail.json").write_text(json.dumps(GOOD))
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_finish(argparse.Namespace(who="Bo", id="RT_toledo_IA", tokens=5, notes="", next=False, brief=False, tsv=True))
    s = F.load(d)
    e = s["submit_pending"][-1]
    assert e["id"] == "RT_toledo_IA" and e["items"] == 1 and "rail_town" in e["notes"], e
    stored = json.load(open(W / "out" / "rail.json"))
    assert stored["rows"][0]["ia_identifier"] == "poorsmanualofr1880newyuoft" and stored["task_id"] == "RT_toledo_IA"
    # a rail task whose images cannot be read here is released, not handed out
    F.rail_tasks.prepare = lambda P, W_: (_ for _ in ()).throw(OSError("no HF"))
    t3, pr3, _, z3 = F.pre_one(dict(t, claimed="RT_b"))
    assert F.after_one(d, "", t3, pr3, z3)[0] == "release"
    print("ok   rail task: prepared -> front of ready -> START with its own prompt -> finish checks and queues it")


def test_no_reading_released(tmp):
    F = load_feeder(tmp / "feed4")
    W = tmp / "w4"
    (W / "out").mkdir(parents=True)
    pf = tmp / "p4.json"; pf.write_text(json.dumps(TOWN_P))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    d = feeder_state(F, "Cy", handed={"RT_toledo_IA": {"task_id": "RT_toledo_IA", "params_file": str(pf), "workdir": str(W),
                                                       "regions": 2, "kind": "rail_town", "at": now}})
    F.q = Q({})
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            F.cmd_finish(argparse.Namespace(who="Cy", id="RT_toledo_IA", tokens=0, notes="", next=False, brief=False, tsv=True))
    except SystemExit as e:
        assert e.code == 4
    assert "NO READING" in out.getvalue() and any(c[0] == "release" for c in F.q.calls)
    assert "RT_toledo_IA" not in F.load(d)["handed"]
    print("ok   finish without rail.json: NO READING, released")


def test_single_reader(tmp):
    import importlib.util
    spec = importlib.util.spec_from_file_location("sr_test", ROOT / "scripts" / "markets" / "single_reader.py")
    SR = importlib.util.module_from_spec(spec); spec.loader.exec_module(SR)
    W = tmp / "w5"
    (W / "img").mkdir(parents=True)
    (W / "img" / "01.jpg").write_bytes(b"\xff\xd8x")
    pf = tmp / "p5.json"; pf.write_text(json.dumps(TOWN_P))
    it = {"task_id": "RT_toledo_IA", "params_file": str(pf), "workdir": str(W), "kind": "rail_town",
          "zooms": [{"path": str(W / "img" / "01.jpg"), "image": 1}]}
    replies = [{"ok": True, "text": "```json\n{\"rows\": []}\n```", "tokens": 10, "cost": 0.01},
               {"ok": True, "text": json.dumps(GOOD), "tokens": 12, "cost": 0.01}]
    calls, fin = [], []
    SR.single_call = lambda c, *a, **k: (calls.append(c), replies[len(calls) - 1])[1]
    SR.feeder = lambda *a, **k: (fin.append(a), (0, "DONE RT_toledo_IA: 1 rows."))[1]
    a = argparse.Namespace(who="Di", model="sonnet", effort="medium", cmd="claude", engine="claude", issues=1)
    with contextlib.redirect_stdout(io.StringIO()):
        SR.one_issue(a, it)
    assert len(calls) == 2 and "failed the format check" in calls[1][-1]["text"]
    assert calls[0][0]["text"].startswith("RAILROAD OPENING DATES") and calls[0][0].get("cache_control")
    assert any(x.get("type") == "image" for x in calls[0])
    assert fin and fin[0][0] == "finish" and fin[0][1] == "RT_toledo_IA"
    assert json.load(open(W / "out" / "rail.json"))["rows"][0]["date"] == "1872-01-01"
    print("ok   single_reader: rail task read in one call, retried once on a bad reply, written, finished")


def test_crop_geometry():
    hocr = ('<div class="ocr_page" title="bbox 0 0 1000 2000">'
            '<p class="ocr_par" title="bbox 100 100 900 300">'
            '<span class="ocrx_word" title="bbox 100 100 200 120">Road</span>'
            '<span class="ocrx_word" title="bbox 210 100 300 120">opened</span>'
            '<span class="ocrx_word" title="bbox 310 100 380 120">to</span>'
            '<span class="ocrx_word" title="bbox 390 100 470 120">Red</span>'
            '<span class="ocrx_word" title="bbox 480 100 560 120">Cloud,</span>'
            '<span class="ocrx_word" title="bbox 570 100 640 120">1878.</span></p>')
    size, words, pars = RS.words_of(hocr)
    assert size == (1000, 2000) and len(words) == 6 and pars == [(100, 100, 900, 300)]
    idx = RS.find_words(words, "Red Cloud")
    assert idx == [[3, 4]], idx
    box = RS.crop_box(size, words, pars, idx[0])
    assert 0 <= box[0] < 0.1 and box[2] > 0.9 and box[1] < 0.05 and box[3] >= 0.15, box
    assert "opened to Red Cloud, 1878." in RS.text_in(words, box, size)
    print("ok   hOCR words, name match, crop around its paragraph, crop text")


def test_matching(tmp):
    assert MS.parse_date("1885-06/1886-05") == (1885, 6, None, "range")
    assert MS.parse_date("1872-01-01")[3] == "day" and MS.parse_date("x") is None
    town = [{"town_key": "toledo_IA", "rows": [
        {"road": "A", "event": "built", "date": "1870"},
        {"road": "B", "event": "opened", "date": "1872-01-01", "ia_identifier": "poors"},
        {"road": "C", "event": "completed", "date": "1872"},
        {"road": "D", "event": "opened", "date": "1880-05"}]}]
    d = MS.direct_dates(town)["toledo_IA"]
    assert d["p"] == (1872, 1, 1, "day") and d["row"]["road"] == "B" and not d["secondary"] and d["n_roads"] == 3
    d2 = MS.direct_dates([{"town_key": "x", "rows": [{"road": "A", "event": "track laid", "date": "1883"}]}])["x"]
    assert d2["secondary"] and d2["p"][0] == 1883
    d3 = MS.direct_dates([{"town_key": "v", "rows": [         # a road's first-section date is not the town's
        {"road": "FE&MV", "event": "opened", "date": "1871-08", "reaches_town": False},
        {"road": "FE&MV", "event": "opened", "date": "1883", "reaches_town": True}]}])["v"]
    assert d3["p"][0] == 1883
    assert MS.vs_atack(1872, 1872, 1877) == "at_lower" and MS.vs_atack(1879, 1868, 1872) == "after"
    assert MS.postal_of("Iowa") == "IA" and MS.postal_of("Neb.") == "NE" and MS.postal_of("Dak") in ("ND", "SD")
    assert MS.clean_place("Stillwater Junction (opp. Hudson)") == "Stillwater"
    towns = [{"town_key": "toledo_IA", "town": "Toledo", "state": "Iowa", "gnis_id": "462271", "rail_lo": "1872",
              "rail_hi": "1877", "lat": "42.0", "lon": "-92.5"}]
    seg = {"toledo_IA": {"p": (1871, None, None, "record_year"), "row": {"company": "X", "from": "A", "to": "B"},
                         "result": {}}}
    rows = MS.combine(towns, MS.direct_dates(town), seg)
    assert rows[0]["rail_year"] == 1871 and rows[0]["source"].startswith("segment") and rows[0]["precision"] == "record_year"
    rows = MS.combine(towns, MS.direct_dates(town), {})
    assert rows[0]["rail_date"] == "1872-01-01" and rows[0]["source"] == "poors" and rows[0]["vs_atack"] == "at_lower"
    print("ok   matching: date parsing, earliest opened/completed over roads, segment vs direct, Atack comparison")


def test_segment_geocode():
    """a segment's termini geocoded in GNIS; a town in the corridor with an Atack line of the year is dated"""
    towns = [{"town_key": "tama_IA", "town": "Tama", "state": "Iowa", "gnis_id": "1", "rail_lo": "1858", "rail_hi": "1863",
              "lat": "41.9669", "lon": "-92.5769"}]
    a, b = MS.geocode("Cedar Rapids", "IA"), MS.geocode("Marshalltown", "IA")
    assert a and b, (a, b)
    MS.line_year_ok = lambda lat, lon, y: True            # (the Atack shapefile is tested by the real run)
    res = [{"type": "rail_segment", "record_year": 1862,
            "rows": [{"state": "Iowa", "company": "C. & N.-W.", "from": "Cedar Rapids", "to": "Marshalltown",
                      "miles": 68, "date": ""}]}]
    best, st = MS.segment_dates(res, towns)
    assert "tama_IA" in best and best["tama_IA"]["p"][0] == 1862 and st["geocoded"] == 1, (best, st)
    res[0]["rows"][0]["to"] = "Dubuque"                   # Tama is not between Cedar Rapids and Dubuque
    assert "tama_IA" not in MS.segment_dates(res, towns)[0]
    print("ok   segments: termini geocoded by name + state; corridor test")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        test_validate()
        test_parse_and_finalize()
        test_prompt()
        test_prepare(t)
        test_claim_rail(t)
        test_claim_into_rail_first(t)
        test_prepare_ready_finish(t)
        test_no_reading_released(t)
        test_single_reader(t)
        test_crop_geometry()
        test_matching(t)
        test_segment_geocode()
    print("all ok")
