"""Markdown tables for output/coverage/REPORT_1850_1922.md (printed to stdout)."""
import pandas as pd
O = "output/coverage"
S = pd.read_csv(f"{O}/center_summary_1850_1922.csv")
Y = pd.read_csv(f"{O}/center_year_titles_1850_1922.csv")
N = pd.read_csv(f"{O}/national_year_state_1850_1922.csv")
CAND = ["Wilmington, Delaware", "Richmond, Virginia"]
cols = ["center", "ring_min_1870_1922", "ring_mean_1870_1922", "ring_continuous_1870_1922", "ring_continuous_1880_1922",
        "ring_ge80pct_1870_1922", "ring_min_1850_1869", "ring_mean_1850_1869", "holds_ge15_from",
        "daily_years_1870_1922", "own_issues_ge250_years_1870_1922", "own_issues_ge250_from", "daily_years_1850_1869", "ring_pages_1870_1922"]
top = S.sort_values(["ring_min_1870_1922", "ring_mean_1870_1922"], ascending=False).head(12)
withd = S[S.own_issues_ge250_years_1870_1922 >= 40].sort_values(["ring_min_1870_1922", "ring_mean_1870_1922"], ascending=False).head(8)
for name, df in (("Top 12 centers by the weakest year of the 150-mile ring, 1870-1922", top),
                 ("Top 8 centers that also have a digitized center daily (own-city issues >= 250) in >= 40 of the 53 years", withd)):
    d = df[cols].copy()
    for c in ("holds_ge15_from", "own_issues_ge250_from"): d[c] = d[c].astype("Int64")
    print(f"### {name}\n"); print(d.to_markdown(index=False)); print()
w = Y[Y.center.isin(CAND)].pivot(index="year", columns="center", values=["ring_titles_ge26", "own_daily", "own_issues"])
w.columns = [f"{c.split(',')[0]} {v}" for v, c in w.columns]
w = w[[f"{c.split(',')[0]} {v}" for c in CAND for v in ("ring_titles_ge26", "own_daily", "own_issues")]]
print("### Wilmington and Richmond by year\n")
print("ring_titles_ge26 = English titles within 150 mi (excluding the center city) with >= 26 issues; own_daily = center titles with >= 250 issues; own_issues = all issues of center-city titles.\n")
print(w.to_markdown()); print()
n = N.groupby("year")[["n_issues", "n_pages", "n_titles", "n_titles_ge26"]].sum()
dec = n.groupby((n.index // 10) * 10).sum()
dec.index = [f"{d}-{min(d + 9, 1922)}" for d in dec.index]
print("### National totals by decade (all states; titles summed over years)\n"); print(dec.to_markdown()); print()
st = N[(N.year >= 1870)].groupby("state")[["n_issues", "n_pages"]].sum().sort_values("n_issues", ascending=False)
st["share_issues"] = (st.n_issues / st.n_issues.sum()).round(3)
print("### Issues and pages by state, 1870-1922 (top 20)\n"); print(st.head(20).to_markdown()); print()
