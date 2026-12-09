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


def test_feeder_flag_on_by_default():
    os.environ.pop("MARKET_DISTANT_FILTER", None)
    src = (ROOT / "scripts" / "markets" / "feeder.py").read_text(encoding="utf-8")
    assert 'os.environ.get("MARKET_DISTANT_FILTER", "1") != "0"' in src


# ---- local override and sub-block crops (distant_filter.override; notes/local_override.md)
# The Beatrice Daily Express (sn84020107), 1914-03-16, page 3 (batch nbu_grackle_ver01): LoC's ALTO lines of the
# MARKETS column (locate.lines rows, x0, y0, x1, y1, text). The bulk pre-locate found only the Kansas City block
# (box below), the distant filter dropped it on its 160-character hint, and the local prices at its foot ("Local
# Grain Market. Furnished by the Pease Grain and Seed Co. Wheat 79c ... Cash Poultry and Produce ...") were never read.
BEATRICE_COL = [
    (0.07, 0.537, 0.156, 0.549, 'MARKETS'),
    (0.037, 0.559, 0.187, 0.562, 'IIII. 41_|l'),
    (0.062, 0.567, 0.162, 0.572, 'Kuuh City I4v* Stock.'),
    (0.047, 0.573, 0.181, 0.578, 'Kansas City1, Kans.. March 16. 16.Cattle—.Receipts -'),
    (0.038, 0.58, 0.186, 0.585, 'Cattle—.Receipts 16.Cattle—.Receipts 11,000; market'),
    (0.036, 0.586, 0.187, 0.591, 'steady; steers $8.60 to 9.35; cows'),
    (0.036, 0.593, 0.186, 0.597, 'and heifers $4.35 to 9.00; calves'),
    (0.037, 0.599, 0.099, 0.604, '$6.50 to 10.50.'),
    (0.047, 0.606, 0.187, 0.611, 'llogs—Receipts 7,000; market'),
    (0.037, 0.612, 0.185, 0.618, '10c, lower; bulk $8.40 to 8.65;'),
    (0.037, 0.618, 0.186, 0.624, 'heavy $8.60 to. 8.70; light $8.40 to'),
    (0.024, 0.623, 0.073, 0.638, "^ 8.6o. '"),
    (0.043, 0.636, 0.149, 0.643, "', Ktliu City Cam."),
    (0.149, 0.644, 0.186, 0.648, 'March 16'),
    (0.038, 0.651, 0.08, 0.656, 'WHEAT—'),
    (0.047, 0.658, 0.186, 0.662, 'No. 2 red 90 to 91'),
    (0.047, 0.664, 0.187, 0.668, 'No. 3 red S8Vi to 90'),
    (0.047, 0.671, 0.187, 0.675, 'No. 4 red 86 Vi to 89'),
    (0.047, 0.677, 0.187, 0.681, 'No. 2 hard 86 Vi to 90'),
    (0.048, 0.684, 0.187, 0.688, 'No. 3 hard ..86 to 89'),
    (0.047, 0.691, 0.187, 0.694, 'No. l hard ..85 to SS'),
    (0.038, 0.697, 0.072, 0.701, 'CORN—'),
    (0.048, 0.703, 0.187, 0.707, 'No. 2 white ..68i/2 to 69'),
    (0.048, 0.71, 0.186, 0.714, 'No. 3 white 6 4 Vi t o 65 Vi'),
    (0.048, 0.717, 0.186, 0.72, 'No. 2 mixed .66 Vi'),
    (0.048, 0.723, 0.189, 0.727, "No. 3 mixed ..63Vi to 65'"),
    (0.048, 0.73, 0.187, 0.734, 'No. 2 yellow -. .66 Vi to 68'),
    (0.048, 0.736, 0.186, 0.74, 'No. 3 yellow 65 Vi to 66 si'),
    (0.039, 0.743, 0.071, 0.747, 'OATS—'),
    (0.048, 0.749, 0.187, 0.753, 'No. 2 white . . 4 0 Vi to 41'),
    (0.037, 0.756, 0.187, 0.76, 'r No. 8 white .4 0 Vi'),
    (0.047, 0.762, 0.187, 0.767, '_No. 2 mixed .40'),
    (0.048, 0.769, 0.186, 0.773, 'No. 3 mixed .3 9 Vi'),
    (0.079, 0.781, 0.147, 0.787, 'Chicago Future*.'),
    (0.151, 0.788, 0.188, 0.792, 'March 1 <5'),
    (0.063, 0.795, 0.188, 0.802, '| tfpen | 10: tO | 11:10 | Clot*'),
    (0.038, 0.804, 0.159, 0.808, 'iWli’t 1'),
    (0.039, 0.81, 0.186, 0.816, 'May ; ; 93 %• os*/, i 03%; 03 Vi'),
    (0.039, 0.817, 0.186, 0.821, 'July ) 88%) 88 %f 88% f, 8S%'),
    (0.039, 0.824, 0.186, 0.828, "Sept 1 '8T%j 87 %! 8 7 % I 88 %"),
    (0.037, 0.83, 0.159, 0.834, 'Corn 1 I t I'),
    (0.039, 0.837, 0.186, 0.841, 'May *j 66% 8 7 % l 6 7 % j 67 %'),
    (0.039, 0.843, 0.186, 0.847, 'July ! s7% 87%; 6 7 *4 ! 67 * 4'),
    (0.039, 0.849, 0.186, 0.854, 'Sept | 66% | 66 66% I 66 >4'),
    (0.039, 0.856, 0.159, 0.86, 'Oat* I t'),
    (0.039, 0.863, 0.186, 0.867, 'May . 30%; 30%: 39%; 39%'),
    (0.039, 0.869, 0.187, 0.873, 'July 3 30%; f 39%i 39 %! 30%'),
    (0.039, 0.875, 0.186, 0.88, 'Sept — i 38%-: 37 % 37%'),
    (0.072, 0.887, 0.155, 0.891, 'l$c*l Crain Market.'),
    (0.049, 0.893, 0.188, 0.898, 'Furnished hy the Pease Crain and'),
    (0.039, 0.9, 0.078, 0.904, "Sped Co. '"),
    (0.04, 0.907, 0.187, 0.911, 'Wheat .7 UC'),
    (0.039, 0.913, 0.188, 0.917, 'White oat* .3;'),
    (0.039, 0.919, 0.188, 0.924, 'Mixed oat* .3s'),
    (0.059, 0.926, 0.169, 0.931, 'Cash Poultry and Produce.'),
    (0.05, 0.932, 0.189, 0.937, 'Furnished hy the Beatrice Poultry'),
    (0.024, 0.939, 0.125, 0.955, '/and Cold Storage Co.'),
    (0.04, 0.945, 0.189, 0.95, 'Springs, smooth, per pound ....10c'),
    (0.041, 0.952, 0.188, 0.956, 'Stags ..8c'),
]
BEATRICE_BOX = [0.026, 0.497, 0.197, 0.664]
BEATRICE_HINT = ("Kansas City1, Kans.. March 16. 16.Cattle\u2014.Receipts -\nCattle\u2014.Receipts 16.Cattle\u2014.Receipts 11,000; "
                 "market\nsteady; steers $8.60 to 9.35; cows\nand heifers $4.35 to")


def as_lines(rows):
    return [dict(x0=a, y0=b, x1=c, y1=d, t=t) for a, b, c, d, t in rows]


def column(texts, x0=0.03, y0=0.10, step=0.0065, width=0.15, centre=()):
    """Synthetic column lines: headings listed in centre are indented as printed (centred)."""
    out = []
    for i, t in enumerate(texts):
        c = t in centre
        out.append((x0 + (0.03 if c else 0.0), y0 + i * step, x0 + width - (0.03 if c else 0.0), y0 + i * step + 0.006, t))
    return out


def mini_alto(rows, path):
    """A minimal ALTO file (one TextBlock per line) holding rows, page 10000 x 10000."""
    from xml.sax.saxutils import quoteattr
    bl = []
    for a, b, c, d, t in rows:
        s = " ".join(f"<String CONTENT={quoteattr(w)}/>" for w in t.split())
        bl.append(f'<TextBlock HPOS="{a * 1e4:.0f}" VPOS="{b * 1e4:.0f}" WIDTH="{(c - a) * 1e4:.0f}" HEIGHT="{(d - b) * 1e4:.0f}">'
                  f'<TextLine HPOS="{a * 1e4:.0f}" VPOS="{b * 1e4:.0f}" WIDTH="{(c - a) * 1e4:.0f}" HEIGHT="{(d - b) * 1e4:.0f}">{s}'
                  f'</TextLine></TextBlock>')
    open(path, "w", encoding="utf-8").write('<alto><Layout><Page HEIGHT="10000" WIDTH="10000">' + "".join(bl) + "</Page></Layout></alto>")


def test_beatrice_local_block_under_national_tables():
    assert dist(BEATRICE_HINT, "beatrice", "Nebraska")             # the old filter: dropped
    crops, nd = DF.local_subblocks(as_lines(BEATRICE_COL), BEATRICE_BOX, "beatrice", "Nebraska")
    assert nd >= 2 and len(crops) == 1, crops
    box, text, kind = crops[0]
    assert kind == "local" and "Pease" in text and "Stags" in text and "Kansas" not in text and "Chicago" not in text
    assert 0.86 < box[1] < 0.89 and box[3] > 0.95 and box[0] < 0.03 and box[2] < 0.21   # just the local block, padded
    # without the paper's town the dealer lines ("Furnished by") still mark it local
    assert DF.local_subblocks(as_lines(BEATRICE_COL), BEATRICE_BOX, None, None)[0]


def test_beatrice_end_to_end_bulk_issue():
    """apply() drops the hint-only region; override() fetches the page ALTO (fake fetcher) and adds the local crop."""
    pid = "sn84020107_19140316_e1_s03"
    reg = {"issue": "ML_sn84020107_19140316e1", "source": "bulk OCR", "pages_without_ocr": [],
           "pages": [{"page_seq": 3, "ocr": True, "iiif_base": "https://tile.loc.gov/image-services/iiif/service:ndnp:"
                      "nbu:batch_nbu_grackle_ver01:data:sn84020107:00517014771:1914031601:0691"}],
           "regions": [{"page_id": pid, "page_seq": 3, "box": BEATRICE_BOX, "ocr_hint": BEATRICE_HINT, "distant_hint": True}]}
    prm = {"pages": [{"page_id": pid, "page_seq": 3, "place": "beatrice", "state": "Nebraska"}]}
    got = []

    def fetcher(url, dest):
        got.append(url)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        mini_alto(BEATRICE_COL, dest)
        return dest
    with tempfile.TemporaryDirectory() as W:
        r1 = DF.apply(reg, prm, W)
        assert r1["regions"] == [] and len(r1["distant_filter"]["dropped"]) == 1
        r2 = DF.override(r1, prm, W, fetch=True, fetcher=fetcher)
        assert got == ["https://tile.loc.gov/storage-services/service/ndnp/nbu/batch_nbu_grackle_ver01/data/sn84020107/"
                       "00517014771/1914031601/0691.xml"]
        (a,) = r2["regions"]
        assert a["source"] == "local_override" and a["page_id"] == pid and a["box"][1] > 0.86, a
        assert r2["distant_filter"]["local_override"][0]["box"] == a["box"]
        json.dumps(r2)
        assert DF.override(r1, prm, W, fetch=False, fetcher=fetcher)["regions"]      # cached ALTO is reused
        assert len(got) == 1
    with tempfile.TemporaryDirectory() as W:      # no ALTO and no fetch: unchanged
        assert DF.override(r1, prm, W, fetch=False) is r1


NATIONAL_ONLY = [
    # Topeka State Journal style: an AP report "furnished by" a press agency (reader headings: 28 of 37 "furnished by"
    # headings were distant)
    ["TODAY'S MARKET REPORT.", "Furnished by the Associated Press to", "the State Journal.", "Chicago, May 15.",
     "WHEAT\u2014May 93 1/2; July 88 3/4.", "CORN\u2014May 66; July 67 1/4.", "OATS\u2014May 39 1/2; July 39.",
     "Kansas City Live Stock.", "Cattle\u2014Receipts 4,000; steady; steers $8.60 to 9.35.", "Hogs\u2014Receipts 7,000; 10c lower."],
    # "corrected daily" naming Kansas City (65 of 161 "corrected" headings were distant)
    ["MARKETS CORRECTED DAILY.", "Kansas City.", "Wheat\u2014No. 2 hard 86 to 90.", "Corn\u2014No. 2 mixed 66 1/2.",
     "Chicago Grain.", "Wheat\u2014May 93; July 88.", "Corn\u2014May 66 1/2; July 67."],
    # a broker's futures table and big-city produce
    ["Chicago Futures.", "Wheat\u2014Open 93; high 94; low 92 1/2; close 93 1/4.", "Corn\u2014Open 66; close 66 1/2.",
     "New York Produce.", "Butter\u2014Creamery extras 31c; firsts 28c.", "Eggs\u2014Fresh 22c; storage 18c.",
     "Liverpool Grain.", "Wheat\u2014Spot steady; No. 2 red 7s 4d.", "Minneapolis Flour.", "Flour\u2014Patents $4.60 to 4.85."],
]


def test_national_only_columns_stay_dropped():
    for texts in NATIONAL_ONLY:
        rows = column(texts, centre={t for t in texts if len(t.split()) <= 4})
        box = [0.02, 0.09, 0.19, 0.16]
        crops, nd = DF.local_subblocks(as_lines(rows), box, "emporia", "Kansas")
        assert nd >= 1 and not crops, (texts[0], crops)


def test_local_cue_variants_under_city_tables():
    for head in ["LOCAL MARKETS.", "Local Graln Market.", "L0CAL PRICES", "HOME MARKETS.", "Prices Paid Here.",
                 "What We Pay.", "Buying Prices.", "EMPORIA MARKETS.", "Furnlshed by J. Smith & Co."]:
        texts = ["Chicago Grain.", "Wheat\u2014May 93; July 88.", "Corn\u2014May 66 1/2; July 67.", head,
                 "Wheat, per bushel 79c", "Oats, per bushel 36c", "Butter, per lb 23c", "Eggs, per dozen 19c"]
        rows = column(texts, centre={"Chicago Grain.", head})
        crops, _ = DF.local_subblocks(as_lines(rows), [0.02, 0.09, 0.19, 0.14], "emporia", "Kansas")
        assert len(crops) == 1 and "Chicago" not in crops[0][1] and "Eggs" in crops[0][1], (head, crops)
    assert DF.STRONG_CUE.search("Local Graln Market") and DF.STRONG_CUE.search("l0cal markets")
    assert DF.WEAK_CUE.search("Furnlshed hy the Pease") and not DF.STRONG_CUE.search("Furnished by the Associated Press")


# False positives found by hand in the first impact run (notes/local_override.md), OCR as printed: a generic
# "<commodity> MARKETS" heading, a broker's futures "furnished by", a garbled "Kan. City" produce report, a dry-goods ad
# with "retail", news with "here" and with the paper's town. None may come back as a local crop.
FALSE_POSITIVES = [
    ["CATTLE MARKETS.", "Buffalo. Cattle, good quality, $4.90.", "Hogs, fair to good 3.60@3.70; best 3.90.",
     "East Liberty, Penn. Best cattle 4.70;", "medium to good 4.25a4.50."],
    ["Range of Prices.", "The following range of prices are", "furnished by A. J. Clark, broker, member",
     "member Chicago board of trade, room 8,", "Wheat\u2014May 1.12; July 1.07.", "Corn\u2014May 62; July 63."],
    ["Produce.", "Kan.- City. Sept. 21. Eggs, 19c per", "doz.; hens, 10c; springs, 12@12 1/2c;", "turkeys 14c; butter, extra 27c."],
    ["LOVETT & DAVIS.", "Wholesale and retail. Send for price", "list. Shoes $3.50, $4.00 and $5.00.", "Boots $2.75 to $6.00."],
    ["Typhoid Fever.", "Clinton, Ia., Dec. 23.\u2014Congressman", "Pepper of the Second Iowa district", "is dead here. He was 52."],
    ["Thursday in Emporia.", "Mrs. Frank Herman of Richland was", "a visitor near here Sunday and", "paid $1.50 for a hat, 25c for gloves."],
]


def test_hand_checked_false_positives_stay_dropped():
    for texts in FALSE_POSITIVES:
        rows = column(["Chicago Grain.", "Wheat\u2014May 93; July 88.", "Corn\u2014May 66 1/2; July 67."] + texts,
                      centre={"Chicago Grain.", texts[0]})
        crops, _ = DF.local_subblocks(as_lines(rows), [0.02, 0.09, 0.19, 0.14], "emporia", "Kansas")
        assert not crops, (texts[0], crops)
    # the paper's town counts only with a market heading in the sub-block's first lines
    rows = column(["Chicago Grain.", "Wheat\u2014May 93; July 88.", "Emporia Market.", "Grain buyers are paying",
                   "Wheat 79c; corn 45c; oats 36c", "Butter, country 20c; eggs 15c"], centre={"Chicago Grain.", "Emporia Market."})
    crops, _ = DF.local_subblocks(as_lines(rows), [0.02, 0.09, 0.19, 0.12], "emporia", "Kansas")
    assert len(crops) == 1 and "Butter" in crops[0][1], crops


def test_regional_markets_survive():
    """Owner, 2026-12-09: only wire reports from the big terminal markets are skipped; a regional market near the
    paper is read (St. Joseph for White Cloud, Kan.; Wichita for Dodge City, Kan.)."""
    for place, head in [("white cloud", "St. Joseph Live Stock."), ("dodge city", "Wichita Markets.")]:
        kept, dropped = DF.filter_regions([{"page_seq": 1, "box": [0.1, 0.1, 0.3, 0.3],
                                            "ocr_hint": head + "\nHogs\u2014Receipts 3,000; steady; $8.40 to 8.65."}],
                                          place, "Kansas")
        assert kept and not dropped, (place, dropped)
        texts = ["Chicago Grain.", "Wheat\u2014May 93; July 88.", "Corn\u2014May 66 1/2; July 67.", head,
                 "Hogs\u2014Receipts 3,000; $8.40 to 8.65", "Cattle\u2014Receipts 1,200; steers $7.50 to 8.25",
                 "Wheat, No. 2 hard 86c; corn 64c"]
        rows = column(texts, centre={"Chicago Grain.", head})
        crops, nd = DF.local_subblocks(as_lines(rows), [0.02, 0.09, 0.19, 0.12], place, "Kansas")
        assert nd == 1 and len(crops) == 1 and crops[0][2] == "regional" and head in crops[0][1] \
            and "Chicago" not in crops[0][1], (place, crops)
    for head in ["Kansas City Live Stock.", "South Omaha Live Stock.", "Elgin Butter Market.", "Duluth Grain.",
                 "Cattle Markets.", "Potato Market.", "Horse and Mule Market."]:
        assert not DF.regional_head(head), head


def test_narrow_kept_mixed_column():
    texts = ["Chicago Grain.", "Wheat\u2014May 93; July 88.", "Corn\u2014May 66 1/2; July 67.", "Oats\u2014May 39; July 39.",
             "Kansas City Live Stock.", "Cattle\u2014Receipts 4,000; steady.", "Hogs\u2014Receipts 7,000; 10c lower.",
             "Sheep\u2014Receipts 2,000; steady.", "LOCAL MARKETS.", "Wheat, per bushel 79c", "Oats, per bushel 36c",
             "Butter, per lb 23c", "Eggs, per dozen 19c"]
    rows = column(texts, centre={"Chicago Grain.", "Kansas City Live Stock.", "LOCAL MARKETS."})
    pid = "x_s02"
    with tempfile.TemporaryDirectory() as W:
        os.makedirs(os.path.join(W, "alto"))
        mini_alto(rows, os.path.join(W, "alto", pid + ".xml"))
        reg = {"regions": [{"page_id": pid, "page_seq": 2, "box": [0.02, 0.09, 0.19, 0.19],
                            "ocr_hint": "Chicago Grain.\nWheat\u2014May 93; July 88.", "distant_hint": True}]}
        prm = {"pages": [{"page_id": pid, "page_seq": 2, "place": "emporia", "state": "Kansas"}]}
        kept, dropped = DF.filter_regions(reg["regions"], "emporia", "Kansas",
                                          text_of=lambda r: DF.region_blocks(os.path.join(W, "alto", pid + ".xml"), r["box"]) or "")
        assert kept and not dropped          # "LOCAL" in the column keeps it whole ...
        out = DF.override(reg, prm, W)
        (r,) = out["regions"]                # ... and the override crops it to the local block
        assert r["box"][1] > 0.135 and "Chicago" not in r["ocr_hint"] and r["narrowed_from"] == [0.02, 0.09, 0.19, 0.19], r
        assert out["distant_filter"]["narrowed"][0]["crops"] == [r["box"]]
        assert DF.override(reg, prm, W, narrow=False) is reg


def test_haiku_distant_verdict_keeps_local_override():
    import haiku_screen
    reg = {"regions": [{"page_id": "x_s03", "page_seq": 3, "box": [0.0, 0.87, 0.2, 0.97], "ocr_hint": "Wheat 79c",
                        "source": "local_override"},
                       {"page_id": "x_s03", "page_seq": 3, "box": [0.3, 0.1, 0.5, 0.3], "ocr_hint": "LOCAL MARKETS.\nWheat 79c"},
                       {"page_id": "x_s03", "page_seq": 3, "box": [0.6, 0.1, 0.8, 0.3], "ocr_hint": "Chicago Grain.\nWheat 93"}],
           "pages_without_ocr": []}
    scr = {"pages": {"3": {"market_report": "distant", "local_quarters": []}}}
    out = haiku_screen.merge(reg, scr, {"pages": [{"page_seq": 3, "page_id": "x_s03"}]})
    assert [r["box"][0] for r in out["regions"]] == [0.0, 0.3]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1
            print("PASS", k)
    print(f"{n} tests passed")
