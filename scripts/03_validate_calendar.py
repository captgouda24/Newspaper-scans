"""Validate the search-facet counts against (a) the calendar endpoint (issues per title-year) and
(b) issue item JSON (pages per issue = number of entries in resources[*].files).
loc.gov JSON API limit is 20 requests/min (1-hour block if exceeded), so this sleeps 4 s per request.
Writes output/coverage/validation_calendar.csv and output/coverage/validation_pages.csv."""
import requests, time, csv, sys, os, random
import pandas as pd
S = requests.Session(); S.headers["User-Agent"] = "research-coverage-survey/0.1"
sys.path.insert(0, "scripts"); import importlib; fc = importlib.import_module("02_fetch_coverage")
fc.RATE = 0.25

def get(url):
    for k in range(4):
        time.sleep(4)
        try:
            r = S.get(url, timeout=90)
            if r.status_code == 200: return r.json()
            raise RuntimeError(r.status_code)
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(60 * (k + 1))
    return None

def calendar(lccn, year):
    d = get(f"https://www.loc.gov/item/{lccn}/?st=calendar&fo=json&year={year}&at=calendar_data")
    issues = (d or {}).get("calendar_data", {}).get("issue_data", []) or []
    return [i for i in issues if i["date"].startswith(str(year))]

def pages_in_issue(lccn, date):
    d = get(f"https://www.loc.gov/item/{lccn}/{date}/ed-1/?fo=json")
    if not d: return None
    return sum(len(r.get("files", [])) for r in d.get("resources", []))

if __name__ == "__main__":
    os.makedirs("output/coverage", exist_ok=True)
    y = pd.read_csv("data/raw/ca_title_year_issues.csv", dtype={"lccn": str})
    rng = random.Random(7)
    sample = [("sn84026749", 1910)]  # Washington Times (daily); first manual check
    cand = y[(y.year >= 1900) & (y.year <= 1925)]
    for _, r in cand.sample(5, random_state=7).iterrows():
        sample.append((r.lccn, int(r.year)))
    cal_rows, pg_rows = [], []
    for lccn, yr in sample:
        iss = calendar(lccn, yr)
        row = y[(y.lccn == lccn) & (y.year == yr)]
        fi = int(row.n_issues.iloc[0]) if len(row) else None
        ppi = float(row.pages_per_issue_5yr.iloc[0]) if len(row) else None
        cal_rows.append([lccn, yr, len(iss), fi, ppi]); print(cal_rows[-1], file=sys.stderr)
        for i in rng.sample(iss, min(2, len(iss))):
            pg_rows.append([lccn, i["date"], pages_in_issue(lccn, i["date"]), ppi]); print(pg_rows[-1], file=sys.stderr)
    with open("output/coverage/validation_calendar.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["lccn", "year", "calendar_issues", "facet_issues", "facet_pages_per_issue_5yr"]); w.writerows(cal_rows)
    with open("output/coverage/validation_pages.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["lccn", "date", "pages_in_item_json", "facet_pages_per_issue_5yr"]); w.writerows(pg_rows)
