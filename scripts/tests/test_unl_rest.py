"""Tier R of the UNL fetch (scripts/nebraska/unl_scrape.py rest_plan): once the monthly sample and weekly fill are done,
every other inventory issue is still fetched (Nebraska issues must never stop flowing), open town-decades first,
student papers last, done issues and out-of-period ones never. No network.

  python3 scripts/tests/test_unl_rest.py
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "nebraska"))
import unl_scrape as S  # noqa: E402


def row(issue, date, town="Plattsmouth", student="0", paper="p1"):
    return dict(issue=issue, lccn=paper, paper=paper, date=date, edition="1", town=town, county="Cass",
                student=student, manifest="m")


def test_rest_plan():
    inv = [row("e1", "1885-01-05", town="Wahoo"), row("o1", "1886-03-02"), row("o0", "1885-02-02"),
           row("d1", "1885-01-01"), row("s1", "1880-01-01", student="1"), row("x1", "1925-01-01"),
           row("p1", "1890-01-01", town="Nowhere")]
    status = {("Cass|Plattsmouth", 1880): {"status": "open"}, ("Cass|Wahoo", 1880): {"status": "empty"}}
    p = S.rest_plan(inv, [], {}, status, {"d1"})
    assert [r["issue"] for _, r in p] == ["o0", "o1", "p1", "e1", "s1"], p
    assert {t for t, _ in p} == {"R"} and all(r["layer"] == "6" for _, r in p)
    print("ok test_rest_plan")


if __name__ == "__main__":
    test_rest_plan()
    print("all passed")
