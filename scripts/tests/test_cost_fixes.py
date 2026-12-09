"""Tests of the 2026-12-09 cost fixes (notes/cost_map.md):
1. the Haiku page screen never fails silently: classify() says why (CLI missing, an error result, no result, a reply
   not understood, a timeout), screen_issue() records it per page (haiku_screen.json "errors"), merge() carries it into
   regions.json ("fail_reason"), and the feeder's notes and a loud alarm say it; the doctor's self-test on the bundled
   page is a WARNING, never a blocker;
2. a failed screen leaves the OCR regions as before the screen (the pre-screen behaviour), a second reading (_R)
   whose screen failed on every page is not finished empty on the OCR alone, and a feeder whose screen keeps failing
   claims no second readings (queue.py claim --no-rereads); the requeue list is offered as <id>_R;
3. `finish` never submits the untouched placeholder as a read, empty issue (NO READING: the issue is released) and
   the single-shot lane stops on it;
4. prompt caching: the rules block is its own first text block with a cache_control marker, the text is unchanged,
   and the single-shot call runs with DISABLE_PROMPT_CACHING (the lean reader keeps the 5-minute cache);
5. finish notes carry the path, the usage split, the screen's outcome and why tokens are 0.
No network, no model calls (fake `claude` scripts), a few seconds.

  python3 scripts/tests/test_cost_fixes.py      # or: python3 -m pytest scripts/tests/test_cost_fixes.py
"""
import argparse, importlib.util, json, os, stat, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="costfix-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import compact_tsv  # noqa: E402
import feeder  # noqa: E402
import haiku_screen  # noqa: E402
import single_reader as sr  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake_cli(body):
    """an executable fake `claude` (a Python script) that reads stdin and behaves as `body` says"""
    d = tempfile.mkdtemp(prefix="fakecli-", dir=_TMP)
    p = Path(d) / "claude"
    p.write_text("#!" + sys.executable + "\nimport json, os, sys\nsys.stdin.read()\n" + body)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


VERDICT = ('print(json.dumps({"type": "result", "is_error": False, "result": json.dumps({"market_report": "local", '
           '"local_quarters": ["r1c2"], "confidence": "high"}), "total_cost_usd": 0.0013, "usage": {"input_tokens": '
           '14000, "output_tokens": 60}}))\n')
VIEWS = None


def views():
    global VIEWS
    if VIEWS is None:
        from PIL import Image
        d = tempfile.mkdtemp(prefix="views-", dir=_TMP)
        VIEWS = [os.path.join(d, n) for n in ["overview.jpg"] + [f"q_{q}.jpg" for q in haiku_screen.QUARTERS]]
        haiku_screen.cut_views(Image.open(haiku_screen.TEST_PAGE).convert("L"), VIEWS)
    return VIEWS


PAGE = {"page_seq": 1, "paper": "Test", "pub_date": "1900-01-01"}


# ------------------------------------------------------------------ 1. the screen says why it failed
def test_classify_ok_and_failure_reasons():
    v = haiku_screen.classify(views(), PAGE, exe=fake_cli(VERDICT))
    assert v and v["market_report"] == "local" and v["local_quarters"] == ["r1c2"], v
    assert haiku_screen.last_failure() is None
    cases = [
        ('print(json.dumps({"type": "result", "is_error": True, "subtype": "error", "result": "model not found: haiku"}))',
         "model not found"),
        ('sys.stderr.write("Error: Not logged in\\n"); sys.exit(1)', "without a result: Error: Not logged in"),
        ('print(json.dumps({"type": "result", "is_error": False, "result": "I cannot tell."}))', "reply not understood"),
    ]
    for body, want in cases:
        assert haiku_screen.classify(views(), PAGE, exe=fake_cli(body)) is None
        assert want in (haiku_screen.last_failure() or ""), (want, haiku_screen.last_failure())
    assert haiku_screen.classify(views(), PAGE, exe=os.path.join(_TMP, "no-such-claude")) is None
    assert haiku_screen.last_failure().startswith("cannot run"), haiku_screen.last_failure()
    assert haiku_screen.classify(views(), PAGE, timeout=1, exe=fake_cli("import time; time.sleep(5)")) is None
    assert haiku_screen.last_failure().startswith("timeout"), haiku_screen.last_failure()


def test_classify_env_and_cwd():
    """no 5-minute cache write forced on a one-off call, prompt caching off, and a neutral working directory"""
    out = os.path.join(_TMP, "envdump.json")
    body = (f'json.dump({{"cwd": os.getcwd(), "f": os.environ.get("FORCE_PROMPT_CACHING_5M"), '
            f'"d": os.environ.get("DISABLE_PROMPT_CACHING")}}, open({out!r}, "w"))\n' + VERDICT)
    os.environ["FORCE_PROMPT_CACHING_5M"] = "1"
    try:
        assert haiku_screen.classify(views(), PAGE, exe=fake_cli(body))
    finally:
        os.environ.pop("FORCE_PROMPT_CACHING_5M", None)
    e = json.load(open(out))
    assert e["f"] is None and e["d"] == "1" and Path(e["cwd"]).resolve() != ROOT.resolve(), e


def _params(tmp, n=3):
    P = Path(tmp) / "params.json"
    P.write_text(json.dumps({"pages": [{"page_id": f"x_s{k:02d}", "page_seq": k} for k in range(1, n + 1)]}))
    return str(P)


def test_screen_issue_records_errors_and_merge_reason():
    tmp = tempfile.mkdtemp(dir=_TMP)
    P = _params(tmp)
    old = (haiku_screen.page_views, haiku_screen.classify)

    def pv(pg, d):
        if pg["page_seq"] == 1:
            raise ModuleNotFoundError("No module named 'PIL'")
        return None if pg["page_seq"] == 2 else ["x"]

    def cl(paths, pg):
        return haiku_screen._fail("claude error (error): rate limit")
    haiku_screen.page_views, haiku_screen.classify = pv, cl
    try:
        scr = haiku_screen.screen_issue(P, tmp)
    finally:
        haiku_screen.page_views, haiku_screen.classify = old
    assert scr["pages"] == {"1": None, "2": None, "3": None}
    assert "PIL" in scr["errors"]["1"] and "not fetched" in scr["errors"]["2"] and "rate limit" in scr["errors"]["3"]
    assert json.load(open(os.path.join(tmp, "haiku_screen.json")))["errors"] == scr["errors"]
    prm = json.load(open(P))
    reg = {"regions": [{"page_seq": 1, "box": [0, 0, 1, 1], "ocr_hint": "Markets"}], "pages_without_ocr": [3]}
    out = haiku_screen.merge(reg, scr, prm)
    # failed pages keep what the OCR gave them: the behaviour before the screen existed
    assert out["regions"] == reg["regions"] and out["pages_without_ocr"] == [3]
    hs = out["haiku_screen"]
    assert hs["failed"] == [1, 2, 3] and not hs["screened"] and not hs["all_pages"]
    assert "(and 2 other)" in hs["fail_reason"], hs["fail_reason"]
    assert haiku_screen.outcome(hs).startswith("screen FAILED on all 3 pages (")
    # an older haiku_screen.json without "errors"
    assert haiku_screen.merge(reg, {"pages": {"1": None}}, prm)["haiku_screen"]["fail_reason"].startswith("no reason")
    ok = {"market_report": "none", "local_quarters": [], "confidence": "high", "cost_usd": 0.002, "tokens": 1}
    hs2 = haiku_screen.merge({"regions": [], "pages_without_ocr": []}, {"pages": {"1": ok, "2": ok, "3": ok},
                                                                       "cost_usd": 0.006}, prm)["haiku_screen"]
    assert "fail_reason" not in hs2 and haiku_screen.outcome(hs2) == "screen 3 pages (all), 0 local, $0.006"
    assert haiku_screen.outcome(None) is None


def test_self_test():
    old = haiku_screen.CLAUDE
    try:
        good, why = haiku_screen.self_test(exe=fake_cli(VERDICT))
        assert good and why.startswith("local"), why
        good, why = haiku_screen.self_test(exe=fake_cli('sys.stderr.write("boom\\n"); sys.exit(2)'))
        assert not good and "boom" in why, why
    finally:
        haiku_screen.CLAUDE = old


def test_doctor_screen_check_is_a_warning():
    doc = _load("doctor_costfix", "scripts/doctor.py")
    d = tempfile.mkdtemp(dir=_TMP)
    doc.ROOT = Path(d)          # its cache file goes here; the screen module is loaded from the real repo below
    (Path(d) / "scripts" / "markets").mkdir(parents=True)
    os.symlink(ROOT / "scripts" / "markets" / "haiku_screen.py", Path(d) / "scripts" / "markets" / "haiku_screen.py")
    os.symlink(ROOT / "scripts" / "markets" / "reader_auth.py", Path(d) / "scripts" / "markets" / "reader_auth.py")
    fails = fake_cli('sys.stderr.write("API Error: model haiku not available\\n"); sys.exit(1)')
    path = os.environ["PATH"]
    os.environ["PATH"] = os.path.dirname(fails) + os.pathsep + path
    try:
        doc.check_haiku_screen(argparse.Namespace(skip_network=False))
        assert not doc.FAILS and doc.WARNS and "Haiku page screen FAILED" in doc.WARNS[-1], (doc.FAILS, doc.WARNS)
        assert not (Path(d) / "work" / "haiku-selftest.json").exists()
        os.environ["PATH"] = os.path.dirname(fake_cli(VERDICT)) + os.pathsep + path
        n = len(doc.WARNS)
        doc.check_haiku_screen(argparse.Namespace(skip_network=False))
        assert len(doc.WARNS) == n and json.loads((Path(d) / "work" / "haiku-selftest.json").read_text())["ok"]
    finally:
        os.environ["PATH"] = path


# ------------------------------------------------------------------ 2. the feeder on a failing screen
def test_screen_alarm():
    d = Path(tempfile.mkdtemp(dir=_TMP))
    feeder._SCREEN_RUN.update(fails=0, said=0.0)
    bad = {"screened": [], "failed": [1, 2], "fail_reason": "cannot run claude: FileNotFoundError"}
    for _ in range(feeder.SCREEN_ALARM):
        feeder.screen_health(d, bad)
    log = (d / "log.txt").read_text()
    assert "WARNING HAIKU SCREEN FAILING" in log and "FileNotFoundError" in log, log
    assert feeder._SCREEN_RUN["fails"] == feeder.SCREEN_ALARM
    feeder.screen_health(d, {"screened": [1], "failed": []})
    assert feeder._SCREEN_RUN["fails"] == 0
    feeder.screen_health(d, None)         # no screen at all (no claude CLI): not counted
    assert feeder._SCREEN_RUN["fails"] == 0


def test_queue_requeue_list_and_no_rereads():
    Q = _load("queue_costfix", "scripts/queue.py")
    d = Path(tempfile.mkdtemp(dir=_TMP))
    Q.RESCREEN, Q.REQUEUE_FAILED_SCREEN = d, d / "requeue_failed_screen.txt"
    Q._RS.clear()
    Q.REQUEUE_FAILED_SCREEN.write_text("# comment\nML_sn1_19000101e1\n\nML_sn2_19000102e1\n")
    assert Q.reopened_hits() == {"ML_sn1_19000101e1", "ML_sn2_19000102e1"}
    assert "full" in Q._RS and "reopen" in Q._RS          # the re-screen data still loads
    assert Q.no_rereads(argparse.Namespace(who="Jane Doe", no_rereads=True))
    assert not Q.no_rereads(argparse.Namespace(who="Jane Doe", no_rereads=False))
    assert Q.no_rereads(argparse.Namespace(who="Jane Doe (GPT-6.1 Terra, xhigh)"))


def test_reread_kinds_and_check_every():
    """rescue re-reads (requeue list, reopen.json) vs check readings (checks/, replicate_every), in queue.py (stamped
    into the claim's params) and single_reader.py (from the params, else the lists); CHECK_EVERY is 8"""
    Q = _load("queue_kinds", "scripts/queue.py")
    d = Path(tempfile.mkdtemp(dir=_TMP))
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT, Q.RESCREEN, Q.REQUEUE_FAILED_SCREEN = wt, d, d / "requeue_failed_screen.txt"
    Q._RS.clear()
    Q.REQUEUE_FAILED_SCREEN.write_text("# c\nML_a_19000101e1\nML_c_19000101e1\n")
    (d / "reopen.json").write_text(json.dumps({"a:1900": {"issues": ["ML_b_19000101e1"]}}))
    (wt / "checks").mkdir()
    (wt / "checks" / "ML_c_19000101e1").write_text("GPT-6.1 Terra, xhigh\n")   # in checks/ and the list: a check
    (wt / "checks" / "ML_d_19000101e1").write_text("GPT-6.1 Terra, xhigh\n")
    assert Q.CHECK_EVERY == 8 and Q.CHECK_ALL_FIRST == 40
    kinds = {t: Q.reread_kind(t) for t in ("ML_a_19000101e1", "ML_a_19000101e1_R", "ML_b_19000101e1_R",
                                           "ML_c_19000101e1_R", "ML_d_19000101e1_R", "ML_e_19000101e1_R")}
    assert kinds == {"ML_a_19000101e1": None, "ML_a_19000101e1_R": "rescue", "ML_b_19000101e1_R": "rescue",
                     "ML_c_19000101e1_R": "check", "ML_d_19000101e1_R": "check", "ML_e_19000101e1_R": "check"}, kinds
    # the claim's local params copy is stamped, also for an _R task materialized before the field existed
    (wt / "tasks" / "params").mkdir(parents=True)
    (wt / "tasks" / "params" / "ML_a_19000101e1_R.json").write_text(json.dumps({"task_id": "ML_a_19000101e1_R"}))
    os.environ["QUEUE_TASKS_DIR"] = str(d / "qt")
    try:
        out = Q._task_params_out({"params": json.dumps({"file": "tasks/params/ML_a_19000101e1_R.json"})},
                                 "ML_a_19000101e1_R")
    finally:
        os.environ.pop("QUEUE_TASKS_DIR")
    assert json.load(open(out["params_file"]))["reread"] == "rescue"
    # trial_check marks a model-clearance re-read as a check, one in CHECK_EVERY after the first CHECK_ALL_FIRST
    (wt / "tasks" / "params" / "ML_f_19000101e1.json").write_text(json.dumps({"task_id": "ML_f_19000101e1"}))
    Q.load_tasks = lambda: [{"task_id": "ML_f_19000101e1", "type": "market_local",
                             "params": json.dumps({"file": "tasks/params/ML_f_19000101e1.json"})}]
    assert Q.trial_check("ML_f_19000101e1", "market_local", "Jane (GPT-6.1 Terra, xhigh)")
    assert json.loads((wt / "tasks" / "params" / "ML_f_19000101e1_R.json").read_text())["reread"] == "check"
    import hashlib
    picked = sum(int(hashlib.md5(f"ML_x_{i}".encode()).hexdigest(), 16) % Q.CHECK_EVERY == 0 for i in range(8000))
    assert 850 < picked < 1150, picked        # about 1 in 8
    # single_reader: the params' field wins; without it, the lists (checks/ in the queue worktree wins)
    old = (sr.RESCREEN, dict(sr._RESCUE), os.environ.get("QUEUE_WORKTREE"))
    sr.RESCREEN, os.environ["QUEUE_WORKTREE"] = d, str(wt)
    sr._RESCUE.clear()
    try:
        pf = d / "p.json"
        pf.write_text(json.dumps({"reread": "check"}))
        assert sr.reread_kind("ML_a_19000101e1_R", str(pf)) == "check"
        assert sr.reread_kind("ML_a_19000101e1", str(pf)) is None
        pf.write_text(json.dumps({}))
        assert [sr.reread_kind(t, str(pf)) for t in ("ML_a_19000101e1_R", "ML_b_19000101e1_R", "ML_c_19000101e1_R",
                                                      "ML_e_19000101e1_R")] == ["rescue", "rescue", "check", "check"]
        assert sr.reread_kind("ML_a_19000101e1_R", str(d / "missing.json")) == "rescue"
    finally:
        sr.RESCREEN = old[0]
        sr._RESCUE.clear(); sr._RESCUE.update(old[1])
        os.environ["QUEUE_WORKTREE"] = old[2]          # set at the top of this file


def test_one_issue_rescue_single_check_lean():
    """Claude lane: a rescue re-read goes to the Sonnet single shot, a check reading to the Opus lean reader"""
    tid, P, z = _issue()
    W = tempfile.mkdtemp(dir=_TMP)
    calls, used = [], []
    old = (sr.read_single, sr.read_lean, sr.feeder)
    sr.read_single = lambda *a, **k: used.append("single") or {
        "tokens": 5000, "retried": False, "enlarged": 0, "ok": True, "errors": [], "usage": None, "calls": 1,
        "cost": 0.01}
    sr.read_lean = lambda it, model, *a, **k: used.append("lean " + model) or {"tokens": 40000, "cost": 0.15}
    sr.feeder = lambda *a, **k: calls.append(a) or (0, "OK\nDONE x: 3 prices.")
    a = argparse.Namespace(who="T", model="sonnet", effort="medium", cmd="claude", engine="claude", issues=5,
                           lean_model="opus", codex_args=None)
    try:
        prm = json.load(open(P))
        for kind, want in (("rescue", ["single"]), ("check", ["lean opus"])):
            json.dump({**prm, "reread": kind}, open(P, "w"))
            used.clear()
            sr.one_issue(a, {"task_id": tid + "_R", "params_file": P, "workdir": W, "zooms": z})
            assert used == want, (kind, used)
            notes = calls[-1][calls[-1].index("--notes") + 1]
            assert notes.startswith("path=rescue re-read: single sonnet" if kind == "rescue"
                                    else "path=lean (check reading) opus"), notes
    finally:
        sr.read_single, sr.read_lean, sr.feeder = old
        json.dump(prm, open(P, "w"))


# ------------------------------------------------------------------ 3. no reading: never submitted as empty
def _work(tmp, tid, placeholder=True, tsv=None):
    W = Path(tmp) / tid
    (W / "out").mkdir(parents=True)
    (W / "out" / "issue.json").write_text(json.dumps({"schema": compact_tsv.SCHEMA, "issue": tid, "pages_checked": [],
                                                      "reports": [], "notes": None} if placeholder else
                                                     {"schema": compact_tsv.SCHEMA, "issue": tid, "pages_checked": [2],
                                                      "reports": [], "notes": "no market report"}))
    (W / "regions.json").write_text(json.dumps({"regions": [{"page_seq": 2}], "haiku_screen": {
        "screened": [1, 2], "failed": [3], "local_pages": [2], "cost_usd": 0.004, "fail_reason": "timeout: x"}}))
    if tsv is not None:
        (W / compact_tsv.TSV_NAME).write_text(tsv)
    return str(W)


def test_no_reading():
    tmp = tempfile.mkdtemp(dir=_TMP)
    assert compact_tsv.no_reading(_work(tmp, "A"))
    assert not compact_tsv.no_reading(_work(tmp, "B", placeholder=False))
    assert not compact_tsv.no_reading(_work(tmp, "C", tsv="P\t2\n"))       # a reply waiting to be converted


def test_finish_releases_an_unread_issue():
    tmp = tempfile.mkdtemp(dir=_TMP)
    who, tid = "Fin Tester", "ML_sn1_19000101e1"
    W = _work(tmp, tid)
    d = feeder.sdir(who)
    feeder.save(d, {"handed": {tid: {"task_id": tid, "params_file": os.path.join(W, "p.json"), "workdir": W,
                                     "regions": 1, "at": feeder.now().isoformat()}}, "ready": [], "finished": [],
                    "width": 1})
    calls = []
    old = feeder.release_many
    feeder.release_many = lambda w, items, notes, tries=6: calls.append((w, [i["task_id"] for i in items], notes)) or []
    try:
        try:
            feeder.cmd_finish(argparse.Namespace(who=who, id=tid, tokens=0, notes="", next=False, brief=False, tsv=True))
            raise AssertionError("finish must stop")
        except SystemExit as e:
            assert e.code == 4, e.code
    finally:
        feeder.release_many = old
    assert calls and calls[0][1] == [tid] and "no reading" in calls[0][2]
    s = feeder.load(d)
    assert tid not in s["handed"] and tid not in s["finished"]


def test_finish_notes_screen_and_zero_tokens():
    tmp = tempfile.mkdtemp(dir=_TMP)
    who, tid = "Notes Tester", "ML_sn1_19000102e1"
    W = _work(tmp, tid, placeholder=False)
    P = Path(W) / "p.json"
    P.write_text(json.dumps({"task_id": tid, "pages": [{"page_seq": k, "page_id": f"x{k}"} for k in (1, 2, 3)]}))
    d = feeder.sdir(who)
    feeder.save(d, {"handed": {tid: {"task_id": tid, "params_file": str(P), "workdir": W, "regions": 1,
                                     "at": feeder.now().isoformat()}}, "ready": [], "finished": [], "width": 1})
    got = []
    oldq, olda = feeder.q, feeder._feeder_alive
    feeder._feeder_alive = lambda s: False
    feeder.q = lambda *a, **k: got.append(a) or __import__("subprocess").CompletedProcess(a, 0, "ok", "")
    try:
        feeder.cmd_finish(argparse.Namespace(who=who, id=tid, tokens=0, notes="", next=False, brief=False, tsv=False))
    finally:
        feeder.q, feeder._feeder_alive = oldq, olda
    notes = got[0][got[0].index("--notes") + 1]
    assert "screen 2 pages, 1 local, $0.004; failed on 1 pages (timeout: x)" in notes, notes
    assert "tokens=0 (not reported" in notes, notes


# ------------------------------------------------------------------ 4. prompt caching
def _issue():
    tmp = Path(tempfile.mkdtemp(dir=_TMP))
    P = tmp / "params.json"
    P.write_text(json.dumps({"task_id": "ML_sn1_19000101e1", "pages": [{"page_id": "sn1_19000101_e1_s01", "page_seq": 1,
                                                                       "paper": "Test", "place": "X", "state": "Y",
                                                                       "pub_date": "1900-01-01", "lccn": "sn1"}]}))
    img = views()[1]
    z = [{"path": img, "page_seq": 1, "page_id": "sn1_19000101_e1_s01", "box": [0, 0, 0.5, 0.5], "kind": "zoom"}]
    return "ML_sn1_19000101e1", str(P), z


def test_content_rules_block_cached_text_unchanged():
    tid, P, z = _issue()
    c = sr.content(tid, P, z)
    assert c[0]["cache_control"] == {"type": "ephemeral"} and c[0]["text"] == sr.rules_text()
    assert c[1]["text"].startswith("\n\nISSUE ") and "cache_control" not in c[1]
    assert c[0]["text"] + c[1]["text"] == sr.head(tid, P, z)        # the model sees the same text as before
    assert sum(1 for b in c if "cache_control" in b) == 1           # at most 4 markers are allowed: one here
    assert c[-1]["text"] == sr.TAIL and c[3]["type"] == "image"


def test_env_cache_modes():
    os.environ["FORCE_PROMPT_CACHING_5M"] = "1"         # what lanes.py gives every lane
    try:
        e = sr._env()
        assert e.get("DISABLE_PROMPT_CACHING") == "1" and "FORCE_PROMPT_CACHING_5M" not in e
        e = sr._env(lean=True)
        assert e.get("FORCE_PROMPT_CACHING_5M") == "1" and "DISABLE_PROMPT_CACHING" not in e
        old, sr.CACHE_MODE = sr.CACHE_MODE, "force5m"
        try:
            assert sr._env().get("FORCE_PROMPT_CACHING_5M") == "1"
        finally:
            sr.CACHE_MODE = old
    finally:
        os.environ.pop("FORCE_PROMPT_CACHING_5M", None)


# ------------------------------------------------------------------ 5. usage split and notes
RESULT = {"type": "result", "is_error": False, "result": "P\t1\n", "total_cost_usd": 0.0181, "num_turns": 1,
          "usage": {"input_tokens": 3476, "cache_read_input_tokens": 2247, "cache_creation_input_tokens": 0,
                    "output_tokens": 1091, "output_tokens_details": {"thinking_tokens": 300}}}


def test_stream_usage_split_and_zero_reasons():
    r = sr._stream(json.dumps(RESULT))
    assert r["usage"] == {"in": 3476, "cache_read": 2247, "cache_write": 0, "out": 1091, "think": 300}
    assert r["tokens"] == 3476 + 2247 + 1091 and r["calls"] == 1 and r["why0"] is None
    r = sr._stream(json.dumps({**RESULT, "usage": None}))
    assert r["tokens"] == 0 and r["why0"] == "the CLI's result carried no usage"
    r = sr._stream("", "Error: usage limit reached\n")
    assert r["tokens"] == 0 and r["why0"] == "no result event from the CLI" and "usage limit" in r["error"]


def test_issue_notes():
    a = {"usage": {"in": 3476, "cache_read": 2247, "cache_write": 0, "out": 1091, "think": 300}, "calls": 1,
         "cost": 0.0181}
    b = {"usage": {"in": 100, "cache_read": 0, "cache_write": 0, "out": 10, "think": 0}, "calls": 1, "cost": 0.001}
    n = sr.issue_notes("single sonnet + retry", [a, b], 6924)
    assert n == ("path=single sonnet + retry; usage in=3576 cache_read=2247 cache_write=0 out=1101 think=300 calls=2 "
                 "cost=$0.0191"), n
    n = sr.issue_notes("lean (check reading) opus", [{"tokens": 0, "why0": "no result event from the CLI",
                                                     "error": "Claude AI usage limit reached"}], 0)
    assert n.endswith("tokens=0 (no result event from the CLI: Claude AI usage limit reached)"), n


def test_one_issue_passes_notes_and_stops_on_no_reading():
    tid, P, z = _issue()
    W = tempfile.mkdtemp(dir=_TMP)
    calls = []
    old = (sr.read_single, sr.read_lean, sr.feeder)
    sr.read_single = lambda *a, **k: {"tokens": 5000, "retried": False, "enlarged": 0, "ok": True, "errors": [],
                                      "usage": {"in": 2000, "cache_read": 2247, "cache_write": 0, "out": 753,
                                                "think": 0}, "calls": 1, "cost": 0.01}
    out = {"v": "OK\nDONE x: 3 prices."}
    sr.feeder = lambda *a, **k: calls.append(a) or (0, out["v"])
    a = argparse.Namespace(who="T", model="sonnet", effort="medium", cmd="claude", engine="claude", issues=5,
                           lean_model="opus", codex_args=None)
    try:
        sr.one_issue(a, {"task_id": tid, "params_file": P, "workdir": W, "zooms": z})
        notes = calls[-1][calls[-1].index("--notes") + 1]
        assert notes.startswith("path=single sonnet; usage in=2000 cache_read=2247 cache_write=0 out=753"), notes
        assert a.issues == 5
        # every call failed: the lean reader wrote nothing, finish says NO READING: the lane stops
        sr.read_single = lambda *a, **k: {"tokens": 0, "retried": False, "enlarged": 0, "ok": False,
                                          "errors": ["usage limit reached"], "usage": None, "calls": 0, "cost": 0,
                                          "why0": "no result event from the CLI", "call_failed": True}
        sr.read_lean = lambda *a, **k: {"tokens": 0, "error": "usage limit reached", "why0": "no result event"}
        out["v"] = "NO READING x: ... released"
        sr.one_issue(a, {"task_id": tid, "params_file": P, "workdir": W, "zooms": z})
        notes = calls[-1][calls[-1].index("--notes") + 1]
        assert "-> lean opus" in notes and "tokens=0 (no result event from the CLI: usage limit reached)" in notes, notes
        assert a.issues == 0
    finally:
        sr.read_single, sr.read_lean, sr.feeder = old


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
