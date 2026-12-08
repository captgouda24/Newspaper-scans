"""Consensus edge set: one row per (town pair, mode) with support across independent sources.
Grades: confirmed = seen in >= 2 distinct sources (different publications or Atack);
        probable  = one source, high-confidence reading (Blue Book and Atack count as high);
        weak      = only low-confidence map readings.
Also: first/last year seen, list of sources, median distance, latest surface.
Usage: python scripts/maps/20_consensus.py data/maps/edges_observed.csv data/maps/edges_consensus.csv"""
import sys, re, numpy as np, pandas as pd
E = pd.read_csv(sys.argv[1]).dropna(subset=["gnis_a", "gnis_b"])
E = E[E.check_flag.fillna("") != "not_adjacent_via_other_route"]
E[["gnis_a", "gnis_b"]] = E[["gnis_a", "gnis_b"]].astype(int)
sw = E.gnis_a > E.gnis_b
E.loc[sw, ["gnis_a", "gnis_b", "town_a", "town_b"]] = E.loc[sw, ["gnis_b", "gnis_a", "town_b", "town_a"]].values
E = E[E.gnis_a != E.gnis_b]
def pub(s):
    s = str(s)
    for k in ("Atack", "Blue Book", "Clason", "AAA", "Rand McNally"):
        if k in s: return k + (" " + m.group(0) if (m := re.search(r"1[89]\d\d", s)) and k != "Atack" else "")
    return s[:30]
E["pub"] = E.source.map(pub); E["family"] = E.pub.str.split().str[0]
E["hi"] = (E.confidence == "high") | E.family.isin(["Atack", "Blue"])
rows = []
for (a, b, mode), g in E.groupby(["gnis_a", "gnis_b", "mode"]):
    pubs = sorted(set(g.pub)); fams = set(g.family)
    grade = "confirmed" if len(pubs) >= 2 else ("probable" if g.hi.any() else "weak")
    sf = g.dropna(subset=["surface"]).sort_values("year")
    rows.append(dict(gnis_a=a, gnis_b=b, town_a=g.town_a.iloc[0], town_b=g.town_b.iloc[0], mode=mode, grade=grade,
                     n_sources=len(pubs), n_families=len(fams), first_year=int(g.year.min()), last_year=int(g.year.max()),
                     distance_mi=round(float(g.distance_mi.median()), 2) if g.distance_mi.notna().any() else None,
                     latest_surface=sf.surface.iloc[-1] if len(sf) else None, sources="; ".join(pubs)))
C = pd.DataFrame(rows); C.to_csv(sys.argv[2], index=False)
print(C.groupby(["mode", "grade"]).size().unstack(fill_value=0))
