"""Unit tests of the securities stubs of market_local (rule 5a of work/types/market_local.md, 2026-12-14,
notes/securities_stubs.md): a stock, bond or money table is noted with heading, place and box, "report_type":
"securities" and no rows. The compact S kind, the repair, the validator, the single-shot check, and that stubs never
count as a market report (queue) nor enter the price panel. No network, a few seconds.

  python3 scripts/tests/test_securities_stubs.py      # or: python3 -m pytest scripts/tests/test_securities_stubs.py
"""
import importlib.util, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import commodities as C  # noqa: E402
import compact_tsv  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402

TID = "ML_sn83035083_18700113e1"
TSV = ("P\t2\n"
       "R\t2\t0.1 0.2 0.3 0.4\tM\tLOCAL MARKETS.\t\t\t\t\n\t\tWheat\t\t55\t\tb\t1\n"
       "R\t2\t0.5 0.1 0.7 0.3\tW\tCHICAGO GRAIN\tChicago\t\t\t\n"
       "R\t2\t0.7 0.1 0.95 0.5\tS\tSTOCKS AND BONDS\tNew York\t\t\t\n"
       "R\t2\t0.1 0.5 0.3 0.7\tS\tBANK STOCKS\t\t\t\t\n")


def _params(tmp):
    P = tmp / "params.json"
    P.write_text(json.dumps({"task_id": TID, "pages": [{"page_id": "x_s02", "lccn": "sn83035083", "page_seq": 2}]}))
    return P


def test_parse_s_kind():
    d = compact_tsv.parse(TSV, TID)
    k = [(r["distant"], r.get("report_type"), len(r["rows"])) for r in d["reports"]]
    assert k == [(False, None, 1), (True, None, 0), (False, "securities", 0), (False, "securities", 0)]
    assert "report_type" not in d["reports"][0] and "report_type" not in d["reports"][1]
    assert [compact_tsv.kind_letter(r) for r in d["reports"]] == ["M", "W", "S", "S"]
    assert [compact_tsv.noted_only(r) for r in d["reports"]] == [False, True, True, True]
    assert d["reports"][2]["market_place"] == "New York" and d["reports"][3]["market_place"] is None


def test_round_trip_through_single_reader_tsv():
    d = compact_tsv.parse(TSV, TID)
    t = sr.to_tsv(d)
    assert "\tS\tSTOCKS AND BONDS\t" in t and "\tW\tCHICAGO GRAIN\t" in t
    assert compact_tsv.parse(t, TID)["reports"] == d["reports"]


def test_repair_normalizes_kind_and_drops_other_report_types():
    d = {"reports": [
        {"bbox": [0.1, 0.1, 0.2, 0.2], "distant": True, "report_type": "money_gold_exchange", "rows": []},
        {"bbox": [0.1, 0.1, 0.2, 0.2], "distant": False, "report_type": "Stocks", "rows": []},
        {"bbox": [0.1, 0.1, 0.2, 0.2], "distant": False, "report_type": "local_produce",
         "rows": [{"commodity_text": "Oats", "price_text": "30", "side": "buying"}]},
        {"bbox": [0.1, 0.1, 0.2, 0.2], "distant": False, "report_type": "stock_yards",
         "rows": [{"commodity_text": "Hogs", "price_text": "4.50", "side": "unspecified"}]}]}
    compact_tsv.repair(d)
    r = d["reports"]
    assert r[0]["report_type"] == r[1]["report_type"] == "securities" and not r[0]["distant"]
    assert "report_type" not in r[2] and len(r[2]["rows"]) == 1
    assert "report_type" not in r[3] and len(r[3]["rows"]) == 1       # a stock-yard report is never securities


def test_validator_accepts_stub_and_rejects_rows():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        P = _params(tmp)
        (tmp / "out").mkdir()
        d = compact_tsv.parse(TSV, TID)
        (tmp / "out" / "issue.json").write_text(json.dumps(d))
        v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), str(P), str(tmp / "out")],
                           capture_output=True, text=True)
        assert v.returncode == 0, v.stdout
        assert "1 market reports, 1 price rows, 1 wire reports noted, 2 securities tables noted" in v.stdout
        d["reports"][2]["rows"] = [{"commodity_text": "Union Pacific", "price_text": "105", "side": "unspecified"}]
        d["reports"][3]["report_type"] = "bonds"
        (tmp / "out" / "issue.json").write_text(json.dumps(d))
        v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), str(P), str(tmp / "out")],
                           capture_output=True, text=True)
        assert v.returncode == 1
        assert "report 3: a securities table" in v.stdout and "report 4: report_type is only" in v.stdout


def test_single_reader_check():
    with tempfile.TemporaryDirectory() as t:
        P = _params(Path(t))
        errs, got = sr.check(TSV, TID, str(P))
        assert errs == [] and sum(compact_tsv.is_securities(r) for r in got["reports"]) == 2
        errs, _ = sr.check(TSV + "\t\tUnion Pacific\t\t105\t\tu\t1\n", TID, str(P))
        assert len(errs) == 1 and "S (securities) table gets no rows" in errs[0]


def test_prompts_carry_the_rule():
    assert "M, W or S" in compact_tsv.SPEC and "none under a W or S line" in compact_tsv.SPEC
    assert "SECURITIES TABLES, noted only" in pz.RULES_BASE and '"report_type": "securities"' in pz.RULES
    assert "fetch nothing for it" in pz.RULES_BASE
    assert "securities" in pz.RULES_VERSION and pz.RULES_VERSION.startswith(compact_tsv.SCHEMA)
    assert compact_tsv.SCHEMA == "market_local/v2"      # stubs add no rows: readings stay comparable
    assert "M, W or S" in sr.rules_text()


def test_queue_does_not_count_stubs_as_markets():
    spec = importlib.util.spec_from_file_location("ns_queue_sec", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.PLACE_CHECK = False
    only = {"reports": [{"distant": False, "report_type": "securities", "rows": []}]}
    assert q._facts_of(only, TID) == (False, False, False, 0)
    both = compact_tsv.parse(TSV, TID)
    f = q._facts_of(both, TID)
    assert f[1] and f[2] and f[3] == 1


def test_panel_skips_stubs():
    d = compact_tsv.parse(TSV, TID)
    d["reports"][2]["rows"] = [{"commodity_text": "Wheat", "price_text": "1.05", "side": "u"}]   # even with rows
    assert C._local_rows(d) == 1
    old = (C.iter_results, C.superseding_rereads)
    C.iter_results = lambda results: iter([(TID, d)])
    C.superseding_rereads = lambda results, rescues=None: {}
    C._PLACES[(None, "sn83035083", "LOCAL MARKETS.")] = {}
    try:
        rows = list(C.iter_rows("unused"))
    finally:
        C.iter_results, C.superseding_rereads = old
    assert len(rows) == 1 and rows[0]["heading"] == "LOCAL MARKETS." and rows[0]["report"] == 0


if __name__ == "__main__":
    fails = 0
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", n)
            except Exception as e:
                fails += 1
                print("FAIL", n, repr(e))
    sys.exit(1 if fails else 0)
