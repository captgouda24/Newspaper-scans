"""Tests of queue.py unscreened_rescue (2026-12-14, notes/codex_audit.md): a market_local first reading by a non-Claude
model that found no local report while the Haiku page screen did not see every page gets a Claude rescue re-read
(<id>_R, "reread": "rescue") in the same commit as its done record, through `done` and `done-many`.

  python3 scripts/tests/test_unscreened_rescue.py      # or: python3 -m pytest scripts/tests/test_unscreened_rescue.py

Covered: an OCR-only close ("0 regions: nothing to read") and an unscreened read with no local report are rescued;
not rescued: Claude's readings, a reading with a local report, an issue screened on every page, an issue picked for a
check (checks/), an existing <id>_R (task, claim or done), a second reading, another task type; the rescue row keeps
the first reading's priority and source, drops skip_screen, and is offered to Claude only (claim --no-rereads rule).
No network, no git.
"""
import contextlib, datetime as dt, importlib.util, io, json, os, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"

CODEX = "Volunteer (GPT-6.1 Terra, xhigh)"
GEMINI = "Volunteer (Gemini 4 Neon, high)"
CLAUDE = "Volunteer"
SCREENED = {"haiku_screen": {"all_pages": True, "screened": [1, 2], "cost_usd": 0.004}, "pages": [{}, {}],
            "regions": []}
UNSCREENED = {"pages": [{}, {}], "regions": []}
LOCAL = {"schema": "market_local/v2", "reports": [{"distant": False, "heading": "HOME MARKETS", "market_place": None,
                                                  "place": {"cls": "own"},
                                                  "rows": [{"commodity_text": "Wheat", "price_text": "60"}]}]}
EMPTY = {"schema": "market_local/v2", "reports": []}
DISTANT = {"schema": "market_local/v2", "reports": [{"distant": True, "heading": "CHICAGO", "rows": []}]}


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_CAP_HITS_FILE"] = str(Path(wt).parent / "cap_hits.json")
    spec = importlib.util.spec_from_file_location(f"q_unscr_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m._MACHINE[:] = ["m-me"]
    m.ensure_worktree = lambda: None
    m.push_change = lambda paths, msg, **k: m._PUSHED.append(list(paths)) or True
    m._PUSHED = []
    m.code_changes = lambda: []
    m.main_commit = lambda: "abc"
    m.limits_probe = lambda: None
    m.other_probe = lambda who: None
    m.update_main = lambda: None
    m.owner_notice = lambda: None
    return m


def mkwt(t):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks/params", "tasks/virtual", "checks", "results/market_local"):
        (wt / d).mkdir(parents=True)
    return wt


def task(wt, q, tid, who, ttype="market_local", skip_screen=False):
    """a claimed source task as queue.py claim writes it: params + virtual row + claim"""
    (wt / "tasks" / "params" / f"{tid}.json").write_text(json.dumps({"task_id": tid, "type": ttype, "pages": [
        {"page_seq": 1}, {"page_seq": 2}], "replicate_of": None}))
    row = {"task_id": tid, "type": ttype, "status": "ready", "priority": "-1", "est_minutes": "90",
           "params": json.dumps({"file": f"tasks/params/{tid}.json"}), "source": "markets_local"}
    if skip_screen:
        row["skip_screen"] = "0.7"
    (wt / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(row))
    (wt / "claims" / f"{tid}.json").write_text(json.dumps({"task_id": tid, "type": ttype, "who": who,
                                                          "claimed_at": (q.now() - dt.timedelta(minutes=5)).isoformat()}))


def results(t, name, issue, regions):
    d = Path(t) / "res" / name
    d.mkdir(parents=True)
    (d / "issue.json").write_text(json.dumps(issue))
    (d / "regions.json").write_text(json.dumps(regions))
    return str(d)


def quiet(f, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            f(*a)
        except SystemExit:
            pass
    return out.getvalue()


def rescued(wt, tid):
    p = wt / "tasks" / "params" / f"{tid}_R.json"
    if not p.exists():
        return None
    return json.loads(p.read_text()), json.loads((wt / "tasks" / "virtual" / f"{tid}_R.json").read_text())


def test_done_many_rescues_unscreened_empties():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        q.trial_check = lambda *a: []          # the 1-in-8 checks are tested in test_cost_fixes
        cases = {   # tid: (issue, regions, expect rescue)
            "ML_a_19000101e1": (EMPTY, UNSCREENED, True),       # OCR-only close: "0 regions: nothing to read"
            "ML_b_19000101e1": (DISTANT, UNSCREENED, True),     # read unscreened: only a distant wire report
            "ML_c_19000101e1": (LOCAL, UNSCREENED, False),      # a local report: the reading stands
            "ML_d_19000101e1": (EMPTY, SCREENED, False),        # screened on every page (claude CLI on that machine)
            "ML_e_19000101e1": (EMPTY, UNSCREENED, False),      # picked for a check: its Claude re-read exists
            "ML_f_19000101e1": (EMPTY, UNSCREENED, False),      # <id>_R already done
            "ML_g_19000101e1": (EMPTY, {**UNSCREENED, "haiku_screen": {"screened": [1], "failed": [2]}}, True),
        }
        ents = []
        for tid, (iss, reg, _) in cases.items():
            task(wt, q, tid, CODEX, skip_screen=tid == "ML_a_19000101e1")
            ents.append({"id": tid, "results": results(t, tid, iss, reg), "items": 0, "tokens": 0,
                         "notes": "0 regions: nothing to read (feeder)"})
        (wt / "checks" / "ML_e_19000101e1").write_text("GPT-6.1 Terra, xhigh\n")
        (wt / "done" / "ML_f_19000101e1_R.json").write_text("{}")
        (Path(t) / "e.json").write_text(json.dumps(ents))
        out = quiet(q.cmd_done_many, SimpleNamespace(who=CODEX, file=str(Path(t) / "e.json")))
        assert "DONE 7 tasks" in out, out
        for tid, (_, _, want) in cases.items():
            assert (rescued(wt, tid) is not None) == want, tid
        P, row = rescued(wt, "ML_a_19000101e1")
        assert P["reread"] == "rescue" and P["task_id"] == "ML_a_19000101e1_R"
        assert P["replicate_of"] == "ML_a_19000101e1" and P["pages"] == [{"page_seq": 1}, {"page_seq": 2}]
        assert row["status"] == "ready" and row["priority"] == "-1" and row["source"] == "markets_local"
        assert "skip_screen" not in row and json.loads(row["params"]) == {"file": "tasks/params/ML_a_19000101e1_R.json"}
        # in the same commit as the done records
        pushed = q._PUSHED[-1]
        assert "tasks/virtual/ML_a_19000101e1_R.json" in pushed and "tasks/params/ML_a_19000101e1_R.json" in pushed
        assert "done/ML_a_19000101e1.json" in pushed
        # queue.py reads the stamped kind: a rescue (single-shot reader), and it is not a check
        assert q.reread_kind("ML_e_19000101e1_R") == "check"
        # done-many again (a retry) adds nothing
        q._PUSHED.clear()
        quiet(q.cmd_done_many, SimpleNamespace(who=CODEX, file=str(Path(t) / "e.json")))
        assert not q._PUSHED


def test_who_type_and_second_readings():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        for tid, who, ttype in (("ML_a_19000101e1", CLAUDE, "market_local"), ("ML_b_19000101e1", GEMINI, "market_local"),
                                ("ML_c_19000101e1_R", CODEX, "market_local"), ("AP_d", CODEX, "ads_page")):
            task(wt, q, tid, who, ttype)
            dst = wt / "results" / ttype / tid
            dst.mkdir(parents=True)
            (dst / "issue.json").write_text(json.dumps(EMPTY))
            (dst / "regions.json").write_text(json.dumps(UNSCREENED))
        os.environ.pop("CODEX_HOME", None)
        assert q.unscreened_rescue("ML_a_19000101e1", "market_local", CLAUDE) == []
        assert q.unscreened_rescue("ML_b_19000101e1", "market_local", GEMINI) == [
            "tasks/params/ML_b_19000101e1_R.json", "tasks/virtual/ML_b_19000101e1_R.json"]
        assert q.unscreened_rescue("ML_b_19000101e1", "market_local", GEMINI) == []   # once
        assert q.unscreened_rescue("ML_c_19000101e1_R", "market_local", CODEX) == []
        assert q.unscreened_rescue("AP_d", "ads_page", CODEX) == []
        os.environ["QUEUE_UNSCREENED_RESCUE"] = "0"         # the switch
        try:
            assert q.unscreened_rescue("ML_a_19000101e1", "market_local", CODEX) == []
        finally:
            os.environ.pop("QUEUE_UNSCREENED_RESCUE")
        # no params file to copy (a hand-made task): nothing, no error
        (wt / "tasks" / "virtual" / "ML_x_19000101e1.json").write_text(json.dumps({"task_id": "ML_x_19000101e1",
                                                                                   "params": "{}"}))
        dst = wt / "results" / "market_local" / "ML_x_19000101e1"
        dst.mkdir(parents=True)
        (dst / "issue.json").write_text(json.dumps(EMPTY))
        assert q.unscreened_rescue("ML_x_19000101e1", "market_local", CODEX) == []


def test_done_single():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        q.trial_check = lambda *a: []
        q.table_check = lambda *a: []
        q.adv_pending_paths = lambda *a: []
        tid = "ML_a_19100101e1"
        task(wt, q, tid, CODEX)
        res = results(t, tid, EMPTY, UNSCREENED)
        quiet(q.cmd_done, SimpleNamespace(id=tid, who=CODEX, results=res, items=0, tokens=0, notes="0 regions"))
        assert rescued(wt, tid) is not None
        assert f"tasks/virtual/{tid}_R.json" in q._PUSHED[-1]


def test_non_claude_never_claims_the_rescue():
    q = load_queue(Path(tempfile.gettempdir()) / "nonexistent-wt")
    # cmd_claim's rule (no_rereads): no second readings (<id>_R) for a non-Claude model
    assert q.no_rereads(SimpleNamespace(who=CODEX)) and q.no_rereads(SimpleNamespace(who=GEMINI))
    assert not q.no_rereads(SimpleNamespace(who="Volunteer (Claude Opus 5.5)"))


def test_panel_check_with_rows_replaces_empty_first_reading():
    """commodities.superseding_rereads: a Claude CHECK re-read with local rows replaces a first reading with none (the
    first reading missed the report); it never replaces one with rows; a deeper rescue with rows still wins."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import commodities as C
    t = tempfile.mkdtemp(prefix="unscr-panel-")
    wt = Path(t)
    rd = wt / "results" / "market_local"
    W, O = ("Wheat", "75"), ("Oats", "30")

    def put(tid, rows, kind=None):
        f = rd / tid / "issue.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"schema": "market_local/v2", "reports": [{"page_seq": 1, "heading": "Markets",
                     "distant": False, "rows": [{"commodity_text": c, "price_text": p} for c, p in rows]}] if rows else []}))
        if kind:
            (wt / "tasks" / "params").mkdir(parents=True, exist_ok=True)
            (wt / "tasks" / "params" / f"{tid}.json").write_text(json.dumps({"reread": kind}))
    put("ML_sn1_19000101e1", []); put("ML_sn1_19000101e1_R", [W], "check")           # missed: the check replaces it
    put("ML_sn1_19000102e1", [O]); put("ML_sn1_19000102e1_R", [W, O], "check")       # first has rows: it stands
    put("ML_sn1_19000103e1", []); put("ML_sn1_19000103e1_R", [], "check")            # both empty: nothing
    put("ML_sn1_19000104e1", []); put("ML_sn1_19000104e1_R", [W], "check")
    put("ML_sn1_19000104e1_R_R", [W, O], "rescue")                                    # deeper rescue with rows wins
    put("ML_sn1_19000105e1", []); put("ML_sn1_19000105e1_R", [W], "check")
    put("ML_sn1_19000105e1_R_R", [], "rescue")                                        # empty rescue: the check stays
    put("ML_sn1_19000106e1", []); put("ML_sn1_19000106e1_R", [O], "rescue")          # rescues as before
    sup = C.superseding_rereads(rd, rescreen=Path(t) / "none")
    assert sup == {"ML_sn1_19000101e1_R": "ML_sn1_19000101e1", "ML_sn1_19000104e1_R_R": "ML_sn1_19000104e1",
                   "ML_sn1_19000105e1_R": "ML_sn1_19000105e1", "ML_sn1_19000106e1_R": "ML_sn1_19000106e1"}, sup
    old = C.RESCREEN
    C.RESCREEN = Path(t) / "none"
    try:
        rows = list(C.iter_rows(rd))
    finally:
        C.RESCREEN = old
    first = {}
    for r in rows:
        if r["reading"] == "first":
            first.setdefault(r["issue"], set()).add(r["task_id"])
    assert first == {"ML_sn1_19000101e1": {"ML_sn1_19000101e1_R"}, "ML_sn1_19000102e1": {"ML_sn1_19000102e1"},
                     "ML_sn1_19000104e1": {"ML_sn1_19000104e1_R_R"}, "ML_sn1_19000105e1": {"ML_sn1_19000105e1_R"},
                     "ML_sn1_19000106e1": {"ML_sn1_19000106e1_R"}}, first
    kinds = {(r["task_id"], r["reading"]) for r in rows}
    assert ("ML_sn1_19000102e1_R", "check") in kinds and ("ML_sn1_19000104e1_R", "check") in kinds


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
