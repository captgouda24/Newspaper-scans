"""Tests of the opened screen (owner, 2026-12-08), on a small fake queue worktree. No network. A few seconds.

  python3 scripts/tests/test_gate_open.py

1. Prepared issues skip the screen: an issue pre-located from bulk OCR whose local region scores at least
   SKIP_SCREEN_MIN (scripts/markets/bulk_score.py) is claimable while its paper-decade is still pending; its task row
   carries skip_screen. A low score, or no local region, stays behind the screen; MARKET_SKIP_SCREEN_MIN=2 turns it off.
2. Nothing is skipped on sample evidence: a closed decade's issues are deprioritised (screen_state "later"), offered
   after all open work in source_candidates and _claim_pool; screen_split agrees; status says issues_skipped 0.
3. status: skip_screen false-alarm rate (skip-screen reads with no local prices) and its warning.
"""
import argparse, gzip, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ["QUEUE_NO_LIMITS"] = "1"
import bulk_score  # noqa: E402
from test_screen_runs import make_wt, load_queue, read, index_rows  # noqa: E402

LOCAL_HINT = "HOME MARKET. Corrected weekly. Butter 15 Eggs 12 Chickens 6 Potatoes 40 Hogs 3 50 Wheat 60 Corn 25"
WIRE_HINT = "CATTLE Shipping steers 3 25 natives HOGS Choice heavy packing receipts estimated WHEAT No. 2 futures"


def rec(tid, hint, distant=False):
    return {"issue": tid, "pages": [{"page_seq": 1}], "regions": [] if hint is None else
            [{"page_seq": 1, "box": [0, 0, 1, 1], "ocr_hint": hint, "distant_hint": distant}], "pages_without_ocr": []}


def test_score():
    hi, lo = bulk_score.score(rec("a", LOCAL_HINT)), bulk_score.score(rec("b", WIRE_HINT))
    assert hi > 0.9 and lo < 0.2, (hi, lo)
    assert bulk_score.score(rec("c", None)) is None and bulk_score.score(rec("d", LOCAL_HINT, distant=True)) is None


def setup(t):
    wt = make_wt(Path(t))
    q = load_queue(wt)
    q.BULK_REGIONS = Path(t) / "bulk"
    q.BULK_REGIONS.mkdir()
    q.BULK_SCORE_CACHE = Path(t) / "scores.json"
    q._BULK_SCORES.clear(); q._SKIP_SCREEN.clear(); q._LATER.clear()
    src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
    rows = index_rows(wt)
    return wt, q, src, rows


def write_bulk(q, recs):
    with gzip.open(q.BULK_REGIONS / "b_ver01.jsonl.gz", "wt") as fh:
        for r in recs:
            fh.write(json.dumps(r) + "\n")
    q._BULK_SCORES.clear()


def era_rest(q, src, rows, era):
    """Monthly-sample issues of the era other than its sample (month_rank 0, not screen sample)."""
    return [q._source_tid(r, 1, src) for r in rows if r["era"] == era and r["screen"] == "0" and r.get("month_rank") == "0"]


def test_prepared_skip():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, rows = setup(t)
        era = "sn1:1880"
        rest = era_rest(q, src, rows, era)
        assert len(rest) > 10
        good, low, none_, wire = rest[3], rest[5], rest[7], rest[9]
        write_bulk(q, [rec(good, LOCAL_HINT), rec(low, WIRE_HINT), rec(none_, None), rec(wire, LOCAL_HINT, True)])
        assert q.era_status(src)[era] == "pending"
        byid = {q._source_tid(r, 1, src): r for r in rows}
        st = q.era_status(src)
        assert q.screen_state(byid[good], st, good, src) is None
        for x in (low, none_, wire, rest[11]):
            assert q.screen_state(byid[x], st, x, src) == "gate", x
        assert q.screen_blocked([good, low, none_]) == {low, none_}
        got = [c[0] for c in q.source_candidates(src, set(), set(), 10 ** 6)]
        assert good in got and not {low, none_, wire} & set(got)
        cand = next(c for c in q.source_candidates(src, set(), set(), 10 ** 6) if c[0] == good)
        row = q.materialize("markets_local", src, cand)
        assert row["skip_screen"] > 0.9
        # the cache: a second process reads the scores without the scorer
        q._BULK_SCORES.clear()
        assert json.loads(q.BULK_SCORE_CACHE.read_text())["b_ver01.jsonl.gz"]["scores"][good] > 0.9
        # tunable: a threshold above 1 turns it off
        q.SKIP_SCREEN_MIN = 2.0
        assert q.screen_state(byid[good], st, good, src) == "gate"
        q.SKIP_SCREEN_MIN = 0.55
        # an open decade's issues are not counted as skip-screen
        q._SKIP_SCREEN.clear()
        read(wt, rest[0], local=True)
        st = q.era_status(src)
        assert st[era] == "open" and q.screen_state(byid[good], st, good, src) is None and good not in q._SKIP_SCREEN


def close_era(wt, q, src, rows, era):
    sample = [q._source_tid(r, 1, src) for r in rows if r["era"] == era and r["screen"] == "1"]
    for x in sample:
        read(wt, x)
    for _ in range(q.HAIKU_EXTRA_RUNS + 2):
        st = q.era_status(src)
        if st[era] == "closed":
            return
        for x in q.extension_ids(src, era):
            if not (wt / "done" / f"{x}.json").exists():
                read(wt, x)
    assert q.era_status(src)[era] == "closed"


def test_deprioritised():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, rows = setup(t)
        write_bulk(q, [])
        close_era(wt, q, src, rows, "sn1:1880")
        # the daily paper's decade opens
        d_sample = [q._source_tid(r, 1, src) for r in rows if r["era"] == "sn2:1890" and r["screen"] == "1"]
        read(wt, d_sample[0], local=True)
        st = q.era_status(src)
        assert st["sn1:1880"] == "closed" and st["sn2:1890"] == "open"
        byid = {q._source_tid(r, 1, src): r for r in rows}
        rest1 = [x for x in era_rest(q, src, rows, "sn1:1880") if not (wt / "done" / f"{x}.json").exists()]
        rest2 = [x for x in era_rest(q, src, rows, "sn2:1890") if not (wt / "done" / f"{x}.json").exists()]
        assert rest1 and rest2
        later = [x for x in rest1 if not q.screen_audit(x)]
        assert all(q.screen_state(byid[x], st, x, src) == "later" for x in later)
        assert not any(q._gated(byid[x], st, x, src) for x in rest1)        # never held back for good
        taken = {p.stem for p in (wt / "done").glob("*.json")}
        got = [c[0] for c in q.source_candidates(src, taken, taken, 10 ** 6, allow_r=False)]
        assert set(later) <= set(got) and set(rest2) <= set(got)
        first_later = min(got.index(x) for x in later)
        assert all(got.index(x) < first_later for x in rest2), "open work must come before deprioritised work"
        assert set(later) <= q._LATER and not set(rest2) & q._LATER
        # a small k: open work only
        small = [c[0] for c in q.source_candidates(src, taken, taken, 5, allow_r=False)]
        assert not set(small) & set(later)
        # screen_split on task ids
        blocked, lat = q.screen_split(later[:5] + rest2[:5])
        assert not blocked and lat == set(later[:5])
        # _claim_pool: deprioritised candidates sort after every open one
        (wt / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
        a = argparse.Namespace(who="Test (Claude test)", type="market_local", prefer=None)
        pool = q._claim_pool(a, 4, 10 ** 6)       # enough open work for the batch: no deprioritised task in view
        assert pool and not any((x[2][2][0] if x[2] else x[1]["task_id"]) in set(later) for x in pool)
        pool = q._claim_pool(a, 10 ** 6, 10 ** 6)  # open work runs out: deprioritised ones fill the batch, last
        keys = [(x[2][2][0] if x[2] else x[1]["task_id"], x[0]) for x in pool]
        lat_pos = [i for i, (k, _) in enumerate(keys) if k in set(later)]
        open_pos = [i for i, (k, _) in enumerate(keys) if k in set(rest2)]
        assert lat_pos and open_pos and max(open_pos) < min(lat_pos)
        assert all(keys[i][1][0] >= q.LATER_PRIORITY - 100 for i in lat_pos)
        # status: nothing skipped, the closed decade's rest counted as deprioritised
        lm = q.local_market_progress([json.loads(p.read_text()) | {"type": "market_local"} for p in (wt / "done").glob("*.json")])
        assert lm["issues_skipped"] == 0 and lm["eras_deprioritised"] >= 1, lm


def test_false_alarm_status():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, rows = setup(t)
        rest = era_rest(q, src, rows, "sn1:1880")[:40]
        write_bulk(q, [rec(x, LOCAL_HINT) for x in rest])
        (wt / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
        for i, x in enumerate(rest):
            (wt / "tasks" / "virtual" / f"{x}.json").write_text(json.dumps({"task_id": x, "skip_screen": 0.9}))
            read(wt, x, local=i % 2 == 0)                   # half without local prices: 50% false alarms
        done = [{"task_id": x, "type": "market_local"} for x in rest]
        q.SKIP_SCREEN_FA_WARN = 0.35
        s = q.local_market_progress(done)["skip_screen"]
        assert s["reads"] == 40 and s["reads_without_local"] == 20 and s["false_alarm_rate"] == 0.5, s
        assert s["warning"] and "MARKET_SKIP_SCREEN_MIN" in s["warning"]
        q.SKIP_SCREEN_FA_WARN = 0.6
        assert q.local_market_progress(done)["skip_screen"]["warning"] is None
        q.SKIP_SCREEN_FA_WARN = 0.35
        assert q.local_market_progress(done[:10])["skip_screen"]["warning"] is None     # too few reads to judge


if __name__ == "__main__":
    test_score(); print("1 ok  bulk score")
    test_prepared_skip(); print("2 ok  prepared issues skip the screen")
    test_deprioritised(); print("3 ok  closed decades deprioritised, not skipped")
    test_false_alarm_status(); print("4 ok  skip-screen false-alarm rate in status")
    print("all ok")
