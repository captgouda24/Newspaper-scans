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
