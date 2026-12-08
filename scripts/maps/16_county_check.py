"""County-level sanity check of route-guide surface against OPR county road statistics.
For each PA county, share of Blue Book route-miles (edges assigned to the county of their first town) whose
surface class is improved (macadam_gravel or better) vs the OPR 1909 percent of all public-road miles improved.
These measure different things (main touring routes vs all roads; 1920 vs 1909), so only the cross-county
ordering is compared (Spearman rank correlation), with counties having >= 15 route-miles.
Usage: python scripts/maps/16_county_check.py <bb_edges.csv> <gazetteer.csv> <opr.csv> <out.csv>"""
import sys, pandas as pd
E = pd.read_csv(sys.argv[1]); G = pd.read_csv(sys.argv[2]).drop_duplicates("gnis_id").set_index("gnis_id"); O = pd.read_csv(sys.argv[3])
E = E[E.adjacent & E.gnis_a.notna() & E.surface.notna()].copy()
E["county"] = E.gnis_a.astype(int).map(G.county); E["state"] = E.gnis_a.astype(int).map(G.state)
E = E[E.state == "PA"]; E["improved"] = E.surface.isin(["concrete", "hard_surfaced", "macadam_gravel"])
C = E.groupby("county").apply(lambda g: pd.Series(dict(route_mi=g.road_mi.sum(), improved_mi=g.road_mi[g.improved].sum()))).reset_index()
C["bb_share_improved"] = (C.improved_mi / C.route_mi).round(3)
O["county"] = O.county.replace({"Centre": "Centre"})
M = C.merge(O[["county", "pct_improved", "total_mi"]], on="county", how="left")
M.to_csv(sys.argv[4], index=False)
m = M[M.route_mi >= 15].dropna(subset=["pct_improved"])
print(m.sort_values("pct_improved").to_string(index=False))
print("counties:", len(m), " Spearman rho:", round(m.bb_share_improved.corr(m.pct_improved, method="spearman"), 2))
