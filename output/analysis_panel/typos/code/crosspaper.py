"""D4: the same place x date x product x grade quoted by 2+ papers (first readings) with different price texts."""
import re, itertools
import numpy as np, pandas as pd

S = "/tmp/claude-0/s/621309755768/scratchpad"
OUT = f"{S}/typos"
r = pd.read_parquet(f"{S}/panel/rows.parquet", columns=[
    "task_id", "issue", "lccn", "date", "page_seq", "report", "row", "place_key", "place_tier", "commodity_text",
    "grade_text", "price_text", "product", "group", "variety", "grade", "form", "key_unit", "v", "in_band", "decade",
    "paper_title"])
r = r[r["product"].notna() & r.price_text.notna() & r.place_key.notna() & ~r.place_key.astype(str).str.startswith("?")]
r = r.copy()
def k(s):
    s = s.fillna("").astype(str).str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True)
    return s.str.split().apply(lambda w: "".join(x[:-1] if len(x) > 3 and x.endswith("s") else x for x in w))
r["label"] = k(r.commodity_text) + "|" + k(r.grade_text)
for c in ["variety", "grade", "form"]:
    r[c] = r[c].fillna("")
key = ["place_key", "date", "product", "variety", "grade", "form", "key_unit", "label"]
r = r.sort_values(["issue", "page_seq", "report", "row"])
r["occ"] = r.groupby(["issue"] + key).cumcount()
key = key + ["occ"]
n = r.groupby(key).lccn.transform("nunique")
m = r[n >= 2].drop_duplicates(key + ["lccn"])
print("cells quoted by 2+ papers:", m.groupby(key).ngroups, "rows", len(m), flush=True)

FR = {"½": "h", "¼": "q", "¾": "Q", "⅛": "e", "⅜": "E", "⅝": "f", "⅞": "F", "1/2": "h", "1/4": "q", "3/4": "Q",
      "1/8": "e", "3/8": "E", "5/8": "f", "7/8": "F"}
tok_re = re.compile(r"\d+/\d+|[½¼¾⅛⅜⅝⅞]|\d+|\?+")
def toks(s):
    return [FR.get(t, "?" if t.startswith("?") else t) for t in tok_re.findall(s.replace("[", "").replace("]", ""))]
def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
def classify(x, y):
    if x.strip() == y.strip(): return "identical"
    a, b = toks(x), toks(y)
    if a == b: return "format"
    if ("?" in x) != ("?" in y): return "qmark"
    nf = lambda L: [t for t in L if t.isdigit() or t == "?"]
    if nf(a) == nf(b): return "fraction"
    if len(a) == len(b):
        d = [(p, q) for p, q in zip(a, b) if p != q]
        if len(d) == 1 and d[0][0].isdigit() and d[0][1].isdigit():
            p, q = d[0]
            if len(p) == len(q) and sorted(p) == sorted(q) and sum(u != v for u, v in zip(p, q)) == 2:
                i = [j for j in range(len(p)) if p[j] != q[j]]
                if i[1] == i[0] + 1: return "leading_zero_transposition" if "0" in (p[0], q[0]) else "transposition"
            if len(p) == len(q) and sum(u != v for u, v in zip(p, q)) == 1: return "one_digit_sub"
            if p.lstrip("0") == q.lstrip("0"): return "leading_zero_dropped"
            if lev(p, q) == 1: return "digit_dropped_or_doubled"
    if len(a) != len(b) and (all(t in b for t in a) or all(t in a for t in b)): return "range_partial"
    return "more"

out = []
for kk, g in m.groupby(key):
    rows = list(g.itertuples())
    for x, y in itertools.combinations(rows, 2):
        c = classify(x.price_text, y.price_text)
        out.append(dict(place=kk[0], date=kk[1], product=kk[2], label=kk[7], tier=x.place_tier, decade=x.decade,
                        paper_a=x.paper_title, issue_a=x.issue, text_a=x.price_text, v_a=x.v,
                        paper_b=y.paper_title, issue_b=y.issue, text_b=y.price_text, v_b=y.v,
                        commodity_a=x.commodity_text, grade_a=x.grade_text, cls=c,
                        dlog=np.log(x.v / y.v) if x.v and y.v and x.v > 0 and y.v > 0 else np.nan))
X = pd.DataFrame(out)
X.to_csv(f"{OUT}/crosspaper_pairs.csv", index=False)
print(X.cls.value_counts().to_string())
print(pd.crosstab(X.tier, X.cls).to_string())
