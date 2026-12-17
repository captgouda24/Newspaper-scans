import sys, pandas as pd
d = pd.read_csv(sys.argv[1]); out = open(sys.argv[2], "w")
f = lambda r: f"{100*r.coef:+.2f} ({100*r.se:.2f})"
out.write("Generated from results.csv (dataset 2026-12-16+main.0608525c4b+queue.683e5c8bda). coef x100 = % per 100 rail miles.\n\n### pooled\n")
out.write("| spec | sample | term | coef ×100 (SE) | N | towns | clusters | R² | within R² |\n|---|---|---|---|---|---|---|---|---|\n")
for _, r in d[d["product"] == "pooled"].iterrows():
    out.write(f"| {r.spec} | {r['sample']} | {r.term} | {f(r)} | {r.N:,} | {r.towns} | {r.clusters} | {r.r2:.3f} | {r.r2_within:.3f} |\n")
for s in d["sample"].unique():
    x = d[(d["sample"] == s) & ~d["product"].isin(["pooled", "export", "local"]) & ~d.spec.str.contains("dec") & ~d.spec.str.startswith("f_")]
    if x.empty: continue
    out.write(f"\n### by product, {s}\n| spec | product | term | coef ×100 (SE) | N | towns |\n|---|---|---|---|---|---|\n")
    for _, r in x.iterrows():
        out.write(f"| {r.spec} | {r['product']} | {r.term} | {f(r)} | {r.N:,} | {r.towns} |\n")
x = d[d.spec.str.startswith("a_lin_dec")]
out.write("\n### decade log gradients (coef x100, SE) [N; towns], a_lin\n")
t = x.assign(dec=x.spec.str[-4:], cell=x.apply(lambda r: f"{f(r)} [{r.N:,}; {r.towns}]", axis=1))
for s in t["sample"].unique():
    out.write(f"\n{s}\n\n" + t[t["sample"] == s].pivot_table(index="product", columns="dec", values="cell", aggfunc="first").to_markdown() + "\n")
x = d[d.spec.str.startswith("f_dollar_gap")]
out.write("\n### dollar gap -> cents per ton-mile (raw coefficients)\n| spec | sample | product | term | coef (SE) | N | towns |\n|---|---|---|---|---|---|---|\n")
for _, r in x.iterrows():
    out.write(f"| {r.spec} | {r['sample']} | {r['product']} | {r.term} | {r.coef:+.4f} ({r.se:.4f}) | {r.N:,} | {r.towns} |\n")
