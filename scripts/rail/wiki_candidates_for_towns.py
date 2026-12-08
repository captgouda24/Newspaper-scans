"""List Wikipedia rail sentences for a set of GNIS towns, joined with the Atack bracket, for reading/adjudication.
Usage: python scripts/rail/wiki_candidates_for_towns.py <towns.csv: gnis_id,...> <wiki_us_places_rail.jsonl.gz>
       <town_rail_arrival.csv.gz> <out.jsonl>
Matches the article titled "<GNIS name>, <State>" (and "St." <-> "Saint")."""
import sys, json, gzip, re, pandas as pd
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wiki_rail_years import ST, ARRIVE
towns, wk, tab, outp = sys.argv[1:5]
W = {}
for l in gzip.open(wk, "rt"):
    r = json.loads(l); W[r["title"]] = r
T = pd.read_csv(towns)[["gnis_id"]].merge(pd.read_csv(tab), on="gnis_id")
n = 0
with open(outp, "w") as f:
    for _, t in T.iterrows():
        full = ST[t.state]
        names = [t["name"], re.sub(r"^St\. ", "Saint ", t["name"]), re.sub(r"^Saint ", "St. ", t["name"])]
        a = next((W[f"{x}, {full}"] for x in names if f"{x}, {full}" in W), None)
        rec = dict(gnis_id=int(t.gnis_id), name=t["name"], state=t.state, county=t.county,
                   bracket=[None if pd.isna(t.earliest_year_lower) else int(t.earliest_year_lower),
                            None if pd.isna(t.earliest_year_upper) else int(t.earliest_year_upper)],
                   exact=t.exact, source=t.source,
                   bracket_1km=[t.earliest_year_lower_1km, t.earliest_year_upper_1km],
                   bracket_3km=[t.earliest_year_lower_3km, t.earliest_year_upper_3km],
                   title=a and a["title"], url=a and a["url"], candidates=a["candidates"] if a else [])
        ay = [min(c["years"]) for c in rec["candidates"] if ARRIVE.search(c["quote"])]
        rec["auto_year"] = min(ay) if ay else None
        n += bool(a)
        f.write(json.dumps(rec, default=lambda o: None if pd.isna(o) else (bool(o) if isinstance(o, (bool,)) else float(o))) + "\n")
print("towns", len(T), "with article", n)
