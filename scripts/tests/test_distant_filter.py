"""Unit tests of scripts/markets/distant_filter.py, from cases in the replay (output/cost_tests/distant_filter.md).
No network, no model calls, under a second.

  python3 scripts/tests/test_distant_filter.py      # or: python3 -m pytest scripts/tests/test_distant_filter.py
"""
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import distant_filter as DF  # noqa: E402


def dist(text, place, state, **v):
    return DF.is_distant(text, place, state, **{**DF.DEFAULT, **v})[0]


# ---- distant regions the replay dropped (reader: distant only)
def test_city_headings_dropped():
    assert dist("CHICAGO MARKETS.\nWheat No. 2 spring 1.05\nCorn 45", "knoxville", "Iowa")
    assert dist("THE MARKETS.\nNEW YORK, May 23, 1872.\nFlour 6.50", "eaton", "Ohio")
    assert dist("Cincinnati Market.\nFLOUR Steady; family 5 15a5 40;", "logan", "Ohio")
    assert dist("Kansas City Live Stock.\nCattle receipts 1,200", "emporia", "Kansas")


def test_ocr_garbled_city():
    assert dist("CHICAQO, Dec. 14.\nWheat 1.05", "knoxville", "Iowa")            # fuzzy: one OCR error
    assert not dist("CHICAQO, Dec. 14.\nWheat 1.05", "knoxville", "Iowa", fuzzy=False)
    assert dist("Detrolt Markets\nWheat 1.10", "alma", "Michigan")


# ---- local cues keep the region
def test_local_words_keep():
    assert not dist("LOCAL MARKETS.\nChicago wheat quoted 1.05\nWheat 95", "eaton", "Ohio")
    assert not dist("Corrected weekly by J. Smith\nChicago Markets\nWheat 95", "eaton", "Ohio")
    assert not dist("Prices paid for produce here\nNew York\nButter 20", "eaton", "Ohio")


def test_paper_town_keeps_even_garbled():
    # White Cloud Kansas Chief 1871-05-25: a side-by-side table "White Cloud. St. Joseph. St. Louis." (OCR "While")
    assert not dist("MARKETS.\nWhile Cloud. St. Joseph. St. Louis.", "white cloud", "Kansas")
    assert dist("MARKETS.\nWhile Cloud. St. Joseph. St. Louis.", "white cloud", "Kansas", fuzzy=False)


def test_named_market_heading_keeps():
    # Woodsfield 1870-04-12: "WOODSFIELD PRODUCE MARKET" (garbled) in the same region as "Cincinnati Market."
    blocks = ["WQODSFtKLB PRODUCE MARKET\nWheat per bushel 1.15\nCorn per bushel 75",
              "v Cihcinnatl Market.\nFLOUR Steady; family 5 15a5 40;"]
    assert not dist(blocks, "woodsfield", "Ohio")
    assert dist(blocks, "woodsfield", "Ohio", named=False)
    # Wichita 1884-06-05: "WIcniTA MARKETS." above "Kansas City Live Stock."
    assert not dist(["WIcniTA MARKETS.\nFat cows 3 25", "Kansas City Live Stock.\nCattle 4 50"], "wichita", "Kansas")
    assert not DF.named_market_head("Live Stock Markets. BUFFALO, November 26.")
    assert not DF.named_market_head("New York Money Market.")
    assert not DF.named_market_head("CHICAOO MARKETS")


def test_city_in_price_row_is_not_a_heading():
    # Emporia News 1872-05-31: "New York, per lb" is a cheese grade in EMPORIA MARKETS
    hint = "Potatoes, per bushel.. 1.00\nNew York, per lb ..... .20\nPOULTRY.\nChickens, dressed, per lb .10"
    assert not dist(hint, "emporia", "Kansas")


def test_head_scope():
    text = "Wheat 95\nCorn 40\nOats 30\nButter 20\nEggs 12\nsold for shipment to Chicago buyers last week"
    assert not dist(text, "eaton", "Ohio", scope="head")
    assert dist(text, "eaton", "Ohio", scope="any", cue=False)


# ---- the paper's own city's market is local
def test_home_city_never_dropped():
    assert not dist("TOLEDO MARKETS.\nWheat 1.20", "perrysburg", "Ohio")             # next to Toledo
    assert not dist("OMAHA LIVE STOCK MARKET\nHogs 4.10", "south omaha", "Nebraska")
    assert not dist("Chicago Grain Market\nWheat 1.02", "chicago", "Illinois")
    assert DF.home_cities("perrysburg", "Ohio") == {"toledo"}
    assert DF.home_cities("toledo", "Iowa") == {"toledo"}                            # name match: kept to be safe
    # Perrysburg 1872-05-31: a telegraph column naming New York ... and TOLEDO: Toledo is local there
    assert not dist("THE MARKETS. NEW YORK, May 23, 1872.\nCHICAGO.\nTOLEDO.\nWheat 1.58", "perrysburg", "Ohio")
    assert dist("THE MARKETS. NEW YORK, May 23, 1872.\nCHICAGO.\nWheat 1.58", "napoleon", "Ohio")


def test_market_words_alone_kept():
    assert not dist("MARKETS.\nWheat 95\nCorn 40\nButter 20\nEggs 12", "eaton", "Ohio")


def test_filter_regions_and_apply():
    regs = [{"page_seq": 3, "page_id": "x_s03", "box": [0.1, 0.1, 0.2, 0.2], "ocr_hint": "CHICAGO MARKETS.\nWheat 1.05"},
            {"page_seq": 3, "page_id": "x_s03", "box": [0.5, 0.1, 0.6, 0.2], "ocr_hint": "EATON MARKETS.\nWheat 95"}]
    kept, dropped = DF.filter_regions(regs, "eaton", "Ohio")
    assert [r["box"][0] for r in kept] == [0.5] and dropped[0]["distant_cities"] == ["chicago"]
    prm = {"pages": [{"place": "eaton", "state": "Ohio", "page_id": "x_s03", "page_seq": 3}]}
    with tempfile.TemporaryDirectory() as W:     # no ALTO in W: the hint is used
        out = DF.apply({"issue": "ML_x", "regions": regs, "pages_without_ocr": []}, prm, W)
        assert len(out["regions"]) == 1 and len(out["distant_filter"]["dropped"]) == 1
        json.dumps(out)
    out = DF.apply({"issue": "ML_x", "regions": regs[1:], "pages_without_ocr": []}, prm, None)
    assert "distant_filter" not in out


def test_feeder_flag_off_by_default():
    os.environ.pop("MARKET_DISTANT_FILTER", None)
    src = (ROOT / "scripts" / "markets" / "feeder.py").read_text(encoding="utf-8")
    assert 'os.environ.get("MARKET_DISTANT_FILTER", "0") == "1"' in src


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1
            print("PASS", k)
    print(f"{n} tests passed")
