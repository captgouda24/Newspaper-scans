"""Validate search-facet counts against (a) the calendar endpoint (issues per title-year) and
(b) issue item JSON (pages per issue). Writes output/coverage/validation_calendar.csv and
output/coverage/validation_pages.csv.
Usage: python3 -I scripts/03_validate_calendar.py  (needs data/raw/ca_title_year_issues.csv or uses a fixed sample)
"""
import requests, time, csv, sys, os, random
S = requests.Session(); S.headers["User-Agent"] = "research-coverage-survey/0.1"
sys.path.insert(0, "scripts"); import importlib; fc = importlib.import_module("02_fetch_coverage")

def get(url):
    for k in range(6):
        try:
            r = S.get(url, timeout=90)
            if r.status_code == 200: return r.json()
            raise RuntimeError(r.status_code)
        except Exception as e:
            time.sleep(5 * 2 ** k)
    return None

def calendar(lccn, year):
    d = get(f"https://www.loc.gov/item/{lccn}/?st=calendar&fo=json&year={year}&at=calendar_data")
    issues = (d or {}).get("calendar_data", {}).get("issue_data", []) or []
    return [i for i in issues if i["date"].startswith(str(year))]

def pages_in_issue(lccn, date):
    d = get(f"https://www.loc.gov/item/{lccn}/{date}/ed-1/?fo=json")
    if not d: return None
    return sum(len(r.get("files", [])) for r in d.get("resources", []))

SAMPLE = [("sn84026749", 1910), ("sn84028490", 1905), ("sn83045462", 1915), ("sn86063381", 1910), ("sn84026824", 1912), ("sn86063034", 1898)]
if __name__ == "__main__":
    os.makedirs("output/coverage", exist_ok=True)
    sample = SAMPLE + [tuple(x.split(",")) for x in sys.argv[1:]]
    cal_rows, pg_rows = [], []
    for lccn, y in sample:
        y = int(y)
        a = y // 10 * 10; b = min(a + 9, 1930)
        if y < 1900: a, b = 1895, 1899
        fi = fc.dates_facet(lccn, a, b, "issue") or {}; fp = fc.dates_facet(lccn, a, b, "page") or {}
        iss = calendar(lccn, y)
        cal_rows.append([lccn, y, len(iss), fi.get(str(y), 0), fp.get(str(y), 0)])
        print(cal_rows[-1], file=sys.stderr)
        for i in random.Random(1).sample(iss, min(3, len(iss))):
            pg_rows.append([lccn, i["date"], pages_in_issue(lccn, i["date"])])
            print(pg_rows[-1], file=sys.stderr)
        time.sleep(1)
    with open("output/coverage/validation_calendar.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["lccn", "year", "calendar_issues", "facet_issues", "facet_pages"]); w.writerows(cal_rows)
    with open("output/coverage/validation_pages.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["lccn", "date", "pages_in_item_json"]); w.writerows(pg_rows)
