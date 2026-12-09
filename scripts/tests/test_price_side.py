"""Unit tests of scripts/markets/price_side.py (buy = paid to farmers / sell = store prices) and of the reader rule
that keeps buying / selling labels in the section field. Cases are real headings and sections from market_local
results. No network, under a second.

  python3 scripts/tests/test_price_side.py      # or: python3 -m pytest scripts/tests/test_price_side.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import price_side as S  # noqa: E402


def cls(t, kind="label"):
    return S.cues(t, kind)[0]


def label(rows, heading=None, source=None, date=None):
    rep = {"heading": heading, "source_text": source, "date_text": date}
    rows = [dict(r) for r in rows]
    S.assign_report(rep, rows)
    return [(r["price_side"], r["price_side_source"], r["price_side_conf"]) for r in rows]


def row(product, side="unspecified", section=None):
    return {"product": product, "side": side, "section": section}


# ---- cues
def test_heading_and_section_cues():
    assert cls("Perrysburg prices paid to farmers.") == "buy"
    assert cls("Buying prices for country produce.") == "buy"
    assert cls("Grain—prices paid farmers") == "buy"
    assert cls("Dealers pay the following prices.", "phrase") == "buy"
    assert cls("we are paying today", "phrase") == "buy"
    assert cls("Canton retail market.") == "sell"
    assert cls("Selling prices at retail") == "sell"
    assert cls("Consumers pay") == "sell" and cls("Retailers pay") == "sell"
    assert cls("Wheeling wholesale market.") == "wholesale"
    assert cls("Marktbericht. Preise für den Großverkauf.") == "wholesale"
    assert cls("Kleinhandel") == "sell"


def test_wholesale_with_a_buying_phrase_is_buying():
    assert cls("Local wholesale (prices paid producer)") == "buy"
    assert cls("Wholesale prices. Grains and hay—street price.") == "buy"


def test_two_sides_in_one_label_are_mixed():
    assert cls("Wichita wholesale and retail prices current.") == "mixed"
    assert cls("selling and paying prices at wholesale") == "mixed"
    assert cls("Dealers pay / retail") == "mixed"


def test_trade_descriptions_are_not_cues():
    assert cls("Corrected weekly by Scott & Roads, wholesale and retail grocers and produce dealers.", "phrase") == ""
    assert cls("Corrected weekly by Richards, Zink & Co. retail grocers.", "phrase") == ""
    assert cls("Corrected by R. T. Watson, dealer in groceries, provisions and queensware", "phrase") == ""
    assert cls("retail grocers / buying prices") == "buy"


def test_a_firm_named_buyers_is_not_a_cue():
    assert cls("Corrected weekly by Buyers & Kennedy.", "phrase") == ""
    assert cls("Report corrected every Wednesday by Mills & Co., Grain Buyers.", "phrase") == "buy"
    assert cls("reported by local buyers", "phrase") == "buy"


def test_no_cue():
    for t in ("Local Markets.", "Hillsboro prices current.", "Produce market report", "THE MARKETS.", "", None):
        assert cls(t) == "", t


def test_weak_cues():
    assert cls("Groceries.") == "weak_sell" and cls("Country produce.") == "weak_buy"
    assert cls("Farm Produce") == "" and cls("Provisions.") == ""          # categories, not sides
    assert cls("Farm Produce from First Hands") == "buy"
    assert cls("Groceries.", "phrase") == ""


# ---- assignment
def test_column_label_wins():
    out = label([row("wheat", "buying"), row("butter", "selling"), row("coffee", "selling")], heading="Local Markets")
    assert out == [("buy", "column", "high"), ("sell", "column", "high"), ("sell", "column", "high")]


def test_column_against_section_is_flagged_low():
    r = [row("butter", "buying", "Retail prices")]
    assert label(r) == [("buy", "column", "low")]


def test_row_text_label():
    rows = [{"product": "salt", "side": "unspecified", "commodity_text": "SALT", "per_text": "bbl. retail"},
            {"product": "field_seed", "side": "unspecified", "commodity_text": "TIMOTHY SEED, selling"},
            {"product": "eggs", "side": "unspecified", "commodity_text": "Eggs", "grade_text": "cash"}]
    S.assign_report({"heading": "Millersburg Market."}, rows)
    assert [(r["price_side"], r["price_side_source"]) for r in rows] == [("sell", "row_text"), ("sell", "row_text"),
                                                                          ("unknown", "")]


def test_section_then_heading():
    out = label([row("butter", section="Retail prices"), row("butter")], heading="Perrysburg prices paid to farmers.")
    assert out == [("sell", "section", "high"), ("buy", "heading", "high")]


def test_commodity_defaults_and_dual_unknown():
    out = label([row("wheat"), row("hogs_live"), row("coffee"), row("salt"), row("butter"), row("eggs"), row("")])
    assert out[:4] == [("buy", "commodity_default", "medium")] * 2 + [("sell", "commodity_default", "high")] * 2
    assert [o[0] for o in out[4:]] == ["unknown"] * 3


def test_unlabelled_farm_list_gives_dual_goods_buy_low():
    out = label([row("wheat"), row("corn"), row("butter"), row("eggs")], heading="Local Markets.")
    assert out[2:] == [("buy", "report_goods", "low")] * 2
    assert label([row("wheat"), row("butter")])[1][0] == "unknown"                       # one farm good: too thin
    assert label([row("wheat"), row("corn"), row("butter")], heading="Retail market")[2][0] == "sell"


def test_mill_products_do_not_inherit_a_buying_label():
    out = label([row("wheat", "buying"), row("corn", "buying"), row("flour_wheat"), row("millfeed"), row("eggs")])
    assert [o[0] for o in out[2:]] == ["unknown", "unknown", "buy"]
    assert label([row("wheat"), row("corn"), row("flour_wheat")])[2][0] == "unknown"


def test_weak_cue_under_mixed_heading_is_ignored():
    out = label([row("butter", section="Country produce")], heading="Wichita Wholesale and Retail Prices Current.")
    assert out[0][0] == "unknown"


def test_a_later_retail_part_does_not_label_the_rows_above_it():
    # Canfield 1913: "Butter, prints, 22c" then "Retail Prices." "Butter, prints, 24c" ...
    rows = [row("butter"), row("eggs"), row("butter", section="Retail Prices."), row("eggs", section="Retail Prices."),
            row("potatoes", "selling"), row("apples")]
    out = label(rows)
    assert [o[0] for o in out[:2]] == ["unknown", "unknown"]
    assert out[5] == ("sell", "report", "medium")


def test_a_lone_row_label_does_not_label_the_report():
    out = label([row("butter"), row("eggs", "buying"), row("ducks"), row("wheat"), row("corn")])
    assert out[1] == ("buy", "column", "medium")
    assert out[0] == ("buy", "report_goods", "low") and out[2] == ("buy", "report_goods", "low")


def test_one_sided_report_labels_dual_goods():
    # grain rows labelled buying, nothing labelled or defaulting to sell: butter and eggs are bought too
    out = label([row("wheat", "buying"), row("corn", "buying"), row("butter"), row("eggs")])
    assert out[2:] == [("buy", "report", "medium")] * 2
    # a coffee row (a store good) makes the list mixed: butter stays unknown
    out = label([row("wheat", "buying"), row("coffee"), row("butter")])
    assert out[2][0] == "unknown"
    # a retail cue anywhere (here a mixed heading) also stops it
    out = label([row("wheat", "buying"), row("butter")], heading="Wholesale and retail prices")
    assert out[1][0] == "unknown"


def test_wholesale_label_on_farm_goods_stays_unknown():
    rows = [dict(row("wheat")), dict(row("sugar"))]
    S.assign_report({"heading": "Wheeling wholesale market."}, rows)
    assert (rows[0]["price_side"], rows[0]["price_side_flag"]) == ("unknown", "wholesale_farm")
    assert (rows[1]["price_side"], rows[1]["price_side_level"]) == ("sell", "wholesale")


def test_store_good_under_buying_heading_is_flagged():
    rows = [dict(row("coffee"))]
    S.assign_report({"heading": "Prices paid to farmers"}, rows)
    assert rows[0]["price_side_flag"] == "store_good_buy" and rows[0]["price_side_conf"] == "low"


def test_raw_cotton_is_a_farm_good():
    assert S.good_class("dry_goods", "Good middling") == "farm"
    assert S.good_class("dry_goods", "Strict low middling", section="COTTON MARKET.") == "farm"
    assert S.good_class("dry_goods", "Cotton") == "farm"
    assert S.good_class("dry_goods", "Cotton yarns") == "store" and S.good_class("dry_goods", "Prints") == "store"


def test_weak_cue_decides_dual_goods_only():
    out = label([row("butter", section="Groceries"), row("wheat", section="Groceries")])
    assert out[0] == ("sell", "section", "low") and out[1] == ("buy", "commodity_default", "medium")


def test_source_line_phrase():
    out = label([row("butter")], heading="Local Markets",
                source="Following are the prices paid by our merchants and dealers for the products named:")
    assert out == [("buy", "heading", "high")]


def test_never_changes_transcribed_fields():
    r = {"product": "butter", "side": "selling", "section": "Retail", "commodity_text": "Butter", "price_text": "20"}
    before = dict(r)
    S.assign_report({"heading": "X"}, [r])
    assert all(r[k] == v for k, v in before.items())


def test_analysis_default():
    assert S.analysis_default({"good_class": "farm", "price_side": "buy", "price_side_conf": "medium"}) == 1
    assert S.analysis_default({"good_class": "dual", "price_side": "buy", "price_side_conf": "low"}) == 0
    assert S.analysis_default({"good_class": "store", "price_side": "sell", "price_side_conf": "high"}) == 0
    # butter, eggs and potatoes of an unlabelled farm list join the default sample (owner, 2026-12-09); other dual
    # goods of such lists, and weak-cue rows, do not
    lst = {"good_class": "dual", "price_side": "buy", "price_side_conf": "low", "price_side_source": "report_goods"}
    for p in ("butter", "eggs", "potatoes"):
        assert S.analysis_default({**lst, "product": p}) == 1
        assert S.side_labelled({**lst, "product": p}) == 0
    assert S.analysis_default({**lst, "product": "chickens"}) == 0
    assert S.analysis_default({**lst, "product": "butter", "price_side_source": "section"}) == 0
    assert S.side_labelled({"price_side_source": "column"}) == 1
    assert S.side_labelled({"price_side_source": "commodity_default"}) == 0


def test_labelled_only_recipe_is_the_old_default():
    """analysis_default == 1 and (side_labelled == 1 or good_class == farm) is exactly the old (high/medium) rule"""
    import itertools
    for g, s, src, c, p in itertools.product(("farm", "dual", "store", ""), ("buy", "sell", "unknown"),
                                             ("column", "row_text", "section", "heading", "report", "report_goods",
                                              "commodity_default", ""), ("high", "medium", "low", ""),
                                             ("butter", "eggs", "potatoes", "wheat", "lard")):
        r = {"good_class": g, "price_side": s, "price_side_source": src, "price_side_conf": c, "product": p}
        old = int(g in ("farm", "dual") and s == "buy" and c in ("high", "medium"))
        new = int(S.analysis_default(r) == 1 and (S.side_labelled(r) == 1 or g == "farm"))
        assert old == new or (g == "dual" and src not in S.LABELLED and c in ("high", "medium")), r


# ---- the flattened rows and the panel carry the side
def test_commodities_rows_carry_side():
    import commodities as C
    for c in ("price_side", "price_side_source", "price_side_conf"):
        assert c in C.COLS and c in C.PANEL_COLS
    base = {"reading": "first", "lccn": "a", "issue": "ML_a_1", "date": "1880-01-01", "place_key": "X", "place_tier":
            "home", "place_miles": 0, "product": "butter", "family": "butter", "group": "dairy", "grade_text": "",
            "unit": "lb", "unit_qty": 1, "usd_lo": .2, "usd_hi": .2, "usd": .2, "good_class": "dual",
            "price_side_conf": "high"}
    P = C.panel_rows([{**base, "price_side": "buy"}, {**base, "price_side": "sell"}])
    assert len(P) == 2 and sorted(o["analysis_default"] for o in P) == [0, 1]


# ---- the reader rule (Claude and Codex prompts share RULES_BASE; the JSON and compact formats are unchanged)
def test_reader_rule_keeps_labels_in_section():
    import compact_tsv
    import prefetch_zooms as pz
    for text in (pz.RULES_BASE, pz.rules("json"), pz.rules("tsv")):
        assert "keep that label in the section field" in text
        assert '"Buying prices for country produce"' in text
    assert compact_tsv.SCHEMA == "market_local/v2" and pz.RULES_VERSION.startswith(compact_tsv.SCHEMA)
    md = (ROOT / "work" / "types" / "market_local.md").read_text(encoding="utf-8")
    assert "keep that label in the `section`" in md
    import single_reader as sr
    assert "keep that label in the section field" in sr.head("ML_sn83035083_18700113e1",
                                                               {"pages": [], "task_id": "x"}, [])


def test_buying_column_city_packed_and_store_goods():
    """Lexington, Mo. (notes/headnote_columns.md): left column = wholesale / what merchants pay. A buying-column row
    of a packer's good ("City S. C. hams", sugar cured) or a store good is a wholesale price, not a farm price"""
    rows = [dict(side="buying", commodity_text="City S. C. hams", product="ham"),
            dict(side="buying", commodity_text="Hams", grade_text="sugar cured", product="ham"),
            dict(side="buying", commodity_text="Shoulders", grade_text="S.C.", product="ham"),
            dict(side="buying", commodity_text="Salt", product="salt"),
            dict(side="buying", commodity_text="Hams", product="ham"),
            dict(side="buying", commodity_text="Wheat", product="wheat"),
            dict(side="selling", commodity_text="City S. C. hams", product="ham"),
            dict(side="unspecified", commodity_text="City hams", product="ham")]
    S.assign_report({"heading": "Lexington Market."}, rows)
    got = [(r["price_side"], r["price_side_level"], r["price_side_flag"], S.analysis_default(r)) for r in rows]
    assert got[0] == ("buy", "wholesale", "city_packed_buy", 0)
    assert got[1] == ("buy", "wholesale", "city_packed_buy", 0)
    assert got[2] == ("buy", "wholesale", "city_packed_buy", 0)
    assert got[3] == ("buy", "wholesale", "store_good_buy", 0)
    assert got[4] == ("buy", "farmgate", "", 1)                  # country hams bought: a farm price
    assert got[5][:2] == ("buy", "farmgate") and got[5][3] == 1
    assert got[6][0] == "sell" and got[6][2] == "" and got[6][3] == 0
    assert got[7][2] != "city_packed_buy"                        # not a buying column: rule not applied
    assert S.analysis_default(dict(price_side="buy", good_class="dual", price_side_conf="high",
                                   price_side_flag="city_packed_buy")) == 0
    assert not S.CITY_PACKED.search("Cityville wheat") and not S.CITY_PACKED.search("Sacks")


def test_reader_rule_headnote_columns():
    """rule 8 (notes/crop_headnote_fix.md): a headnote that defines the columns -> one row per column with side and
    the note's words in section; 'a@b' or 'a / b' called two columns is two rows, not a range"""
    import prefetch_zooms as pz
    import single_reader as sr
    for text in (pz.RULES_BASE, sr.rules_text()):
        assert "If a note under the heading says what the columns mean" in text
        assert '"Country produce: merchants paying"' in text and "two rows, not a range" in text
    md = (ROOT / "work" / "types" / "market_local.md").read_text(encoding="utf-8")
    assert "If a note under the heading says what the columns mean" in md and "two rows, not a range" in md


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for f in fns:
        f()
    print(f"ok: {len(fns)} tests")
