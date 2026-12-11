"""Tests of the weekly fill of the focus states (scope_order.py --weekly, queue.py WEEK_FILL_LAYERS; owner 2026-12-09:
thick data from the five focus states before anything national), on a small fake queue worktree. No network.

  python3 scripts/tests/test_weekly_fill.py

1. Without --weekly, scope_order.py writes the same index as the version before the weekly fill (OLD_REF), and queue.py
   gives the same candidates in the same order as OLD_REF's queue.py: nothing changes until --weekly is run.
2. With --weekly: one fill issue per focus paper-week with no monthly issue; layer 4 (nearest the 1st of the month)
   before layer 5; none outside the focus state.
3. Claim order: a fill issue is held while its paper-decade is pending (source_candidates, screen_blocked); once the
   decade is open, fill issues follow every open monthly issue of the focus state and come before every other state's
   issues; the monthly candidates keep their order (old queue.py's list = new list minus fill issues).
"""
import collections, datetime as dt, gzip, importlib.util, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import make_wt, read, index_rows  # noqa: E402


OLD_REF = os.environ.get("WEEKLY_OLD_REF", "d9ef941940^")   # main just before the weekly fill was merged (it was
#                                                            origin/main while the change was on its branch)


def git_show(path, dest):
    dest.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{OLD_REF}:{path}"], check=True,
                                    capture_output=True).stdout)
    return dest


def load(wt, path, name):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m.ROOT = ROOT          # an old copy outside the repo still reads the repo's data files
    m.RESCREEN = ROOT / "data" / "markets" / "rescreen"
    m.NONCOMMERCIAL = ROOT / "data" / "markets" / "noncommercial_papers.csv"
    m.BULK_REGIONS = wt / "no_bulk"
    m.BULK_SCORE_CACHE = wt / "scores.json"
    return m


def scope(script, wt, weekly=False):
    subprocess.run([sys.executable, str(script), "--states", "Ohio", "--wt", str(wt)] + (["--weekly"] if weekly else []),
                   check=True, capture_output=True)


def unzip(p):
    with gzip.open(p, "rt") as fh:
        return fh.read()


def cands(q, src):
    q._LATER.clear()
    return [c[0] for c in q.source_candidates(src, set(), set(), 10 ** 6)]


def setup(t, weekly):
    t = Path(t)
    wt = make_wt(t)
    old_scope, old_queue = git_show("scripts/markets/scope_order.py", t / "old_scope.py"), git_show("scripts/queue.py", t / "old_queue.py")
    scope(ROOT / "scripts/markets/scope_order.py", wt, weekly)
    src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
    return wt, src, old_scope, old_queue


def test_unchanged_without_weekly():
    with tempfile.TemporaryDirectory() as t:
        wt, src, old_scope, old_queue = setup(t, weekly=False)
        new_idx = unzip(wt / src["index"])
        wt2 = make_wt(Path(t) / "b")
        scope(old_scope, wt2)
        assert unzip(wt2 / src["index"]) == new_idx, "scope_order.py without --weekly must match OLD_REF"
        rows = index_rows(wt)
        assert not any(r["layer"] in ("4", "5") for r in rows)
        qn, qo = load(wt, ROOT / "scripts/queue.py", "q_new_a"), load(wt, old_queue, "q_old_a")
        sid = lambda r: qn._source_tid(r, 1, src)
        for state in ("pending", "open"):
            if state == "open":
                for e in ("sn1:1880", "sn2:1890"):
                    read(wt, next(sid(r) for r in rows if r["era"] == e and r["screen"] == "1"), local=True)
            a, b = cands(qn, src), cands(qo, src)
            assert a == b and a, (state, len(a), len(b))
            assert qn.screen_split(a[:300]) == qo.screen_split(a[:300])


def test_fill_layers():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        rows = index_rows(wt)
        wk = lambda r: (r["lccn"],) + dt.date.fromisoformat(r["date"]).isocalendar()[:2]
        fill = [r for r in rows if r["layer"] in ("4", "5")]
        assert fill and all(r["lccn"] == "sn1" for r in fill), "fill only in the focus state (sn1, Ohio)"
        monthly_weeks = {wk(r) for r in rows if r["lccn"] == "sn1" and (r["screen"] == "1" or r["month_rank"] == "0")}
        fw = [wk(r) for r in fill]
        assert len(fw) == len(set(fw)) and not set(fw) & monthly_weeks
        all_weeks = {wk(r) for r in rows if r["lccn"] == "sn1"}
        assert set(fw) | monthly_weeks == all_weeks, "every week of the weekly paper is covered"
        per_month = collections.Counter(r["dateed"][:6] for r in fill if r["layer"] == "4")
        assert set(per_month.values()) == {1}
        pos = {id(r): i for i, r in enumerate(rows)}
        assert max(pos[id(r)] for r in fill if r["layer"] == "4") < min(pos[id(r)] for r in fill if r["layer"] == "5")
        lay3 = [pos[id(r)] for r in rows if r["layer"] == "3"]
        assert max(lay3) < min(pos[id(r)] for r in fill)
        meta = json.loads((wt / "tasks/sources/markets_local.json").read_text())["focus"]
        assert meta["weekly"] and meta["n_by_layer"]["4"] + meta["n_by_layer"]["5"] == len(fill)


def test_claim_order():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, old_queue = setup(t, weekly=True)
        rows = index_rows(wt)
        qn, qo = load(wt, ROOT / "scripts/queue.py", "q_new_c"), load(wt, old_queue, "q_old_c")
        sid = lambda r: qn._source_tid(r, 1, src)
        fill = {sid(r) for r in rows if r["layer"] in ("4", "5")}
        # pending decade: no fill issue offered or let through
        a = cands(qn, src)
        assert not fill & set(a) and a == cands(qo, src)
        assert qn.screen_blocked(sorted(fill)[:40]) == set(sorted(fill)[:40])
        # both decades open
        for e in ("sn1:1880", "sn2:1890"):
            read(wt, next(sid(r) for r in rows if r["era"] == e and r["screen"] == "1"), local=True)
        a, b = cands(qn, src), cands(qo, src)
        got = [x for x in a if x in fill]
        assert got and set(got) == fill - {x[:-2] for x in a if x.endswith("_R")}
        assert [x for x in a if x not in fill] == b, "the monthly candidates keep their order"
        ohio_m = [i for i, x in enumerate(a) if x.startswith("ML_sn1_") and x not in fill]
        iowa = [i for i, x in enumerate(a) if x.startswith("ML_sn2_")]
        fpos = [i for i, x in enumerate(a) if x in fill]
        assert max(ohio_m) < min(fpos) and max(fpos) < min(iowa), "focus monthly, then fill, then other states"
        assert not qn.screen_blocked(sorted(fill)[:40])
        # a fill issue already materialised (released back to tasks.csv) is also let through by screen_split
        assert qo.screen_blocked(sorted(fill)[:40]) == set(sorted(fill)[:40])


def test_focus_status():
    """status.json local_markets.focus (queue.focus_progress): per focus state, monthly / twice-monthly / weekly done
    and left, split by paper-decade state; the other states' monthly sample; nothing without the focus layers."""
    with tempfile.TemporaryDirectory() as t:
        wt, src, _, _ = setup(t, weekly=True)
        rows = index_rows(wt)
        q = load(wt, ROOT / "scripts/queue.py", "q_new_s")
        sid = lambda r: q._source_tid(r, 1, src)
        scope = lambda r: r["screen"] == "1" or r["month_rank"] == "0"
        n4 = sum(r["layer"] == "4" for r in rows); n5 = sum(r["layer"] == "5" for r in rows)
        n_oh = sum(scope(r) for r in rows if r["lccn"] == "sn1"); n_ia = sum(scope(r) for r in rows if r["lccn"] == "sn2")
        done = lambda: [{"task_id": p.stem, "type": "market_local"} for p in (wt / "done").glob("*.json")]
        lm = q.local_market_progress(done())
        assert "focus_error" not in lm, lm.get("focus_error")
        f = lm["focus"]
        assert f["states"] == ["Ohio"] and f["by_state"]["Ohio"]["papers"] == 1 and f["total"]["papers"] == 1
        oh = f["by_state"]["Ohio"]
        assert oh["monthly"]["total"] == n_oh and f["others"]["total"] == n_ia
        assert oh["monthly"]["total"] + f["others"]["total"] == lm["issues_total"] == src["n_tasks"]
        assert (oh["twice_monthly"]["total"], oh["weekly"]["total"]) == (n4, n5) and n4 and n5
        # sample pending: every fill issue waits (left_pending), nothing done
        assert oh["weekly"]["left_pending"] == n5 and oh["weekly"]["left_open"] == 0 and oh["weekly"]["done"] == 0
        # open the Ohio decade and read one fill issue of each layer
        read(wt, next(sid(r) for r in rows if r["era"] == "sn1:1880" and r["screen"] == "1"), local=True)
        f4 = next(sid(r) for r in rows if r["layer"] == "4"); f5 = next(sid(r) for r in rows if r["layer"] == "5")
        read(wt, f4); read(wt, f5); read(wt, f5 + "_R")     # a re-read does not count
        q._FACTS.clear()
        lm = q.local_market_progress(done())
        f = lm["focus"]; oh = f["by_state"]["Ohio"]
        assert oh["twice_monthly"]["done"] == 1 and oh["weekly"]["done"] == 1
        assert oh["weekly"]["left_open"] == n5 - 1 and oh["weekly"]["left_pending"] == 0
        assert oh["monthly"]["done"] == 1 and f["total"] == {"papers": 1, **{k: oh[k] for k in q.FOCUS_PARTS}, "all_weeks": oh["all_weeks"], "other_issues": oh["other_issues"]}
        assert f["others"]["done"] == 0 and f["others"]["left_pending"] == n_ia
        assert lm["issues_done_in_scope"] == 1 and lm["issues_done"] == 3      # the two fill reads are outside n_tasks
        # an index without the focus layers (scope_order.py never run): no focus block, nothing else breaks
        wt2 = make_wt(Path(t) / "b")
        q2 = load(wt2, ROOT / "scripts/queue.py", "q_new_s2")
        lm2 = q2.local_market_progress([])
        assert "focus" not in lm2 and "focus_error" not in lm2 and lm2["issues_total"] == src["n_tasks"]


if __name__ == "__main__":
    for f in (test_unchanged_without_weekly, test_fill_layers, test_claim_order, test_focus_status):
        f()
        print("ok", f.__name__)
