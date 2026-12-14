"""Tests of the Nebraska gap-fill for the Advantage sample (scripts/portal/adv_gapfill.py), its fetch tier in
adv_scrape.weekly_plan and adv_fetch blocks, and the newspaper filter fix in adv_places.py. No network; the county
test reads the repo's AHCB files (a few seconds).

  python3 scripts/tests/test_ne_gapfill.py
"""
import csv, gzip, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import adv_gapfill as G     # noqa: E402
import adv_places as AP     # noqa: E402
import adv_scrape as S      # noqa: E402
import adv_fetch as F       # noqa: E402


def title(host, pub, y0, y1, pages, lat=41.0, lon=-98.0, **k):
    return dict(dict(host=host, pub_id=pub, title=f"Paper {pub}", y0=str(y0), y1=str(y1), pages=str(pages),
                     st="NE", state="Nebraska", town="Town", county="C", lat=str(lat), lon=str(lon), newspaper="1",
                     page_names="", ca_lccn="", place_src="gnis"), **k)


def test_targets_priorities():
    r = lambda i, y, den, l4, l3: dict(id=i, year=str(y), in_denominator=den, L4=l4, L3=l3)
    rows = [r("a", 1890, "True", "False", "False"), r("a", 1891, "True", "False", "True"),   # county a: no L4 at all
            r("b", 1890, "True", "True", "True"), r("b", 1891, "True", "False", "False"),    # b has an L4 year
            r("b", 1892, "True", "False", "True"), r("b", 1893, "False", "False", "False")]  # not in the denominator
    t = G.targets_from(rows)
    assert t == {("a", 1890): 1, ("a", 1891): 1, ("b", 1891): 2, ("b", 1892): 3}
    print("ok targets")


def test_places_from_nebraskaccess():
    na = [dict(host="libne.historyarchives.online", title="The Elgin Advance", town="Elgin", county="Antelope",
               lat="41.98", lon="-98.08"),
          dict(host="libne.historyarchives.online", title="Other Paper", town="Ord", county="Valley", lat="41.6",
               lon="-98.9"),
          dict(host="libne.historyarchives.online", title="Twice", town="A", county="X", lat="41", lon="-98"),
          dict(host="libne.historyarchives.online", title="Twice", town="B", county="Y", lat="42", lon="-99"),
          dict(host="one.advantage-preservation.com", title="Solo", town="S", county="Z", lat="40", lon="-97")]
    places, nc = G.nebraskaccess_places(na)
    k = ("libne.advantage-preservation.com", "elginadvance")
    assert places[k]["town"] == "Elgin" and nc["libne.advantage-preservation.com"] == 4
    assert ("libne.advantage-preservation.com", "twice") not in places       # two towns: ambiguous
    ts = [title("libne.advantage-preservation.com", "1", 1890, 1900, 5000, title="Elgin Advance (The)",
                place_src="host", town=""),
          title("libne.advantage-preservation.com", "2", 1890, 1900, 5000, place_src="host", town=""),   # unknown
          title("one.advantage-preservation.com", "3", 1890, 1900, 5000, place_src="host", town="")]   # one county
    out, c = G.place_titles(ts, places, nc)
    assert [t["pub_id"] for t in out] == ["1", "3"] and out[0]["town"] == "Elgin"
    assert out[0]["place_src"] == "nebraskaccess" and c["dropped: host spans counties"] == 1
    print("ok places")


def test_eligible_titles():
    hosts = [dict(host="a.advantage-preservation.com", **{"class": "live"}),
             dict(host="m.advantage-preservation.com", **{"class": "moved_newer"})]
    ts = [title("a.advantage-preservation.com", "1", 1880, 1890, 900),
          title("m.advantage-preservation.com", "2", 1880, 1890, 900),                  # moved to the newer platform
          title("a.advantage-preservation.com", "3", 1880, 1890, 900, town="Omaha City"),   # excluded market city
          title("a.advantage-preservation.com", "4", 1880, 1890, 900, newspaper="0"),   # not a newspaper ...
          title("a.advantage-preservation.com", "5", 1880, 1890, 900, newspaper="0", place_src="nebraskaccess"),
          title("a.advantage-preservation.com", "6,7", 1880, 1890, 900),                # combined pub ids
          title("a.advantage-preservation.com", "8", 1930, 1950, 900),                  # out of period
          title("a.advantage-preservation.com", "9", 1880, 1890, 900, st="IA")]
    out = G.eligible_titles(ts, hosts, {"omaha"})
    assert [t["pub_id"] for t in out] == ["1", "5"] and out[0]["ppy"] == 900 / 11
    print("ok eligible titles")


def test_plan_units():
    ts = [dict(title("h.advantage-preservation.com", "1", 1880, 1889, 5000), y0=1880, y1=1889, pages=5000,
               ppy=500.0),
          dict(title("h.advantage-preservation.com", "2", 1880, 1889, 2000), y0=1880, y1=1889, pages=2000, ppy=200.0),
          dict(title("h.advantage-preservation.com", "3", 1880, 1889, 9000), y0=1880, y1=1889, pages=9000, ppy=900.0),
          dict(title("h.advantage-preservation.com", "4", 1885, 1885, 8), y0=1885, y1=1885, pages=8, ppy=8.0)]
    county = {(t["host"], t["pub_id"], y): "c1" for t in ts for y in range(1880, 1890)}
    targets = {("c1", 1881): 2, ("c1", 1885): 1}
    sampled = {("h.advantage-preservation.com", "3", 1881)}         # title 3's 1881 was tried: not again
    units, picks = G.plan(ts, county, targets, sampled, max_titles=2)
    p81 = [p["pub_id"] for p in picks if p["year"] == 1881]
    assert p81 == ["1", "2"]                                          # most pages a year, title 3 left out for 1881
    p85 = [p for p in picks if p["year"] == 1885]
    assert [p["pub_id"] for p in p85] == ["3", "1"]                   # title 4 (thin) ranks below
    assert picks[0]["year"] == 1885                                   # priority 1 first
    u81 = [u for u in units if u["year"] == 1881 and u["pub_id"] == "1"]
    assert [(u["month"], u["layer"]) for u in u81] == [(10, "1"), (1, "2"), (4, "2"), (7, "2")]
    assert u81[0]["unit"] == "Padv_h_1_188110" and u81[0]["gapfill"] == 2 and u81[0]["group"] == 0
    units3, picks3 = G.plan(ts, county, targets, sampled, max_titles=4)
    thin = [u for u in units3 if u["pub_id"] == "4"]
    assert len(thin) == 12 and [u["layer"] for u in thin].count("3") == 8   # thin title: every month
    assert len({u["unit"] for u in units3}) == len(units3)
    print("ok plan")


def test_merge_and_fetch_order():
    cols = S.SAMPLE_COLS
    assert cols[-1] == "gapfill"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "sample.tsv.gz"
        old = [dict(unit="Padv_h_9_188010", host="h.advantage-preservation.com", pub_id="9", title="Old", town="T",
                    year="1880", month="10", layer="1", gap="1", title_pages="900", state="Nebraska", st="NE",
                    county="C", group="0", in_ca="0")]
        with gzip.open(p, "wt") as f:
            w = csv.DictWriter(f, cols[:-1], delimiter="\t", lineterminator="\n")   # an old file: no gapfill column
            w.writeheader(); w.writerows(old)
        ts = [dict(title("h.advantage-preservation.com", "1", 1880, 1889, 5000), y0=1880, y1=1889, pages=5000,
                   ppy=500.0)]
        county = {("h.advantage-preservation.com", "1", y): "c1" for y in range(1880, 1890)}
        units, _ = G.plan(ts, county, {("c1", 1882): 3, ("c1", 1881): 1}, set())
        units.append(dict(old[0]))                                     # an id already in the sample is not doubled
        assert G.merge(p, units) == 8
        with gzip.open(p, "rt") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
    assert len(rows) == 9 and rows[-1]["unit"] == "Padv_h_9_188010" and rows[-1]["gapfill"] == ""
    assert rows[0]["unit"] == "Padv_h_1_188110" and rows[0]["gapfill"] == "1"
    # weekly_plan: gap-fill units first (tier G), by priority, layer, year; done ones left out; the rest as before
    done = {"Padv_h_1_188110": "empty"}
    plan, _ = S.weekly_plan(rows, done, {})
    tiers = [t for t, _ in plan]
    assert tiers[:7] == ["G"] * 7 and tiers[7:] == ["A"]
    g = [u for t, u in plan if t == "G"]
    assert [(u["gapfill"], u["layer"], u["year"]) for u in g][:4] == [("1", "2", "1881")] * 3 + [("3", "1", "1882")]
    assert all(u["unit"] != "Padv_h_1_188110" for u in g)
    # blocks: G units are planned like monthly units, before the others
    blocks = F.make_blocks(plan)
    assert "G" in blocks[0]["tier"]
    assert blocks[0]["units"][0] == g[0]["unit"] and F.EST_REQ["G"] == 12
    assert [t for t, _ in S.block_units({"units": [g[0]["unit"]]}, rows)] == ["M"]
    print("ok merge and fetch order")


def test_sample_rebuild_keeps_gapfill_rows():
    """adv_scrape.py sample keeps Nebraska group-0 rows, the gap-fill ones (and their gapfill column) included."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        with open(d / "titles_all.tsv", "w") as f:
            w = csv.DictWriter(f, ["host", "pub_id", "title", "y0", "y1", "pages", "in_period", "state", "st",
                                   "town", "county", "newspaper", "ca_lccn", "page_names"], delimiter="\t")
            w.writeheader()
        with gzip.open(d / "title_years.tsv.gz", "wt") as f:
            f.write("host\tpub_id\tyear\tpages\n")
        ts = [dict(title("h.advantage-preservation.com", "1", 1880, 1889, 5000), y0=1880, y1=1889, pages=5000,
                   ppy=500.0)]
        units, _ = G.plan(ts, {("h.advantage-preservation.com", "1", 1883): "c1"}, {("c1", 1883): 1}, set())
        with gzip.open(d / "sample.tsv.gz", "wt") as f:
            w = csv.DictWriter(f, S.SAMPLE_COLS, delimiter="\t", lineterminator="\n")
            w.writeheader(); w.writerows(units)
        S.sample(d / "titles_all.tsv", d / "title_years.tsv.gz", d / "sample.tsv.gz")
        with gzip.open(d / "sample.tsv.gz", "rt") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
    assert len(rows) == 4 and {r["gapfill"] for r in rows} == {"1"} and {r["group"] for r in rows} == {"0"}
    print("ok sample rebuild")


def test_fix_titles():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "titles_all.tsv"
        cols = ["host", "pub_id", "title", "st", "town", "county", "lat", "lon", "place_src", "newspaper"]
        rows = [dict(host="libne.advantage-preservation.com", pub_id="1", title="The Elgin Advance", st="NE", town="",
                     county="Hall", lat="40.9", lon="-98.3", place_src="host", newspaper="1"),
                dict(host="libne.advantage-preservation.com", pub_id="2", title="North Platte Telegraph", st="NE",
                     town="North Platte", county="Lincoln", lat="41.1", lon="-100.7", place_src="gnis", newspaper="0"),
                dict(host="x.advantage-preservation.com", pub_id="3", title="Atlas of Fillmore County", st="NE",
                     town="", county="Fillmore", lat="40.5", lon="-97.6", place_src="host", newspaper="0")]
        with open(p, "w") as f:
            w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n")
            w.writeheader(); w.writerows(rows)
        places = {("libne.advantage-preservation.com", "elginadvance"):
                  dict(town="Elgin", county="Antelope", lat=41.98, lon=-98.08)}
        assert G.fix_titles(p, places) == 2
        out = list(csv.DictReader(open(p), delimiter="\t"))
    assert out[0]["town"] == "Elgin" and out[0]["county"] == "Antelope" and out[0]["place_src"] == "nebraskaccess"
    assert out[0]["lat"] == "41.9800000"
    assert out[1]["newspaper"] == "1" and out[1]["town"] == "North Platte"     # filter fixed, place kept (gnis)
    assert out[2]["newspaper"] == "0"
    print("ok fix titles")


def test_newspaper_filter():
    news = ["North Platte Telegraph", "The Platte Valley Independent", "Plattsmouth Journal", "The Mitchell Index",
            "Carroll Index", "Brownville Biograph", "Sioux County Index Reporter", "Wayne Herald"]
    not_news = ["Plat Book of Cass County", "Cass County Plat", "Plat Books", "Obituary Index", "Index to Deaths",
                "Index", "Historical Slide Index", "Centennial Index", "Illustrated Album Biography",
                "Biographical Record", "Atlas of Fillmore County", "Geneva High School Yearbooks"]
    assert all(AP.is_newspaper(t) for t in news), [t for t in news if not AP.is_newspaper(t)]
    assert not any(AP.is_newspaper(t) for t in not_news), [t for t in not_news if AP.is_newspaper(t)]
    print("ok newspaper filter")


def test_county_of_historical():
    ts = [dict(host="h", pub_id="1", lat=40.8136, lon=-96.7026, y0=1890, y1=1890),     # Lincoln: Lancaster
          dict(host="h", pub_id="2", lat=41.6033, lon=-98.9295, y0=1880, y1=1880),     # Ord: Valley
          dict(host="h", pub_id="3", lat=45.0, lon=-90.0, y0=1890, y1=1890)]           # Wisconsin: nowhere
    c = G.county_of(ts)
    assert c[("h", "1", 1890)] == "nes_lancaster" and c[("h", "2", 1880)] == "nes_valley"
    assert ("h", "3", 1890) not in c
    print("ok county of")


if __name__ == "__main__":
    for f in (test_targets_priorities, test_places_from_nebraskaccess, test_eligible_titles, test_plan_units,
              test_merge_and_fetch_order, test_sample_rebuild_keeps_gapfill_rows, test_fix_titles,
              test_newspaper_filter, test_county_of_historical):
        f()
    print("all ne_gapfill tests passed")
