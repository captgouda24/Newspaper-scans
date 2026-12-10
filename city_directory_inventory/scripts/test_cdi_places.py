#!/usr/bin/env python3
"""Small test of cdi_places.normalize on a fixture place list (run: python3 test_cdi_places.py)."""
import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdi_places as P  # noqa: E402

FIX = [
    # state, place, county, pops 1880..1930, inc, variants
    ("MN", "Duluth", "St. Louis", 838, 33115, 52969, 78466, 98917, 101463, "Y", "West Duluth|Lakeside|New Duluth"),
    ("MN", "West Duluth", "St. Louis", "", 1500, "", "", "", "", "Y", ""),
    ("MN", "St. Paul", "Ramsey", 41473, 133156, 163065, 214744, 234698, 271606, "Y", ""),
    ("IA", "Fort Dodge", "Webster", 3586, 4871, 12162, 15543, 19347, 21895, "Y", ""),
    ("KS", "Kansas City", "Wyandotte", "", 38316, 51418, 82331, 101177, 121857, "Y", "Wyandotte|Armourdale|Argentine"),
    ("KS", "Argentine", "Wyandotte", "", 4732, 5878, "", "", "", "Y", ""),
    ("IN", "Gas City", "Grant", "", "", 3622, 3224, 2870, 3087, "Y", ""),
    ("IN", "Michigan City", "La Porte", 7366, 10776, 14850, 19027, 19457, 26735, "Y", ""),
    ("MI", "Sault Ste. Marie", "Chippewa", 1947, 5760, 10538, 12615, 12096, 13755, "Y", "Sault de Ste. Marie"),
    ("OH", "Cleveland", "Cuyahoga", 160146, 261353, 381768, 560663, 796841, 900429, "Y", "Ohio City|Brooklyn"),
    ("OH", "Mount Vernon", "Knox", 5249, 6027, 6633, 9087, 9237, 9370, "Y", ""),
]
COLS = ["state", "place", "county", "pop_1880", "pop_1890", "pop_1900", "pop_1910", "pop_1920", "pop_1930",
        "incorporated_flag", "variants", "notes"]

CASES = [
    (("MN", "West Duluth and vicinity"), ("West Duluth", "St. Louis", "high")),
    (("MN", "Saint Paul"), ("St. Paul", "Ramsey", "high")),
    (("MN", "St. Paul City Directory 1895"), ("St. Paul", "Ramsey", "high")),
    (("IA", "Ft. Dodge"), ("Fort Dodge", "Webster", "high")),
    (("IA", "Fort Dodge City"), ("Fort Dodge", "Webster", "medium")),
    (("KS", "Wyandotte"), ("Kansas City", "Wyandotte", "medium")),
    (("KS", "Kansas City, Kan."), ("Kansas City", "Wyandotte", "high")),
    (("KS", "Argentine"), ("Argentine", "Wyandotte", "high")),
    (("IN", "Gas City"), ("Gas City", "Grant", "high")),
    (("IN", "Michigan City and suburbs"), ("Michigan City", "La Porte", "high")),
    (("MI", "Sault de Ste. Marie"), ("Sault Ste. Marie", "Chippewa", "medium")),
    (("MI", "Sault Sainte Marie"), ("Sault Ste. Marie", "Chippewa", "high")),
    (("OH", "Mt. Vernon"), ("Mount Vernon", "Knox", "high")),
    (("OH", "Cuyahoga County"), ("", "Cuyahoga", "high")),
    (("OH", "Ohio City"), ("Cleveland", "Cuyahoga", "medium")),
    (("OH", "Clevland"), ("Cleveland", "Cuyahoga", "low")),
    (("OH", "Nowhere Junction"), ("Nowhere Junction", "", "")),
]


def main():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "places.csv")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(COLS)
            for r in FIX:
                w.writerow(list(r) + [""])
        bad = 0
        for (st, raw), want in CASES:
            got = P.normalize(st, raw, path=path)
            ok = got == want
            bad += not ok
            print("ok  " if ok else "FAIL", st, repr(raw), "->", got, "" if ok else f"(want {want})")
        assert P.key("Saint Joseph") == P.key("St. Joseph") == P.key("St Joseph")
        assert P.key("Ft. Wayne") == P.key("Fort Wayne")
        print("failures:", bad)
        return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
