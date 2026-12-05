"""Compare the same mode between two map editions on their common footprint (pairs whose two towns are both
named on both maps' edge lists). Reports pairs in both, only in the earlier, only in the later.
Only-later/only-earlier pairs are candidate openings/closings, but also include reading misses (recall ~60%),
so they are leads for checking, not findings.
Usage: python scripts/maps/18_compare_map_years.py <edges_observed.csv> <mode> <source_substr_early> <source_substr_late> <out.csv>"""
import sys, pandas as pd
E = pd.read_csv(sys.argv[1]).dropna(subset=["gnis_a", "gnis_b"]); mode, s0, s1, out = sys.argv[2:6]
E = E[E["mode"] == mode]; E["k"] = [tuple(sorted((int(a), int(b)))) for a, b in zip(E.gnis_a, E.gnis_b)]
A = E[E.source.str.contains(s0, regex=False)]; B = E[E.source.str.contains(s1, regex=False)]
nodes = (set(A.gnis_a.astype(int)) | set(A.gnis_b.astype(int))) & (set(B.gnis_a.astype(int)) | set(B.gnis_b.astype(int)))
ka = {k for k in A.k if k[0] in nodes and k[1] in nodes}; kb = {k for k in B.k if k[0] in nodes and k[1] in nodes}
hi = lambda D: {k for k, c in zip(D.k, D.confidence) if c == "high"}
names = dict(zip(E.k, E.town_a + " - " + E.town_b))
R = pd.DataFrame([dict(pair=names[k], in_early=k in ka, in_late=k in kb, early_high=k in hi(A), late_high=k in hi(B)) for k in sorted(ka | kb)])
R.to_csv(out, index=False)
print(f"{mode}: common towns {len(nodes)}; pairs early {len(ka)}, late {len(kb)}, both {len(ka & kb)}; "
      f"only early {len(ka - kb)} (high in early: {len((ka - kb) & hi(A))}); only late {len(kb - ka)} (high in late: {len((kb - ka) & hi(B))})")
