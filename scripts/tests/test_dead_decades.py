"""Tests of the dead-decade rules (owner, 2026-12-13: "One a month, then, will do"; notes/dead_decades.md):

1. DEAD_DECADE_MONTHLY_ONLY: in a read-all focus state, a paper-decade the screen did not open (closed, or extending)
   offers its monthly layers (1-3) but not its weekly fill (layers 4-5), except audit issues; screen_split holds the
   weekly ids too. Once a place-checked local report opens the decade, the weekly fill is offered. A pending decade
   is unchanged. Every-issue states: the extra layers (4-7) of a dead decade are held the same way.
2. PLACE_CHECK: a report opens its decade only if its market place is the paper's own town or a non-terminal place
   within 50 miles (market_place_lookup classes own / local / nearby): a terminal-market list the reader did not mark
   distant (Indianapolis, St. Paul stock yards) does not open it; with no place stored, the place is resolved by
   market_place_lookup (a real Ohio paper: Indianapolis -> terminal, its own town -> own); a paper the lookup cannot
   place keeps the reader's definition.

  python3 scripts/tests/test_dead_decades.py
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
os.environ["QUEUE_NO_LIMITS"] = "1"
from test_screen_runs import make_wt, read, index_rows  # noqa: E402
from test_weekly_fill import load, cands  # noqa: E402

SCOPE = ROOT / "scripts/markets/scope_order.py"
ERA = "sn1:1880"       # the Ohio (focus, read-all) weekly paper-decade of the fixture


def setup(t, name, every_issue=False):
    wt = make_wt(Path(t))
    flags = ["--weekly", "--read-all"] + (["--every-issue", "Ohio"] if every_issue else [])
    subprocess.run([sys.executable, str(SCOPE), "--states", "Ohio", "--wt", str(wt), *flags], check=True,
                   capture_output=True)
    src = json.loads((wt / "tasks/sources/markets_local.json").read_text())
    q = load(wt, ROOT / "scripts/queue.py", name)
    q.PLACE_CACHE = Path(t) / "places.json"
    return wt, src, q


def report(wt, tid, place_cls=None, market_place=None, heading="MARKETS"):
    """A finished issue with one report the reader did not mark distant, with rows; place_cls as feeder.py stores it."""
    read(wt, tid)
    rep = {"distant": False, "heading": heading, "market_place": market_place, "rows": [{"commodity_text": "Wheat",
                                                                                         "price_text": "60c"}]}
    if place_cls:
        rep["place"] = {"place": market_place, "cls": place_cls}
    (wt / "results/market_local" / tid / "issue.json").write_text(json.dumps({"reports": [rep]}))


def close_decade(wt, q, src):
    """Read the decade's samples and every extension run empty (Haiku-screened): the screen closes it."""
    rows = index_rows(wt)
    for r in rows:
        if r["era"] == ERA and r["screen"] == "1":
            read(wt, q._source_tid(r, 1, src))
    for _ in range(6):
        st = q.era_status(src)
        if st[ERA] != "extend" or ERA in q._STUCK:
            break
        for x in q.extension_ids(src, ERA):
            if not (wt / "done" / f"{x}.json").exists():
                read(wt, x)
    return q.era_status(src)[ERA]


def ids_by_layer(wt, q, src, layers):
    return {q._source_tid(r, 1, src) for r in index_rows(wt)
            if r["lccn"] == "sn1" and r["screen"] == "0" and r["layer"] in layers}


def test_dead_decade_monthly_only():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(t, "q_dd_m")
        weekly = ids_by_layer(wt, q, src, ("4", "5"))
        monthly = {x for x in ids_by_layer(wt, q, src, ("1", "2", "3"))}
        assert weekly and monthly
        # pending: everything offered as before (read all)
        a = set(cands(q, src))
        assert weekly <= a, "pending decade: weekly fill offered (unchanged)"
        st = close_decade(wt, q, src)
        assert st in ("closed", "extend"), st
        a = set(cands(q, src))
        audits = {x for x in weekly if q.screen_audit(x)}
        open_monthly = {x for x in monthly if not (wt / "done" / f"{x}.json").exists()}
        month0 = {q._source_tid(r, 1, src) for r in index_rows(wt) if r["lccn"] == "sn1" and r["screen"] == "0"
                  and r["layer"] in ("1", "2", "3") and r.get("month_rank") == "0"}
        assert (open_monthly & month0) and (open_monthly & month0) <= a, "dead decade: monthly rows still offered"
        assert not ((weekly - audits) & a), "dead decade: weekly fill held"
        assert audits <= a, "audit issues kept"
        held = q.screen_blocked(sorted(weekly))
        assert held == weekly - audits - {x for x in weekly if (wt / "done" / f"{x}.json").exists()} or \
            held == weekly - audits, (len(held), len(weekly))
        # the flag switches it back
        q.DEAD_DECADE_MONTHLY_ONLY = False
        assert (weekly - {x for x in weekly if (wt / "done" / f"{x}.json").exists()}) <= set(cands(q, src))
        assert not q.screen_blocked(sorted(weekly))
        q.DEAD_DECADE_MONTHLY_ONLY = True
        # a terminal-market list (stored place class) found in a monthly issue does not open the decade
        m = sorted(open_monthly & month0)
        report(wt, m[0], "terminal", "Indianapolis")
        assert q.era_status(src)[ERA] != "open"
        assert not ((weekly - audits) & set(cands(q, src)))
        # a place-checked own-town report opens it: the weekly fill is offered
        report(wt, m[1], "own", "Akron")
        assert q.era_status(src)[ERA] == "open"
        a = set(cands(q, src))
        assert (weekly - {x for x in weekly if (wt / "done" / f"{x}.json").exists()}) <= a, "open: weekly fill offered"
        assert not q.screen_blocked(sorted(weekly))


def test_reread_terminal_does_not_open():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(t, "q_dd_r")
        close_decade(wt, q, src)
        sample = [q._source_tid(r, 1, src) for r in index_rows(wt) if r["era"] == ERA and r["screen"] == "1"]
        report(wt, sample[0] + "_R", "terminal", "St. Paul", "UNION STOCK YARDS")
        assert q.era_status(src)[ERA] != "open", "a terminal list in a second reading opens nothing"
        report(wt, sample[1] + "_R", "nearby", "Canton")
        assert q.era_status(src)[ERA] == "open", "a nearby non-terminal place opens it"


def test_every_issue_dead():
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(t, "q_dd_e", every_issue=True)
        extra = ids_by_layer(wt, q, src, ("4", "5", "6"))
        assert extra
        assert extra <= set(cands(q, src)), "pending: every issue offered"
        close_decade(wt, q, src)
        audits = {x for x in extra if q.screen_audit(x)}
        a = set(cands(q, src))
        assert not ((extra - audits) & a), "dead decade of an every-issue state: layers 4-6 held"
        assert ids_by_layer(wt, q, src, ("1", "2", "3")) & a, "its monthly layers still offered"
        m = sorted(ids_by_layer(wt, q, src, ("1", "2", "3")) - {p.stem for p in (wt / "done").glob("*.json")})
        report(wt, m[0], "local", "Akron")
        assert q.era_status(src)[ERA] == "open"
        done = {p.stem for p in (wt / "done").glob("*.json")}
        assert (extra - done) <= set(cands(q, src))


def test_place_resolved():
    """Readings stored before place.cls (2026-12-09): the place is resolved by market_place_lookup (and cached)."""
    with tempfile.TemporaryDirectory() as t:
        wt, src, q = setup(t, "q_dd_p")
        tid = "ML_sn85038119_18910101e1"     # Hocking Sentinel (Logan, Ohio)
        rep = lambda mp, h="MARKETS": {"reports": [{"distant": False, "market_place": mp, "heading": h,
                                                   "rows": [{"commodity_text": "Wheat", "price_text": "60c"}]}]}
        assert not q._facts_of(rep("Indianapolis"), tid)[0], "a terminal market"
        assert not q._facts_of(rep("Pittsburgh"), tid)[0]
        assert q._facts_of(rep("Logan"), tid)[0], "the paper's own town"
        assert q._facts_of(rep(None, None), tid)[0], "no place printed: own town"
        assert q._facts_of(rep("Indianapolis"), "ML_sn1_18800101e1")[0], \
            "a paper the lookup cannot place (every place unknown): the reader's definition"
        f = q._facts_of(rep("Indianapolis"), tid)
        assert f[2] and f[3] == 1, "the reader's counts are kept"
        q.PLACE_CHECK = False
        assert q._facts_of(rep("Indianapolis"), tid)[0], "switch back: the reader's definition"
        q.PLACE_CHECK = True
        q._save_places()
        c = json.loads(q.PLACE_CACHE.read_text())
        assert c.get("sn85038119|Indianapolis|MARKETS") == "terminal"


if __name__ == "__main__":
    for fn in (test_dead_decade_monthly_only, test_reread_terminal_does_not_open, test_every_issue_dead,
               test_place_resolved):
        fn()
        print("ok", fn.__name__)
