"""Tests of the 2026-12-08 screen fixes after the sampling check (notes/sampling_check.md): foreign-language papers go
straight to the Haiku screen on every page, the usual-pages filter only narrows the Haiku screen after a confirmed
report, the Haiku screen extends its cache page by page, a paper-decade closes only after Haiku-screened empty issues
(scripts/queue.py HAIKU_CLOSE_MIN), re-screened decades reopen, and non-commercial papers are read last.
No network, no model calls, a few seconds.

  python3 scripts/tests/test_screen_fixes.py      # or: python3 -m pytest scripts/tests/test_screen_fixes.py
"""
import gzip, importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
_TMP = tempfile.mkdtemp(prefix="screenfix-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import feeder  # noqa: E402
import haiku_screen  # noqa: E402


def load_queue():
    spec = importlib.util.spec_from_file_location("queue_under_test", ROOT / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    return Q


Q = load_queue()

# ------------------------------------------------------------------ feeder: which pages Haiku screens


def params(tmp, lccn, n=6):
    P = Path(tmp) / "params.json"
    P.write_text(json.dumps({"pages": [{"page_id": f"{lccn}_18900101_e1_s{k:02d}", "page_seq": k, "lccn": lccn}
                                       for k in range(1, n + 1)]}))
    return str(P)


class FakeScreen:
    """Stands in for haiku_screen.screen_issue: verdicts from a dict {seq: market_report}, records each call's pages."""

    def __init__(self, verdicts, n=6):
        self.v, self.n, self.calls, self.seen = verdicts, n, [], {}

    def __call__(self, P, W, pages=None, jobs=4, native=()):
        self.calls.append(None if pages is None else sorted(pages))
        for k in (range(1, self.n + 1) if pages is None else pages):
            self.seen[k] = {"market_report": self.v.get(k, "none"), "local_quarters": ["r1c1"], "confidence": "high",
                            "cost_usd": 0.002, "tokens": 1}
        return {"model": "haiku", "pages": {str(k): v for k, v in sorted(self.seen.items())},
                "cost_usd": 0.002 * len(self.seen)}


def run_screen(tid, reg, verdicts, usual=None, n=6):
    fake = FakeScreen(verdicts, n)
    old = (haiku_screen.available, haiku_screen.screen_issue, feeder.usual_pages)
    haiku_screen.available = lambda: True
    haiku_screen.screen_issue = fake
    feeder.usual_pages = lambda lccn: usual
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = feeder.screen_filter(tid, reg, params(tmp, tid.split("_")[1], n), tmp)
    finally:
        haiku_screen.available, haiku_screen.screen_issue, feeder.usual_pages = old
    return out, fake


def ocr_reg(*seqs):
    return {"regions": [{"page_seq": s, "page_id": f"p{s}", "box": [0, 0, 1, 1]} for s in seqs], "pages_without_ocr": []}


ENG = "ML_sn85026945_18900102e1"        # The Abbeville Banner: English (not an audit issue)
ENG_AUDIT = "ML_sn85026945_18900101e1"  # md5 % USUAL_AUDIT == 0: every page, nothing dropped
GER = "ML_sn86063815_18900101e1"        # Der Deutsche Beobachter: German
NOR = "ML_sn83045473_18900101e1"        # Decorah-Posten: "English, Norwegian" (LoC lists languages alphabetically)


def test_foreign_language_from_title_record():
    assert feeder.foreign_language("sn86063815")            # German
    assert feeder.foreign_language("sn83045473")            # English, Norwegian
    assert feeder.foreign_language("2019270503")            # Danish, English
    assert not feeder.foreign_language("sn85026945")        # English
    assert not feeder.foreign_language("no-such-lccn")      # unknown: treated as English (OCR screen runs)


def test_foreign_skips_keyword_screen_and_screens_every_page():
    reg = ocr_reg(8)                    # OCR keyword region on p8; the report is on p7 (Decorah-Posten case)
    out, fake = run_screen(GER, reg, {7: "local"}, usual={8}, n=8)
    assert fake.calls == [None]          # every page, at once, even though usual pages are known
    assert all(r["page_seq"] == 7 for r in out["regions"]) and out["regions"]
    assert all(r["source"] == "haiku_screen" for r in out["regions"])      # no OCR regions
    assert out["pages_without_ocr"] == [7]                                # its overview for the reader
    assert out["keyword_screen"]["skipped"] and out["haiku_screen"]["foreign_language"]
    assert out["haiku_screen"]["all_pages"]


def test_foreign_nothing_found_is_empty_after_all_pages():
    out, fake = run_screen(GER, ocr_reg(2, 3), {})
    assert out["regions"] == [] and out["pages_without_ocr"] == []
    assert out["haiku_screen"]["all_pages"] and fake.calls == [None]


def test_foreign_failed_pages_stay_for_the_reader():
    fake = FakeScreen({})
    orig = fake.__call__

    def failing(P, W, pages=None, jobs=4, native=()):
        r = orig(P, W, pages, jobs)
        r["pages"]["4"] = None           # fetch or call failed on p4
        return r
    old = (haiku_screen.available, haiku_screen.screen_issue)
    haiku_screen.available, haiku_screen.screen_issue = (lambda: True), failing
    try:
        with tempfile.TemporaryDirectory() as tmp:
            out = feeder.screen_filter(GER, ocr_reg(), params(tmp, "sn86063815"), tmp)
    finally:
        haiku_screen.available, haiku_screen.screen_issue = old
    assert out["pages_without_ocr"] == [4] and not out["haiku_screen"]["all_pages"]


def test_english_usual_pages_empty_then_every_page():
    # report on p4, usual pages 2-3 (Emporia News case): the usual pages show nothing, so every page is screened
    out, fake = run_screen(ENG, ocr_reg(2, 4), {4: "local"}, usual={2, 3})
    assert fake.calls == [[2, 3], None]
    assert [r["page_seq"] for r in out["regions"]] == [4]                 # OCR region on p4 kept, p2 dropped
    assert out["haiku_screen"]["stage"] == "usual pages, then all pages" and out["haiku_screen"]["all_pages"]


def test_english_usual_pages_confirmed_drops_other_pages():
    out, fake = run_screen(ENG, ocr_reg(2, 5), {2: "local"}, usual={2, 3})
    assert fake.calls == [[2, 3]]                                         # no second call
    assert [r["page_seq"] for r in out["regions"]] == [2]
    assert out["page_filter"]["dropped"] == 1 and out["haiku_screen"]["stage"] == "usual pages"
    assert not out["haiku_screen"]["all_pages"]


def test_english_empty_issue_is_screened_on_every_page():
    out, fake = run_screen(ENG, ocr_reg(1), {}, usual={1})
    assert fake.calls == [[1], None] and out["regions"] == [] and out["haiku_screen"]["all_pages"]
    out, fake = run_screen(ENG, ocr_reg(1), {}, usual=None)
    assert fake.calls == [None] and out["haiku_screen"]["all_pages"]


def test_audit_issue_screens_every_page_and_drops_nothing():
    out, fake = run_screen(ENG_AUDIT, ocr_reg(2, 5), {2: "local"}, usual={2, 3})
    assert fake.calls == [None] and sorted(r["page_seq"] for r in out["regions"]) == [2, 5]
    assert out["haiku_screen"]["audit"]


def test_page_filter_off_by_default():
    old = feeder.usual_pages
    feeder.usual_pages = lambda lccn: {2}
    try:
        reg = ocr_reg(2, 4)
        assert feeder.page_filter(ENG, reg) is reg
    finally:
        feeder.usual_pages = old


def test_screen_off_keeps_ocr_regions():
    old = haiku_screen.available
    haiku_screen.available = lambda: False
    try:
        reg = ocr_reg(3)
        assert feeder.screen_filter(GER, reg, "unused", "unused") is reg
    finally:
        haiku_screen.available = old


# ------------------------------------------------------------------ haiku_screen: cache grows page by page


def test_screen_issue_cache_is_incremental():
    calls = []
    old = (haiku_screen.page_views, haiku_screen.classify)
    haiku_screen.page_views = lambda pg, d: ["x"]
    haiku_screen.classify = lambda paths, pg: calls.append(pg["page_seq"]) or {
        "market_report": "none", "local_quarters": [], "confidence": "high", "cost_usd": 0.001, "tokens": 5}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            P = params(tmp, "sn85026945", 4)
            a = haiku_screen.screen_issue(P, tmp, pages={2})
            assert sorted(a["pages"]) == ["2"] and calls == [2]
            b = haiku_screen.screen_issue(P, tmp, pages=None)
            assert sorted(b["pages"]) == ["1", "2", "3", "4"] and sorted(calls) == [1, 2, 3, 4]
            assert abs(b["cost_usd"] - 0.004) < 1e-9
            haiku_screen.screen_issue(P, tmp, pages={3})        # all cached: no call
            assert len(calls) == 4
    finally:
        haiku_screen.page_views, haiku_screen.classify = old


def test_screen_issue_retries_failed_pages():
    calls = []
    old = (haiku_screen.page_views, haiku_screen.classify)
    haiku_screen.page_views = lambda pg, d: ["x"]
    fail_once = {2}

    def classify(paths, pg):
        calls.append(pg["page_seq"])
        if pg["page_seq"] in fail_once:
            fail_once.discard(pg["page_seq"])
            return None
        return {"market_report": "none", "local_quarters": [], "confidence": "high", "cost_usd": 0.001, "tokens": 5}
    haiku_screen.classify = classify
    try:
        with tempfile.TemporaryDirectory() as tmp:
            P = params(tmp, "sn85026945", 3)
            a = haiku_screen.screen_issue(P, tmp)
            assert a["pages"]["2"] is None
            b = haiku_screen.screen_issue(P, tmp)          # only the failed page is tried again
            assert b["pages"]["2"] and sorted(calls) == [1, 2, 2, 3]
    finally:
        haiku_screen.page_views, haiku_screen.classify = old


def test_merge_all_pages_flag():
    prm = {"pages": [{"page_seq": 1, "page_id": "a"}, {"page_seq": 2, "page_id": "b"}]}
    v = {"market_report": "none", "local_quarters": [], "confidence": "high"}
    assert haiku_screen.merge(ocr_reg(), {"pages": {"1": v, "2": v}}, prm)["haiku_screen"]["all_pages"]
    assert not haiku_screen.merge(ocr_reg(), {"pages": {"1": v, "2": None}}, prm)["haiku_screen"]["all_pages"]
    assert not haiku_screen.merge(ocr_reg(), {"pages": {"1": v}}, prm)["haiku_screen"]["all_pages"]


# ------------------------------------------------------------------ queue: closing rule, reopen, non-commercial


import test_screen_runs as TR  # noqa: E402  (scripts/tests on sys.path below) its fake queue worktree


def test_close_ok_rule():
    assert not Q.close_ok(0) and not Q.close_ok(Q.HAIKU_CLOSE_MIN - 1) and Q.close_ok(Q.HAIKU_CLOSE_MIN)


def fake_queue(t, rescreen=None):
    wt = TR.make_wt(Path(t))
    q = TR.load_queue(wt)
    q.RESCREEN = Path(t) / "rescreen"
    q.RESCREEN.mkdir()
    for name, body in (rescreen or {}).items():
        (q.RESCREEN / name).write_text(body)
    q._RS.clear()
    src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
    rows = TR.index_rows(wt)
    sample = [q._source_tid(r, 1, src) for r in rows if r["era"] == "sn1:1880" and r["screen"] == "1"]
    return wt, q, src, sample


ERA = "sn1:1880"


def test_era_without_haiku_screen_reads_another_run():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, sample = fake_queue(t)
        for x in sample:
            TR.read(wt, x, haiku=False)                     # OCR-screened only (as before 2026-12-08)
        assert q.era_status(src)[ERA] == "extend"
        run1 = sorted(q.extension_ids(src, ERA))
        assert len(run1) == 4
        for x in run1:
            TR.read(wt, x, haiku=False)
        st = q.era_status(src)
        assert st[ERA] == "extend" and q._EXT_NEED[ERA] == q.EXTRA_RUNS + 1    # NOT closed: one more run
        run2 = sorted(q.extension_ids(src, ERA) - set(run1))
        assert len(run2) == 4
        byid = {q._source_tid(r, 1, src): r for r in TR.index_rows(wt)}
        assert all(not q._gated(byid[x], st, x, src) for x in run2)           # let through
        for x in run2[:1]:
            TR.read(wt, x)                                                    # screened on every page
        assert q.era_status(src)[ERA] == "extend"                            # run 2 not finished yet
        for x in run2[1:]:
            TR.read(wt, x)
        assert q.era_status(src)[ERA] == "closed"


def test_era_with_haiku_screen_closes_as_before():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, sample = fake_queue(t)
        for k, x in enumerate(sample):
            TR.read(wt, x, haiku=k < Q.HAIKU_CLOSE_MIN)
        assert q.era_status(src)[ERA] == "extend"
        for x in q.extension_ids(src, ERA):
            TR.read(wt, x, haiku=False)
        assert q.era_status(src)[ERA] == "closed"


def test_era_never_haiku_screened_never_closes():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, sample = fake_queue(t)
        for x in sample:
            TR.read(wt, x, haiku=False)
        for _ in range(q.HAIKU_EXTRA_RUNS + 2):
            for x in q.extension_ids(src, ERA):
                TR.read(wt, x, haiku=False)
            q.era_status(src)
        assert q.era_status(src)[ERA] == "extend"
        assert q._EXT_NEED[ERA] == q.EXTRA_RUNS + q.HAIKU_EXTRA_RUNS


def test_legacy_regions_without_flag_count():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, sample = fake_queue(t)
        for x in sample:
            TR.read(wt, x, haiku=False)
        assert q.era_status(src)[ERA] == "extend"
        for x in q.extension_ids(src, ERA):
            TR.read(wt, x, haiku=False)
        q.era_status(src)
        for x in sample[:2]:      # an older feeder: all pages screened, no all_pages flag
            (wt / "results/market_local" / x / "regions.json").write_text(json.dumps(
                {"pages": [{"page_seq": 1}, {"page_seq": 2}], "haiku_screen": {"screened": [1, 2], "failed": []}}))
        assert q.era_status(src)[ERA] == "closed"


def test_rescreen_counts_and_reopens():
    with tempfile.TemporaryDirectory() as t:
        wt, q, src, sample = fake_queue(t)
        full = "".join(json.dumps({"issue": x, "n_pages": 4, "screened": [1, 2, 3, 4], "failed": []}) + "\n"
                       for x in sample[:2])
        (q.RESCREEN / "rescreen_issues.jsonl").write_text(full)
        for x in sample:
            TR.read(wt, x, haiku=False)
        assert q.era_status(src)[ERA] == "extend"
        for x in q.extension_ids(src, ERA):
            TR.read(wt, x, haiku=False)
        assert q.era_status(src)[ERA] == "closed"               # the re-screen's all-page issues count
        bad = json.dumps({"issue": sample[0], "n_pages": 4, "screened": [1, 2, 3], "failed": [4]}) + "\n"
        (q.RESCREEN / "rescreen_issues.jsonl").write_text(bad)
        q._RS.clear()
        assert q.era_status(src)[ERA] == "extend"               # a failed page: not a full screen
        (q.RESCREEN / "reopen.json").write_text(json.dumps({ERA: {"issues": [sample[2]], "pages": {sample[2]: [2]}}}))
        q._RS.clear()
        assert q.era_status(src)[ERA] == "open"                 # the re-screen found a local page
        assert sample[2] in q.check_ids()                       # its hit issue is offered for a second reading


def test_rescreen_log_append_and_budget():
    """rescreen_closed: a line cut short by an interrupted run does not swallow the next record, and every record
    (an issue retried for failed pages has several) counts toward the budget."""
    spec = importlib.util.spec_from_file_location("rescreen_closed", ROOT / "scripts" / "markets" / "rescreen_closed.py")
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    with tempfile.TemporaryDirectory() as t:
        R.ISSUES = Path(t) / "rescreen_issues.jsonl"
        R.ISSUES.write_text(json.dumps({"issue": "A", "failed": [3], "cost_usd": 0.5}) + "\n" + '{"issue": "B", "fai')
        R.append_record({"issue": "A", "failed": [], "cost_usd": 0.25})
        R.append_record({"issue": "C", "failed": [], "cost_usd": 1.0})
        done = R.done_screened()
        assert set(done) == {"A", "C"} and done["A"]["failed"] == []       # the latest record of A, B's stub dropped
        assert abs(R.total_spent() - 1.75) < 1e-9


def test_noncommercial_read_last():
    nc = Q.noncommercial_lccns()
    assert {"46032385", "sn83025186", "ca06001655"} <= nc      # The Commoner, Iowa State Bystander, Indian Leader
    assert "sn86063815" not in nc and "sn85026945" not in nc   # foreign-language and ordinary papers are not
    rows = [{"lccn": "sn83025186", "i": 0}, {"lccn": "sn85026945", "i": 1}, {"lccn": "46032385", "i": 2},
            {"lccn": "sn85026946", "i": 3}]
    assert [r["i"] for r in Q.defer_noncommercial(iter(rows))] == [1, 3, 0, 2]


def test_noncommercial_deferred_in_source_candidates():
    tmp = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT = tmp
    (tmp / "tasks" / "sources").mkdir(parents=True)
    with gzip.open(tmp / "tasks" / "sources" / "i.tsv.gz", "wt") as f:
        f.write("lccn\tdateed\tedition\tn_pages\n46032385\t1901010101\t1\t8\nsn85026945\t1890010101\t1\t4\n")
    src = {"type": "market_local", "id_prefix": "ML", "pages_per_task": 0, "index": "tasks/sources/i.tsv.gz"}
    got = [c[0] for c in Q.source_candidates(src, set(), set(), 5)]
    assert got == ["ML_sn85026945_18900101e1", "ML_46032385_19010101e1"]
    got = [c[0] for c in Q.source_candidates({**src, "type": "ads_page"}, set(), set(), 5)]
    assert got[0] == "ML_46032385_19010101e1"                # other task types keep the index order


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                fails += 1
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if fails else 0)
