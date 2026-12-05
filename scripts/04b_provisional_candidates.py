"""Provisional candidate selection used after the search API rate-limited us mid-screen.
Title 'likely continuous 1900-1925' = screen says dense in all 5-yr buckets 1900-1924 if screened,
else metadata span covers 1900-1925 with >= 26*26 digitized issues. Picks top N distinct centers
(>= 100 mi apart) and writes data/raw/candidate_lccns.txt (titles within 150 mi whose span
overlaps 1900-1925 and with >= 26 issues) and data/raw/candidate_centers.txt."""
import sys, json; sys.path.insert(0, "scripts")
from common import *
N = int(sys.argv[1]) if len(sys.argv) > 1 else 8
t = load_titles(); c = load_cities()
scr = {}
for line in open("data/raw/_ckpt/screen.jsonl"):
    j = json.loads(line); scr[j["key"]] = j["res"] or {}
def dense_all(l):
    b = {int(k[:4]): v for k, v in scr[l].items() if " to " in k}
    return all(b.get(y, 0) >= 130 for y in (1900, 1905, 1910, 1915, 1920))
span = (t.fy <= 1900) & (t.ly >= 1925) & (t.issue_count >= 26 * 26)
t["cand"] = [dense_all(l) if l in scr else s for l, s in zip(t.lccn, span)]
rows = []
for _, r in c.iterrows():
    d = haversine_mi(r.lat, r.lon, t.lat.values, t.lon.values); own = own_city(t, r)
    ring = (d <= 150) & ~own & t.english.values
    rows.append((r.center, int((ring & t.cand.values).sum()), r.lat, r.lon))
rows.sort(key=lambda x: -x[1])
picked = []
for name, n, la, lo in rows:
    if len(picked) >= N: break
    if all(haversine_mi(la, lo, p[2], p[3]) >= 100 for p in picked): picked.append((name, n, la, lo))
rel = (t.fy <= 1925) & (t.ly >= 1900) & (t.issue_count >= 26)
sel = set()
for name, n, la, lo in picked:
    d = haversine_mi(la, lo, t.lat.values, t.lon.values)
    s = set(t.lccn[(d <= 150) & rel]); print(name, n, len(s)); sel |= s
open("data/raw/candidate_lccns.txt", "w").write("\n".join(sorted(sel)) + "\n")
open("data/raw/candidate_centers.txt", "w").write("\n".join(p[0] for p in picked) + "\n")
print(len(sel), "titles")
