"""Tests of the study's year bound and the rail-window priority (owner, 2026-12-13; notes/rail_window.md), on a small
fake queue worktree (test_screen_runs.make_wt: sn1 an Ohio weekly of the 1880s, sn2 an Iowa daily of 1890-91) plus a
fake set of CA batch manifests. No network. A few seconds.

  python3 scripts/tests/test_rail_window.py

1. years.py: no lower bound in practice (the 1730s are in), 1922 still the last year; build_local_index's --years
   default and the UNT portal bound (reading_stage.UNT_YEAR_MIN) follow it.
2. build_local_index.py --add-years: appends the pre-1870 issues of the manifests (latest batch wins, impossible dates
   and market-city papers left out), new paper-decades with a screen sample; refuses years the index already holds;
   --dry-run writes nothing.
3. commodities.parse_price: shillings and pence are flagged "shillings", not read as dollars.
4. rail_window.py apply: marks the monthly sample (screen samples and month_rank 0, never fall-backs) of each paper's
   window [lo - 15, hi + 10] R1 (one per paper-year, October first) / R2 (quarterly) / R3 (monthly); window rows go
   first, towns with digitized issues on both sides first, R1 before R2 before R3; idempotent.
5. queue.py: a window row is offered whatever its paper-decade's screen (pending), an out-of-window month issue of the
   same decade is held; screen_split agrees; RAIL_WINDOW = False holds the window rows again.
"""
import csv, datetime as dt, gzip, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import make_wt, index_rows  # noqa: E402
from test_weekly_fill import load, cands  # noqa: E402
import years as YRS  # noqa: E402
import commodities as C  # noqa: E402

BLI = ROOT / "scripts/markets/build_local_index.py"
RW = ROOT / "scripts/markets/rail_window.py"


def run(*a, check=True):
    return subprocess.run([sys.executable, *map(str, a)], check=check, capture_output=True, text=True)


def wednesdays(y0, y1):
    d, out = dt.date(y0, 1, 1), []
    while d.year <= y1:
        if d.weekday() == 2:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def manifests(t):
    """sn3 (Indiana weekly, 1845-1872, in two batches: the later one wins), sn4 (a Cincinnati paper: excluded),
    one impossible date."""
    m = Path(t) / "manifests"
    m.mkdir()
    lines_a = [f"sn3\tr1\t{d:%Y%m%d}01\t4" for d in wednesdays(1845, 1872)]
    lines_b = [f"sn3\tr2\t{d:%Y%m%d}01\t6" for d in wednesdays(1860, 1860)]       # a later batch: 6 pages
    lines_a += [f"sn4\tr1\t{d:%Y%m%d}01\t8" for d in wednesdays(1850, 1851)]
    lines_a += ["sn3\tr1\t1855000001\t4", "sn3\tr1\t1856023001\t4"]
    lines_a += ["sn1\tr1\t1885010701\t4"]          # an sn1 issue the index lacks, inside a decade it holds
    for name, ls in (("a_batch_ver01", lines_a), ("b_batch_ver01", lines_b)):
        with gzip.open(m / f"{name}.tsv.gz", "wt") as fh:
            fh.write("\n".join(ls) + "\n")
    tc = Path(t) / "titles.csv"
    with open(tc, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["lccn", "title", "state", "city", "county", "lat", "lon", "language", "first_issue", "last_issue",
                    "issue_count"])
        w.writerow(["sn3", "The Star (Shelbyville, Ind.) 1845-1872", "Indiana", "shelbyville", "", "", "", "English",
                    "", "", ""])
        w.writerow(["sn4", "The Gazette (Cincinnati, Ohio) 1850-1851", "Ohio", "cincinnati", "", "", "", "English",
                    "", "", ""])
    mc = Path(t) / "market_cities.csv"
    mc.write_text("state,city,tier,exclude,series\nOhio,cincinnati,A,1,x\n")
    return m, tc, mc


def setup(t):
    wt = make_wt(Path(t))
    titles = wt / "tasks/sources/titles/t.json"
    titles.write_text(json.dumps({"sn1": {"state": "Ohio"}, "sn2": {"state": "Iowa"}, "sn3": {"state": "Indiana"},
                                  "sn4": {"state": "Ohio"}}))
    m, tc, mc = manifests(t)
    return wt, m, tc, mc


def add(wt, m, tc, mc, years="1690-1869", dry=False):
    return run(BLI, "--add-to", wt, "--add-years", years, "--titles", tc, "--exclude-cities", mc, "--manifests", m,
               *(["--dry-run"] if dry else []), check=False)


def test_years_bound():
    assert YRS.MARKET_YEAR_MIN <= 1730 and YRS.MARKET_YEAR_MAX == 1922
    assert YRS.in_period(1731) and YRS.in_period("1869-05-01") and not YRS.in_period(1923)
    assert "--years" in BLI.read_text() and "YRS.years_arg()" in BLI.read_text()
    import importlib.util
    spec = importlib.util.spec_from_file_location("rs_years", ROOT / "scripts/portal/reading_stage.py")
    RS = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RS)
    assert (RS.UNT_YEAR_MIN, RS.UNT_YEAR_MAX) == (YRS.MARKET_YEAR_MIN, YRS.MARKET_YEAR_MAX)


def test_add_years():
    with tempfile.TemporaryDirectory() as t:
        wt, m, tc, mc = setup(t)
        before = index_rows(wt)
        r = add(wt, m, tc, mc, dry=True)
        assert r.returncode == 0, r.stderr
        s = json.loads(r.stdout)
        assert index_rows(wt) == before, "--dry-run writes nothing"
        n_sn3 = len([d for d in wednesdays(1845, 1869)])
        assert s["added_issues"] == n_sn3 and s["new_papers"] == 1 and s["left_out_market_city_issues"] > 0, s
        assert set(s["by_decade"]) == {"1840", "1850", "1860"}
        r = add(wt, m, tc, mc)
        assert r.returncode == 0, r.stderr
        rows = index_rows(wt)
        assert rows[:len(before)] == before, "existing rows untouched, new rows appended"
        new = rows[len(before):]
        assert len(new) == n_sn3 and {x["lccn"] for x in new} == {"sn3"}
        assert all(x["date"] < "1870" and x["era"] == f"sn3:{x['date'][:3]}0" for x in new)
        assert {x["n_pages"] for x in new if x["date"][:4] == "1860"} == {"6"}, "the later batch wins"
        for e in ("sn3:1840", "sn3:1850", "sn3:1860"):
            assert sum(x["screen"] == "1" for x in new if x["era"] == e) == 4, e
        with gzip.open(wt / "tasks/sources/idx.screen.tsv.gz", "rt") as fh:
            assert sum(1 for l in fh if "\tsn3\t" in l) == 12
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        assert src["years"][0] == 1690
        # adding the same years again adds nothing; an issue inside a paper-decade the index holds is refused
        r = add(wt, m, tc, mc, years="1690-1869")
        assert r.returncode == 0 and json.loads(r.stdout)["added_issues"] == 0
        r = add(wt, m, tc, mc, years="1880-1889")
        assert r.returncode != 0 and "already in the index" in (r.stderr + r.stdout)


def test_shillings():
    for x in ("4s 6d", "1s 4½d", "10s", "5 1-32d", "6.06d", "£2"):
        assert C.parse_price(x, 1.0)[2] == "shillings", x
    assert C.parse_price("75 cts")[:2] == (0.75, 0.75)
    assert C.parse_price("$1.25")[:2] == (1.25, 1.25)
    assert C.parse_price("37½", 0.4)[:2] == (0.375, 0.375)


def prepared(t):
    """The fixture with sn3's pre-1870 issues, monthly sample, focus layers and rail dates: sn3 (Shelbyville IN)
    railroad 1858 (window 1843-1868: both sides digitized), sn2 (Iowa) 1895-1897 (window 1880-1907: only before)."""
    wt, m, tc, mc = setup(t)
    assert add(wt, m, tc, mc).returncode == 0
    run(ROOT / "scripts/markets/month_sample.py", "--wt", wt)
    run(ROOT / "scripts/markets/scope_order.py", "--states", "Ohio", "--wt", wt)
    pc = Path(t) / "rail.csv"
    pc.write_text("lccn,state,town,town_key,gnis_id,rail_lo,rail_hi,date_source\n"
                  "sn3,Indiana,Shelbyville,shelbyville_IN,1,1858,1858,wikipedia\n"
                  "sn2,Iowa,Ames,ames_IA,2,1895,1897,atack_bracket\n")
    return wt, pc


def apply(wt, pc):
    r = run(RW, "apply", "--wt", wt, "--papers", pc)
    return r


def test_window_layers_and_order():
    with tempfile.TemporaryDirectory() as t:
        wt, pc = prepared(t)
        dry = run(RW, "apply", "--wt", wt, "--papers", pc, "--dry-run")
        rep = json.loads(dry.stdout)
        assert rep["both_sided_towns_digitized"] == 1 and rep["window_papers"] == 2, rep
        assert "rail" not in index_rows(wt)[0], "--dry-run writes nothing"
        apply(wt, pc)
        rows = index_rows(wt)
        win = [r for r in rows if r["rail"]]
        assert win and rows[:len(win)] == win, "window rows first"
        for r in win:
            y = int(r["date"][:4])
            assert (r["lccn"] == "sn3" and 1843 <= y <= 1868) or (r["lccn"] == "sn2" and 1880 <= y <= 1907), r
            assert r["screen"] == "1" or r["month_rank"] == "0", "fall-backs are never marked"
        out = [r for r in rows if not r["rail"] and r["lccn"] == "sn3" and r["month_rank"] == "0"]
        assert out and all(r["date"][:4] == "1869" for r in out), "1869 is outside sn3's window"
        # the both-sided town (sn3) first, then sn2; R1 < R2 < R3 within each
        k = [(r["lccn"], r["rail"]) for r in win]
        assert k == sorted(k, key=lambda x: (x[0] != "sn3", x[1])), k[:20]
        # R1: one issue per paper-year, October if the year has one; R2 the other quarter months
        r1 = [r for r in win if r["rail"] == "R1"]
        years = [(r["lccn"], r["date"][:4]) for r in r1]
        assert len(years) == len(set(years))
        assert all(r["date"][5:7] == "10" for r in r1 if r["lccn"] == "sn3")
        assert all(r["date"][5:7] in ("01", "04", "07") for r in win if r["rail"] == "R2" and r["lccn"] == "sn3")
        assert not any(r["date"][5:7] in ("01", "04", "07", "10") for r in win if r["rail"] == "R3"
                       and r["month_rank"] == "0" and r["lccn"] == "sn3")
        # every month of the window has its issue marked
        months = {r["date"][:7] for r in rows if r["lccn"] == "sn3" and r["month_rank"] == "0"
                  and "1843" <= r["date"][:4] <= "1868"}
        assert months == {r["date"][:7] for r in win if r["lccn"] == "sn3" and r["month_rank"] == "0"}
        # idempotent
        with gzip.open(wt / "tasks/sources/idx.tsv.gz", "rt") as fh:
            a = fh.read()
        apply(wt, pc)
        with gzip.open(wt / "tasks/sources/idx.tsv.gz", "rt") as fh:
            assert fh.read() == a
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        assert src["rail_window"]["both_sided_towns"] == 1


def test_queue_reads_window_whatever_the_screen():
    with tempfile.TemporaryDirectory() as t:
        wt, pc = prepared(t)
        apply(wt, pc)
        src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
        q = load(wt, ROOT / "scripts/queue.py", "q_rail_window")
        rows = index_rows(wt)
        tid = lambda r: q._source_tid(r, 1, src)
        eras = q.era_status(src)
        assert eras["sn3:1860"] == "pending" and eras["sn3:1850"] == "pending"
        win = [tid(r) for r in rows if r["rail"] and r["screen"] == "0"]
        held = [tid(r) for r in rows if r["lccn"] == "sn3" and not r["rail"] and r["month_rank"] == "0"
                and r["screen"] == "0"]
        assert win and held
        c = cands(q, src)
        assert set(win) <= set(c), "window rows are read whatever the decade screen"
        assert not set(held) & set(c), "an out-of-window month issue of a pending decade is held"
        n = sum(1 for r in rows if r["rail"])
        assert c[:n] == [tid(r) for r in rows[:n]], "the window rows come first, in index order"
        blocked = q.screen_blocked(set(win) | set(held))
        assert blocked == set(held), "screen_split agrees with screen_state"
        q.RAIL_WINDOW = False
        c2 = set(cands(q, src))
        assert not {x for x in win if x.split("_")[1] == "sn3"} & c2, "RAIL_WINDOW off: held like any other row"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
