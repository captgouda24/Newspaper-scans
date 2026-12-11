"""Tests of "read all" in the focus states (owner, 2026-12-11: "okay, so we're just going to read all of them";
scope_order.py --read-all, queue.py READ_ALL_LAYERS / screen_state "focus"), of second readings opening a decade
(era_status), of the non-commercial deferral (defer_noncommercial with era states), and of the market-city exclusion
matched on (state, city) (build_local_index.excluded_lccns / --add-to). Small fake queue worktree; no network.

  python3 scripts/tests/test_read_all.py

1. --read-all writes the same index as --weekly alone and sets focus.read_all; without it nothing changes.
2. Claim order, focus decade pending: its samples first, then every in-scope paper-week of the decade (monthly and
   weekly fill), then the other state; screen_split lets them through. Open: the same list as without read_all.
3. Closed decades: the focus state's rows are read before the other state's (not deprioritised); the other state's
   closed decade stays "later" as before.
4. A second reading (<id>_R) with a local report opens its decade.
5. Non-commercial papers: an open decade reads in place, an undecided one waits at the end; a read-all focus state's
   non-commercial paper is never deferred.
6. Exclusion matched on (state, city): the five wrongly excluded titles are kept, real market-city papers are not;
   --add-to appends a re-included paper's issues with a screen sample.
7. status.json focus panel: read_all flag and all_weeks (every in-scope paper-week).
8. --every-issue (owner 2026-12-11: Kansas): a weekly paper's every issue is read whatever the screen; a daily
   paper-decade reads its weekly issues plus a 6-issue harvest-month probe, and its other days only once the probe
   shows day-to-day price changes (decide_cadence); status.json records the cadence.
"""
import csv, gzip, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import make_wt, read, index_rows, rows_of, WEEKLY, write_tsv  # noqa: E402
from test_weekly_fill import load, unzip, cands  # noqa: E402
import build_local_index as bli  # noqa: E402

SCOPE = ROOT / "scripts/markets/scope_order.py"


def scope(wt, *flags):
    subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio", "--wt", str(wt), *flags], check=True,
                   capture_output=True)


def setup(t, read_all=True, name="q"):
    wt = make_wt(Path(t))
    scope(wt, "--weekly", *(["--read-all"] if read_all else []))
    src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
    q = load(wt, ROOT / "scripts/queue.py", name)
    return wt, src, q


def test_index_unchanged():
    with tempfile.TemporaryDirectory() as t:
        wt, src, _ = setup(Path(t) / "a")
        wt2, src2, _ = setup(Path(t) / "b", read_all=False)
        assert unzip(wt / src["index"]) == unzip(wt2 / src2["index"])
        assert src["focus"]["read_all"] and "read_all" not in src2["focus"]
        r = subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio", "--wt", str(wt), "--read-all"],
                           capture_output=True)
        assert r.returncode != 0, "--read-all without --weekly must fail"


def test_order_pending_and_open():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(Path(t) / "a", name="q_ra_p")
        wt2, src2, q2 = setup(Path(t) / "b", read_all=False, name="q_ra_p2")
        rows = index_rows(wt)
        sid = lambda r: q._source_tid(r, 1, src)
        a = cands(q, src)
        ohio = [x for x in a if x.startswith("ML_sn1_")]
        iowa = [x for x in a if x.startswith("ML_sn2_")]
        scope_ids = {sid(r) for r in rows if r["lccn"] == "sn1" and (r["screen"] == "1" or r["month_rank"] == "0"
                                                                        or r["layer"] in ("4", "5"))}
        assert set(ohio) == scope_ids, (len(ohio), len(scope_ids))
        assert a.index(iowa[0]) > a.index(ohio[-1]), "every Ohio paper-week before Iowa"
        samples = [sid(r) for r in rows if r["lccn"] == "sn1" and r["screen"] == "1"]
        assert ohio[:len(samples)] == samples, "the decade's samples first"
        assert iowa == [x for x in cands(q2, src2) if x.startswith("ML_sn2_")], "Iowa unchanged"
        assert not q._LATER
        # one Ohio issue per ISO week
        import datetime as dt
        wk = [dt.date(int(x[7:11]), int(x[11:13]), int(x[13:15])).isocalendar()[:2] for x in ohio]
        assert len(wk) == len(set(wk)) == len({d.isocalendar()[:2] for d in WEEKLY})
        assert not q.screen_blocked(ohio) and q2.screen_blocked(ohio[len(samples):]) == set(ohio[len(samples):])
        assert not any(q.screen_split(ohio)), "read-all ids are neither held nor deprioritised"
        # open: the same list as without read_all
        for w in (wt, wt2):
            read(w, samples[0], local=True)
        assert cands(q, src) == cands(q2, src2)


def test_order_closed():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(Path(t) / "a", name="q_ra_c")
        closed = {"sn1:1880": "closed", "sn2:1890": "closed"}
        q.era_status = lambda s: dict(closed)
        a = cands(q, src)
        ohio = [x for x in a if x.startswith("ML_sn1_")]
        iowa = [x for x in a if x.startswith("ML_sn2_")]
        assert not set(ohio) & q._LATER, "focus rows of a closed decade are not deprioritised"
        iowa_later = [x for x in iowa if x in q._LATER]
        assert iowa_later and a.index(ohio[-1]) < a.index(iowa_later[0])
        assert len(ohio) == len({x for x in ohio})
        rows = {q._source_tid(r, 1, src): r for r in index_rows(wt)}
        assert all(q.screen_state(rows[x], closed, x, src) in (None, "focus") for x in ohio)
        r2 = next(r for x, r in rows.items() if x.startswith("ML_sn2_") and r["era"] == "sn2:1890" and r["screen"] == "0")
        assert q.screen_state(r2, closed, q._source_tid(r2, 1, src), src) in ("later", None)


def test_reread_opens():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(Path(t) / "a", read_all=False, name="q_ra_r")
        rows = index_rows(wt)
        sample = [q._source_tid(r, 1, src) for r in rows if r["era"] == "sn2:1890" and r["screen"] == "1"]
        for x in sample:
            read(wt, x)
        assert q.era_status(src)["sn2:1890"] == "extend"
        read(wt, sample[0] + "_R", local=True)
        assert q.era_status(src)["sn2:1890"] == "open"
        read(wt, sample[1] + "_R")     # an empty re-read opens nothing (other decade unaffected)
        assert q.era_status(src)["sn1:1880"] == "pending"


def test_noncommercial():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(Path(t) / "a", name="q_ra_n")
        rows = index_rows(wt)
        q.noncommercial_lccns = lambda: {"sn1", "sn2"}
        eras = {"sn1:1880": "pending", "sn2:1890": "open"}
        out = list(q.defer_noncommercial(rows, eras, src))
        assert out == rows, "Ohio (read all) never deferred; Iowa's open decade read in place"
        eras = {"sn1:1880": "pending", "sn2:1890": "pending"}
        out = list(q.defer_noncommercial(rows, eras, src))
        assert [r["lccn"] for r in out if r["lccn"] == "sn2"] and out[-1]["lccn"] == "sn2"
        assert [r for r in out if r["lccn"] == "sn1"] == [r for r in rows if r["lccn"] == "sn1"]
        # without era states (loc_prep, ilin_stage): every non-commercial row last, as before
        q2 = load(wt, ROOT / "scripts/queue.py", "q_ra_n2")
        q2.noncommercial_lccns = lambda: {"sn1"}
        out = list(q2.defer_noncommercial(rows))
        assert out[-1]["lccn"] == "sn1" and out[0]["lccn"] == "sn2"


def test_exclusion():
    T = list(csv.DictReader(open(ROOT / "data/raw/ca_titles.csv", encoding="utf-8")))
    ex = bli.load_exclusions(ROOT / "data/market_cities.csv")
    d = bli.excluded_lccns(T, ex)
    for l in ("sn85038008", "sn93060356", "sn83035546", "sn85032031", "sn85067184"):
        assert l not in d, l
    by = {}
    for r in T:
        by.setdefault(r["lccn"], []).append(r)
    old = {r["lccn"] for r in T if any((r["state"], c.strip()) in ex for c in r["city"].lower().split(";"))}
    assert d <= old, "the fix only re-includes papers"
    # real market-city papers stay out
    for city, st in (("chicago", "Illinois"), ("omaha", "Nebraska"), ("detroit", "Michigan"), ("cleveland", "Ohio")):
        if (st, city) in ex:
            hits = [l for l, rs in by.items() if len(rs) == 1 and rs[0]["state"] == st and rs[0]["city"].lower() == city]
            assert hits and all(l in d for l in hits), (city, len(hits))
    # synthetic rows
    syn = [{"lccn": "a", "state": "Oregon", "city": "portland;beatrice", "title": "X ([Beatrice, Nebraska])"},
           {"lccn": "a", "state": "Nebraska", "city": "portland;beatrice", "title": "X ([Beatrice, Nebraska])"},
           {"lccn": "b", "state": "Kansas", "city": "topeka;kansas city", "title": "Y (Topeka, Kan.) 1888"},
           {"lccn": "c", "state": "Kansas", "city": "kansas city", "title": "Z (Kansas City, Kan.)"},
           {"lccn": "e", "state": "Tennessee", "city": "memphis;x;y", "title": "M (Memphis, Tenn.)"},
           {"lccn": "e", "state": "Alabama", "city": "memphis;x;y", "title": "M (Memphis, Tenn.)"}]
    exs = {("Oregon", "portland"), ("Kansas", "kansas city"), ("Tennessee", "memphis")}
    assert bli.excluded_lccns(syn, exs) == {"c", "e"}


def test_add_missing():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        wt = make_wt(t)
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        before = unzip(wt / src["index"])
        full = rows_of("sn1", WEEKLY) + rows_of("sn3", WEEKLY) + rows_of("sn4", WEEKLY)
        cols = ["date", "lccn", "edition", "n_pages", "batch", "dateed"]
        write_tsv(t / "full.tsv.gz", cols, full)
        with open(t / "titles.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["lccn", "title", "state", "city"])
            w.writerow(["sn1", "A (Akron, Ohio)", "Ohio", "akron"])
            w.writerow(["sn3", "W (Beatrice, Neb.)", "Oregon", "portland;beatrice"])
            w.writerow(["sn3", "W (Beatrice, Neb.)", "Nebraska", "portland;beatrice"])
            w.writerow(["sn4", "O (Omaha, Neb.)", "Nebraska", "omaha"])
        with open(t / "mc.csv", "w", newline="") as fh:
            fh.write("state,city,tier,exclude,series\nOregon,portland,A,1,x\nNebraska,omaha,A,1,x\n")
        r = subprocess.run([sys.executable, str(ROOT / "scripts/markets/build_local_index.py"), str(t / "full.tsv.gz"),
                            "--add-to", str(wt), "--titles", str(t / "titles.csv"), "--exclude-cities",
                            str(t / "mc.csv")], check=True, capture_output=True, text=True)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        assert out["added_papers"] == ["sn3"] and out["added_issues"] == len(WEEKLY) and out["added_screen"] == 4
        after = unzip(wt / src["index"])
        assert after.startswith(before), "existing rows keep their place"
        rows = index_rows(wt)
        sn3 = [r for r in rows if r["lccn"] == "sn3"]
        assert sum(r["screen"] == "1" for r in sn3) == 4 and all(r["era"] == "sn3:1880" for r in sn3)
        with gzip.open(wt / src["screen_index"], "rt") as fh:
            assert sum("\tsn3\t" in l for l in fh) == 4
        # then month_sample.py runs cleanly on it
        subprocess.run([sys.executable, str(ROOT / "scripts/markets/month_sample.py"), "--wt", str(wt)], check=True,
                       capture_output=True)


def test_focus_status():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(Path(t) / "a", name="q_ra_s")
        f = q.local_market_progress([])["focus"]
        oh = f["by_state"]["Ohio"]
        assert f["read_all"] is True
        aw = oh["all_weeks"]
        assert aw["total"] == sum(oh[p]["total"] for p in q.FOCUS_PARTS) and aw["left_pending"] == aw["total"]
        assert f["total"]["all_weeks"] == aw
        wt2, src2, q2 = setup(Path(t) / "b", read_all=False, name="q_ra_s2")
        assert q2.local_market_progress([])["focus"]["read_all"] is False


def _read_prices(wt, tid, prices):
    read(wt, tid)
    d = wt / "results/market_local" / tid
    (d / "issue.json").write_text(json.dumps({"reports": [{"distant": False, "heading": "LOCAL MARKETS",
        "rows": [{"commodity_text": k, "price_text": v, "legible": True} for k, v in prices.items()]}]}))


def test_every_issue():
    with tempfile.TemporaryDirectory() as t:
        wt = make_wt(Path(t))
        subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio,Iowa", "--weekly", "--read-all", "--every-issue",
                        "Ohio,Iowa", "--wt", str(wt)], check=True, capture_output=True)
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        assert src["focus"]["every_issue"] == ["Ohio", "Iowa"]
        probes = src["focus"]["probes"]
        assert list(probes) == ["sn2:1890"], "only the daily paper-decade gets a probe"
        pd = probes["sn2:1890"]
        assert len(pd) == 6 and all(x[4:6] == "07" for x in pd), pd       # a harvest month (July)
        q = load(wt, ROOT / "scripts/queue.py", "q_ra_e")
        rows = index_rows(wt)
        oh = [r for r in rows if r["lccn"] == "sn1"]
        ia = [r for r in rows if r["lccn"] == "sn2"]
        assert not any(r["layer"] in ("7", "9") for r in oh), "a weekly: every issue (layers 0-6)"
        assert not any(r["layer"] == "9" for r in ia) and sum(r["layer"] == "7" for r in ia) > 300
        sid = lambda r: q._source_tid(r, 1, src)
        probe_ids = {f"ML_sn2_{x[:8]}e{int(x[8:])}" for x in pd}
        assert probe_ids <= {sid(r) for r in ia if r["layer"] in ("0", "1", "2", "3", "4", "5", "6")}
        a = cands(q, src)                       # both decades pending
        ia_c = [x for x in a if x.startswith("ML_sn2_")]
        oh_c = [x for x in a if x.startswith("ML_sn1_")]
        assert set(oh_c) == {sid(r) for r in oh}, "every Ohio (weekly) issue, whatever the screen"
        l7 = {sid(r) for r in ia if r["layer"] == "7"}
        assert ia_c and not set(ia_c) & l7 and probe_ids <= set(ia_c), "daily: weekly + probe, other days held"
        assert q.screen_blocked(sorted(l7)[:20]) == set(sorted(l7)[:20]) and not q.screen_blocked(sorted(probe_ids))
        f = q.local_market_progress([])["focus"]
        assert f["cadence"] == {"sn2:1890": {"cadence": "pending", "printed": ""}}
        assert f["by_state"]["Iowa"]["daily_rest"]["total"] == len(l7)
        # the probe read: prices change from one day to the next -> every day is offered
        for k, x in enumerate(sorted(probe_ids)):
            _read_prices(wt, x, {"Wheat": f"{60 + (k % 2)}c", "Corn": "30c"})
        q2 = load(wt, ROOT / "scripts/queue.py", "q_ra_e2")
        assert q2.cadence_status(src)["sn2:1890"][0] == "daily"
        a2 = cands(q2, src)
        assert l7 - {x for x in a2} == set(), "a daily cadence opens the other days"
        assert not q2.screen_blocked(sorted(l7)[:20])
        r = subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio", "--weekly", "--read-all", "--every-issue",
                            "Iowa", "--wt", str(wt)], capture_output=True)
        assert r.returncode != 0, "--every-issue must name focus states"


def test_decide_cadence():
    import importlib.util
    spec = importlib.util.spec_from_file_location("q_cad", ROOT / "scripts/queue.py")
    q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
    rep = lambda p, h="MARKETS", **k: {"reports": [{"distant": False, "heading": h, **k,
                                                    "rows": [{"commodity_text": c, "price_text": v} for c, v in p.items()]}]}
    same = [rep({"Wheat": "60c", "Eggs": "12c"})] * 6
    assert q.decide_cadence(same) == ("weekly", "")
    ch = same[:3] + [rep({"Wheat": "61c", "Eggs": "12c"})] + same[4:]
    assert q.decide_cadence(ch)[0] == "daily"
    assert q.decide_cadence(same[:5] + [None]) == ("pending", "")
    none = [{"reports": []}] * 5 + [rep({"Wheat": "60c"})]
    assert q.decide_cadence(none)[0] == "unknown"
    hd = [rep({"Wheat": "60c"}, h="HOME MARKETS. Corrected every Friday")] + [{"reports": []}] * 5
    assert q.decide_cadence(hd) == ("weekly", "corrected every friday")
    dist = [{"reports": [{"distant": True, "rows": [{"commodity_text": "Wheat", "price_text": f"{k}c"}]}]} for k in range(6)]
    assert q.decide_cadence(dist)[0] == "unknown", "distant markets do not count"
    # a new commodity appearing is not a change; a price differing on a shared one is
    grow = [rep({"Wheat": "60c"}), rep({"Wheat": "60c", "Oats": "20c"})] + same[:4]
    assert q.decide_cadence(grow)[0] == "weekly"


if __name__ == "__main__":
    for fn in (test_index_unchanged, test_order_pending_and_open, test_order_closed, test_reread_opens,
               test_noncommercial, test_exclusion, test_add_missing, test_focus_status, test_every_issue, test_decide_cadence):
        fn()
        print("ok", fn.__name__)
