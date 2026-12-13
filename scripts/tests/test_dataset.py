"""Tests for the canonical dataset build (scripts/dataset/build.py) and the parsing edge cases it relies on.

    python3 -m pytest -q scripts/tests/test_dataset.py
"""
import importlib.util, math, sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import commodities as C  # noqa: E402
import price_repair as PR  # noqa: E402

spec = importlib.util.spec_from_file_location("dataset_build", ROOT / "scripts" / "dataset" / "build.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


# ---------------------------------------------------------------- parser edge cases (main's commodities.py)

def test_bracketed_guessed_digit():
    lo, hi, flag = C.parse_price("4[0]c")
    assert (lo, hi, flag) == (0.4, 0.4, "guessed")
    lo, hi, flag = C.parse_price("$1.[2]5")
    assert flag == "guessed" and abs(lo - 1.25) < 1e-9
    # a bare bracketed number is resolved by the typical price, still flagged guessed
    lo, hi, flag = C.parse_price("4[0]", typical=0.45)
    assert flag == "guessed" and abs(lo - 0.40) < 1e-9


def test_question_mark_is_illegible_not_guessed():
    assert C.parse_price("4?c")[2] == "illegible"


def test_dropped_decimal_is_a_repair_candidate():
    # "275" for wheat ($2.75 read as 275 dollars or cents): the bare 3-digit text gives a dropped_decimal reading
    assert PR.bare_digits("275") and not PR.bare_digits("2.75")
    r = pd.Series({"product": "wheat", "v": 275.0, "f_key": 1.0, "price_text": "275", "ref_ext": 2.6, "tol": 0.3,
                   "key_unit": "bu", "unit": "bu", "usd": 275.0, "unit_qty": 1, "price_flag": "ok",
                   "ref_town": float("nan"), "ref_issue": float("nan")})
    cands = PR.candidates(r)
    assert ("dropped_decimal", 2.75) in [(t, round(v, 4)) for t, v in cands]
    ty, val, conf, _ = PR.decide(r, cands)
    assert ty in ("dropped_decimal", "cents_dollars") and abs(val - 2.75) < 1e-9


def test_flour_sack_is_not_a_barrel():
    assert C.parse_unit(None, "per sack")[:2] == ("sack", 1)
    assert C.parse_unit("bbl")[:2] == ("bbl", 1)
    # a sack has no fixed weight: never converted to barrels (it stays in its own unit)
    assert PR.to_std("sack", "flour_wheat", "bbl") is None
    assert abs(PR.to_std("cwt", "flour_wheat", "bbl") - 1.96) < 1e-9
    # flour with no printed unit at a quarter of the barrel price: flagged as a probable sack price
    assert B.flour_sack_suspect("flour_wheat", "default", "bbl", 1.5, 6.0)
    assert not B.flour_sack_suspect("flour_wheat", "per", "bbl", 1.5, 6.0)
    assert not B.flour_sack_suspect("flour_wheat", "default", "bbl", 5.5, 6.0)
    assert not B.flour_sack_suspect("wheat", "default", "bu", 0.3, 1.0)


def test_cents_and_fractions():
    assert C.parse_price(".12½")[:2] == (0.125, 0.125)
    lo, hi, _ = C.parse_price("3 77½")
    assert abs(lo - 3.775) < 1e-9


# ---------------------------------------------------------------- build helpers

def test_issue_id():
    assert B.issue_id("sn84027239", "1870022301", "1") == "ML_sn84027239_18700223e1"
    assert B.issue_id("sn84027239", "1870022302") == "ML_sn84027239_18700223e2"


def test_reader_model():
    assert B.reader_model("Nicholas Decker (GPT-6.1 Terra, xhigh)", "lanes.py codex x25") == "GPT-6.1 Terra, xhigh"
    assert B.reader_model("X (GPT-6.1 sol medium)", "") == "GPT-6.1 Sol, medium"
    assert B.reader_model("Angus", "3 regions; reader 1 min; width 16; feeder; path=single sonnet; usage in=1") \
        == "Claude Sonnet"
    assert B.reader_model("Lea", "path=lean (check reading) opus; usage") == "Claude Opus"
    assert B.reader_model("Angus", "0 regions after the Haiku screen (8 pages screened, all pages, $0.01): nothing "
                                   "to read (feeder); lanes.py claude x32") == "none (screen: no market region)"
    assert B.reader_model("Tyler", "budget: 5 tasks. Opus 5.5; general-purpose worker.") == "Claude Opus"
    assert B.reader_model("Lea", "0 regions; reader 0 min; width 16; feeder; lanes.py claude x16") \
        == "Claude (model not recorded)"
    assert B.reader_model("owner (owner session)", "") == "Claude (model not recorded)"
    assert B.reader_model("", "") == "unknown"


def test_digit_swap():
    assert set(B.digit_swaps("38c")) == {"88c", "33c"}
    assert B.digit_swaps("25c") == []
    # 83c between two 33c neighbours: the 8 is a worn 3
    assert B.swap_explains("83c", 0.83, 0.33, 0.335, C.parse_price, 0.83)
    # 50c between 33c neighbours: no 3/8 or 6/9 exchange explains it
    assert not B.swap_explains("50c", 0.50, 0.33, 0.335, C.parse_price, 0.50)


def test_stale_shares():
    rows = []
    for iss, date, prices in (("A", "1880-01-01", ("90", "35", "20")), ("B", "1880-01-08", ("90", "35", "20")),
                              ("C", "1880-01-15", ("95", "35", "22")), ("D", "1880-06-01", ("95", "35", "22"))):
        for (c, pr) in zip(("Wheat", "Corn", "Oats"), prices):
            rows.append({"issue": iss, "lccn": "x", "date": date, "report": 0, "commodity_text": c,
                         "grade_text": None, "price_text": pr})
    s = B.stale_shares(pd.DataFrame(rows)).set_index("issue")
    assert math.isnan(s.at["A", "stale_share"])
    assert s.at["B", "stale_share"] == 1.0 and s.at["B", "prev_issue"] == "A"
    assert abs(s.at["C", "stale_share"] - 1 / 3) < 1e-9
    assert pd.isna(s.at["D", "prev_issue"])         # more than 35 days later: not compared


# ---------------------------------------------------------------- portal (county-archive) papers and report flags

def test_portal_paper_gets_town_state_and_coordinates():
    papers = B.load_papers()
    pp = papers.set_index("lccn")
    assert pp.at["adv1662", "source"] == "adv" and pp.at["sn84027239", "source"] == "ca"
    rows = pd.DataFrame({"lccn": ["adv1662", "unl2016270200", "sn84027239"]})
    p = B.attach_paper(rows, papers).set_index("lccn")
    assert p.at["adv1662", "paper_town"] == "Hooper" and p.at["adv1662", "paper_state"] == "Nebraska"
    assert p.at["adv1662", "paper_county"] == "Dodge"
    assert abs(p.at["adv1662", "paper_lat"] - 41.61) < 0.01 and abs(p.at["adv1662", "paper_lon"] + 96.55) < 0.01
    assert p.at["unl2016270200", "paper_town"] == "Plattsmouth" and pd.notna(p.at["unl2016270200", "paper_lat"])
    assert p.at["sn84027239", "paper_state"] != "" and pd.notna(p.at["sn84027239", "paper_state"])


def test_portal_paper_missing_from_titles_csv_is_placed_from_the_queue(tmp_path):
    t = tmp_path / "tasks" / "sources" / "titles"
    t.mkdir(parents=True)
    (t / "portal_titles.json").write_text(
        '{"adv99999": {"title": "Test Crete Paper", "city": "Crete", "state": "Nebraska", "site": "adv", '
        '"host": "x.advantage-preservation.com", "source_title": "Test Crete Paper", "source_title_id": "99999"}}')
    p = B.load_papers(tmp_path).set_index("lccn")
    assert p.at["adv99999", "town"] == "Crete" and p.at["adv99999", "state"] == "Nebraska"
    assert abs(p.at["adv99999", "lat"] - 40.63) < 0.1 and abs(p.at["adv99999", "lon"] + 96.96) < 0.1


def _write_index(path, cols, rows):
    import gzip
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(r.get(c, "") for c in cols) + "\n")


def test_coverage_includes_portal_issues(tmp_path):
    src = tmp_path / "tasks" / "sources"
    src.mkdir(parents=True)
    _write_index(src / "index_all_ca_1850_1922.tsv.gz", ["date", "lccn", "edition", "n_pages", "batch", "dateed"],
                 [{"date": "1880-01-01", "lccn": "sn84027239", "edition": "1", "n_pages": "4", "batch": "b",
                   "dateed": "1880010101"}])
    _write_index(src / "index_markets_local.tsv.gz", ["lccn", "dateed", "era", "screen", "month_rank", "layer",
                                                      "dist_mi", "tier", "band"],
                 [{"lccn": "sn84027239", "dateed": "1880010101", "era": "sn84027239:1880", "screen": "0",
                   "month_rank": "0", "layer": "3"}])
    _write_index(src / "index_markets_portal.tsv.gz", ["date", "lccn", "edition", "n_pages", "batch", "reel",
                                                       "dateed", "era", "screen", "month_rank", "layer"],
                 [{"date": "1898-08-04", "lccn": "adv1662", "edition": "1", "n_pages": "1", "batch": "portal/x",
                   "dateed": "1898080401", "era": "adv1662:1890", "screen": "0", "layer": "2"},
                  {"date": "1866-05-01", "lccn": "adv1662", "edition": "1", "n_pages": "1", "batch": "portal/x",
                   "dateed": "1866050101", "era": "adv1662:1860", "screen": "0", "layer": "9"}])
    tid = "ML_adv1662_18980804e1"
    done = {tid: ("2026-12-12T00:00:00", "Ann (GPT-6.1 Terra, xhigh)", "lanes.py codex")}
    facts = {tid: ("v2", 1, 1, 2, False)}
    prices = pd.DataFrame({"issue_id": [tid, tid], "usd": [0.5, 0.2], "product": ["wheat", "corn"]})
    papers = B.load_papers()
    cov, notes = B.build_coverage(tmp_path, {}, set(), done, facts, {}, prices, papers)
    c = cov.set_index("issue_id")
    assert {"ML_sn84027239_18800101e1", tid, "ML_adv1662_18660501e1"} <= set(c.index)
    assert c.at[tid, "source"] == "portal" and c.at["ML_sn84027239_18800101e1", "source"] == "ca"
    assert c.at[tid, "state"] == "Nebraska" and c.at[tid, "town"] == "Hooper"
    assert bool(c.at[tid, "read"]) and bool(c.at[tid, "in_scope"]) and not bool(c.at[tid, "market_city_paper"])
    assert c.at[tid, "n_quotes_in_prices"] == 2 and c.at[tid, "reader_model"] == "GPT-6.1 Terra, xhigh"
    assert c.at[tid, "sample_layer_label"] == B.LAYERS["2"]
    assert c.at[tid, "decade_screen_state"] == "no screen (portal source)"
    assert tid not in notes["read_not_in_index"]


def test_years_ago_reprint_flag():
    heading = ["Twenty-four Years Ago", "TWENTY-ONE YEARS AGO THIS WEEK", "Ravenna 43 Years Ago",
               "Markets of the day (Twenty-four Years Ago)", "Local Markets", None, "Ago today", "Home Markets"]
    section = [None, None, None, None, None, "one year ago", None, "Grain"]
    assert list(B.years_ago_reprint(heading, section)) == [True, True, True, True, False, True, True, False]


def test_duplicate_report_flag():
    rows = []

    def rep(issue, page, report, items):
        for i, (c, pr) in enumerate(items):
            rows.append({"issue": issue, "page_seq": page, "report": report, "row": i, "commodity_text": c,
                         "grade_text": None, "price_text": pr})
    m = [("Wheat", "60c"), ("Corn", "22c"), ("Oats", "18c"), ("Butter", "15c")]
    rep("A", 2, 0, m)                      # the first copy
    rep("A", 3, 1, m[:3] + [("Butter", "15")])     # transcribed again on page 3, one text differs (3 of 4 = 75%)
    rep("A", 4, 2, m)                      # printed a third time: identical
    rep("A", 4, 3, [("Wheat", "60c"), ("Corn", "22c")])        # too short to call a duplicate
    rep("B", 1, 0, m)
    rep("B", 1, 1, [("Wheat", "62c"), ("Corn", "25c"), ("Oats", "20c")])   # a different report
    rep("C", 1, 0, m)                      # another issue with the same prices: not a within-issue duplicate
    d = B.duplicate_reports(pd.DataFrame(rows))
    got = {(i, r): o for i, r, o in zip(d.issue, d.report, d.duplicate_of_report)}
    assert got == {("A", 2): 0}
    rep("A", 5, 4, [("Wheat", "60c"), ("Corn", "22c"), ("Oats", "18c")])  # 3 rows, all in the first copy
    d = B.duplicate_reports(pd.DataFrame(rows))
    assert {(i, r): o for i, r, o in zip(d.issue, d.report, d.duplicate_of_report)} == {("A", 2): 0, ("A", 4): 0}


# ---------------------------------------------------------------- the Ord Quiz (own source, notes/ord_quiz.md)

_ORD_COLS = ["crop_path", "issue_date", "file", "page", "report", "heading", "market_place", "date_text", "row",
             "section", "commodity_text", "grade_text", "price_text", "per_text", "side", "legible", "note",
             "issue_date_final", "date_fix_note", "flag_same_as_prev", "same_as_prev_crop", "duplicate_scan_of"]


def _ord_csv(path, rows):
    pd.DataFrame([{c: r.get(c, "") for c in _ORD_COLS} for r in rows]).to_csv(path, index=False)


def _ord_row(crop, date, row, com, price, final="", legible="1", dup="", page="4"):
    return {"crop_path": f"ord_quiz/market_crops/{crop}.png", "issue_date": date, "file": "1907_01", "page": page,
            "report": "1", "heading": "Ord Market", "market_place": "Ord", "row": str(row), "commodity_text": com,
            "price_text": price, "side": "unspecified", "legible": legible, "issue_date_final": final,
            "duplicate_scan_of": dup}


def test_ord_quiz_rows(tmp_path):
    p = tmp_path / "quotes.csv"
    _ord_csv(p, [_ord_row("a", "1907-01-04", 1, "Wheat", "60c", final="1907-01-03"),
                 _ord_row("a", "1907-01-04", 2, "Hogs", "$5.[2]0", final="1907-01-03", legible="0"),
                 _ord_row("b", "1907-01-04", 1, "Corn", "35c", final="1907-01-03", page="9"),   # second list, same day
                 _ord_row("c", "1907-01-04", 1, "Corn", "35c", final="1907-01-03", dup="ord_quiz/market_crops/b.png"),
                 _ord_row("d", "", 1, "Oats", "30c")])                                          # undated: left out
    rows, facts = B.ord_issue_rows(C, p)
    assert len(rows) == 3 and set(facts) == {"ML_ordquiz_19070103e1"}
    assert facts["ML_ordquiz_19070103e1"] == ("ord_quiz", 2, 2, 3, False)
    assert {r["date"] for r in rows} == {"1907-01-03"}                  # issue_date_final wins over issue_date
    assert [r["report"] for r in rows] == [0, 0, 1]
    w = rows[0]
    assert w["lccn"] == "ordquiz" and w["product"] == "wheat" and w["schema"] == "ord_quiz"
    assert w["place_key"].startswith("Ord") and w["legible"] is True and rows[1]["legible"] is False
    for r in rows:
        C.standardize(r)                                                 # the same parser as every other source
    assert abs(rows[0]["usd"] - 0.60) < 1e-9


def test_ord_quiz_paper_and_quotes_file():
    r = B.ord_paper_row()
    assert r["lccn"] == "ordquiz" and r["source"] == "ord_quiz" and r["title"] == "The Ord Quiz"
    assert abs(float(r["lat"]) - 41.60) < 0.05 and abs(float(r["lon"]) + 98.93) < 0.05
    assert B.load_papers().set_index("lccn").at["ordquiz", "source"] == "ord_quiz"
    q = B.ord_quotes()
    assert (q.date != "").all()                                          # every crop dated after the date review
    import datetime as dt
    for d in set(q.date):                                                # Friday paper to 1900, Thursday from 1907
        x = dt.date.fromisoformat(d)                                     # (Tue/Fri semi-weekly Apr-May 1907)
        if x.year <= 1900:
            assert x.weekday() == 4, d
        elif dt.date(1907, 4, 2) <= x <= dt.date(1907, 5, 28):
            assert x.weekday() in (1, 4), d
        else:
            assert x.weekday() == 3, d
    assert q.flag_same_as_prev.isin(["0", "1"]).all()


def test_ord_quiz_coverage_moves_1907_fridays():
    oc = B.ord_coverage("ord_quiz")
    d = set(oc.date)
    assert "1907-01-03" in d and "1907-01-04" not in d                   # weekly Thursday
    assert "1907-04-05" in d                                             # semi-weekly Friday kept
    assert oc.in_scope.all() and set(oc.lccn) == {"ordquiz"}


# ---------------------------------------------------------------- greenback era: currency basis and gold prices

def test_gold_series_covers_the_greenback_era():
    g = B.gold_series()
    yms = [f"{y}-{m:02d}" for y in range(1862, 1879) for m in range(1, 13)]
    assert set(g) == set(yms)
    assert all(100 <= g[k] <= 290 for k in yms)
    assert max(g, key=g.get) == "1864-07" and abs(g["1864-07"] - 258.1) < 1e-9
    # the annual means of the monthly averages reproduce Mitchell's Table 1 (Elliott's annual averages)
    table1 = {1862: 113.3, 1863: 145.2, 1864: 203.3, 1865: 157.3, 1866: 140.9, 1867: 138.2, 1868: 139.7,
              1869: 133.0, 1870: 114.9, 1871: 111.7, 1872: 112.4, 1873: 113.8, 1874: 111.2, 1875: 114.9,
              1876: 111.5, 1877: 104.8, 1878: 100.8}
    for y, v in table1.items():
        assert abs(sum(g[f"{y}-{m:02d}"] for m in range(1, 13)) / 12 - v) <= 0.1, y


def test_currency_basis_rules():
    cb = B.currency_basis
    assert cb("1870-05", "OH") == ("currency", "assumed: greenback era 1862-01..1878-12")
    assert cb("1861-12", "OH")[0] == "gold" and cb("1879-01", "OH")[0] == "gold"
    assert cb("1875-03", "CA")[0] == "gold" and cb("1875-03", "OR")[1].startswith("assumed: Pacific")
    # a mark with the price wins over the list and the assumption
    assert cb("1873-05", "TX", "16@18c", "per lb. gold") == ("gold", "price text: gold")
    assert cb("1873-05", "CA", "18@21c", "currency") == ("currency", "price text: currency")
    assert cb("1873-05", "TX", "9 cents, gold, 10 currency")[0] == "unknown"
    # the list: a heading / section / reader's note that says so
    assert cb("1870-01", "ID", "$5", "", "", "Wholesale Prices Current--Coin Rates.")[0] == "gold"
    assert cb("1871-10", "OH", "18c", "", "Pay, IN GREENBACKS") == ("currency", "list heading/section/note: currency")
    assert cb("1866-02", "IA", "1.10", "", "", "", "prices are in gold")[0] == "gold"
    # a bare 'CURRENCY' heading, 'Gold' as a commodity name or pins 'per paper' are not basis marks
    assert cb("1870-03", "OH", "15c", "", "", "ASHLAND CURRENCY. Corrected weekly")[1].startswith("assumed")
    assert cb("1870-03", "OH", "12c", "per paper")[1].startswith("assumed")
    # the Confederacy during the war: flagged, never converted, even when marked 'currency'; Tennessee after the war
    assert cb("1863-06", "VA")[0] == "confederate"
    assert cb("1863-06", "GA", "$5", "currency")[0] == "confederate"
    assert cb("1861-06", "SC")[0] == "confederate"
    assert cb("1865-07", "TN")[0] == "currency"
    assert cb("1863-06", "MD")[0] == "currency"           # a loyal border state
    assert cb("", "OH") == ("unknown", "no date")


def test_place_state():
    assert B.place_state("Pittsburgh, PA", "Ohio") == "PA"
    assert B.place_state(None, "Oregon") == "OR"
    assert B.place_state("", "OH") == "OH"


def test_add_gold_columns():
    gold = {"1864-07": 258.1, "1875-01": 112.0}
    p = pd.DataFrame({"date": ["1864-07-15", "1875-01-02", "1875-01-02", "1863-03-01", "1880-05-01", None],
                      "paper_state": ["Ohio", "Ohio", "California", "Virginia", "Ohio", "Ohio"],
                      "place_key": ["Canton, OH", None, "Stockton, CA", "Richmond, VA", "Canton, OH", None],
                      "price_text": ["$2.58", "1.12", "1.00", "$10", "0.80", "1"], "per_text": [None] * 6,
                      "section": [None] * 6, "heading": [None] * 6, "report_note": [None] * 6,
                      "price_std_best": [2.581, 1.12, 1.00, 10.0, 0.80, 1.0],
                      "chicago_usd": [2.0, 1.0, 1.0, None, 0.9, None]})
    p = B.add_gold_columns(p, gold)
    assert list(p.price_currency_basis) == ["currency", "currency", "gold", "confederate", "gold", "unknown"]
    assert abs(p.price_gold[0] - 1.0) < 1e-9 and abs(p.price_gold[1] - 1.0) < 1e-9
    assert p.price_gold[2] == 1.0 and p.price_gold[4] == 0.80
    assert pd.isna(p.price_gold[3]) and pd.isna(p.price_gold[5])
    assert abs(p.gold_premium[0] - 258.1) < 1e-9 and pd.isna(p.gold_premium[4])
    # the benchmark on the same basis: a currency row's ratio to Chicago is unchanged, a gold row's is now comparable
    assert abs(p.chicago_usd_gold[0] - 2.0 * 100 / 258.1) < 1e-9 and p.chicago_usd_gold[4] == 0.9
    assert abs(p.price_gold[0] / p.chicago_usd_gold[0] - 2.581 / 2.0) < 1e-9
    assert abs(p.price_gold[2] / p.chicago_usd_gold[2] - 1.0 / (100 / 112.0)) < 1e-9


def test_report_note_is_flattened():
    assert "report_note" in C.COLS
    assert "report_note" in [c for c, _ in B.PRICE_COLS]
