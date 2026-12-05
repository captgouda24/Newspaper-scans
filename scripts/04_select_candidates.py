"""Screen candidate centers from the 5-year bucket issue counts and pick titles for full per-year fetch.
A title is 'dense' in a 5-year bucket if bucket issues >= 5*26. Score = English titles within 150 mi
(excluding the center city's own) dense in all five buckets 1900-1924.
Writes output/coverage/center_screen_5yr.csv and data/raw/candidate_lccns.txt."""
import sys; sys.path.insert(0, "scripts")
import pandas as pd, numpy as np
from common import *

t = load_titles(); c = load_cities()
b = pd.read_csv("data/raw/ca_title_5yr_issues.csv", dtype={"lccn": str})
b = b[b.bucket_start != "total_1895_1930"].astype({"bucket_start": int})
w = b.pivot_table(index="lccn", columns="bucket_start", values="n_issues", aggfunc="sum").reindex(columns=range(1895, 1931, 5)).fillna(0)
t = t.merge(w, left_on="lccn", right_index=True, how="inner")
B = [1900, 1905, 1910, 1915, 1920]
dense = (t[B] >= 130)
t["dense_all"] = dense.all(axis=1); t["dense_n"] = dense.sum(axis=1)
rows = []
for _, r in c.iterrows():
    dist = haversine_mi(r.lat, r.lon, t.lat.values, t.lon.values)
    own = own_city(t, r)
    ring = (dist <= 150) & ~own & t.english.values
    rows.append(dict(center=r.center, state=r.state, pop1910_k=r.pop1910_k,
        ring_dense_all=int((ring & t.dense_all.values).sum()),
        ring_dense_ge3=int((ring & (t.dense_n.values >= 3)).sum()),
        **{f"ring_dense_{y}": int((ring & dense[y].values).sum()) for y in B},
        own_dense_all=int((own & t.dense_all.values).sum()),
        own_daily_like=int((own & (t[B].min(axis=1).values >= 5 * 250)).sum()),
        ring_states=";".join(sorted(set(t.state[ring & (t.dense_n.values >= 1)])))))
s = pd.DataFrame(rows).sort_values(["ring_dense_all", "ring_dense_ge3"], ascending=False)
s.to_csv("output/coverage/center_screen_5yr.csv", index=False)
print(s.head(25).to_string())
# greedy distinct clusters: centers >= 100 mi apart
picked = []
cc = c.set_index("center")
for name in s.center:
    if len(picked) >= int(sys.argv[1] if len(sys.argv) > 1 else 10): break
    if all(haversine_mi(cc.lat[name], cc.lon[name], cc.lat[p], cc.lon[p]) >= 100 for p in picked):
        picked.append(name)
print("picked:", picked)
sel = set()
for p in picked:
    dist = haversine_mi(cc.lat[p], cc.lon[p], t.lat.values, t.lon.values)
    sel |= set(t.lccn[(dist <= 150) & (t.dense_n.values >= 1)])
open("data/raw/candidate_lccns.txt", "w").write("\n".join(sorted(sel)) + "\n")
open("data/raw/candidate_centers.txt", "w").write("\n".join(picked) + "\n")
print(len(sel), "titles for yearly fetch")
