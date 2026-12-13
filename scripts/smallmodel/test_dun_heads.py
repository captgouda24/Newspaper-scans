#!/usr/bin/env python3
"""Tests for the running heads (dun_heads.py) and their use in dun_towns.py. Run: python3 scripts/smallmodel/test_dun_heads.py"""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dun_heads, dun_towns


class ParseHead(unittest.TestCase):
    def test_heads_as_read(self):
        for text, want in [
            ("MISSISSIPPI—She Sum", ("state", "MISSISSIPPI")), ("Cha Che—ILLINOIS", ("state", "ILLINOIS")),
            ("Riv-KENTUCKY Sal", ("state", "KENTUCKY")), ("Spr Swi-10WA", ("state", "IOWA")), ("KENTCUKY—Ire", ("state", "KENTUCKY")),
            ("Eye Eai—MASSACHU", ("state", "MASSACHUSETTS")), ("NEW YORK—Abb", ("state", "NEW YORK")),
            ("Gre\nHed—MONTANA\nGHamilton L. H.....Autos", ("state", "MONTANA")),
            ("CHICAGO, ILL.—Hug Int", ("city", "CHICAGO", "ILLINOIS")), ("Kah Kea—CHICAGO, ILL.", ("city", "CHICAGO", "ILLINOIS")),
            ("Pro Cor—BALTIMORE MD", ("city", "BALTIMORE", "MARYLAND")), ("ST. LOUIS. MO.—Bli Bur", ("city", "ST. LOUIS", "MISSOURI")),
            ("Cas Kas—RICHMOND. VA.", ("city", "RICHMOND", "VIRGINIA")), ("WASHINGTON, D. C.—Smi", ("city", "WASHINGTON", "DISTRICT OF COLUMBIA")),
            ("NEW YORK CITY—MANHATTAN AND BRONX—Fag", ("city", "NEW YORK CITY", "NEW YORK")),
            ("KANSAS CITY WYANDOTTE CO. KAN", ("city", "KANSAS CITY", "KANSAS")), ("ST. PAUL, RAMSEY CO., MINN.", ("city", "ST. PAUL", "MINNESOTA")),
            ("---", None), ("Abb Zed", None), ("", None), ("KAN", None)]:
            self.assertEqual(dun_heads.parse_head(text), want, text)


def page(d, img, side, cols):
    """Write the pipe files of one page side: cols = {column: [lines of segment 1, lines of segment 2, ...]}."""
    for c, segs in cols.items():
        for s, lines in enumerate(segs, 1):
            (d / f"x_{img}_{side}_c{c}_s{s}.txt").write_text("\n".join(lines), encoding="utf-8")


def towns(d, img, side, c):
    out = []
    for f in sorted(d.glob(f"x_{img}_{side}_c{c}_s?.txt")):
        out += [l.split("|")[1] for l in f.read_text(encoding="utf-8").split("\n") if l.startswith("T|")]
    return out


FIRMS = [f"F||Firm {i}|Gro|M|4|" for i in range(6)]
TOP = ["T|?|||||cont"] + FIRMS


class Towns(unittest.TestCase):
    def run_apply(self, build, heads, **carry):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); build(d); r = dun_towns.apply(d, None, None, carry.get("town"), carry.get("city"), heads)
            return d, r, {f.name: f.read_text(encoding="utf-8") for f in d.glob("*.txt")}

    def test_city_named_with_nothing_carried_in(self):
        def build(d): page(d, "0232", "L", {c: [TOP, TOP] for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0232_L": "CHICAGO, ILL.—Joh Kah", "0232_R": "Kah Kea—CHICAGO, ILL."})
        self.assertEqual(r["carry_city"], "CHICAGO")
        self.assertTrue(files["x_0232_L_c1_s1.txt"].startswith("S|ILLINOIS\nT|CHICAGO|||||cont"))
        self.assertTrue(files["x_0232_L_c3_s1.txt"].startswith("T|CHICAGO|||||cont"))

    def test_stray_mark_in_one_column_does_not_end_the_city(self):
        def build(d):
            cols = {c: [TOP, TOP] for c in range(1, 6)}
            cols[3] = [TOP + ["T|?|||||cont"] + FIRMS, TOP]            # an unnamed heading in mid-crop, column 3 only
            page(d, "0117", "L", cols)
        _, r, files = self.run_apply(build, {"0117_L": "BALTIMORE. MD.—Sta"}, town="BALDWIN")
        self.assertEqual(r["carry_city"], "BALTIMORE")
        self.assertNotIn("BALDWIN", "".join(files.values()))

    def test_state_head_ends_a_city_carried_in(self):
        def build(d): page(d, "0118", "L", {c: [TOP] for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0118_L": "MARYLAND—Ban"}, town="BARTON", city="BALTIMORE")
        self.assertIsNone(r["carry_city"])
        self.assertIn("T|BARTON|||||cont", files["x_0118_L_c2_s1.txt"])
        self.assertTrue(files["x_0118_L_c1_s1.txt"].startswith("S|MARYLAND\n"))

    def test_small_town_unknown_at_a_chain_start_is_said_so(self):
        def build(d): page(d, "0300", "L", {c: [TOP] for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0300_L": "Abb Ada—OHIO"})
        self.assertIn(f"T|{dun_towns.NO_TOWN}|||||cont", files["x_0300_L_c1_s1.txt"])

    def test_without_heads_nothing_changes(self):
        def build(d): page(d, "0300", "L", {c: [TOP] for c in range(1, 6)})
        _, r, files = self.run_apply(build, None, town="AKRON")
        self.assertEqual(files["x_0300_L_c1_s1.txt"].split("\n")[0], "T|AKRON|||||cont")


def firms(letters, n=4):
    return [f"F||{l}{chr(97 + i)}son Bros.|Gro|M|4|" for l in letters for i in range(n)]


class CityEdges(Towns):
    """The cases the rented-card run of 2026-12-11 turned up (1913 and 1920 pages named in the comments)."""

    def test_state_headed_page_opens_with_the_end_of_a_city(self):          # Baltimore, 1913 image 118 L
        def build(d):
            page(d, "0118", "L", {c: [["T|?|||||cont"] + firms("WXYZ"[c - 2:c] or "W") + [f"T|BARTON{c}|Allegany|2 C|50||"] + firms("AB")]
                                  for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0117_R": "Sch Sta\u2014BALTIMORE MD", "0118_L": "MARYLAND\u2014Ban"}, town="BALDWIN", city="BALTIMORE")
        for c in range(1, 6): self.assertIn("T|BALTIMORE|||||cont", files[f"x_0118_L_c{c}_s1.txt"].split("\n")[:2])
        self.assertIsNone(r["carry_city"]); self.assertEqual(r["carry_town"], "BARTON5")

    def test_state_headed_page_that_opens_among_small_towns_drops_the_city(self):   # after San Diego, 1920 image 90 L
        def build(d):
            page(d, "0090", "L", {c: [["T|?|||||cont"] + firms("FAH"[c % 3]) + [f"T|SAN DIMAS{c}|Los Angeles|8 H|1200||"] + firms("AB")] for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0090_L": "CALIFORNIA\u2014San"}, town="SAN DIEGUITO", city="SAN DIEGO")
        self.assertNotIn("T|SAN DIEGO|", "".join(files.values()))
        self.assertIn("T|SAN DIEGUITO|||||cont", files["x_0090_L_c1_s1.txt"])

    def test_pieces_of_a_city_heading_read_as_towns_start_the_city(self):   # San Francisco, 1920 image 90 L
        def build(d):
            cols = {c: [["T|?|||||cont"] + firms("FG") + ["T|?|||||cont"] + firms("AB")] for c in range(1, 6)}
            cols[1] = [["T|?|||||cont"] + firms("FG") + ["T|LOS ANGELES|San Francisco|4 K|463516||"] + firms("AB")]
            cols[3] = [["T|?|||||cont"] + firms("FG") + ["T|SILICON VALLEY|San Francisco|4 H|238910||"] + firms("AB")]
            page(d, "0090", "L", cols)
        _, r, files = self.run_apply(build, {"0090_L": "CALIFORNIA\u2014San", "0090_R": "Aar Bau\u2014SAN FRANCISCO, CAL."}, town="SAN FERNANDO")
        text = "".join(files.values())
        self.assertNotIn("SILICON VALLEY", text); self.assertNotIn("LOS ANGELES", text)
        for c in range(1, 6): self.assertIn("T|SAN FRANCISCO|||||cont", files[f"x_0090_L_c{c}_s1.txt"])
        self.assertTrue(files["x_0090_L_c2_s1.txt"].split("\n")[0] in ("T|SAN FERNANDO|||||cont", "S|CALIFORNIA"))
        self.assertEqual(r["carry_city"], "SAN FRANCISCO")

    def test_city_start_seen_as_pieces_in_one_column_and_marks_in_others(self):   # San Diego, 1920 image 89 L
        def build(d):
            cols = {c: [["T|?|||||cont"] + firms("DL") + ["T|?|||||cont"] + firms("BD")] for c in range(1, 6)}
            cols[1] = [["T|SAN BRUNO|San Mateo|5 C|3000||"] + firms("B") + ["T|SAN FRANCISCO|San Francisco|10 J|53330||", "T|?|||||53330|Location on Map. 10|"] + firms("AB")]
            cols[5] = [["T|?|||||cont"] + firms("W") + ["T|SAN CARLOS|San Mateo|5 C|||"] + firms("H") + ["T|SANDBERG|Los Angeles|7 G|||"] + firms("S")]
            page(d, "0089", "L", cols)
        _, r, files = self.run_apply(build, {"0089_L": "CALIFORNIA\u2014San", "0089_R": "Zuc\u2014SAN DIEGO, CAL."}, town="SAN BENITO")
        text = "".join(files.values()); self.assertNotIn("SAN FRANCISCO", text)
        for c in (1, 2, 3, 4): self.assertIn("T|SAN DIEGO|||||cont", files[f"x_0089_L_c{c}_s1.txt"])
        self.assertIn("T|SAN BRUNO|||||cont", files["x_0089_L_c2_s1.txt"])       # the small town carries on above the band
        self.assertEqual(r["carry_city"], "SAN DIEGO")

    def test_stray_mark_before_a_city_that_starts_on_the_next_page(self):   # the page before Baltimore, 1913 image 109 L
        def build(d):
            cols = {c: [["T|?|||||cont"] + firms("MN") + [f"T|ARLINGTON{c}|Baltimore|3 M|400||"] + firms("AB")] for c in range(1, 6)}
            cols[4] = [["T|?|||||cont"] + firms("MN") + ["T|?|||||cont"] + firms("PQ") + ["T|ANTIETAM|Washington|2 G|||"] + firms("AB")]
            page(d, "0109", "L", cols)
        _, r, files = self.run_apply(build, {"0109_L": "MARYLAND", "0109_R": "BALTIMORE. MD.\u2014Aar"}, town="ANNAPOLIS")
        self.assertNotIn("BALTIMORE|||||cont", "".join(files.values()))
        self.assertIn("T|ANTIETAM|Washington", files["x_0109_L_c4_s1.txt"]); self.assertIsNone(r["carry_city"])

    def test_misread_city_name_takes_the_spelling_carried_in(self):         # "CH CAGO", 1920 image 240 L
        def build(d): page(d, "0240", "L", {c: [TOP] for c in range(1, 6)})
        _, r, files = self.run_apply(build, {"0240_L": "CH CAGO, ILL.\u2014Mor Nel"}, city="CHICAGO")
        self.assertIn("T|CHICAGO|||||cont", files["x_0240_L_c2_s1.txt"]); self.assertNotIn("CH CAGO", "".join(files.values()))

    def test_town_lines_inside_a_city_page_all_name_the_city(self):         # "Oliver Typewriter Co." as a town, 1920 image 241 R
        def build(d):
            cols = {c: [TOP, TOP] for c in range(1, 6)}
            cols[1] = [["T|Oliver Typewriter Co., The|Mfrs|AA||Also Branches|A1"] + FIRMS, TOP + ["T|Special Capital||||"] + FIRMS]
            page(d, "0241", "R", cols)
        _, r, files = self.run_apply(build, {"0241_R": "Nel Oli\u2014CHICAGO, ILL.", "0242_L": "CHICAGO, ILL.\u2014Oli Per"})
        towns_c1 = [l.split("|")[1] for n, t in files.items() if "_c1_" in n for l in t.split("\n") if l.startswith("T|")]
        self.assertEqual(set(towns_c1), {"CHICAGO"})

    def test_opening_heading_is_told_from_a_running_head(self):
        self.assertTrue(dun_heads.is_opening("KANSAS CITY WYANDOTTE CO. KAN")); self.assertFalse(dun_heads.is_opening("Kah Kea\u2014CHICAGO, ILL."))


class Sanitise(unittest.TestCase):
    """dun_pipeline.py --skip-ocr on a made-up task: reader lines that used to break the rows."""

    def test_bad_state_line_and_firm_written_as_town(self):
        import json, subprocess
        R = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / "raw").mkdir(); (d / "crops").mkdir()
            lines = ["T|AKRON|Summit|3 H|||", "F||Able Bros.|Gro|M|4|", "S", "S|Butte|Linder", "T||Rector W. H. & Co.|Whol Eggs||2|E", "F||Zeller A.|Meat|M|4|"]
            (d / "raw" / "x_0300_L_c1_s1.txt").write_text("\n".join(lines), encoding="utf-8")
            (d / "crops" / "x_0300_crops.json").write_text(json.dumps([dict(file="x_0300_L_c1_s1.jpg", side="L", column=1, segment=1)]))
            r = subprocess.run([sys.executable, str(R / "scripts/smallmodel/dun_pipeline.py"), "--crops", str(d / "crops"), "--out", str(d), "--model", "dun",
                                "--edition", "1913-01", "--loc-id", "x", "--state", "OHIO", "--skip-ocr"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            import csv
            rows = list(csv.DictReader(open(d / "rows.csv", newline="", encoding="utf-8")))
            self.assertEqual([x["firm_name"] for x in rows], ["Able Bros.", "Rector W. H. & Co.", "Zeller A."])
            self.assertEqual({x["state"] for x in rows}, {"OHIO"}); self.assertEqual({x["town"] for x in rows}, {"AKRON"})


if __name__ == "__main__":
    unittest.main()
