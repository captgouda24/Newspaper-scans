"""150-mile ring screen for 1850-1922 from the full title-year table (scripts/02b + 02c).

Same logic as scripts/04-06 (English titles within 150 mi of a 1910 city of 25k-250k, excluding the
center city's own papers; a title 'counts' in a year with >= 26 digitized issues; a center daily is
an own-city title with >= 250 issues in the year), now with exact per-year counts for every title.

Outputs (output/coverage/):
  center_summary_1850_1922.csv     one row per center
  center_year_titles_1850_1922.csv center x year: ring_titles_ge26, own_titles_ge26, own_daily, ring_pages
  region_titles_1850_1922_{center}.csv  title lists for the reported centers
"""
import sys, os; sys.path.insert(0, "scripts")
import pandas as pd, numpy as np
from common import haversine_mi, load_titles, load_cities, own_city

OUT = "output/coverage"; R, MIN_ISS, DAILY = 150, 26, 250
YEARS = list(range(1850, 1923)); IX = {y: i for i, y in enumerate(YEARS)}
t = load_titles(); c = load_cities()
y = pd.read_csv("data/raw/ca_title_year_issues_1850_1922.csv", dtype={"lccn": str})
iss = y.pivot_table(index="lccn", columns="year", values="n_issues", aggfunc="sum").reindex(columns=YEARS).fillna(0)
pg = y.pivot_table(index="lccn", columns="year", values="n_pages", aggfunc="sum").reindex(columns=YEARS).fillna(0)
tt = t.set_index("lccn").reindex(iss.index)
ok = tt.lat.notna().values
dm = (iss.values >= MIN_ISS); dly = iss.values >= DAILY
SOUTH = {"Virginia", "North Carolina", "South Carolina", "Georgia", "Florida", "Alabama", "Mississippi",
         "Louisiana", "Texas", "Arkansas", "Tennessee"}

def cols(a, b): return slice(IX[a], IX[b] + 1)

def earliest_run(v, k):
    """Earliest start year S such that v >= k in every year S..1922 (None if 1922 itself fails)."""
    s = None
    for yr in reversed(YEARS):
        if v[IX[yr]] >= k: s = yr
        else: break
    return s

rows, yrows = [], []
for _, r in c.iterrows():
    d = np.where(ok, haversine_mi(r.lat, r.lon, tt.lat.fillna(0).values, tt.lon.fillna(0).values), 1e9)
    own = own_city(tt.reset_index().fillna({"city": "", "lat": 0, "lon": 0}), r) & ok
    inr = d <= R
    ring = inr & ~own & tt.english.fillna(False).values.astype(bool)
    per = dm[ring].sum(axis=0); od = dly[own].sum(axis=0) if own.any() else np.zeros(len(YEARS))
    oi = iss.values[own].sum(axis=0) if own.any() else np.zeros(len(YEARS))  # all own-city issues (catches title changes mid-year)
    for yr in YEARS:
        j = IX[yr]
        yrows.append(dict(center=r.center, year=yr, ring_titles_ge26=int(per[j]), own_titles_ge26=int(dm[own, j].sum()),
                          own_daily=int(od[j]), own_issues=int(oi[j]), ring_pages=int(pg.values[inr & ok, j].sum())))
    row = dict(center=r.center, state=r.state, pop1910_k=r.pop1910_k)
    for a in (1850, 1860, 1870, 1880):
        row[f"ring_continuous_{a}_1922"] = int((ring & dm[:, cols(a, 1922)].all(axis=1)).sum())
    row["ring_ge80pct_1870_1922"] = int((ring & (dm[:, cols(1870, 1922)].mean(axis=1) >= 0.8)).sum())
    for a, b in ((1850, 1869), (1870, 1922), (1880, 1922)):
        row[f"ring_min_{a}_{b}"] = int(per[cols(a, b)].min()); row[f"ring_mean_{a}_{b}"] = round(float(per[cols(a, b)].mean()), 1)
    for k in (5, 10, 15):
        row[f"holds_ge{k}_from"] = earliest_run(per, k)
    row["daily_years_1870_1922"] = int((od[cols(1870, 1922)] > 0).sum())
    row["daily_years_1850_1869"] = int((od[cols(1850, 1869)] > 0).sum())
    row["daily_from"] = earliest_run(od, 1)
    row["own_issues_ge250_years_1870_1922"] = int((oi[cols(1870, 1922)] >= DAILY).sum())
    row["own_issues_ge250_from"] = earliest_run(oi, DAILY)
    row["first_daily_year"] = next((yr for yr in YEARS if od[IX[yr]] > 0), None)
    row["ring_titles_1858_1866"] = "/".join(str(int(per[IX[yr]])) for yr in range(1858, 1867))
    row["own_daily_1858_1866"] = "/".join(str(int(od[IX[yr]])) for yr in range(1858, 1867))
    row["ring_pages_1870_1922"] = int(pg.values[inr & ok][:, cols(1870, 1922)].sum())
    row["ring_pages_1850_1922"] = int(pg.values[inr & ok].sum())
    row["south"] = r.state in SOUTH
    row["own_daily_titles"] = "; ".join(tt.title[own & dly[:, cols(1870, 1922)].any(axis=1)].str.slice(0, 50))
    rows.append(row)
S = pd.DataFrame(rows).sort_values(["ring_min_1870_1922", "ring_continuous_1870_1922"], ascending=False)
S.to_csv(f"{OUT}/center_summary_1850_1922.csv", index=False)
pd.DataFrame(yrows).to_csv(f"{OUT}/center_year_titles_1850_1922.csv", index=False)

# title lists for the two candidates + leaders with a daily
lead = list(S[S.daily_years_1870_1922 >= 40].center[:6])
for name in dict.fromkeys(["Wilmington, Delaware", "Richmond, Virginia"] + lead):
    r = c[c.center == name].iloc[0]
    d = np.where(ok, haversine_mi(r.lat, r.lon, tt.lat.fillna(0).values, tt.lon.fillna(0).values), 1e9)
    own = own_city(tt.reset_index().fillna({"city": "", "lat": 0, "lon": 0}), r) & ok
    m = d <= R
    L = tt[m][["title", "state", "city", "language"]].copy()
    L["dist_mi"] = d[m].round(0); L["own_city"] = own[m]
    L["years_ge26_1870_1922"] = dm[m][:, cols(1870, 1922)].sum(axis=1)
    L["years_ge26_1850_1869"] = dm[m][:, cols(1850, 1869)].sum(axis=1)
    yrs = np.array(YEARS)
    L["first_year_ge26"] = [yrs[x].min() if x.any() else None for x in dm[m]]
    L["last_year_ge26"] = [yrs[x].max() if x.any() else None for x in dm[m]]
    L["issues_1850_1922"] = iss.values[m].sum(axis=1).astype(int); L["pages_1850_1922"] = pg.values[m].sum(axis=1).astype(int)
    L = L[L.issues_1850_1922 > 0].sort_values(["own_city", "years_ge26_1870_1922"], ascending=False)
    L.to_csv(f"{OUT}/region_titles_1850_1922_{name.split(',')[0].replace(' ', '_').replace('.', '')}_{r.state.replace(' ', '_')}.csv")
show = ["center", "ring_min_1870_1922", "ring_mean_1870_1922", "ring_continuous_1870_1922", "ring_continuous_1880_1922",
        "holds_ge5_from", "holds_ge10_from", "daily_years_1870_1922", "daily_from"]
print(S[show].head(20).to_string(index=False))
