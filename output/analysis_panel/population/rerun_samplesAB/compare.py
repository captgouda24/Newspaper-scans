import sys, pandas as pd, numpy as np
old = pd.read_csv("/home/user/Newspaper-scans/output/analysis_panel/population/results.csv")
A = pd.read_csv("out_A/results.csv"); B = pd.read_csv("out_B/results.csv")
k = ["table", "spec", "term", "note"]
for x in (old, A, B):
    x["note"] = x["note"].fillna("")
cols = ["est", "se", "p", "n", "papers", "counties"]
m = (old[k + cols].rename(columns={c: c + "_old" for c in cols})
     .merge(A[k + cols].rename(columns={c: c + "_A" for c in cols}), on=k, how="outer")
     .merge(B[k + cols].rename(columns={c: c + "_B" for c in cols}), on=k, how="outer"))
m.to_csv("results_compare.csv", index=False)
def f(r, s):
    if pd.isna(r.get("est_" + s)): return "–"
    return f"{r['est_'+s]:.3f} ({r['se_'+s]:.3f}) N={int(r['n_'+s]):,} p={int(r['papers_'+s])} c={int(r['counties_'+s])}"
def show(mask, title):
    print(f"\n### {title}\n\n| table | spec | term | note | old | A new default | B labelled only |\n|---|---|---|---|---|---|---|")
    for _, r in m[mask].iterrows():
        print(f"| {r.table} | `{r.spec}` | {r.term} | {r.note} | {f(r,'old')} | {f(r,'A')} | {f(r,'B')} |")
show(m.term.isin(["lcpop", "lcpop_x_local", "lcpop_x_unl", "lcpop_x_local_x_unl", "ltpop", "ltpop_x_local", "lcpop_census"]), "all population terms")
