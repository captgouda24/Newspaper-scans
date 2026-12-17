"""County-week coverage of the market_local readings (notes/coverage_county_weeks.md).

  python3 output/coverage/code/county_weeks.py ISSUE_FACTS.csv.gz
ISSUE_FACTS: output of issue_facts_all.py (queue.issue_facts on every finished issue). An issue is read if its first
reading or an <id>_R re-read is finished; it has a local price if either has a local report with price rows that passes
queue.py's place check. Issues -> paper (lccn) x year -> AHCB county (data/link/paper_county_year.csv.gz).
Week = ISO year-week of the issue date (Monday-Sunday). State = the paper's state (as linked).
Writes output/coverage/county_week_summary.csv (state x decade, plus state totals and the overall total).
"""
import sys, re
import pandas as pd, numpy as np

f = pd.read_csv(sys.argv[1])
f["lccn"] = f.base_id.str.split("_").str[1]
f["date"] = pd.to_datetime(f.base_id.str.split("_").str[2].str[:8], format="%Y%m%d", errors="coerce")
iss = f.groupby(["base_id", "lccn", "date"]).agg(local=("has_local_placed", "max"),
                                                 local_any=("has_local_any", "max")).reset_index()
print("finished issues", len(iss), "with local (placed)", int(iss.local.sum()), "bad dates", iss.date.isna().sum())
iss = iss[iss.date.notna()]
iss["year"] = iss.date.dt.year
iso = iss.date.dt.isocalendar()
iss["week"] = iso.year.astype(str) + "-W" + iso.week.astype(str).str.zfill(2)
L = pd.read_csv("data/link/paper_county_year.csv.gz", dtype={"lccn": str, "county_fips": str})
L = L[L.county_id.notna()]
m = iss.merge(L[["lccn", "year", "county_id", "county_version", "town_state"]], on=["lccn", "year"], how="left")
print("issues linked to a county:", m.county_id.notna().sum(), "of", len(m),
      "| with local:", int(m[m.county_id.notna()].local.sum()), "of", int(m.local.sum()))
unl = m[m.county_id.isna()].groupby("lccn").size().sort_values(ascending=False)
print("unlinked issues by paper (top):", unl.head(10).to_dict())
m = m[m.county_id.notna()].copy()
m["decade"] = (m.year // 10) * 10


def summ(g):
    cw = g.groupby(["county_id", "week"]).local.max()
    cy = g.groupby(["county_id", "year"]).local.max()
    return pd.Series({"issues_read": len(g), "issues_with_local": int(g.local.sum()),
                      "papers_read": g.lccn.nunique(), "papers_with_local": g[g.local == 1].lccn.nunique(),
                      "county_weeks_read": len(cw), "county_weeks_with_local": int(cw.sum()),
                      "county_years_read": len(cy), "county_years_with_local": int(cy.sum()),
                      "counties_read": g.county_id.nunique(), "counties_with_local": g[g.local == 1].county_id.nunique()})


a = m.groupby(["town_state", "decade"]).apply(summ, include_groups=False).reset_index()
b = m.groupby("town_state").apply(summ, include_groups=False).reset_index().assign(decade="all")
c = summ(m).to_frame().T.assign(town_state="all", decade="all")
out = pd.concat([a, b, c])[["town_state", "decade"] + list(c.columns[:-2])]
out = out.rename(columns={"town_state": "state"})
for col in out.columns[2:]:
    out[col] = out[col].astype(int)
out.to_csv("output/coverage/county_week_summary.csv", index=False)
print(out[out.decade == "all"].sort_values("county_weeks_with_local", ascending=False).to_string(index=False))
