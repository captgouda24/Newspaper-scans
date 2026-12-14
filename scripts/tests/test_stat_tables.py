"""Tests of the printed-table queue types stat_table and news_items (notes/table_queue.md): the validator, the pilot
round trip, the gold scorer, the task list and the queue's "pages" sources (claim tier by tier, materialize, done
refuses results that need fixing). No network: fake queue folders.

  python3 scripts/tests/test_stat_tables.py      # or: python3 -m pytest scripts/tests/test_stat_tables.py

1. Every pilot (Iowa 1869 stations, Missouri 1903 surplus, Iowa dealers 1903, Kansas 1879 crops) converts to a
   results folder that passes the validator; the Iowa 1869 wool total (printed 1,000 over its rows) is a flagged
   warning, not an error; build.py --pilots writes them into cells.csv / pages.csv.
2. The validator refuses: commas in numbers, a blank cell without the blank flag, a value in a blank-flagged cell,
   unknown flags, a column that does not add up to its unflagged printed total, a leaf two away from the task's,
   rows of a closed page; accepts fractions (87 1/2) and closed pages with a reason; news_items checks states,
   events and capacities.
3. The gold scorer passes the pilots' own answers and fails a reading with shifted rows.
4. data/stat_tables/tasks.csv is what build_tasks.py makes: unique ids, tiers in order, the expected sources.
5. Queue: a "pages" source offers its first tier only (then the next once the first is all taken), materializes the
   params from the index row, and `done` refuses a stat_table result that fails the validator (exit 6) and accepts
   a valid one.
"""
import contextlib, csv, io, json, os, shutil, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "stat_tables"))
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_ALLOW_LOCAL_CHANGES"] = "1"
os.environ["QUEUE_NO_NET_PROBE"] = "1"
os.environ.setdefault("QUEUE_CAP_HITS_FILE", os.path.join(tempfile.mkdtemp(), "cap_hits.json"))

import validate as V  # noqa: E402
import pilots as PI  # noqa: E402
import build_tasks as BT  # noqa: E402
import seed_queue as SQ  # noqa: E402
import score_gold as SG  # noqa: E402
import build as BUILD  # noqa: E402


def quiet(f, *a, **k):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = f(*a, **k)
    return r, out.getvalue()


def pilot_dirs(t):
    PI.write_all(t)
    return {p.name: p for p in Path(t).iterdir()}


def rewrite_cells(folder, fn):
    p = Path(folder) / "cells.csv"
    rows = list(csv.DictReader(p.read_text(encoding="utf-8").splitlines()))
    rows = fn(rows)
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=V.CELL_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def test_pilots_round_trip():
    with tempfile.TemporaryDirectory() as t:
        d = pilot_dirs(t)
        assert set(d) == {"ST_censusofiowaasre00iowa_0_n0150", "ST_annualreportbur00inspgoog_n0025",
                          "ST_annualreportbur00inspgoog_n0026", "ST_officialdirector1903unse_n0012",
                          "ST_quarterlyreporto00unse_n0010", "ST_quarterlyreporto00unse_n0011"}
        n = {}
        for tid, f in d.items():
            errs, warns, k = V.validate_stat_table(f, {"task_id": tid, "leaf": int(tid.rsplit("_n", 1)[1])})
            assert not errs, (tid, errs[:3])
            n[tid] = k
            if tid.startswith("ST_censusofiowa"):
                assert any("160800" in w and "161800" in w and "flagged" in w for w in warns), warns
        assert n["ST_censusofiowaasre00iowa_0_n0150"] == 312 and n["ST_officialdirector1903unse_n0012"] == 28
        assert n["ST_annualreportbur00inspgoog_n0025"] + n["ST_annualreportbur00inspgoog_n0026"] == 180 + 4
        assert n["ST_quarterlyreporto00unse_n0010"] == 74 * 6     # 73 counties + total, (winter wheat, rye) x 3 measures
        # the Kansas totals add up exactly (the check ran: an altered county value breaks it)
        k = d["ST_quarterlyreporto00unse_n0010"]
        rewrite_cells(k, lambda rs: [dict(r, value=str(int(r["value"]) + 1)) if r["row"] == "1" and r["col_id"] == "c1"
                                     else r for r in rs])
        errs, _, _ = V.validate_stat_table(k)
        assert any("rows add to" in e and "column c1" in e for e in errs), errs
        out = Path(t) / "build"
        quiet(BUILD.main, ["--queue", "none", "--pilots", "--out", str(out)])
        pages = list(csv.DictReader((out / "pages.csv").read_text().splitlines()))
        cells = list(csv.DictReader((out / "cells.csv").read_text().splitlines()))
        assert len(pages) == 6 and all(p["valid"] == "1" for p in pages)
        assert len(cells) == 312 + 184 + 28 + 444 + 444
        assert {c["value_num"] for c in cells if c["task_id"].endswith("n0010") and c["row_label"] == "Allen"} >= {
            "5256", "78840", "74898"}
    print("ok pilots round trip")


def test_validator_refusals():
    with tempfile.TemporaryDirectory() as t:
        base = pilot_dirs(t)["ST_annualreportbur00inspgoog_n0025"]
        P = {"task_id": "ST_annualreportbur00inspgoog_n0025", "leaf": 25}

        def case(fn, page_fn=None):
            f = Path(t) / "case"
            if f.exists():
                shutil.rmtree(f)
            shutil.copytree(base, f)
            rewrite_cells(f, fn)
            if page_fn:
                pg = json.loads((f / "page.json").read_text())
                page_fn(pg)
                (f / "page.json").write_text(json.dumps(pg))
            return V.validate_stat_table(f, P)[0]

        first = lambda rs, **kw: [dict(rs[0], **kw)] + rs[1:]
        assert any("without commas" in e for e in case(lambda rs: first(rs, value="4,583")))
        assert any("needs the flag blank" in e for e in case(lambda rs: first(rs, value="")))
        assert not case(lambda rs: first(rs, value="", flags="blank"))
        assert any("flag blank but value" in e for e in case(lambda rs: first(rs, flags="blank")))
        assert any("unknown flags" in e for e in case(lambda rs: first(rs, flags="smudged")))
        assert any("add the flag illegible" in e for e in case(lambda rs: first(rs, value="45?3")))
        assert not case(lambda rs: first(rs, value="45?3", flags="illegible"))
        assert not case(lambda rs: first(rs, value="87 1/2"))
        assert any("not a number" in e for e in case(lambda rs: first(rs, value="4583x")))
        assert any("appears twice" in e for e in case(lambda rs: rs + [rs[0]]))
        assert any("not in page.json" in e for e in case(lambda rs: first(rs, col_id="c9")))
        assert any("more than one leaf" in e for e in case(lambda rs: rs, lambda pg: pg.update(leaf_read=27)))
        assert not case(lambda rs: rs, lambda pg: pg.update(leaf_read=26))      # a neighbouring leaf is fine
        # a total row: checked against its group's rows; unflagged mismatch is an error, flagged a warning
        tot = lambda v, fl="": (lambda rs: rs + [dict(rs[0], row="999", row_label="Total", is_total="1", value=v,
                                                      flags=fl, row_group="ADAIR")])
        adair = float(sum(V._num(r["value"]) for r in csv.DictReader((base / "cells.csv").read_text().splitlines())
                          if r["row_group"] == "ADAIR"))
        assert not case(tot(f"{adair:.2f}"))
        assert any("rows add to" in e for e in case(tot(f"{adair + 1:.2f}")))
        assert not case(tot(f"{adair + 1:.2f}", "total_mismatch"))
        assert not case(tot("5", "not_a_sum"))
        # a closed page: a reason and no rows
        closed = lambda pg: pg.update(is_table=False, close_reason="not_target_table", tables=[], notes="revenue table")
        assert any("cells.csv has rows" in e for e in case(lambda rs: rs, closed))
        assert not case(lambda rs: [], closed)
        assert any("close_reason" in e for e in case(lambda rs: [], lambda pg: pg.update(is_table=False)))
    print("ok validator refusals")


def test_news_items():
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "n"
        f.mkdir()
        P = {"task_id": "NI_x_n0012", "leaf": 12, "states": ["IA", "KS", "NE"]}
        (f / "page.json").write_text(json.dumps({"task_id": "NI_x_n0012", "leaf_read": 12, "is_news_page": True,
                                                 "close_reason": "", "issue_date": "1903-01-10", "notes": ""}))

        def items(*rows):
            with open(f / "items.csv", "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=V.ITEM_COLUMNS)
                w.writeheader()
                for r in rows:
                    w.writerow({**{c: "" for c in V.ITEM_COLUMNS}, **r})
            return V.validate_news_items(f, P)[0]

        good = {"task_id": "NI_x_n0012", "item": "1", "state": "IA", "town": "Ames", "firms": "J. Smith",
                "events": "bought;sold", "capacity_bu": "25000", "snippet": "Ames, Ia.-J. Smith has bought ..."}
        assert not items(good)
        assert not items()                                   # a news page with no item of the task's states
        assert any("not one of this task's states" in e for e in items(dict(good, state="IL")))
        assert any("unknown events" in e for e in items(dict(good, events="bot")))
        assert any("capacity_bu" in e for e in items(dict(good, capacity_bu="25,000")))
        assert any("snippet" in e for e in items(dict(good, snippet="")))
        assert any("unique number" in e for e in items(good, good))
        (f / "page.json").write_text(json.dumps({"leaf_read": 12, "is_news_page": False, "close_reason": "nope"}))
        assert any("close_reason" in e for e in V.validate_news_items(f, P)[0])
    print("ok news_items")


def test_gold_scorer():
    gold = ROOT / "work" / "gold" / "stat_table"
    with tempfile.TemporaryDirectory() as t:
        res = Path(t) / "res"
        shutil.copytree(gold / "answers", res)
        r = SG.score(gold, res)
        assert r["pass"] and r["recall"] == 1.0, r
        # the gold answers are the pilots' transcription, unchanged
        fresh = Path(t) / "fresh"
        PI.write_all(fresh)
        for tid in PI.GOLD:
            assert (fresh / tid / "cells.csv").read_text() == (gold / "answers" / tid / "cells.csv").read_text()
        # a reading whose values slid one row down in a column fails
        f = res / "ST_quarterlyreporto00unse_n0010"
        rewrite_cells(f, lambda rs: [dict(r, value=rs[i - 9]["value"]) if r["col_id"] == "c2" and r["is_total"] == "0"
                                     and i >= 9 else r for i, r in enumerate(rs)])
        r = SG.score(gold, res)
        assert not r["pass"], r
        shutil.rmtree(res / "ST_censusofiowaasre00iowa_0_n0150")
        r = SG.score(gold, res)
        assert r["pages"]["ST_censusofiowaasre00iowa_0_n0150"]["error"] == "no results folder"
    print("ok gold scorer")


def test_task_list():
    T = BT.build()
    with open(ROOT / "data" / "stat_tables" / "tasks.csv", newline="") as fh:
        have = list(csv.DictReader(fh))
    assert [r["task_id"] for r in have] == [t["task_id"] for t in T], "tasks.csv is stale: run build_tasks.py"
    ids = [t["task_id"] for t in T]
    assert len(ids) == len(set(ids))
    st = [t for t in T if t["type"] == "stat_table"]
    assert [t["tier"] for t in st] == sorted(t["tier"] for t in st)
    assert all(i.startswith(("ST_", "NI_")) for i in ids)
    by = {}
    for t in T:
        by[t["source_id"]] = by.get(t["source_id"], 0) + 1
    assert by["mo_surplus_1903"] == 57 and by["ne_surplus_1903"] == 12 and by["ne_surplus_1913"] == 26
    assert st[0]["source_id"] == "mo_surplus_1897" and {t["tier"] for t in st if t["source_id"].startswith("mo_surplus_1")
                                                         and t["source_id"][-4:] in ("1897", "1903")} == {1}
    assert sum(v for k, v in by.items() if k.startswith("crop_")) + 12 == 1542   # 12 NE crop pages = NE surplus 1903
    assert by["gdj_news"] == 1741
    assert all(t["hint"] for t in T)
    assert "ST_censusofiowaasre00iowa_0_n0150" not in ids          # the pilot page is done
    # the seed files: two "pages" sources with gzipped TSV indexes, held by default
    files = SQ.source_files(SQ.load_tasks(), "held")
    src = json.loads(files["tasks/sources/stat_tables.json"])
    assert src["kind"] == "pages" and src["status"] == "held" and src["n_tasks"] == len(st)
    assert src["tiers"]["1"]["tasks"] == 111 + 57
    print("ok task list")


def load_queue(wt):
    import importlib.util
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"q_st_{id(wt)}", ROOT / "scripts" / "queue.py")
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


def test_queue_pages_source():
    with tempfile.TemporaryDirectory() as t:
        wt = Path(t) / "wt"
        for d in ("claims", "done", "tasks/sources", "calibration", "checks"):
            (wt / d).mkdir(parents=True)
        os.environ["QUEUE_TASKS_DIR"] = str(Path(t) / "qt")
        rows = BT.build()
        # a small source: 3 tasks of tier 1, 2 of tier 2, 1 of tier 4
        pick = [r for r in rows if r["tier"] == 1][:3] + [r for r in rows if r["tier"] == 2][:2] + \
               [r for r in rows if r["tier"] == 4 and r["type"] == "stat_table"][:1]
        for rel, data in SQ.source_files(pick, "ready").items():
            (wt / rel).write_bytes(data)
        q = load_queue(wt)
        name, src = [(n, s) for n, s in q.load_sources() if s["type"] == "stat_table"][0]
        c = q.source_candidates(src, set(), set(), 10)
        assert [x[0] for x in c] == [r["task_id"] for r in pick[:3]]          # tier 1 only, though k = 10
        c = q.source_candidates(src, {r["task_id"] for r in pick[:2]}, set(), 10)
        assert [x[0] for x in c] == [pick[2]["task_id"]]
        c = q.source_candidates(src, {r["task_id"] for r in pick[:3]}, set(), 10)
        assert [x[0] for x in c] == [r["task_id"] for r in pick[3:5]]          # tier 1 all taken: tier 2
        # claim one (calibrated), params come from the index row
        (wt / "calibration" / "ann__stat_table.json").write_text(json.dumps({"pass": True}))
        a = SimpleNamespace(who="Ann", type="stat_table", pilot=False, no_status=True, batch=None)
        got, _ = quiet(q.claim_one, a)
        tid = got["claimed"]
        assert tid in {r["task_id"] for r in pick[:3]} and got["type"] == "stat_table"     # tier 1, picked at random
        P = json.loads(Path(got["params"]["params_file"]).read_text())
        assert P["leaf"] == int(next(r for r in pick if r["task_id"] == tid)["leaf"]) and P["family"] == "surplus_mo_block" and P["hint"]
        assert P["image_url"].startswith("https://archive.org/download/") and P["tier"] == 1
        # not calibrated: no stat_table work for this person
        b = SimpleNamespace(who="Bob", type="stat_table", pilot=False, no_status=True, batch=None)
        try:
            quiet(q.claim_one, b)
            raise AssertionError("claimed without calibration")
        except SystemExit as e:
            assert e.code == 5
        # done: an invalid result is refused (nothing written), a valid one is recorded
        res = Path(t) / "res"
        res.mkdir()
        (res / "page.json").write_text(json.dumps({"task_id": tid, "leaf_read": P["leaf"], "is_table": False}))
        try:
            quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
            raise AssertionError("done accepted an invalid result")
        except SystemExit as e:
            assert e.code == 6
        assert not (wt / "done" / f"{tid}.json").exists()
        (res / "page.json").write_text(json.dumps({"task_id": tid, "leaf_read": P["leaf"], "is_table": False,
                                                   "close_reason": "not_a_table", "notes": "county description"}))
        quiet(q.cmd_done, SimpleNamespace(who="Ann", id=tid, results=str(res), items=0, tokens=0, notes=""))
        d = json.loads((wt / "done" / f"{tid}.json").read_text())
        assert d["type"] == "stat_table" and (wt / "results" / "stat_table" / tid / "page.json").exists()
        # build.py reads it back from the queue folder
        out = Path(t) / "out"
        pages, cells, _, _ = BUILD.collect(str(wt))
        assert [p["task_id"] for p in pages] == [tid] and pages[0]["close_reason"] == "not_a_table"
        assert pages[0]["valid"] == 1 and not cells
    print("ok queue pages source")


if __name__ == "__main__":
    for f in (test_pilots_round_trip, test_validator_refusals, test_news_items, test_gold_scorer, test_task_list,
              test_queue_pages_source):
        f()
    print("all stat_table tests passed")
