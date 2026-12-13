"""Tests of the Florida and South Carolina portals (sites fl, sc): the scraper's parsers and sample
(scripts/portal/state_scrape.py) and their issues in the market_local reading queue (scripts/portal/reading_stage.py,
source markets_portal_unt). No network, a few seconds.

  python3 scripts/tests/test_portal_flsc.py      # or: python3 -m pytest scripts/tests/test_portal_flsc.py

1. Inventory parsers: UF serial hierarchy dates, Florida place -> town, Florida-or-not, CA title match (Florida has no
   LCCNs), ONI word coordinates and pdftotext -bbox words -> word boxes -> ALTO -> the region finder.
2. Sample: one issue per paper-month from 1830 to 1922, layers 1 (one per paper-year, October first) / 2 quarterly /
   3 monthly, papers not on CA first within a layer.
3. Shards: a fetched record has unt_scrape.py's schema (regions, manifest, ocr), and ship() writes the five shard files.
4. reading_stage: fl / sc ids, state, CA papers (LCCN, in_ca flag) and Charleston (excluded market city) left out,
   years outside UNT_YEAR_MIN..UNT_YEAR_MAX left out, weekly rows held in dead decades, staging of an fl shard
   (JPEGs copied as they are), titles from data/portal/<site>_titles.tsv.
"""
import gzip, io, json, os, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
os.environ.setdefault("MARKET_HAIKU_SCREEN", "0")

import reading_stage as RS  # noqa: E402
import state_scrape as SS  # noqa: E402

MARKET = ["HOME MARKETS.", "Corrected weekly by Smith & Co.", "Corn, per bushel 75", "Oats, per bushel 50",
          "Cotton, per pound 9 1/2", "Butter, per pound 25", "Eggs, per dozen 15", "Bacon, sides 10",
          "Flour, per barrel 6 50", "Sweet potatoes 60", "Chickens, each 20", "Rice, per pound 7"]


def page_words(lines=MARKET, x0=1000, y0=2000, lh=120):
    ws = []
    for i, line in enumerate(lines):
        x = x0
        for t in line.split():
            w = 60 * len(t)
            ws.append([t, x, y0 + i * lh, w, 90])
            x += w + 40
    # filler text elsewhere on the page
    for i in range(30):
        ws.append([f"word{i}", 200 + (i % 5) * 300, 200 + i * 40, 250, 30])
    return ws


# ---------------------------------------------------------------- 1. parsers
def test_fl_dates():
    tree = [{"key": "1889", "values": [{"key": "January", "values": [
        {"vid": "00315", "text": "January 1, 1889", "item_title": "x"},
        {"vid": "01539", "text": "January 8, 1889"}]}]},
        {"key": "1890", "values": [{"key": "March", "values": [{"vid": "00400", "text": "March 1890"}]}]}]
    assert SS.fl_dates(tree) == [("00315", "1889-01-01"), ("01539", "1889-01-08"), ("00400", "")]
    assert SS.parse_date("Sept. 3, 1901") == "" and SS.parse_date("September 3, 1901") == "1901-09-03"
    assert SS.parse_date("1912-02-29") == "1912-02-29"
    assert SS.in_window("1830-01-01") and SS.in_window("1922-12-31") and not SS.in_window("1923-01-02")
    assert not SS.in_window("1829-12-31") and not SS.in_window("")


def test_fl_places():
    assert SS.fl_town("DeLand Volusia Co. Fla") == "DeLand"
    assert SS.fl_town("Key West, Fla.") == "Key West"
    assert SS.fl_town("Fernandina [Fla.]") == "Fernandina"
    assert SS.fl_town("Alachua, FL") == "Alachua"
    assert SS.is_florida("Jacksonville, Fla.", None) and SS.is_florida("Ocala, Florida", None)
    assert not SS.is_florida("San Juan, P.R.", ["29.6,-82.3"])            # a place given wins over coordinates
    assert SS.is_florida("", ["29.7895,-82.4876"]) and not SS.is_florida("", ["18.4,-66.1"])
    assert not SS.is_florida("", None)


def test_ca_match():
    by, _ = SS.ca_index("Florida")
    # a CA Florida title is found by its title and town, and not in another town
    k = next(iter(by))
    lccn, city = by[k][0]
    assert SS.ca_match(by, k, city) == lccn
    assert SS.ca_match(by, "A paper CA does not have 12345", city) == ""
    assert SS.norm_title("The Ocala evening star (Ocala, Fla.) 1895-1943") == SS.norm_title("Ocala evening star.")
    assert SS.title_id("fl", "", "The Volusia County record", "DeLand") == \
        RS.unt_title_id("fl", "", "The Volusia County record", "DeLand")
    assert SS.title_id("sc", "sn92065673") == "scsn92065673"


def test_words_and_regions():
    import prelocate
    d = {"width": "31136", "height": "39008",
         "coords": {"Corn,": [["100", "200", "300", "100"], ["500", "900", "300", "100"]], "x": [["1", "1", "0", "5"]]}}
    W, H, ws = SS.coords_words(d)
    assert (W, H) == (31136, 39008) and sorted(ws) == [["Corn,", 100, 200, 300, 100], ["Corn,", 500, 900, 300, 100]]
    xh = ('<doc><page width="1797.45" height="1801.16"><word xMin="465.2" yMin="198.5" xMax="496.8" yMax="211.5">'
          'iption.</word><word xMin="502.8" yMin="198.5" xMax="570.4" yMax="211.5">$1.50&amp;</word></page>'
          '<page width="100" height="200"></page></doc>')
    pp = SS.bbox_pages(xh)
    assert pp[0][:2] == (17974, 18012) and pp[0][2][1] == ["$1.50&", 5028, 1985, 676, 130] and pp[1][2] == []
    with tempfile.TemporaryDirectory() as t:
        pg, rs = SS.regions_of("Psc_x_18800101", 2, "sn1", page_words(), 6000, 8000, Path(t), prelocate)
    assert pg["ocr"] and rs and all(r["page_seq"] == 2 for r in rs) and not rs[0]["distant_hint"]
    b = rs[0]["box"]
    assert 0 <= b[0] < b[2] <= 1 and 0.2 < b[1] < b[3] < 0.5     # the market lines sit at y 2000-3400 of 8000


# ---------------------------------------------------------------- 2. sample
def inv_row(date, lccn="sn1", ark=None, in_ca=0, serial="P", town="T"):
    return dict(ark=ark or f"{lccn}e1", date=date, serial=serial, lccn=lccn, state="South Carolina", county="C",
                town=town, pub_place="", pages="", language="eng", rights="", access="public", partner="",
                in_ca=str(in_ca), src="")


def test_sample_layers():
    rows = [inv_row(f"18{y}-{m:02d}-{d:02d}") for y in (35, 80) for m in range(1, 13) for d in (3, 17)]
    rows += [inv_row("1923-01-04"), inv_row("1829-10-01")]
    rows += [inv_row("1880-10-05", lccn="snca", in_ca=1), inv_row("1880-04-05", lccn="snca", in_ca=1)]
    rows += [inv_row("1881-02-02", lccn="", serial="No LCCN", town="Aiken", ark="AA1_00001")]
    s = SS.sample_rows("sc", rows)
    assert all("1830" <= r["date"][:4] <= "1922" for r in s)
    by = {(r["paper"], r["date"][:7]): r for r in s}
    assert len([r for r in s if r["paper"] == "sn1"]) == 24                   # one a month, two years
    assert by[("sn1", "1835-10")]["layer"] == 1 and by[("sn1", "1835-10")]["date"] == "1835-10-03"
    assert by[("sn1", "1835-04")]["layer"] == 2 and by[("sn1", "1835-05")]["layer"] == 3
    assert by[("snca", "1880-10")]["layer"] == 1 and by[("snca", "1880-04")]["layer"] == 2
    assert by[("No LCCN|Aiken", "1881-02")]["layer"] == 1                    # a paper-year's only month
    assert by[("No LCCN|Aiken", "1881-02")]["issue"] == "Psc_AA1_00001_18810202"
    l1 = [r for r in s if r["layer"] == 1]
    assert [r["in_ca"] for r in l1] == sorted(r["in_ca"] for r in l1)        # papers not on CA first
    assert [r["layer"] for r in s] == sorted(r["layer"] for r in s)


# ---------------------------------------------------------------- 3. shard format
def test_record_and_ship():
    r = dict(inv_row("1880-10-07", lccn="sn9", ark="sn9e2"), issue="Psc_sn9e2_18801007", layer="1", paper="sn9")
    pages = {1: {"page_seq": 1, "ocr": True}, 2: {"page_seq": 2, "ocr": False}}
    regs = [{"page_id": "Psc_sn9e2_18801007_s01", "page_seq": 1, "box": [0.1, 0.2, 0.3, 0.4], "ocr_hint": "Corn 75",
             "distant_hint": False}]
    with tempfile.TemporaryDirectory() as t:
        w = Path(t) / "w"; (w / "images").mkdir(parents=True)
        (w / "images" / "Psc_sn9e2_18801007_s01.jpg").write_bytes(b"jpg")
        imgs = [{"page_seq": 1, "file": "Psc_sn9e2_18801007_s01.jpg", "width": 10, "height": 20, "bytes": 3,
                 "src_url": "u", "src_bytes": 9, "regions": [[0.1, 0.2, 0.3, 0.4]]}]
        rec = SS.record("sc", r, pages, regs, [2], [{"issue": r["issue"], "page_seq": 1, "words": []}], imgs, 2)
        m = rec["manifest"]
        assert m["edition"] == 2 and m["rank"] == 1 and m["lccn"] == "sn9" and m["host"] == "historicnewspapers.sc.edu"
        assert rec["regions"]["pages_without_ocr"] == [2] and rec["regions"]["n_pages"] == 2
        (w / "issues.jsonl").write_text(json.dumps(rec) + "\n")
        out = Path(t) / "hf"
        SS.ship("sc", w, 0, final=True, local=out)
        got = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
        assert [g.split("/")[2] for g in got] == ["done", "ocr", "page_images", "page_images", "regions"]
        assert all(g.startswith("portal/sc/") for g in got)
        tarp = next(p for p in out.rglob("*.tar"))
        with tarfile.open(tarp) as tf:
            assert tf.getnames() == ["manifest.jsonl", "Psc_sn9e2_18801007_s01.jpg"]
        assert not (w / "issues.jsonl").exists() and not list(w.glob("*.tar"))


# ---------------------------------------------------------------- 4. reading_stage
def man(site="fl", issue="Pfl_UF1_00001_18891001", lccn="", date="1889-10-01", rank=1, in_ca=0, serial="The Record",
        town="DeLand", county="Volusia", pages=(2,)):
    state = RS.UNT_STATE[site]
    return {"issue": issue, "rank": rank, "lccn": lccn, "date": date, "edition": 1, "n_pages": 4, "ark": "UF1_00001",
            "serial": serial, "town": town, "county": county, "state": state, "in_ca": in_ca,
            "source": "https://ufdc.ufl.edu", "host": RS.SITES[site][5], "note": "",
            "pages": [{"page_seq": k, "file": f"{issue}_s{k:02d}.jpg", "width": 2700, "height": 3600, "bytes": 9,
                       "src_url": f"https://x/{k}", "regions": [[0.1, 0.2, 0.3, 0.4]]} for k in pages]}


def rec(issue="Pfl_UF1_00001_18891001", hint="Corn 75 Oats 50 Cotton 9", pages=(2,)):
    return {"issue": issue, "pages": [{"page_seq": k, "ocr": True} for k in range(1, 5)],
            "regions": [{"page_id": f"{issue}_s{k:02d}", "page_seq": k, "box": [0.1, 0.2, 0.3, 0.4],
                         "ocr_hint": hint, "distant_hint": False} for k in pages],
            "pages_without_ocr": [], "n_pages": 4}


def test_stage_ids_and_rules():
    assert {"fl", "sc"} <= set(RS.UNT_SITES) and RS.UNT_SOURCE == "markets_portal_unt"
    mline, brec, files = RS.convert("fl", man(), rec(), "s0", None)
    tid = RS.unt_title_id("fl", "", "The Record", "DeLand")
    assert tid.startswith("flx") and mline["issue"] == f"ML_{tid}_18891001e1"
    assert files == {f"{tid}_18891001_e1_s02.jpg": "Pfl_UF1_00001_18891001_s02.jpg"}
    p = brec["portal"]
    assert (p["site"], p["state"], p["host"]) == ("fl", "Florida", "ufdc.ufl.edu")
    assert RS.convert("sc", man("sc", lccn="sn92065673", town="Aiken", county="Aiken"), rec(), "s0",
                      None)[0]["lccn"] == "scsn92065673"
    old = dict(RS._CA)
    RS._CA["s"] = frozenset({"sn84026853"})
    try:
        st = []
        for k, (site, lccn, in_ca, town, date) in enumerate([
                ("fl", "", 0, "DeLand", "1889-10-01"),            # kept
                ("fl", "sn99000001", 1, "Ocala", "1895-10-01"),   # CA (title match: in_ca flag)
                ("sc", "sn84026853", 0, "Abbeville", "1890-10-01"),   # CA by LCCN
                ("sc", "sn1", 0, "Charleston", "1890-10-01"),     # excluded market city
                ("sc", "sn2", 0, "Aiken", "1922-10-05"),          # kept
                ("sc", "sn2", 0, "Aiken", "1923-01-04"),          # after the period
                ("fl", "", 0, "Tampa", f"{RS.UNT_YEAR_MIN - 1}-10-01")]):   # before UNT_YEAR_MIN
            iss = f"P{site}_a{k}_{date.replace('-', '')}"
            m = man(site, issue=iss, lccn=lccn, in_ca=in_ca, town=town, date=date)
            st.append((f"portal/{site}-s0",) + RS.convert(site, m, rec(iss), "s0", None)[:2])
        rows, titles, left = RS.unt_queue(st)
        assert sorted(r["date"] for r in rows) == ["1889-10-01", "1922-10-05"], rows
        assert left == {"on_ca": 2, "market_city": 1, "out_of_period": 2, "dead_decade_weekly": 0}
        assert {v["state"] for v in titles.values()} == {"Florida", "South Carolina"}
        town_of = RS.place_titles(titles)
        g = town_of["scsn2"][1]
        assert g["state"] == "SC" and g["county"] == "Aiken"
        assert town_of[tid][1]["state"] == "FL"
    finally:
        RS._CA.clear(); RS._CA.update(old)


def test_dead_decade_weekly_fl():
    old = dict(RS._CA)
    RS._CA["s"] = frozenset()
    try:
        mk = lambda date, rank, hint: (("portal/fl-s0",) + RS.convert(
            "fl", man(issue=f"Pfl_b_{date}", date=date, rank=rank), rec(f"Pfl_b_{date}", hint), "s0", None)[:2])
        st = [mk("1885-10-01", 1, "Corn 75 Oats 50 Cotton 9"), mk("1885-10-15", 4, "Country produce bought"),
              mk("1891-10-01", 1, "Country produce bought"), mk("1891-10-15", 4, "Corn 75 Oats 50 Cotton 9")]
        rows, _, left = RS.unt_queue(st)
        assert [(r["date"], r["layer"]) for r in rows] == [("1885-10-01", "1"), ("1891-10-01", "1"),
                                                           ("1885-10-15", "4")]
        assert left["dead_decade_weekly"] == 1
    finally:
        RS._CA.clear(); RS._CA.update(old)


def test_stage_fl_shard():
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        m = man(pages=(2, 3))
        r = rec(pages=(3,))
        jp = {}
        for p in m["pages"]:
            b = io.BytesIO(); Image.new("L", (2700, 3600), 200).save(b, "JPEG"); jp[p["file"]] = b.getvalue()
        tar = d / "hf" / "portal/fl/page_images/s0.tar"
        tar.parent.mkdir(parents=True)
        with tarfile.open(tar, "w") as t:
            mj = (json.dumps(m) + "\n").encode()
            ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(mj); t.addfile(ti, io.BytesIO(mj))
            for f, b in jp.items():
                ti = tarfile.TarInfo(f); ti.size = len(b); t.addfile(ti, io.BytesIO(b))
        old = RS.dl
        RS.dl = lambda p, local: str(Path(__import__("shutil").copy(d / "hf" / p, d / Path(p).name)))
        try:
            picked = RS.select("fl", {r["issue"]: r}, {m["issue"]: m})
            mp, tp, rp, lines = RS.stage_shard("fl", "s0", picked, d / "work", d / "cache")
        finally:
            RS.dl = old
        tid = RS.unt_title_id("fl", "", "The Record", "DeLand")
        with tarfile.open(tp) as t:
            names = t.getnames()
            assert names == ["manifest.jsonl", f"{tid}_18891001_e1_s02.jpg", f"{tid}_18891001_e1_s03.jpg"]
            assert t.extractfile(names[2]).read() == jp["Pfl_UF1_00001_18891001_s03.jpg"]
        b = [json.loads(l) for l in gzip.open(rp, "rt")]
        assert b[0]["portal"]["site"] == "fl" and b[0]["portal"]["state"] == "Florida"


def test_state_titles_table():
    """reading_stage reads data/portal/fl_titles.tsv / sc_titles.tsv (state_scrape.py inventory) for title and language."""
    old = dict(RS._UNT)
    try:
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "fl_titles.tsv"
            f.write_text("\t".join(SS.TITLE_COLS) + "\n" + "\t".join(
                {"title_id": "flx0123456789", "site": "fl", "title": "The Record (full)", "language": "spa"}.get(c, "")
                for c in SS.TITLE_COLS) + "\n")
            st, RS.STATE_TITLES = RS.STATE_TITLES, [f]
            RS._UNT.clear()
            try:
                assert RS.unt_titles()["flx0123456789"]["title"] == "The Record (full)"
                titles = {"flx0123456789": {"title": "The Record", "city": "DeLand", "state": "Florida", "site": "fl",
                                            "host": "ufdc.ufl.edu", "source_title": "The Record",
                                            "source_title_id": "", "dates": ["1889-10-01"],
                                            "places": __import__("collections").Counter({("DeLand", "Volusia", "Florida"): 1})}}
                town_of = RS.place_titles(titles)
                tr = RS.title_rows(titles, town_of)[0]
                assert tr["title"] == "The Record (full)" and tr["language"] == "Spanish" and tr["state"] == "Florida"
                assert tr["county"].lower() == "volusia" and tr["lat"]
            finally:
                RS.STATE_TITLES = st
    finally:
        RS._UNT.clear(); RS._UNT.update(old)



def test_fl_downloads_shapes():
    """UFDC's downloads answer is a dict for most items but a list for some (an Actions run died on it, 2026-12-13)."""
    assert SS.fl_downloads({"pdf": ["a.pdf"], "jp2": None}) == {"pdf": ["a.pdf"], "jp2": []}
    d = SS.fl_downloads(["x/00001.jp2", "00002.jp2", {"name": "b.pdf"}, "00001.txt", 7])
    assert d["jp2"] == ["00001.jp2", "00002.jp2"] and d["pdf"] == ["b.pdf"] and d["txt"] == ["00001.txt"]
    assert SS.fl_downloads(None) == {} and SS.fl_downloads("x") == {}

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
