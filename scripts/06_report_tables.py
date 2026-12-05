"""Print markdown tables for output/coverage/REPORT.md from the coverage CSVs."""
import pandas as pd
O = "output/coverage"
S = pd.read_csv(f"{O}/center_summary.csv")
Y = pd.read_csv(f"{O}/center_year_titles.csv")
TOP = ["Wilmington, Delaware", "Richmond, Virginia", "Charlotte, North Carolina", "Harrisburg, Pennsylvania"]
cols = ["center", "ring_min_per_year", "ring_mean_per_year", "ring_max_per_year", "ring_continuous_1900_1925",
        "ring_continuous_1900_1922", "best20_n", "best20_start", "best15_n", "own_daily_years_1900_1922",
        "own_daily_years", "pages_all_english_in_radius", "pages_all_english_in_radius_1900_1922", "states_dense"]
c = S[S.complete][cols].copy()
c["best20_start"] = c.best20_start.astype("Int64")
print("### Centers with complete per-year data\n"); print(c.to_markdown(index=False)); print()
w = Y[Y.center.isin(TOP)].pivot(index="year", columns="center", values="ring_titles_ge26")[TOP]
o = Y[Y.center.isin(TOP)].pivot(index="year", columns="center", values="own_daily")[TOP]
o.columns = [x.split(",")[0] + " center dailies" for x in o.columns]
print("### English titles within 150 mi (excl. center city) with >= 26 issues, by year\n")
print(pd.concat([w, o], axis=1).to_markdown()); print()
