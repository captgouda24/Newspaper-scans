"""Follow-ups to 03_geography.py: connectivity within each volume, and whether implausible edges are the book's own
figures (the same mileage printed in another edition) or a one-off reading.

Usage (repo root): python3 output/bluebook_audit/code/04_followups.py data/maps/bluebook_audit"""
import collections, json, sys
import pandas as pd

D = sys.argv[1]
e = pd.read_csv(f"{D}/edges.csv.gz")


def comps(es):
    p = {}

    def f(x):
        p.setdefault(x, x)
        while p[x] != x:
            p[x] = p[p[x]]; x = p[x]
        return x
    for a, b in zip(es.a, es.b):
        p[f(a)] = f(b)
    c = collections.Counter(f(x) for x in list(p)); s = sorted(c.values(), reverse=True)
    return dict(nodes=sum(s), components=len(s), giant_share=round(s[0] / sum(s), 3), comps_ge5=sum(1 for x in s if x >= 5))


g = e[(e.ratio.isna() & e.road_mi.isna()) | e.ratio.between(0.95, 3) | (e.crow_mi < 3)]
v = pd.DataFrame([dict(year=y, archive_id=a, **comps(es)) for (y, a), es in g.groupby(["year", "archive_id"])])
v.to_csv(f"{D}/network_by_volume.csv", index=False)

# ratio by straight-line distance
e2 = e[e.ratio.notna() & (e.crow_mi >= 1)].copy()
e2["crow_bin"] = pd.cut(e2.crow_mi, [1, 3, 5, 8, 15, 30, 1e4]).astype(str)
bins = e2.groupby("crow_bin").ratio.agg(n="size", median="median", lt_0_8=lambda x: (x < 0.8).mean(),
                                        lt_0_95=lambda x: (x < 0.95).mean(), gt_2=lambda x: (x > 2).mean()).round(4)

# implausible edges (3-30 mi straight line): same mileage in another edition?
e3 = e[e.road_mi.notna()].copy()
e3["pair"] = [tuple(sorted(x)) for x in zip(e3.a, e3.b)]
other = {p: q[["year", "route_uid", "road_mi"]].values.tolist() for p, q in e3.groupby("pair")}
bad = e3[e3.crow_mi.between(3, 30) & ((e3.ratio < 0.8) | (e3.ratio > 2.5))].copy()
chk = []
for r in bad.itertuples():
    o = [x for x in other[r.pair] if x[1] != r.route_uid and x[0] != r.year]
    chk.append("no other edition" if not o else
               ("same in another edition" if any(abs(x[2] - r.road_mi) <= 0.3 for x in o) else "differs in other editions"))
bad["cross_edition"] = chk
bad["kind"] = (bad.ratio < 0.8).map({True: "ratio<0.8", False: "ratio>2.5"})
out = dict(network_by_volume_median_giant_share=float(v.giant_share.median()),
           ratio_by_crow_bin=bins.reset_index().to_dict("records"),
           implausible_3_30mi_cross_edition={f"{k[0]} | {k[1]}": int(n) for k, n in bad.groupby(["kind", "cross_edition"]).size().items()})
bad.drop(columns="pair").to_csv(f"{D}/edges_implausible_cross_edition.csv.gz", index=False)
json.dump(out, open(f"{D}/followups_summary.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))

# forward vs reverse route totals (same volume): the book measures each direction separately
R = pd.read_csv(f"{D}/routes.csv.gz")
R = R[(R.replicate == 0) & R.total_mi.notna()]
R["rn"] = R.route.astype(str).str.strip().str.lower()
R["rr"] = R.reverse_route.fillna("").astype(str).str.strip().str.lower()
tot = R.drop_duplicates(["archive_id", "rn"]).set_index(["archive_id", "rn"]).total_mi
fr = R[R.rr != ""]
pairs = [(t, tot.get((a, rr))) for a, rr, t in zip(fr.archive_id, fr.rr, fr.total_mi)]
pairs = [(a, b) for a, b in pairs if b is not None and pd.notna(b)]
d = pd.Series([abs(a - b) / max(a, b) for a, b in pairs])
out2 = dict(routes_with_reverse=int(len(fr)), reverse_found=int(len(pairs)),
            within_1pct=round(float((d <= 0.01).mean()), 4), within_5pct=round(float((d <= 0.05).mean()), 4),
            over_10pct=round(float((d > 0.10).mean()), 4))
out["forward_vs_reverse_totals"] = out2
json.dump(out, open(f"{D}/followups_summary.json", "w"), indent=1, default=str)
print(json.dumps(out2))
