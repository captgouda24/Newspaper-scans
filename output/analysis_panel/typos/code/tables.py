"""Tables for summary.md (printed as markdown)."""
import json, re
import numpy as np, pandas as pd

S = "/tmp/claude-0/s/621309755768/scratchpad"
O = f"{S}/typos"
def md(df):
    df = df.reset_index() if not isinstance(df.index, pd.RangeIndex) else df
    cols = [str(c) for c in df.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join("" if (isinstance(x, float) and x != x) else str(x) for x in r) + " |")
    return "\n".join(out)
P = pd.read_csv(f"{O}/pairs.csv.gz", low_memory=False)
P["keyed"] = P["match"] != "4_fuzzy"
ORDER = ["identical", "format", "qmark", "fraction", "one_digit_sub", "two_digit_sub", "one_char_indel",
         "range_partial", "more"]
print("## A")
nF, nC = 40044, 45655
print(f"pairs {len(P)}; keyed {P.keyed.sum()}; fuzzy {(~P.keyed).sum()}; first rows {nF}; check rows {nC}")
print(P["match"].value_counts().to_string())
K = P[P.keyed]
def rates(df, by):
    t = pd.crosstab(df[by], df.cls).reindex(columns=ORDER, fill_value=0)
    n = t.sum(axis=1)
    o = (t.div(n, axis=0) * 100).round(2)
    o.insert(0, "pairs", n)
    o["digit_disagree(1-2 digit sub+indel)"] = ((t.one_digit_sub + t.two_digit_sub + t.one_char_indel) / n * 100).round(2)
    o["implied_e_one_digit(%)"] = (t.one_digit_sub / n / 2 * 100).round(2)
    return o
K = K.assign(all="all")
print(md(rates(K, "all")))
print(md(rates(P.assign(all="all incl fuzzy"), "all")))
print(md(rates(K, "decade")))
print(md(rates(K, "group_f")))
print(md(rates(K, "first_model")))
print(md(rates(K, "check_kind")))
K["band"] = K.in_band_f.map({True: "in band", False: "out of band"}).fillna("no ref/product")
print(md(rates(K, "band")))
cc = K[K.first_model == "Claude"]
print("Claude-first only:"); print(md(rates(cc, "all")))
# size of disagreements
dis = K[~K.cls.isin(["identical", "format"]) & K.dlog.notna()]
a = dis.dlog.abs()
print("disagreements with both values:", len(dis), "median |dlog|", round(a.median(), 3),
      ">10%", round((a > np.log(1.1)).mean(), 3), ">25%", round((a > np.log(1.25)).mean(), 3),
      "quantiles", a.quantile([.25, .5, .75, .9]).round(3).to_dict())
for c in ["one_digit_sub", "fraction", "more", "two_digit_sub", "range_partial"]:
    x = K[(K.cls == c) & K.dlog.notna()].dlog.abs()
    print(c, len(x), "median", round(x.median(), 3), ">10%", round((x > np.log(1.1)).mean(), 3), ">25%",
          round((x > np.log(1.25)).mean(), 3), ">factor 2", round((x > np.log(2)).mean(), 3))
od = K[K.cls == "one_digit_sub"]
print("one-digit subs where one side bracketed [ ]:", round(od.bracket.mean(), 3),
      "in band (first):", od.in_band_f.value_counts(dropna=False).to_dict())
od_ib = od[od.in_band_f == True]
print("one-digit subs with first in band, |dlog|>10%:", int((od_ib.dlog.abs() > np.log(1.1)).sum()), "of", len(od_ib))
# per-row typo rate in in-band, keyed pairs among Claude/Claude
x = K[(K.in_band_f == True)]
print("in-band keyed pairs:", len(x), "one-digit sub share", round((x.cls == "one_digit_sub").mean() * 100, 2),
      "any digit-level disagreement (sub/indel/2sub/more) with |dlog|>10%:",
      round(((~x.cls.isin(["identical", "format", "qmark"])) & (x.dlog.abs() > np.log(1.1))).mean() * 100, 2))
P.sample(0)

print("## B")
B = pd.read_csv(f"{O}/spike_flags.csv.gz", low_memory=False)
E = B[B.eligible]
print("quotes with value", len(B), "eligible", len(E), "spike20", int(E.spike20.sum()),
      round(E.spike20.mean() * 100, 2), "% ; spike10", int(E.spike10.sum()), round(E.spike10.mean() * 100, 2), "%")
t = E.groupby("decade").agg(eligible=("spike20", "size"), spike20_pct=("spike20", "mean"), spike10_pct=("spike10", "mean"))
t[["spike20_pct", "spike10_pct"]] *= 100
print(md(t.round(2)))
t = E.groupby("product").agg(eligible=("spike20", "size"), spike20_pct=("spike20", "mean"), spike10_pct=("spike10", "mean"))
t[["spike20_pct", "spike10_pct"]] *= 100
print(md(t[t.eligible >= 1500].sort_values("eligible", ascending=False).round(2).head(20)))
# spike vs check agreement
m = E.merge(P[["task_id_f", "page_seq_f", "report_f", "row_f", "cls", "keyed", "price_text_c"]],
            left_on=["task_id", "page_seq", "report", "row"], right_on=["task_id_f", "page_seq_f", "report_f", "row_f"])
m = m[m.keyed]
m["agree"] = np.where(m.cls.isin(["identical", "format"]), "check agrees", np.where(m.cls == "qmark", "one has ?",
                      "check disagrees on digits"))
t = m.groupby("agree").agg(n=("spike20", "size"), spike20=("spike20", "sum"), spike10=("spike10", "sum"))
t["spike20_pct"] = (t.spike20 / t.n * 100).round(2); t["spike10_pct"] = (t.spike10 / t.n * 100).round(2)
print(md(t))
t = m.groupby("cls").agg(n=("spike20", "size"), spike20=("spike20", "sum"))
t["pct"] = (t.spike20 / t.n * 100).round(2); print(md(t))
sp = m[m.spike20]
print("spikes in double-read rows", len(sp), "of which check disagrees on digits", (sp.agree == "check disagrees on digits").sum())
m.loc[m.spike20, ["issue", "date", "commodity_text", "grade_text", "price_text", "price_text_c", "cls", "val", "lp", "ln"]].to_csv(
    f"{O}/spikes_with_check.csv", index=False)

print("## D1")
L = pd.read_csv(f"{O}/leading_zero_flags.csv", low_memory=False)
print("tokens", len(L), "rows", L.rid.nunique(), "papers", L.lccn.nunique())
print(L.verdict.value_counts().to_string())
t = pd.crosstab(L.decade, L.verdict); print(md(t))
t = pd.crosstab(L["product"], L.verdict); t["n"] = t.sum(axis=1); print(md(t.sort_values("n", ascending=False).head(15)))
for tn in ["nb", "issue", "band"]:
    h = L[L["has_" + tn]]
    print(tn, len(h), "printed fits", round(h["print_fits_" + tn].mean() * 100, 1), "swap fits",
          round(h["swap_fits_" + tn].mean() * 100, 1), "swap fits & printed not", int(((h["swap_fits_" + tn] == 1) & (h["print_fits_" + tn] == 0)).sum()))
top = L.groupby("paper").size().sort_values(ascending=False)
print("share of tokens in top 10 papers", round(top.head(10).sum() / len(L), 3))

print("## D2/D3")
SP = pd.read_csv(f"{O}/spike_alternatives.csv", low_memory=False)
kinds = ["transposition", "sub_69", "sub_38", "sub_17", "doubled_digit", "dropped_digit", "any_one_digit"]
rows = []
for k in kinds:
    hit = SP[f"hit_{k}"].notna()
    tried = SP[f"n_{k}"].fillna(0)
    rows.append(dict(kind=k, spikes_explained=int(hit.sum()), pct_of_spikes=round(hit.mean() * 100, 1),
                     alternatives_tried=int(tried.sum()),
                     hits_per_100_alternatives=round(hit.sum() / tried.sum() * 100, 2) if tried.sum() else np.nan))
print(md(pd.DataFrame(rows).set_index("kind")))
print("spikes", len(SP), "in band", int(SP.in_band.sum()))
spec = SP[["hit_transposition", "hit_sub_69", "hit_sub_38", "hit_sub_17", "hit_doubled_digit", "hit_dropped_digit"]].notna().any(axis=1)
print("explained by a named compositor error:", int(spec.sum()), round(spec.mean() * 100, 1), "%")
# share of B's spike20 explained by transposition
Bm = E[E.spike20].merge(SP, on=["task_id", "page_seq", "report", "row"], how="left", suffixes=("", "_d"))
print("B spikes", len(Bm), "transposition explains", int(Bm.hit_transposition.notna().sum()),
      round(Bm.hit_transposition.notna().mean() * 100, 1), "%; any named", int(Bm[[c for c in Bm if c.startswith('hit_') and c != 'hit_any_one_digit']].notna().any(axis=1).sum()))

print("## D4")
X = pd.read_csv(f"{O}/crosspaper_pairs.csv")
print("same-date cells", len(X)); print(X.cls.value_counts().to_string())
R = pd.read_csv(f"{O}/reprint_row_pairs.csv")
R["gap"] = (pd.to_datetime(R.date_b) - pd.to_datetime(R.date_a)).dt.days.abs()
T = R[(R.gap <= 3) & (R.share_same >= 0.8)]
print("tight reprints (<=3 days, >=80% same):", len(T), "rows", T[["issue_a", "issue_b"]].drop_duplicates().shape[0], "issue pairs")
print(T.cls.value_counts().to_string())
print(T[~T.cls.isin(["identical", "format"])][["place", "date_a", "date_b", "paper_a", "paper_b", "commodity", "grade",
                                                "text_a", "text_b", "check_a", "check_b", "cls"]].pipe(md))
