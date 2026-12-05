"""Sheet and task estimates for sanborn_sheets, 1900-1925, digitized LoC editions only.
Task = one town-edition if sheets <= 12, else blocks of ~10 sheets.
Business-district (BD) option: assumed BD sheets per edition = 1 (<=4 sheets), 2 (5-10), else ceil(15%) (an assumption
to be checked on the key maps; Avoca 1909/1920: 1 of 3 sheets holds the BD)."""
import pandas as pd, numpy as np, re
d = pd.read_csv("data/sanborn/loc_labs_metadata.csv.gz", low_memory=False)
d["sheets"] = d.Notes.fillna("").str.extract(r"(\d+)\s*sheet", flags=re.I)[0].astype(float)
d["year"] = pd.to_numeric(d.Date.astype(str).str[:4], errors="coerce")
p = d[(d.year >= 1900) & (d.year <= 1925) & d.Digitized.astype(bool) & (d.Country_text == "United States")].copy()
p["sheets"] = p.sheets.fillna(p.Number_of_files)
p["tasks_full"] = np.where(p.sheets <= 12, 1, np.ceil(p.sheets / 10))
p["bd_sheets"] = np.where(p.sheets <= 4, 1, np.where(p.sheets <= 10, 2, np.ceil(0.15 * p.sheets)))
p["tasks_bd"] = np.ceil(p.bd_sheets / 10)
# small towns: drop editions of cities with > 100 sheets (big cities; not catchment towns) as an alternative scope
big = p.groupby("Location_full_name").sheets.max() > 100
p["big_city"] = p.Location_full_name.map(big).fillna(False).astype(bool)
rows = []
for name, q in [("Iowa", p[p.State_text == "Iowa"]), ("Pennsylvania", p[p.State_text == "Pennsylvania"]),
                ("Illinois", p[p.State_text == "Illinois"]), ("Indiana", p[p.State_text == "Indiana"]), ("Ohio", p[p.State_text == "Ohio"]),
                ("IA+IL+IN+OH", p[p.State_text.isin(["Iowa", "Illinois", "Indiana", "Ohio"])]), ("National", p)]:
    s = q[~q.big_city]
    rows.append(dict(scope=name, towns=q.Location_full_name.nunique(), editions=len(q), sheets=int(q.sheets.sum()),
        tasks_full=int(q.tasks_full.sum()), editions_excl_big=len(s), sheets_excl_big=int(s.sheets.sum()),
        tasks_full_excl_big=int(s.tasks_full.sum()), bd_sheets_excl_big=int(s.bd_sheets.sum()), tasks_bd_excl_big=len(s),
        median_sheets_per_edition=float(q.sheets.median())))
o = pd.DataFrame(rows); o.to_csv("output/sanborn/coverage/task_estimates_1900_1925.csv", index=False); print(o.to_string())
