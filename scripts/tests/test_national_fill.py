"""Tests of the national weekly fill (scope_order.py --weekly --fill-others; owner, 2026-12-11: thicker panels for
every state once the monthly sample is done), on a small fake queue worktree (Ohio = focus, Iowa = another state).
No network.

  python3 scripts/tests/test_national_fill.py

1. --fill-others needs --weekly. With it, the focus state's rows are exactly as with --weekly alone (same rows, same
   order, same layers); the other state's non-fill rows keep their relative order; its fill rows (one per paper-week
   without a monthly issue) go to the very end, every layer 4 before every layer 5, each by date across states.
2. Claim order with every decade open: focus monthly, focus fill, other states' monthly, their layer 4, their layer 5.
   The non-fill candidates are those of --weekly alone, in the same order.
3. Pending decade: the other state's fill is not offered and is held by screen_blocked; empty (closed) decade: never
   offered as fill, while its monthly issues are still deprioritised (read last) as before.
4. status.json local_markets.focus.national: the other states' monthly / twice-monthly / weekly done and left by
   decade state; the focus block is unchanged.
5. Non-commercial papers' monthly issues (read after all other rows) still come before the national fill.
6. loc_prep image staging: the other state's twice-monthly shard after every monthly-sample shard; its weekly
   layer is not staged unless LOC_PREP_NATIONAL_FILL includes 5.
"""
import gzip, json, os, subprocess, sys, tempfile, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import make_wt, read, index_rows  # noqa: E402
from test_weekly_fill import load  # noqa: E402

SCOPE = ROOT / "scripts/markets/scope_order.py"


def scope(wt, *flags, check=True):
    return subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio", "--wt", str(wt), *flags], check=check,
                          capture_output=True, text=True)


def build(t, *flags):
    wt = make_wt(Path(t))
    scope(wt, *flags)
    return wt, json.loads((wt / "tasks/sources/markets_local.json").read_text())


def cands(q, src):
    q._LATER.clear()
    return [c[0] for c in q.source_candidates(src, set(), set(), 10 ** 6)]


def key(r):
    return (r["lccn"], r["dateed"], r["edition"])


def test_needs_weekly():
    with tempfile.TemporaryDirectory() as t:
        wt = make_wt(Path(t))
        r = scope(wt, "--fill-others", check=False)
        assert r.returncode and "--weekly" in (r.stderr + r.stdout)


def test_index():
    with tempfile.TemporaryDirectory() as t:
        wa, _ = build(Path(t) / "a", "--weekly")
        wb, src = build(Path(t) / "b", "--weekly", "--fill-others")
        a, b = index_rows(wa), index_rows(wb)
        assert sorted(map(key, a)) == sorted(map(key, b))
        oh_a = [r for r in a if r["lccn"] == "sn1"]; oh_b = [r for r in b if r["lccn"] == "sn1"]
        assert oh_a == oh_b and b[:len(oh_b)] == oh_b, "the focus state is unchanged and first"
        fill = [r for r in b if r["lccn"] == "sn2" and r["layer"] in ("4", "5")]
        rest = [r for r in b if r["lccn"] == "sn2" and r["layer"] not in ("4", "5")]
        assert fill and all(r["layer"] == "" for r in rest)
        assert [key(r) for r in rest] == [key(r) for r in a if r["lccn"] == "sn2" and key(r) not in set(map(key, fill))]
        assert b[len(b) - len(fill):] == fill, "the other states' fill is at the very end"
        lay = [r["layer"] for r in fill]
        assert lay == sorted(lay), "every layer 4 before every layer 5"
        for L in ("4", "5"):
            xs = [(r["dateed"], r["lccn"]) for r in fill if r["layer"] == L]
            assert xs == sorted(xs), "by date within a layer"
        wk = lambda r: (r["lccn"],) + dt.date.fromisoformat(r["date"]).isocalendar()[:2]
        monthly = {wk(r) for r in b if r["lccn"] == "sn2" and (r["screen"] == "1" or r["month_rank"] == "0")}
        fw = [wk(r) for r in fill]
        assert len(fw) == len(set(fw)) and not set(fw) & monthly
        assert set(fw) | monthly == {wk(r) for r in b if r["lccn"] == "sn2"}, "every week of the paper is covered"
        f = src["focus"]
        assert f["fill_others"] and f["others_n_by_layer"] == {"4": lay.count("4"), "5": lay.count("5")}
        assert "every other state's weekly fill" in src["description"]


def test_claim_order():
    with tempfile.TemporaryDirectory() as t:
        wa, src_a = build(Path(t) / "a", "--weekly")
        wb, src = build(Path(t) / "b", "--weekly", "--fill-others")
        qa, qb = load(wa, ROOT / "scripts/queue.py", "q_nat_a"), load(wb, ROOT / "scripts/queue.py", "q_nat_b")
        rows = index_rows(wb)
        sid = lambda r: qb._source_tid(r, 1, src)
        ofill = {sid(r): r["layer"] for r in rows if r["lccn"] == "sn2" and r["layer"] in ("4", "5")}
        # Iowa decade pending (Ohio open): no Iowa fill offered, and screen_blocked holds it
        for w in (wa, wb):
            read(w, next(sid(r) for r in rows if r["era"] == "sn1:1880" and r["screen"] == "1"), local=True)
        c = cands(qb, src)
        assert not set(c) & set(ofill) and c == cands(qa, src_a)
        some = sorted(ofill)[:40]
        assert qb.screen_blocked(some) == set(some)
        # every decade open
        for w in (wa, wb):
            read(w, next(sid(r) for r in rows if r["era"] == "sn2:1890" and r["screen"] == "1"), local=True)
        qa._FACTS.clear(); qb._FACTS.clear()
        ca, cb = cands(qa, src_a), cands(qb, src)
        assert [x for x in cb if x not in ofill] == ca, "everything else keeps its order"
        got = [x for x in cb if x in ofill]
        assert set(got) == set(ofill) - {x[:-2] for x in cb if x.endswith("_R")}
        ohfill = {sid(r) for r in rows if r["lccn"] == "sn1" and r["layer"] in ("4", "5")}
        pos = lambda pred: [i for i, x in enumerate(cb) if pred(x)]
        oh_m = pos(lambda x: x.startswith("ML_sn1_") and x not in ohfill)
        oh_f = pos(lambda x: x in ohfill)
        ia_m = pos(lambda x: x.startswith("ML_sn2_") and x not in ofill and not x.endswith("_R"))
        ia_4 = pos(lambda x: ofill.get(x) == "4"); ia_5 = pos(lambda x: ofill.get(x) == "5")
        assert ia_4 and ia_5
        assert max(oh_m) < min(oh_f) < max(oh_f) < min(ia_m), "focus monthly, then focus fill, then other states"
        assert max(ia_m) < min(ia_4) and max(ia_4) < min(ia_5), "other monthly, then layer 4, then layer 5"
        assert not qb.screen_blocked(some)
        # an empty (closed) Iowa decade: its fill is never offered, its monthly issues are deprioritised as before
        for q in (qa, qb):
            real = q.era_status
            q.era_status = lambda s, real=real: {**real(s), "sn2:1890": "closed"}
        ca, cb = cands(qa, src_a), cands(qb, src)
        assert not set(cb) & set(ofill) and cb == ca
        assert qb.screen_blocked(some) == set(some)


def test_status():
    with tempfile.TemporaryDirectory() as t:
        wb, src = build(t, "--weekly", "--fill-others")
        rows = index_rows(wb)
        q = load(wb, ROOT / "scripts/queue.py", "q_nat_s")
        sid = lambda r: q._source_tid(r, 1, src)
        n4 = sum(r["layer"] == "4" and r["lccn"] == "sn2" for r in rows)
        n5 = sum(r["layer"] == "5" and r["lccn"] == "sn2" for r in rows)
        n_ia = sum(r["screen"] == "1" or r["month_rank"] == "0" for r in rows if r["lccn"] == "sn2")
        done = lambda: [{"task_id": p.stem, "type": "market_local"} for p in (wb / "done").glob("*.json")]
        f = q.local_market_progress(done())["focus"]
        N = f["national"]
        assert N["fill_others"] and list(N["by_state"]) == ["Iowa"] and N["total"]["papers"] == 1
        ia = N["by_state"]["Iowa"]
        assert (ia["monthly"]["total"], ia["twice_monthly"]["total"], ia["weekly"]["total"]) == (n_ia, n4, n5)
        assert ia["monthly"] == f["others"] and ia["weekly"]["left_pending"] == n5
        oh_n = sum(r["layer"] == "4" for r in rows if r["lccn"] == "sn1")
        assert f["by_state"]["Ohio"]["twice_monthly"]["total"] == oh_n, "the focus block counts only the focus state"
        read(wb, next(sid(r) for r in rows if r["era"] == "sn2:1890" and r["screen"] == "1"), local=True)
        f4 = next(sid(r) for r in rows if r["layer"] == "4" and r["lccn"] == "sn2")
        read(wb, f4)
        q._FACTS.clear()
        ia = q.local_market_progress(done())["focus"]["national"]["by_state"]["Iowa"]
        assert ia["twice_monthly"]["done"] == 1 and ia["twice_monthly"]["left_open"] == n4 - 1
        assert ia["weekly"]["left_open"] == n5 and ia["monthly"]["done"] == 1


def test_noncommercial():
    with tempfile.TemporaryDirectory() as t:
        wb, src = build(t, "--weekly", "--fill-others")
        q = load(wb, ROOT / "scripts/queue.py", "q_nat_nc")
        rows = index_rows(wb)
        for e in ("sn1:1880", "sn2:1890"):
            read(wb, next(q._source_tid(r, 1, src) for r in rows if r["era"] == e and r["screen"] == "1"), local=True)
        q._NC["l"] = {"sn1"}                       # Ohio's paper is non-commercial: all its rows after the others
        out = list(q.defer_noncommercial(iter(rows)))
        assert sorted(map(key, out)) == sorted(map(key, rows))
        lay = lambda r: r["lccn"] == "sn2" and r["layer"] in ("4", "5")
        i_nc = [i for i, r in enumerate(out) if r["lccn"] == "sn1"]
        i_nat = [i for i, r in enumerate(out) if lay(r)]
        assert max(i_nc) < min(i_nat), "non-commercial monthly (and focus fill) before the national fill"
        assert [r["layer"] for r in out[min(i_nat):]] == sorted(r["layer"] for r in out[min(i_nat):])
        q._NC["l"] = {"sn2"}                       # the other state's paper is non-commercial
        out = list(q.defer_noncommercial(iter(rows)))
        tail = [r for r in out if r["lccn"] == "sn2"]
        assert all(not lay(r) for r in tail[:len(tail) - sum(map(lay, tail))]) and out[-len(tail):] == tail


def test_loc_prep():
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import loc_prep
    from test_fill_images import rebatch, BATCH
    with tempfile.TemporaryDirectory() as t:
        wb, src = build(t, "--weekly", "--fill-others")
        rebatch(wb)
        rows = index_rows(wb)
        q = load(wb, ROOT / "scripts/queue.py", "q_nat_lp")
        for e in ("sn1:1880", "sn2:1890"):
            read(wb, next(q._source_tid(r, 1, src) for r in rows if r["era"] == e and r["screen"] == "1"), local=True)
        _, _, groups = loc_prep.open_plan(q, wb)
        ks = [k for k, _ in sorted(groups.items(), key=lambda kv: kv[1][0])]
        assert ks == [(BATCH["sn1"], "0"), (BATCH["sn1"], "4"), (BATCH["sn1"], "5"), (BATCH["sn2"], "0"),
                      (BATCH["sn2"], "4")], ks
        f4 = {q._source_tid(r, 1, src) for r in rows if r["lccn"] == "sn2" and r["layer"] == "4"}
        assert set(groups[(BATCH["sn2"], "4")][1]) == f4
        saved = loc_prep.NATIONAL_FILL_STAGE
        loc_prep.NATIONAL_FILL_STAGE = ("4", "5")
        try:
            _, _, groups = loc_prep.open_plan(q, wb)
        finally:
            loc_prep.NATIONAL_FILL_STAGE = saved
        ks = [k for k, _ in sorted(groups.items(), key=lambda kv: kv[1][0])]
        assert ks[-2:] == [(BATCH["sn2"], "4"), (BATCH["sn2"], "5")], ks


if __name__ == "__main__":
    for f in (test_needs_weekly, test_index, test_claim_order, test_status, test_noncommercial, test_loc_prep):
        f()
        print("ok", f.__name__)
