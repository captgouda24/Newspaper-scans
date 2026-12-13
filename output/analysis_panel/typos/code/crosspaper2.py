"""D4b: reprinted reports. Pairs of issues from different papers, same market place, dates within 10 days, whose
rows (matched by label + occurrence) agree on >= 70% of price texts (digits): the same report set twice. Within such
pairs every price disagreement is a printer or reader error."""
import re, sys, itertools
import numpy as np, pandas as pd
sys.path.insert(0, "/tmp/claude-0/s/621309755768/scratchpad/typos")
from crosspaper_lib import toks, classify  # noqa: E402

S = "/tmp/claude-0/s/621309755768/scratchpad"
OUT = f"{S}/typos"
r = pd.read_parquet(f"{S}/panel/rows.parquet", columns=[
    "task_id", "issue", "lccn", "date", "page_seq", "report", "row", "place_key", "place_tier", "commodity_text",
    "grade_text", "price_text", "product", "v", "in_band", "decade", "paper_title", "check_price_text"])
r = r[r.price_text.notna() & r.place_key.notna() & ~r.place_key.astype(str).str.startswith("?")].copy()
r["price_text"] = r.price_text.astype(str)
def k(s):
    s = s.fillna("").astype(str).str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True)
    return s.str.split().apply(lambda w: "".join(x[:-1] if len(x) > 3 and x.endswith("s") else x for x in w))
r["label"] = k(r.commodity_text) + "|" + k(r.grade_text)
r = r.sort_values(["issue", "page_seq", "report", "row"])
r["occ"] = r.groupby(["issue", "place_key", "label"]).cumcount()
r["tk"] = r.price_text.map(lambda t: "|".join(toks(t)))
r["dt"] = pd.to_datetime(r.date, errors="coerce")
iss = r.groupby(["place_key", "issue"]).agg(lccn=("lccn", "first"), dt=("dt", "first"), n=("label", "size")).reset_index()
iss = iss[iss.n >= 4]
cand = []
for pk, g in iss.groupby("place_key"):
    if g.lccn.nunique() < 2:
        continue
    g = g.sort_values("dt")
    a = g.to_dict("records")
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            if (a[j]["dt"] - a[i]["dt"]).days > 10:
                break
            if a[i]["lccn"] != a[j]["lccn"]:
                cand.append((pk, a[i]["issue"], a[j]["issue"]))
print("candidate issue pairs", len(cand), flush=True)
R = {k_: g for k_, g in r.groupby(["place_key", "issue"])}
out, rep = [], []
for pk, ia, ib in cand:
    A, B = R[(pk, ia)], R[(pk, ib)]
    m = A.merge(B, on=["label", "occ"], suffixes=("_a", "_b"))
    if len(m) < 4:
        continue
    same = (m.tk_a == m.tk_b).mean()
    rep.append(dict(place=pk, issue_a=ia, issue_b=ib, matched=len(m), share_same=same))
    if same >= 0.7:
        for x in m.itertuples():
            out.append(dict(place=pk, tier=x.place_tier_a, issue_a=ia, issue_b=ib, paper_a=x.paper_title_a,
                            paper_b=x.paper_title_b, date_a=x.date_a, date_b=x.date_b, decade=x.decade_a,
                            product=x.product_a, commodity=x.commodity_text_a, grade=x.grade_text_a,
                            text_a=x.price_text_a, text_b=x.price_text_b, v_a=x.v_a, v_b=x.v_b,
                            check_a=x.check_price_text_a, check_b=x.check_price_text_b, share_same=same,
                            cls=classify(x.price_text_a, x.price_text_b)))
P = pd.DataFrame(rep); X = pd.DataFrame(out)
P.to_csv(f"{OUT}/reprint_issue_pairs.csv", index=False)
X.to_csv(f"{OUT}/reprint_row_pairs.csv", index=False)
print("issue pairs with >=4 matched rows", len(P), "reprints (>=70% same)", (P.share_same >= .7).sum())
print("rows in reprints", len(X)); print(X.cls.value_counts().to_string())
