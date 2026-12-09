"""Unit tests of scripts/markets/commodities.py (commodity lookup, attributes, units, price parsing).
Cases are real transcriptions from market_local results. No network, under a second.

  python3 scripts/tests/test_commodities.py      # or: python3 -m pytest scripts/tests/test_commodities.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import commodities as C  # noqa: E402


def prod(name, section=None):
    return C.classify_name(name, section)["product"]


def approx(a, b):
    return a is not None and abs(a - b) < 1e-6


# ---- names
def test_staples():
    for name, p in [("Wheat", "wheat"), ("WHEAT, No. 2 red", "wheat"), ("Corn, shelled", "corn"), ("Oats", "oats"),
                    ("Flour", "flour_wheat"), ("Corn Meal", "cornmeal"), ("Butter", "butter"), ("Eggs", "eggs"),
                    ("Potatoes", "potatoes"), ("Hogs", "hogs_live"), ("Dressed Hogs", "hogs_dressed"),
                    ("Beeves", "cattle"), ("Hay", "hay"), ("Timothy Seed", "field_seed"), ("Lard", "lard")]:
        assert prod(name) == p, (name, prod(name))


def test_linked_goods_share_a_family():
    fam = lambda n: C.classify_name(n)["family"]
    assert fam("Wheat") == fam("Spring wheat flour") == fam("Bran") == fam("Graham flour") == "wheat"
    assert fam("Corn") == fam("Corn Meal") == fam("Hominy") == "corn"
    assert fam("Hogs") == fam("Dressed hogs") == fam("Hams") == fam("Lard") == fam("Mess pork") == "hogs"
    assert fam("Cattle") == fam("Dried beef") == fam("Hides") == fam("Tallow") == "cattle"


def test_order_matters():
    assert prod("Buckwheat") == "buckwheat"                 # not wheat
    assert prod("Buckwheat flour") == "flour_buckwheat"     # not wheat flour
    assert prod("Corn beef") == "beef_cured"                # not corn
    assert prod("Apple butter") == "apple_butter"           # not butter
    assert prod("Lard oil") == "lard_oil"                   # not lard
    assert prod("Tallow candles") == "candles"              # not tallow
    assert prod("Veal hides") == "calfskins"                # not veal
    assert prod("Sheep pelts") == "pelts"                   # not sheep
    assert prod("Wheat straw") == "straw"                   # not wheat
    assert prod("Timothy hay") == "hay"                     # not seed
    assert prod("Prairie chickens") == "game_birds"         # not chickens
    assert prod("Salt pork") == "pork_salt"                 # not salt
    assert prod("Feathers, live geese") == "feathers"


def test_no_substring_traps():
    assert prod("Strawberries") == "fruit_fresh_other"      # 'straw'
    assert prod("Gooseberries") == "fruit_fresh_other"      # 'goose'
    assert prod("Pineapples") == "fruit_imported"           # 'apples'
    assert prod("Napoleon Mills Gem") == "flour_wheat"      # 'oleo'
    assert prod("Cottonwood") == "lumber"                   # 'cotton'
    assert prod("Egg plant") == "vegetables_other"          # 'egg'
    assert prod("Pecan") == "nuts"                          # 'can'
    assert prod("Kippered herring") == "fish"               # 'kip'
    assert prod("Cream tartar") == "baking_supplies"        # 'cream'
    assert prod("Heavy brown ducking") == "dry_goods"       # 'duck'
    assert prod("Coats thread") == ""                       # 'oats'


def test_section_resolves_bare_names():
    assert prod("Imperial") == "tea" and prod("Rio") == "coffee"
    assert prod("White", "GROCERIES. SUGARS.") == "sugar"
    assert prod("White", "FISH.") == "fish"
    assert prod("Brazil", "NUTS.") == "nuts"
    assert prod("New Orleans", "MOLASSES.") == "molasses_syrup"
    assert prod("New Orleans") == "molasses_syrup"          # fallback
    assert prod("Cat", "Furs") == "furs"
    assert C.classify_name("Do.")["matched_by"] == "ditto"


def test_spelling_variants():
    assert prod("Turkies") == "turkeys" and prod("Mackeral") == "fish" and prod("Laed") == "lard"
    assert prod("Midlings") == "millfeed" and prod("Raisens") == "fruit_imported" and prod("Beesway") == "beeswax"


# ---- attributes
def test_attributes():
    a = C.attributes("wheat", "Wheat", "No. 2 red winter")
    assert a["variety"] == "winter" and a["grade"] == "no2"
    assert C.attributes("wheat", "Spring wheat", None)["variety"] == "spring"
    assert C.attributes("corn", "Corn", "shelled")["form"] == "shelled"
    assert C.attributes("corn", "Corn in the ear", "new") == {"form": "ear", "crop": "new"}
    assert C.attributes("hogs_live", "Hogs", "live, heavy")["form"] == "live"
    assert C.attributes("hides", "Hides", "green salted")["form"] == "green"
    assert C.attributes("butter", "Creamery butter", None)["variety"] == "creamery"
    assert C.attributes("tea", "Y. Hyson", None)["variety"] == "young_hyson"
    assert C.attributes("furs", "Coon", "No. 1")["variety"] == "raccoon"
    assert C.attributes("flour_wheat", "Flour", "XXX")["grade"] == "xxx"


# ---- units
def test_units():
    assert C.parse_unit("per bush.")[:2] == ("bu", 1)
    assert C.parse_unit("℔ bu")[:2] == ("bu", 1)
    assert C.parse_unit("per cwt")[:2] == ("cwt", 1)
    assert C.parse_unit("cwt. gross")[:2] == ("cwt", 1)
    assert C.parse_unit("100 lbs")[:2] == ("cwt", 1)
    assert C.parse_unit("per lb.")[:2] == ("lb", 1)
    assert C.parse_unit("per doz")[:2] == ("doz", 1)
    assert C.parse_unit("½ bbl.")[:2] == ("bbl", .5)
    assert C.parse_unit(None, "per sack")[:2] == ("sack", 1)
    assert C.parse_unit(None, None, "60c per bu")[:2] == ("bu", 1)
    assert C.parse_unit("", None, "60") == (None, None, None)
    assert C.lb_per_unit("bu", "wheat") == 60 and C.lb_per_unit("bu", "oats") == 32
    assert C.lb_per_unit("bbl", "flour_wheat") == 196 and C.lb_per_unit("cwt", "hogs_live") == 100


# ---- prices
def test_marked_prices():
    assert C.parse_price("60c") == (.6, .6, "ok")
    assert C.parse_price("$1.25") == (1.25, 1.25, "ok")
    assert C.parse_price("$6 40") == (6.4, 6.4, "ok")
    assert C.parse_price("1,50") == (1.5, 1.5, "ok")
    assert C.parse_price(".18") == (.18, .18, "ok")
    assert C.parse_price("12½c")[:2] == (.125, .125)
    assert C.parse_price("$1 25c. @ $1 30")[:2] == (1.25, 1.3)
    assert C.parse_price("30 @ 33c")[0] is not None                  # bare 30 read from the 33c beside it
    lo, hi, f = C.parse_price("30 @ 33c")
    assert approx(lo, .30) and approx(hi, .33) and f == "inferred"


def test_ranges_mixed_units():
    lo, hi, _ = C.parse_price("90@$1.00")
    assert approx(lo, .9) and approx(hi, 1.0)
    lo, hi, _ = C.parse_price("85c@$1.15")
    assert approx(lo, .85) and approx(hi, 1.15)
    lo, hi, _ = C.parse_price("1 20a1 25")
    assert approx(lo, 1.2) and approx(hi, 1.25)
    lo, hi, _ = C.parse_price("$1 50a 1 56")
    assert approx(lo, 1.5) and approx(hi, 1.56)
    lo, hi, _ = C.parse_price("$1.10 to 115")
    assert approx(lo, 1.1) and approx(hi, 1.15)
    lo, hi, _ = C.parse_price("15 00a16 00")
    assert approx(lo, 15) and approx(hi, 16)
    lo, hi, _ = C.parse_price("33a38c")
    assert approx(lo, .33) and approx(hi, .38)


def test_bare_numbers_need_a_typical_price():
    assert C.parse_price("62")[2] == "unparsed"
    lo, _, f = C.parse_price("62", typical=1.1)       # wheat: 62 means 62 cents
    assert approx(lo, .62) and f == "inferred"
    lo, _, _ = C.parse_price("6", typical=6.4)        # flour: 6 means $6 a barrel
    assert approx(lo, 6)
    lo, _, _ = C.parse_price("$ 99", typical=1.1)     # '$ 99' on wheat is 99 cents
    assert approx(lo, .99)
    lo, hi, _ = C.parse_price("11@12½", typical=.1)
    assert approx(lo, .11) and approx(hi, .125)


def test_n_for_price():
    lo, hi, _ = C.parse_price("3 for 25c")
    assert approx(lo, .25 / 3) and approx(hi, .25 / 3)
    assert C.parse_unit("per kit")[:2] == ("kit", 1)


def test_no_price():
    assert C.parse_price("")[2] == "no_price"
    assert C.parse_price("None in market")[2] == "no_price"
    assert C.parse_price("1 ?5")[2] == "illegible"


# ---- sides
def test_side_from_context():
    assert C.side_std("unspecified", "BUYING PRICES FOR COUNTRY PRODUCE.", None) == ("buying", "section")
    assert C.side_std("unspecified", "RETAIL PRICES.", None) == ("selling", "section")
    assert C.side_std("unspecified", None, "Prices paid for produce") == ("buying", "heading")
    assert C.side_std("buying", "RETAIL PRICES.", None) == ("buying", "row")
    assert C.side_std("unspecified", "GRAIN", "THE MARKETS.") == ("unspecified", "")


# ---- parser fixes from the price-repair study (output/price_repair/repaired_rows.csv.gz; notes/price_repair.md)
def test_fraction_after_decimals():
    # the fraction is of the last decimal place: '.12½' is 12½ cents, not 12 cents + half a dollar ($0.62)
    assert C.parse_price(".12½") == (.125, .125, "ok")            # eggs, ML_2023271001_19080529e1
    assert C.parse_price("0.12½") == (.125, .125, "ok")           # butter, ML_2019270501_18961016e1
    assert C.parse_price(".06¼") == (.0625, .0625, "ok")          # flour per lb, ML_2010270504_19180222e1
    assert C.parse_price(".20½@ .23½")[:2] == (.205, .235)        # oats, ML_2018270203_19051221e1 (was $0.715)
    assert C.parse_price(".20—.22½")[:2] == (.2, .225)            # butter per Pfund
    assert C.parse_price("$1.12½")[:2] == (1.125, 1.125)


def test_fraction_after_dollars_and_cents():
    # '3 77½' is $3.77½, not 77½ cents ($0.775) or $77.50
    assert C.parse_price("3 77½", typical=5) == (3.775, 3.775, "ok")    # hogs, ML_sn82014635_18900515e1
    assert C.parse_price("$3 77½")[:2] == (3.775, 3.775)
    assert C.parse_price("3 77 1/2", typical=5)[:2] == (3.775, 3.775)
    assert C.parse_price("4 22½", typical=5)[:2] == (4.225, 4.225)       # hogs, ML_sn82014635_18900916e1 (was $22.50)
    assert C.parse_price("$5 40@5 62½")[:2] == (5.4, 5.625)              # bacon sides per cwt (was $3.01)
    assert C.parse_price("$4 47½@4 52½")[:2] == (4.475, 4.525)           # hogs (was $50.00)
    assert C.parse_price("4 1/2c")[:2] == (.045, .045)                   # was 4c: no \b between '2' and 'c'
    assert C.parse_price("621/2", typical=.6)[:2] == (.625, .625)        # a fraction typed against its number


def test_two_numbers_without_separator():
    # read as a range when the joined reading ($18.22) is far from the typical price and the range is the one
    # reading near it (price_repair's rule), or when the text is plainly two prices
    lo, hi, f = C.parse_price("18 20", typical=.2)                  # eggs, ML_sn2006060001_18880216e1
    assert (lo, hi, f) == (.18, .2, "inferred")
    assert C.parse_price("40 42", typical=.35)[:2] == (.4, .42)     # oats, ML_sn2006060001_18830315e1
    assert C.parse_price("84 85", typical=.9)[:2] == (.84, .85)     # wheat, ML_sn2006060001_18880216e1
    assert C.parse_price("10 11", typical=.1)[:2] == (.1, .11)      # rice per lb, ML_sn82016419_18710317e1
    assert C.parse_price("18 22", typical=20)[:2] == (18.22, 18.22) # where $18.22 is the plausible reading: kept
    assert C.parse_price("4 50", typical=5)[:2] == (4.5, 4.5)       # dollars and cents, not a range
    assert C.parse_price("18 22")[:2] == (18.22, 18.22)             # no typical price: unchanged
    assert C.parse_price("10 12 1-2", typical=.2)[:2] == (.1, .125) # butter (not $10.12½)
    assert C.parse_price("23 23⅛", typical=.35)[:2] == (.23, .23125) # oats, July close
    assert C.parse_price("25 30c")[:2] == (.25, .3)                 # cents marked: two prices
    assert C.parse_price("1 50 1 60")[:2] == (1.5, 1.6)             # two dollars-and-cents prices


def test_weight_classes_are_not_units():
    # hogs_live / cattle grade text: weight classes and head counts (702 livestock rows got unit lb from these)
    for g, p in [("over 220 lbs.", "hogs_live"), ("110 to 150 lbs", "hogs_live"), ("120@200 lbs", "hogs_live"),
                 ("Selected heavy, over 300 pounds", "hogs_live"), ("Light packing, 150 to 200 lbs.", "hogs_live"),
                 ("Steers, 1,100 to 1,300 pounds", "cattle"), ("Native shipping steers, fancy, 1400@1650 lbs", "cattle"),
                 ("10 head, dock 40, av. wt. 260", "hogs_live"), ("200 lbs", "hogs_live"),
                 ("No. 2, test 56 lbs.", "wheat"), ("red, 58 lb. test", "wheat")]:
        assert C.parse_unit(None, g, None, p) == (None, None, None), g
    assert C.parse_unit(None, "per 100 lbs", None, "hogs_live")[:2] == ("cwt", 1)
    assert C.parse_unit(None, "per head", None, "cattle")[:2] == ("each", 1)
    assert C.parse_unit(None, "yearling steers (19 head)", None, "cattle")[:2] == ("each", 1)  # no average weight
    assert C.parse_unit(None, "5 lb cans")[:2] == ("lb", 1)          # a package, not a weight class


def _row(product, price, grade=None, per=None):
    r = {"product": product, "commodity_text": product, "grade_text": grade, "price_text": price, "per_text": per,
         "side": None, "section": None, "heading": None, "default_unit": ""}
    return C.standardize(r)


def test_livestock_cents_are_per_lb():
    # cents for cattle, hogs, sheep, calves, lambs with no printed unit: per lb live weight -> $ per 100 lb
    r = _row("hogs_live", "15@16c")                                  # ML_2010270500_19220216e1
    assert (r["unit"], r["usd_lo"], r["usd_hi"], r["unit_source"]) == ("cwt", 15, 16, "cents_lb")
    r = _row("sheep", "3c", "Good stock, wethers, 75@85")            # ML_sn82014635_18900318e1
    assert (r["unit"], r["usd"]) == ("cwt", 3)
    r = _row("cattle", ".03 to .08")                                 # a decimal under 40 cents is per lb too
    assert (r["unit"], r["usd_lo"], r["usd_hi"]) == ("cwt", 3, 8)
    r = _row("calves", "5 cents")                                    # default unit each: still per lb
    assert (r["unit"], r["usd"]) == ("cwt", 5)
    r = _row("calves", "4½to5c", "live")                             # ML_sn87076843_18960919e1 (image checked)
    assert (r["unit"], r["usd_lo"], r["usd_hi"]) == ("cwt", 4.5, 5)
    r = _row("hogs_live", "6.00", "over 220 lbs.")                   # dollars, weight class ignored: per cwt
    assert (r["unit"], r["usd"], r["unit_source"]) == ("cwt", 6, "default")
    r = _row("cattle", "3 cents", "Mr. Ford of Ray county to Mark and Rupple, June 15, 5 head, 3,830 pounds")
    assert (r["unit"], r["usd"]) == ("cwt", 3)                       # a sale by weight, not per head
    r = _row("cattle", "4c", per="per head")                         # a printed unit wins
    assert (r["unit"], r["usd"]) == ("each", .04)
    r = _row("cattle", "$2¼@3c.", "Texans")                          # a stray '$': not converted to $114/cwt
    assert r["unit_source"] == "default"
    r = _row("cattle", "20 00@30 00")                                # per head prices stay as they are
    assert r["usd"] == 25 and r["unit_source"] == "default"


if __name__ == "__main__":
    fails = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", k)
            except AssertionError as e:
                fails += 1
                print("FAIL", k, e)
    sys.exit(1 if fails else 0)
