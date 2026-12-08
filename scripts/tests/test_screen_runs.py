"""Tests of the market_local paper-decade screen as RUNS (owner's decision 2026-12-08): scripts/markets/screen_runs.py,
build_local_index.pick, rebuild_screen.py and queue.py era_status / extension_ids / _gated / screen_blocked, on a
small fake queue worktree. No network. A few seconds.

  python3 scripts/tests/test_screen_runs.py

1. Frequency: a weekly and a tri-weekly are not daily; a Monday-Saturday paper is.
2. pick, weekly: 4 consecutive issues (7 days apart), skipping a stretch with missing issues.
3. pick, daily: every issue of one window of 8 consecutive days, every publishing weekday in it.
4. The next run: another season and another year than the sample run; a daily's next window likewise.
5. Queue: an era whose sample is read empty is "extend"; its next run (4 consecutive issues, outside the monthly
   sample too) is let through by _gated and screen_blocked, other issues are not; read empty, the era closes.
   With distant markets it needs two runs. A local report anywhere opens it.
6. rebuild_screen.py: an era with a read sample keeps it; an unread era gets a run; the screen index follows.
"""
import datetime as dt, gzip, importlib.util, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import screen_runs as sr  # noqa: E402
from build_local_index import pick  # noqa: E402

D = dt.date


def every(start, end, weekdays):
    out, d = [], start
    while d <= end:
        if d.weekday() in weekdays:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def rows_of(lccn, days):
    return [{"date": d.isoformat(), "lccn": lccn, "edition": "1", "n_pages": "4", "batch": "b",
             "dateed": d.strftime("%Y%m%d") + "01", "era": f"{lccn}:{d.year // 10 * 10}"} for d in days]


WEEKLY = every(D(1880, 1, 1), D(1889, 12, 31), {3})            # Thursdays
DAILY = every(D(1890, 1, 1), D(1891, 12, 31), {0, 1, 2, 3, 4, 5})


def test_frequency():
    assert not sr.is_daily(WEEKLY)
    assert not sr.is_daily(every(D(1880, 1, 1), D(1881, 1, 1), {0, 2, 4}))
    assert sr.is_daily(DAILY)
    assert sr.is_daily(every(D(1880, 1, 1), D(1881, 1, 1), {0, 1, 3, 4}))


def test_pick_weekly():
    s = sorted(sr.as_date(r["date"]) for r in pick(rows_of("sn1", WEEKLY)))
    assert len(s) == 4 and all((b - a).days == 7 for a, b in zip(s, s[1:])), s
    # the middle of the decade has gaps (missing issues): the run must still be 4 truly consecutive issues
    holes = [d for i, d in enumerate(WEEKLY) if not (200 < i < 330 and i % 2)]
    s = sorted(sr.as_date(r["date"]) for r in pick(rows_of("sn1", holes)))
    assert len(s) == 4 and all((b - a).days == 7 for a, b in zip(s, s[1:])), s


def test_pick_daily():
    s = sorted(sr.as_date(r["date"]) for r in pick(rows_of("sn2", DAILY)))
    assert (s[-1] - s[0]).days <= 7, s
    assert s == [d for d in DAILY if s[0] <= d <= s[0] + dt.timedelta(days=7)], s      # ALL issues of the window
    assert {d.weekday() for d in s} == {0, 1, 2, 3, 4, 5} and len(s) == 7, s


def test_next_run():
    first = sr.next_run(WEEKLY, [])
    nxt = sr.next_run(WEEKLY, first)
    assert len(nxt) == 4 and all((b - a).days == 7 for a, b in zip(nxt, nxt[1:]))
    sea = lambda run: sr.season(run[len(run) // 2].month)
    assert sea(nxt) != sea(first) and nxt[0].year != first[0].year, (first, nxt)
    third = sr.runs(WEEKLY, first, 2)[1]
    assert sea(third) not in (sea(first), sea(nxt)) and not set(third) & set(first + nxt)
    w1 = sr.next_run(DAILY, [])
    w2 = sr.next_run(DAILY, w1)
    assert (w2[-1] - w2[0]).days <= 7 and len(w2) == 7 and sea(w2) != sea(w1) and w2[3].year != w1[3].year
    # an era with too few issues left: the issues left
    assert sr.next_run(WEEKLY[:6], WEEKLY[:4]) == WEEKLY[4:6]
    assert sr.next_run(WEEKLY[:4], WEEKLY[:4]) == []


# ---- a fake queue worktree ----
COLS = ["date", "lccn", "edition", "n_pages", "batch", "dateed", "era", "screen", "era_rest"]


def write_tsv(p, cols, rows):
    with gzip.open(p, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(r.get(c, "") for c in cols) + "\n")


def make_wt(tmp, sample_old=False):
    wt = tmp / "wt"
    (wt / "tasks/sources/titles").mkdir(parents=True)
    (wt / "done").mkdir(); (wt / "claims").mkdir()
    rows = rows_of("sn1", WEEKLY) + rows_of("sn2", DAILY)
    for e in ("sn1:1880", "sn2:1890"):
        rs = [r for r in rows if r["era"] == e]
        sel = {id(x) for x in (rs[100:104] if sample_old else pick(rs))}
        for r in rs:
            r["screen"] = "1" if id(r) in sel else "0"
            r["era_rest"] = "0"
    src = {"type": "market_local", "description": "test", "index": "tasks/sources/idx.tsv.gz",
           "screen_index": "tasks/sources/idx.screen.tsv.gz", "titles": "tasks/sources/titles/t.json",
           "id_prefix": "ML", "pages_per_task": 0, "screen": True, "n_screen": 0,
           "first_group": {"states": ["Ohio"], "screen": 0}, "focus": {"states": ["Ohio"]}}
    (wt / "tasks/sources/markets_local.json").write_text(json.dumps(src))
    (wt / src["titles"]).write_text(json.dumps({"sn1": {"state": "Ohio"}, "sn2": {"state": "Iowa"}}))
    write_tsv(wt / src["index"], COLS, rows)
    write_tsv(wt / src["screen_index"], COLS, [r for r in rows if r["screen"] == "1"])
    subprocess.run([sys.executable, str(ROOT / "scripts/markets/month_sample.py"), "--wt", str(wt)], check=True,
                   capture_output=True)
    return wt


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"queue_screen_{id(wt)}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    return m


def read(wt, tid, local=False, distant=False, haiku=True):
    """A finished issue; haiku: Haiku-screened on every page (queue.HAIKU_CLOSE_MIN needs some before closing)."""
    (wt / "done" / f"{tid}.json").write_text(json.dumps({"task_id": tid}))
    d = wt / "results/market_local" / tid
    d.mkdir(parents=True, exist_ok=True)
    (d / "regions.json").write_text(json.dumps({"pages": [{"page_seq": 1}], "regions": [],
                                                "haiku_screen": {"screened": [1] if haiku else [], "failed": [],
                                                                 "all_pages": haiku}}))
    reps = ([{"distant": False, "rows": [{"x": 1}]}] if local else []) + ([{"distant": True, "rows": []}] if distant else [])
    (d / "issue.json").write_text(json.dumps({"reports": reps}))


def index_rows(wt):
    with gzip.open(wt / "tasks/sources/idx.tsv.gz", "rt") as fh:
        h = fh.readline().rstrip("\n").split("\t")
        return [dict(zip(h, l.rstrip("\n").split("\t"))) for l in fh]


def test_queue(distant):
    with tempfile.TemporaryDirectory() as t:
        wt = make_wt(Path(t))
        q = load_queue(wt)
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        tid = lambda r: q._source_tid(r, 1, src)
        rows = index_rows(wt)
        era = "sn1:1880"
        sample = [tid(r) for r in rows if r["era"] == era and r["screen"] == "1"]
        assert len(sample) == 4
        assert q.era_status(src)[era] == "pending"
        for k, x in enumerate(sample):
            read(wt, x, distant=distant and k == 0)
        st = q.era_status(src)
        assert st[era] == "extend", st
        ext = q.extension_ids(src, era)
        assert len(ext) == (8 if distant else 4), ext
        exd = sorted(sr.as_date(x.split("_")[2][:8]) for x in ext)
        first4 = exd[:4] if not distant else sorted(exd)[:4]
        assert all((b - a).days == 7 for a, b in zip(first4, first4[1:])), exd
        byid = {tid(r): r for r in rows}
        assert any(byid[x]["era"].startswith("m:") for x in ext), "a run should include issues outside the monthly sample"
        for x in ext:
            assert not q._gated(byid[x], st, x, src), x
        others = [x for x, r in byid.items() if r["era"].removeprefix("m:") == era and x not in ext and r["screen"] == "0"]
        assert all(q._gated(byid[x], st, x, src) for x in others)
        assert not q.screen_blocked(sorted(ext)) and set(q.screen_blocked(others[:50])) == set(others[:50])
        run1 = sorted(ext)[:4] if not distant else [x for x in sorted(ext)][:4]
        for x in run1:
            read(wt, x)
        st = q.era_status(src)
        assert st[era] == ("extend" if distant else "closed"), st[era]
        if distant:
            for x in ext:
                read(wt, x)
            assert q.era_status(src)[era] == "closed"
        # the daily era: a local report in its sample opens it
        d_sample = [tid(r) for r in rows if r["era"] == "sn2:1890" and r["screen"] == "1"]
        assert len(d_sample) == 7
        read(wt, d_sample[0], local=True)
        assert q.era_status(src)["sn2:1890"] == "open"


def test_rebuild():
    with tempfile.TemporaryDirectory() as t:
        wt = make_wt(Path(t), sample_old=True)          # old-style samples: issues 100-103 of each era
        rows = index_rows(wt)
        old = {e: [r["dateed"] for r in rows if r["screen"] == "1" and r["era"].removeprefix("m:") == e]
               for e in ("sn1:1880", "sn2:1890")}
        t0 = old["sn1:1880"][0]
        (wt / "claims" / f"ML_sn1_{t0[:8]}e1.json").write_text("{}")      # sn1's sample is being read: keep it
        r = subprocess.run([sys.executable, str(ROOT / "scripts/markets/rebuild_screen.py"), "--wt", str(wt)],
                           check=True, capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["eras_kept_already_screening"] == 1 and out["eras_rebuilt"] == 1, out
        rows = index_rows(wt)
        new = {e: [r["dateed"] for r in rows if r["screen"] == "1" and r["era"].removeprefix("m:") == e] for e in old}
        assert sorted(new["sn1:1880"]) == sorted(old["sn1:1880"])
        dd = sorted(sr.as_date(x) for x in new["sn2:1890"])
        assert len(dd) == 7 and (dd[-1] - dd[0]).days <= 7, dd
        with gzip.open(wt / "tasks/sources/idx.screen.tsv.gz", "rt") as fh:
            next(fh)
            scr = sorted(l.split("\t")[5] for l in fh)
        assert scr == sorted(new["sn1:1880"] + new["sn2:1890"])
        assert json.loads((wt / "tasks/sources/markets_local.json").read_text())["n_screen"] == 11
        # non-focus papers (sn2, Iowa): samples first in the index
        sn2 = [r for r in rows if r["lccn"] == "sn2"]
        assert all(r["screen"] == "1" for r in sn2[:7])


if __name__ == "__main__":
    test_frequency(); print("1 ok")
    test_pick_weekly(); print("2 ok")
    test_pick_daily(); print("3 ok")
    test_next_run(); print("4 ok")
    test_queue(False); test_queue(True); print("5 ok")
    test_rebuild(); print("6 ok")
    print("all ok")
