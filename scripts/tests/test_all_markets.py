"""Unit tests of the all-markets change (market_local/v2, notes/all_markets.md): the compact output with M/W flags and
the bbox repair, market-place tiers, the reader prompt (wire list, paper line, zoom padding), the Sonnet single-shot
reader's check and retry (with a fake `claude`), and the place-keyed price panel. No network, a few seconds.

  python3 scripts/tests/test_all_markets.py      # or: python3 -m pytest scripts/tests/test_all_markets.py
"""
import json, os, stat, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import commodities as C  # noqa: E402
import compact_tsv  # noqa: E402
import market_place_lookup as mpl  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402


# ---- compact output and repair
def test_flags_and_schema():
    d = compact_tsv.parse("P\t3\nR\t3\t0.1 0.2 0.3 0.4\tM\tMARKETS.\tSt. Joseph\t\t\t\n\t\tWheat\t\t55\t\tu\t1\n"
                          "R\t3\t0.5 0.1 0.7 0.3\tW\tCHICAGO\tChicago\t\t\t\nR\t4\t0.1 0.1 0.2 0.2\tD\tX\tNew York\t\t\t\n"
                          "R\t4\t0.1 0.3 0.2 0.4\tL\tY\t\t\t\t\n\t\tOats\t\t30\t\tb\t1\n", "T")
    assert d["schema"] == compact_tsv.SCHEMA == "market_local/v2"
    assert [r["distant"] for r in d["reports"]] == [False, True, True, False]     # v1's L/D still read


def test_bbox_in_four_fields_is_joined():
    d = compact_tsv.parse("P\t2\nR\t2\t0.52\t0.62\t0.85\t0.97\tM\tDelaware Markets\tDelaware\t\t\t\n"
                          "\t\tWheat\t\t1 00\t\tb\t1\n", "T")
    r = d["reports"][0]
    assert r["bbox"] == [0.52, 0.62, 0.85, 0.97] and r["heading"] == "Delaware Markets" and r["market_place"] == "Delaware"
    assert not r["distant"] and r["rows"][0]["price_text"] == "1 00"


def test_bbox_repairs():
    assert compact_tsv.repair_bbox([0.6, 0.9, 0.4, 0.5]) == [0.4, 0.5, 0.6, 0.9]          # swapped corners
    assert compact_tsv.repair_bbox([10, 20, 30, 40]) == [0.1, 0.2, 0.3, 0.4]              # percentages
    assert compact_tsv.repair_bbox(["0.1", "0.2", "0.3", "1.01"]) == [0.1, 0.2, 0.3, 1.0]  # strings, a hair over 1
    assert compact_tsv.repair_bbox([0.1, 0.2, 0.3]) == [0.1, 0.2, 0.3]                    # not fixable: left alone
    j = {"reports": [{"bbox": [0.5, 0.5, 0.1, 0.1]}, {"bbox": [0.1, 0.1, 0.2, 0.2]}]}
    assert compact_tsv.repair(j) == 1 and j["reports"][0]["bbox"] == [0.1, 0.1, 0.5, 0.5]


# ---- market places
L = None


def lk():
    global L
    if L is None:
        L = mpl.Lookup()
    return L


def test_tiers():
    r = lambda mp, lccn: mpl.resolve(mp, lccn, L=lk())
    assert r("St. Joseph", "sn82015486")["tier"] == "nearby"            # White Cloud, Kan.: 28 mi
    assert r("St. Joseph", "sn82015486")["terminal"] is True
    assert r("St. Louis", "sn82015486")["tier"] == "terminal"
    assert r("", "sn82015486")["tier"] == "home"
    assert r("Cleveland", "sn83035083")["tier"] == "nearby"            # Ravenna: 33 mi
    assert r("Cleveland", "sn83035174")["tier"] == "terminal"          # Ashland: 54 mi
    assert r("Toledo", "sn87058333")["tier"] == "home"                 # Toledo, Iowa paper
    assert r("Liverpool", "sn83035174")["tier"] == "terminal"
    o = r("Orford", "sn87058333")                  # Montour, Iowa, "originally called Orford" (GNIS variant)
    assert (o["place"], o["state"], o["tier"]) == ("Montour", "IA", "nearby")
    o = r("Adams township", "sn87058308")
    assert o["tier"] == "unknown" and o["place"] == "Adams township" and o["miles"] is None


def test_old_names_and_spellings():
    r = lambda mp, lccn: mpl.resolve(mp, lccn, L=lk())
    h = r("New Lexington", "sn85038158")          # Hillsboro, O.: Highland, O. (GNIS variant), not Preble Co. (62 mi)
    assert (h["place"], h["state"], h["miles"]) == ("Highland", "OH", 9.9)
    assert r("Lynchburg", "sn85038158")["state"] == "OH"
    assert r("Mechanicstown", "sn84026688")["place"] == "Thurmont"          # renamed 1894
    assert r("Brockway Centre", "sn2006060001")["tier"] == "home"           # override: Yale, Mich.
    assert r("Ste. Genevieve", "sn87052181")["tier"] == "home"
    assert r("Warren Ohio", "sn84028385")["tier"] == "home"
    assert r("Washington C. H., Ohio", "sn85038145")["tier"] == "home"
    assert r("Dickinson county", "sn84029386")["tier"] == "home"             # the paper's own county
    assert r("Wichita Union Stock Yards", "sn82014635")["tier"] == "home"
    assert r("Union Stock Yards", "sn82014635")["place"] == "Chicago"
    assert r("Pittsburg", "sn84028490")["place"] == "Pittsburgh"            # Canton, O.
    assert r("Pittsburg", "sn83040340")["state"] == "KS"                    # Iola, Kan.: Pittsburg, Kan.
    assert r("St. Joe", "sn82016014")["place"] == "Saint Joseph"            # Topeka
    assert r("Calumet", "sn96076998")["state"] == "MI"                      # in-state namesake preferred
    assert r("London, Madison Co., O.", "sn84028385")["state"] == "OH"
    assert r("Kansas City, Mo.", "sn83040340")["state"] == "MO"
    assert r("Western Nebraska", "2023271005")["tier"] == "unknown"
    assert r("Concord", "sn84022552")["place"] == "Concord"                 # a variant only 2x closer does not win


def test_near_wire():
    assert [c for c, _ in mpl.near_wire("sn83035083")] == ["Cleveland"]   # Ravenna
    assert mpl.near_wire("sn82015486") == []                               # White Cloud: St. Joseph is not on the list


# ---- the reader prompt
def test_rules_name_the_wire_list_and_no_local_call():
    t = pz.RULES_BASE
    for c in ("Chicago", "New York", "Liverpool", "Toledo (Ohio)", "Cleveland", "New Orleans"):
        assert c in t
    assert "TRANSCRIBE EVERY MARKET REPORT" in t and "Do not judge whether" in t
    assert "St. Joseph" in t                       # named as a market to transcribe
    assert "M, W or S" in compact_tsv.SPEC and "ONE field" in compact_tsv.SPEC
    assert pz.RULES_VERSION.startswith(compact_tsv.SCHEMA)


def _issue(tmp, lccn="sn83035083", place="ravenna", state="Ohio", box=(0.5, 0.817, 0.689, 0.937)):
    P = tmp / "params.json"
    P.write_text(json.dumps({"task_id": f"ML_{lccn}_18700113e1", "pages": [
        {"page_id": f"{lccn}_18700113_e1_s02", "lccn": lccn, "place": place, "state": state, "page_seq": 2}]}))
    (tmp / "regions.json").write_text(json.dumps({"regions": [
        {"page_id": f"{lccn}_18700113_e1_s02", "page_seq": 2, "box": list(box)}], "pages_without_ocr": []}))
    return P


def test_paper_lines_and_padding():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        P = _issue(tmp)
        lines = pz.paper_lines(str(P))
        assert lines[0] == "PAPER printed in: Ravenna, Ohio"
        assert lines[1].startswith("NEAR THIS PAPER") and "Cleveland (33 mi)" in lines[1]
        calls = []
        old_run, old_staged, old_shrink = pz._run, pz._staged, pz._shrink
        try:
            pz._staged = lambda page, box, pages: None

            def fake_run(args):
                calls.append(args)
                p = tmp / "pages" / args[1] / "zoom1.jpg"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x")
                return f"{p} (scale 1.0)"
            pz._run, pz._shrink = fake_run, lambda p: None
            z = pz.prefetch(str(P), str(tmp))
        finally:
            pz._run, pz._staged, pz._shrink = old_run, old_staged, old_shrink
        # the Ravenna report starts at 0.740; the old 0.06 padding began the zoom at 0.757
        assert z[0]["box"] == [0.49, 0.717, 0.699, 1.0], z[0]["box"]
        assert z[0]["box"][1] < 0.740


# ---- the single-shot reader
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
msg = json.loads(sys.stdin.readline())
n_text = sum(1 for c in msg["message"]["content"] if c["type"] == "text")
retry = any("failed the format check" in c.get("text", "") for c in msg["message"]["content"] if c["type"] == "text")
open(os.environ["FAKE_LOG"], "a").write(("retry" if retry else "first") + "\n")
good = "P\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n\t\tWheat\t\t1 10\tper bu\tb\t1\n"
bad = "```\nP\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n```\n"
text = good if retry else bad
print(json.dumps({"type": "result", "result": text, "is_error": False, "total_cost_usd": 0.01,
                  "usage": {"input_tokens": 100, "output_tokens": 50}}))
'''


def test_single_reader_retry_and_write():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        P = _issue(tmp)
        img = tmp / "z.jpg"
        img.write_bytes(b"\xff\xd8\xff")
        zs = [{"path": str(img), "page_seq": 2, "page_id": "x", "box": [0.49, 0.717, 0.699, 0.997], "kind": "zoom"}]
        fake = tmp / "fake_claude.py"
        fake.write_text(FAKE)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        os.environ["FAKE_LOG"] = str(tmp / "log")
        r = sr.read_single("ML_sn83035083_18700113e1", str(P), str(tmp), zs, cmd=str(fake))
        assert r["ok"] and r["retried"], r
        assert "needs at least one price row" in r["first_errors"][0]
        assert (tmp / "log").read_text().split() == ["first", "retry"]
        t = (tmp / compact_tsv.TSV_NAME).read_text()
        assert t.startswith("P\t2\nR\t2") and "Wheat" in t and "```" not in t
        assert r["tokens"] == 300 and abs(r["cost"] - 0.02) < 1e-9
        h = sr.head("ML_sn83035083_18700113e1", str(P), zs)
        assert "NEAR THIS PAPER" in h and "image 1: page 2" in h and "reply with ONLY these lines" in h


def test_clean_keeps_records_only():
    t = "Here you go:\n```\nP\t1\nR\t1\t0.1 0.1 0.2 0.2\tM\tX\t\t\t\t\n\t\tCorn\t\t40\t\tu\t1\n```\nC\tsure\n"
    assert sr.clean(t) == "P\t1\nR\t1\t0.1 0.1 0.2 0.2\tM\tX\t\t\t\t\n\t\tCorn\t\t40\t\tu\t1\n"


# ---- the panel
def test_panel_merges_same_place_date_across_papers():
    def row(lccn, issue, place, usd, reading="first", miles=28.0):
        return {"reading": reading, "lccn": lccn, "issue": issue, "date": "1870-01-13", "place_key": place,
                "place_tier": "nearby", "place_lat": 39.7, "place_lon": -94.8, "place_terminal": True,
                "place_miles": miles, "product": "wheat", "family": "wheat", "group": "grain", "commodity_text": "Wheat",
                "grade_text": "No. 2", "side_std": "buying", "unit": "bu", "unit_qty": 1, "usd_lo": usd, "usd_hi": usd,
                "usd": usd, "price_flag": "ok", "price_text": str(usd)}
    rows = [row("a", "ML_a_1", "Saint Joseph, MO", 0.55), row("b", "ML_b_1", "Saint Joseph, MO", 0.55, miles=40.0),
            row("b", "ML_b_1_R", "Saint Joseph, MO", 0.55, reading="check"),
            row("c", "ML_c_1", "Saint Joseph, MO", 0.56), row("a", "ML_a_1", "White Cloud, KS", 0.50)]
    P = C.panel_rows(rows)
    assert len(P) == 3
    sj = [o for o in P if o["place_key"] == "Saint Joseph, MO" and o["usd"] == 0.55][0]
    assert sj["n_papers"] == 2 and sj["papers"] == "a;b" and sj["min_miles"] == 28.0
    assert C.place_key({"place": "Saint Joseph", "state": "MO", "tier": "nearby"}, "St. Joseph", "x") == "Saint Joseph, MO"
    assert C.place_key({"place": "Orford", "state": None, "tier": "unknown"}, "Orford", "sn1") == "? Orford [sn1]"


FAKE_FEEDER = r'''import json, os, sys
log = os.environ["FAKE_LOG"]
open(log, "a").write("feeder " + " ".join(sys.argv[1:3]) + "\n")
if sys.argv[1] == "next":
    n = sum(1 for l in open(log) if l.startswith("feeder next"))
    print("WIDTH 1 | running 0" if n == 1 else "WAIT: nothing ready yet")
    if n == 1:
        print("\nSTART ML_sn83035083_18700113e1  (1 regions, 1 images pre-fetched)\nPROMPT: ...")
elif sys.argv[1] == "finish":
    t = os.path.join(os.environ["FAKE_W"], "issue.tsv")
    print("OK: 1 market reports" if os.path.exists(t) else "FIX NEEDED")
'''


def test_lane_loop_reads_then_stops_on_wait():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        P = _issue(tmp)
        img = tmp / "z.jpg"
        img.write_bytes(b"\xff\xd8\xff")
        zs = [{"path": str(img), "page_seq": 2, "page_id": "x", "box": [0.49, 0.717, 0.699, 0.997], "kind": "zoom"}]
        fd = tmp / "feed" / "tester"
        fd.mkdir(parents=True)
        (fd / "state.json").write_text(json.dumps({"handed": {"ML_sn83035083_18700113e1": {
            "task_id": "ML_sn83035083_18700113e1", "params_file": str(P), "workdir": str(tmp), "zooms": zs}}}))
        (tmp / "fake_feeder.py").write_text(FAKE_FEEDER)
        fake = tmp / "fake_claude.py"
        fake.write_text(FAKE)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        os.environ.update(FAKE_LOG=str(tmp / "log"), FAKE_W=str(tmp), MARKET_FEED_DIR=str(tmp / "feed"))
        old = sr.FEEDER
        sr.FEEDER = tmp / "fake_feeder.py"
        try:
            sr.lane(type("A", (), dict(who="Tester", issues=3, model="sonnet", lean_model="opus", effort="medium",
                                       cmd=str(fake)))())
        finally:
            sr.FEEDER = old
            os.environ.pop("MARKET_FEED_DIR")
        assert (tmp / "log").read_text().split("\n")[:-1] == [
            "feeder next --who", "first", "retry", "feeder finish ML_sn83035083_18700113e1", "feeder next --who"]


def test_page_numbers_that_are_image_numbers():
    zs = [{"page_seq": 3, "box": [0.04, 0.57, 0.2, 0.88], "kind": "zoom"},
          {"page_seq": 5, "box": [0.5, 0.1, 0.7, 0.4], "kind": "zoom"}]
    d = {"pages_checked": [1, 2], "reports": [
        {"page_seq": 1, "bbox": [0.05, 0.6, 0.19, 0.8]},     # "image 1" = page 3
        {"page_seq": 2, "bbox": [0.52, 0.12, 0.68, 0.3]},    # "image 2" = page 5
        {"page_seq": 5, "bbox": [0.52, 0.12, 0.68, 0.3]},    # right already
        {"page_seq": 7, "bbox": [0.06, 0.6, 0.18, 0.7]}]}    # no such image: the zoom holding it
    assert compact_tsv.repair_pages(d, zs) == 3
    assert [r["page_seq"] for r in d["reports"]] == [3, 5, 5, 3] and d["pages_checked"] == [3, 5]


def test_check_rejects_a_page_not_shown():
    with tempfile.TemporaryDirectory() as dd:
        P = _issue(Path(dd))
        zs = [{"page_seq": 2, "box": [0.49, 0.7, 0.7, 1.0], "kind": "zoom"}]
        t = "P\t2\nR\t4\t0.1 0.1 0.2 0.2\tM\tX\t\t\t\t\n\t\tWheat\t\t1\t\tu\t1\n"
        P2 = json.loads(P.read_text())
        P2["pages"].append(dict(P2["pages"][0], page_seq=4))
        P.write_text(json.dumps(P2))
        errs, _ = sr.check(t, "T", str(P), zs)
        assert errs and "not the page of any image shown" in errs[0], errs


def test_tab_realignment():
    d = compact_tsv.parse("P\t1\nR\t1\t0.1 0.1 0.2 0.2\tM\tX\t\t\t\t\n"
                          "\tWheat\t\t1 00\tper bu\tb\t1\n"            # missing the section TAB
                          "\t\t\tOats\t\t40\t\tu\t1\n", "T")           # one TAB too many
    rows = d["reports"][0]["rows"]
    assert [(w["commodity_text"], w["price_text"], w["side"]) for w in rows] == [("Wheat", "1 00", "buying"),
                                                                              ("Oats", "40", "unspecified")]


def test_gap_bridging():
    old_min = pz.MIN_W, pz.MIN_BELOW
    pz.MIN_W = pz.MIN_BELOW = 0            # the bridging logic alone (minimum zoom size: test_minimum_zoom_size)
    try:
        _gap_bridging()
    finally:
        pz.MIN_W, pz.MIN_BELOW = old_min


def test_minimum_zoom_size():
    """a region narrower than MIN_W is widened about its centre; below a region whose zooms stop short of MIN_BELOW
    below its top, a separate continuation zoom (not a taller zoom: resolution) overlapping the one above
    (Alma 1889: heading-only region; Napoleon 1884 / Wichita 1905: the rest of the report below; crop_headnote_fix)"""
    R = lambda b, pid="p": dict(page_seq=5, page_id=pid, box=b)
    alma = [z["box"] for z in pz.plan([R([0.069, 0.01, 0.157, 0.099])])]      # the heading block only
    assert alma == [[0.018, 0.0, 0.208, 0.199], [0.018, 0.169, 0.208, 0.41]], alma
    assert alma[0][0] <= 0.04 and alma[0][2] >= 0.19 and alma[1][3] >= 0.20     # the whole report (0.04-0.19, to 0.20)
    edge = [z["box"] for z in pz.plan([R([0.95, 0.5, 0.98, 0.55])])]           # right edge: shifted onto the page
    assert edge == [[0.82, 0.4, 1.0, 0.65], [0.82, 0.62, 1.0, 0.9]], edge
    assert [z["box"] for z in pz.plan([R([0.1, 0.8, 0.4, 0.9])])] == [[0.09, 0.7, 0.41, 1.0]]   # nothing below
    assert [z["box"] for z in pz.plan([R([0.1, 0.2, 0.4, 0.5])])] == [[0.09, 0.1, 0.41, 0.6]]   # tall enough
    assert [z["box"] for z in pz.plan([R([0.1, 0.2, 0.4, 0.48])])] == [[0.09, 0.1, 0.41, 0.58]]  # < 0.03 short
    # stacked regions of one column: the zooms below count as coverage, no duplicate continuations
    col = [z["box"] for z in pz.plan([R([0.2, 0.1, 0.4, 0.15]), R([0.2, 0.3, 0.4, 0.35])])]
    assert col == [[0.19, 0.0, 0.41, 0.25], [0.19, 0.2, 0.41, 0.45], [0.19, 0.42, 0.41, 0.7]], col
    # another column or page does not count
    two = pz.plan([R([0.2, 0.1, 0.4, 0.15]), R([0.6, 0.1, 0.8, 0.5])])
    assert [z["box"] for z in two if z["box"][0] < 0.5] == [[0.19, 0.0, 0.41, 0.25], [0.19, 0.22, 0.41, 0.5]], two
    old = pz.MIN_W, pz.MIN_BELOW
    pz.MIN_W = pz.MIN_BELOW = 0
    try:
        assert [z["box"] for z in pz.plan([R([0.069, 0.01, 0.157, 0.099])])] == [[0.059, 0.0, 0.167, 0.199]]
    finally:
        pz.MIN_W, pz.MIN_BELOW = old


def _gap_bridging():
    R = lambda y0, y1, x0=0.1, x1=0.3: dict(page_seq=7, page_id="p", box=[x0, y0, x1, y1])
    # padded 0.10 above and below: [0.1, 0.32] and [0.35, 0.58], gap 0.03, union 0.48 high
    assert [z["box"] for z in pz.plan([R(0.2, 0.22), R(0.45, 0.48)])] == [[0.09, 0.1, 0.31, 0.58]]  # merged
    b = [z["box"] for z in pz.plan([R(0.2, 0.3), R(0.55, 0.6)])]                                     # too tall: bridged
    assert b == [[0.09, 0.1, 0.31, 0.4], [0.09, 0.37, 0.31, 0.48], [0.09, 0.45, 0.31, 0.7]], b
    assert len(pz.plan([R(0.2, 0.25), R(0.5, 0.55, 0.6, 0.8)])) == 2                                 # other column
    old = pz.BRIDGE
    pz.BRIDGE = False
    try:
        assert len(pz.plan([R(0.2, 0.25), R(0.5, 0.55)])) == 2
    finally:
        pz.BRIDGE = old


def test_large_regions_are_tiled():
    """a zoom longer than TILE_MAX is cut into overlapping tiles that cover it, each naming its region"""
    zs = pz.plan([dict(page_seq=5, page_id="p", box=[0.01, 0.48, 0.56, 0.9])])      # padded: 0.57 x 0.62
    assert len(zs) == 4, zs
    reg = zs[0]["region"]
    assert reg == [0.0, 0.38, 0.57, 1.0] and all(z["region"] == reg for z in zs)
    assert min(z["box"][0] for z in zs) == 0.0 and max(z["box"][2] for z in zs) == 0.57
    assert min(z["box"][1] for z in zs) == 0.38 and max(z["box"][3] for z in zs) == 1.0
    for z in zs:
        assert z["box"][2] - z["box"][0] <= pz.TILE_MAX and z["box"][3] - z["box"][1] <= pz.TILE_MAX
    xs = sorted({tuple(z["box"][0::2]) for z in zs})
    assert xs[0][1] - xs[1][0] >= pz.TILE_OVERLAP - 1e-9           # neighbours overlap
    one = pz.plan([dict(page_seq=5, page_id="p", box=[0.1, 0.2, 0.25, 0.45])])
    assert len(one) == 2 and all("region" not in z for z in one)      # the zoom and its continuation, untiled
    head = sr.head("ML_x_18950418e1", "/nonexistent", [dict(zs[0], kind="zoom", path="a.jpg")])
    assert "tiles overlap" in head


def test_priceless_rows_dropped():
    t = ("P\t1\nR\t1\t0.1 0.1 0.2 0.2\tM\tH\tX\t\t\t\n\t\tWhite Beans\t\ta\tbushel\tb\t0\n"
         "\t\tCorn\t\t65\t\tb\t1\n\t\tEggs\t\t?\t\tb\t0\n\t\tLard\t\t½\t\tb\t1\n")
    d = compact_tsv.parse(t, "ML_x_19130717e1")
    assert [w["commodity_text"] for w in d["reports"][0]["rows"]] == ["Corn", "Eggs", "Lard"]
    d = {"reports": [{"rows": [{"commodity_text": "Beans", "price_text": None},
                               {"commodity_text": "Corn", "price_text": "65"}]}]}
    compact_tsv.repair(d)
    assert [w["commodity_text"] for w in d["reports"][0]["rows"]] == ["Corn"]


def test_more_requests_and_enlarge():
    zs = [dict(path="a.jpg", page_seq=5, page_id="p5", box=[0.162, 0.0, 0.397, 0.365], kind="zoom"),
          dict(path="b.jpg", page_seq=6, page_id="p6", box=[0.3, 0.7, 0.46, 1.0], kind="zoom")]
    t = ("P\t5 6\nR\t5\t0.18 0.347 0.31 0.365\tM\tVocke\tNapoleon\t\t\tcut off at bottom of image\n"
         "\t\tWheat\t\t85\t\tu\t1\nR\t6\t0.33 0.84 0.46 0.95\tM\tYale\tYale\t\t\t\n\t\tOats\t\t27\t\tu\t1\n")
    assert sr.more_requests(t, "ML_x_18840717e1", zs) == {0: {"bottom"}, 1: {"right"}}
    assert sr.more_requests(t.replace("cut off at bottom of image", ""), "ML_x_18840717e1", zs) == {}
    assert sr.more_requests(t.replace("cut off at bottom of image", "") + "MORE\t2\tleft\n", "ML_x_18840717e1",
                            zs) == {1: {"left"}}
    got = []
    old = pz.fetch_box
    pz.fetch_box = lambda page, pid, box, P, pages: got.append(box) or f"/x/{len(got)}.jpg"
    try:
        with tempfile.TemporaryDirectory() as W:
            P = os.path.join(W, "params.json")
            json.dump({"pages": [{"page_id": "p5"}, {"page_id": "p6"}]}, open(P, "w"))
            z2 = sr.enlarge(zs, {0: {"bottom"}}, P, W)
            assert json.load(open(os.path.join(W, "zooms.json"))) == z2
    finally:
        pz.fetch_box = old
    assert len(z2) == 3 and z2[2] == zs[1]                  # 0.515 tall: two tiles
    assert z2[0]["region"] == [0.162, 0.0, 0.397, 0.515] and z2[0]["enlarged"] and z2[0]["path"] == "/x/1.jpg"
    assert z2[0]["box"][1] == 0.0 and z2[1]["box"][3] == 0.515
    assert "MORE" in sr.SPEC_REPLY and "MORE" not in sr.clean("MORE\t1\tbottom\nP\t1\n")


def test_wire_names_and_market_towns():
    w, t = mpl.wire_names(), mpl.market_towns()
    assert {"st louis", "toledo", "cleveland", "liverpool", "south omaha"} <= w
    assert {"st joseph", "peoria", "wichita", "indianapolis", "pittsburgh"} <= t
    assert not (w & t) and "superior" not in t and "brooklyn" not in t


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
