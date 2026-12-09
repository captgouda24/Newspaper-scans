"""Analysis A: match first and check (_R) readings of the same issue row by row and classify price-text differences."""
import re, difflib, sys
import numpy as np, pandas as pd

S = "/tmp/claude-0/s/621309755768/scratchpad"
OUT = f"{S}/typos"
cols = ["task_id", "issue", "reading", "date", "lccn", "page_seq", "report", "row", "heading", "market_place",
        "place_key", "place_tier", "commodity_text", "grade_text", "price_text", "per_text", "product", "group", "unit",
        "usd_lo", "usd_hi", "usd"]
d = pd.read_csv(f"{S}/panel/prices_flat.csv.gz", low_memory=False, usecols=cols)
chk_issues = set(d.loc[d.reading == "check", "issue"])
d = d[d.issue.isin(chk_issues) & d.price_text.notna()].copy()
d["price_text"] = d.price_text.astype(str)

# first-reading repair columns
r = pd.read_parquet(f"{S}/panel/rows.parquet", columns=["task_id", "page_seq", "report", "row", "in_band", "in_scope",
                                                         "repair_type", "repair_confidence", "dev", "v", "key_unit"])
r = r.drop_duplicates(["task_id", "page_seq", "report", "row"])

def k(s):
    s = s.fillna("").astype(str).str.lower().str.replace(r"[^a-z0-9 ]", "", regex=True)
    return s.str.split().apply(lambda w: "".join(x[:-1] if len(x) > 3 and x.endswith("s") else x for x in w))

d["comm_k"] = k(d.commodity_text); d["grade_k"] = k(d.grade_text)
d["place_k"] = k(d.place_key.fillna(d.market_place))
d["label_k"] = d.comm_k + d.grade_k
d["uid"] = np.arange(len(d))
F = d[d.reading == "first"].copy(); C = d[d.reading == "check"].copy()
print("rows with price text: first", len(F), "check", len(C), "issues", F.issue.nunique(), C.issue.nunique(), flush=True)

pairs = []
def stage(keys, name):
    global F, C
    for x in (F, C):
        x["occ"] = x.groupby(keys).cumcount()
    m = F.merge(C, on=keys + ["occ"], suffixes=("_f", "_c"))
    m = m[["uid_f", "uid_c"]].assign(match=name)
    pairs.append(m)
    F = F[~F.uid.isin(m.uid_f)]; C = C[~C.uid.isin(m.uid_c)]
    print(name, len(m), flush=True)

stage(["issue", "place_k", "comm_k", "grade_k"], "1_place_comm_grade")
stage(["issue", "comm_k", "grade_k"], "2_comm_grade")
stage(["issue", "label_k"], "3_label_joined")
# 4: fuzzy within issue
fz = []
Cg = dict(tuple(C.groupby("issue")))
for iss, f in F.groupby("issue"):
    c = Cg.get(iss)
    if c is None: continue
    cand = []
    for a in f.itertuples():
        for b in c.itertuples():
            same_prod = isinstance(a.product, str) and a.product == b.product
            ra = difflib.SequenceMatcher(None, a.label_k, b.label_k).ratio()
            if ra >= 0.8 or (same_prod and ra >= 0.6):
                cand.append((-(ra + 0.1 * same_prod + 0.05 * (a.place_k == b.place_k)), a.uid, b.uid))
    used_a, used_b = set(), set()
    for s, ua, ub in sorted(cand):
        if ua in used_a or ub in used_b: continue
        used_a.add(ua); used_b.add(ub); fz.append((ua, ub))
m = pd.DataFrame(fz, columns=["uid_f", "uid_c"]).assign(match="4_fuzzy")
pairs.append(m); print("4_fuzzy", len(m), flush=True)
P = pd.concat(pairs)
D = d.set_index("uid")
keep = ["task_id", "issue", "date", "lccn", "page_seq", "report", "row", "heading", "place_key", "place_tier",
        "commodity_text", "grade_text", "price_text", "per_text", "product", "group", "unit", "usd_lo", "usd_hi", "usd"]
A = D.loc[P.uid_f.values, keep].reset_index(drop=True).add_suffix("_f")
B = D.loc[P.uid_c.values, keep].reset_index(drop=True).add_suffix("_c")
P = pd.concat([P.reset_index(drop=True), A, B], axis=1)
P = P.merge(r.rename(columns=lambda c: c + "_f"), on=["task_id_f", "page_seq_f", "report_f", "row_f"], how="left")

# ---------- classification ----------
FR = {"½": "h", "¼": "q", "¾": "Q", "⅛": "e", "⅜": "E", "⅝": "f", "⅞": "F", "⅓": "t", "⅔": "T",
      "1/2": "h", "1/4": "q", "3/4": "Q", "1/8": "e", "3/8": "E", "5/8": "f", "7/8": "F", "1/3": "t", "2/3": "T"}
FRVAL = {"h": .5, "q": .25, "Q": .75, "e": .125, "E": .375, "f": .625, "F": .875, "t": 1/3, "T": 2/3}
tok_re = re.compile(r"\d+/\d+|[½¼¾⅛⅜⅝⅞⅓⅔]|\d+|\?+")
def toks(s):
    out = []
    for t in tok_re.findall(s.replace("[", "").replace("]", "")):
        if t in FR: out.append(FR[t])
        elif "/" in t: out.append("/")   # odd fraction
        elif t.startswith("?"): out.append("?")
        else: out.append(t)
    return out

def lev(a, b):
    if a == b: return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def classify(tf, tc, lof, hif, loc, hic):
    if tf.strip() == tc.strip(): return "identical"
    a, b = toks(tf), toks(tc)
    if a == b: return "format"
    if all(pd.notna(x) for x in (lof, hif, loc, hic)) and np.isclose(lof, loc) and np.isclose(hif, hic):
        return "format"
    qa, qb = "?" in tf, "?" in tc
    if qa != qb: return "qmark"
    isfr = lambda t: t in FRVAL
    if [t for t in a if not isfr(t)] == [t for t in b if not isfr(t)]: return "fraction"
    sa, sb = "|".join(a), "|".join(b)
    if len(a) == len(b):
        diffs = [(x, y) for x, y in zip(a, b) if x != y]
        if len(diffs) == 1:
            x, y = diffs[0]
            if x.isdigit() and y.isdigit() and len(x) == len(y) and sum(p != q for p, q in zip(x, y)) == 1:
                return "one_digit_sub"
    if lev(sa, sb) == 1: return "one_char_indel"
    # one reading is a sub-range / single of the other (lost or added one end of a range)
    if len(a) != len(b) and (all(t in b for t in a) or all(t in a for t in b)): return "range_partial"
    if len(a) == len(b) and lev(sa, sb) == 2:
        nd = [(x, y) for x, y in zip(a, b) if x != y]
        if all(x.isdigit() and y.isdigit() and len(x) == len(y) for x, y in nd):
            return "two_digit_sub"
    return "more"

P["bracket"] = P.price_text_f.str.contains(r"\[") | P.price_text_c.str.contains(r"\[")
P["cls"] = [classify(*z) for z in zip(P.price_text_f, P.price_text_c, P.usd_lo_f, P.usd_hi_f, P.usd_lo_c, P.usd_hi_c)]
with np.errstate(divide="ignore", invalid="ignore"):
    P["dlog"] = np.log(P.usd_f / P.usd_c)
P.loc[~np.isfinite(P.dlog), "dlog"] = np.nan
P["decade"] = (pd.to_datetime(P.date_f, errors="coerce").dt.year // 10 * 10)
meta = pd.read_csv(f"{OUT}/reader_meta.csv")
def mdl(w):
    if not isinstance(w, str): return "unknown"
    m = re.search(r"\((.*)\)", w)
    if not m: return "Claude"
    s = m.group(1)
    if "owner" in s: return "Claude"
    s = re.sub(r"(?i)gpt-6.1 sol,? medium", "GPT-6.1 Sol, medium", s)
    return s
meta["first_model"] = meta.first_who.map(mdl)
meta["first_lane"] = meta.first_notes.str.extract(r"lanes\.py (\w+)")[0].fillna(
    meta.first_notes.str.extract(r"\b(lean|agent)\b")[0]).fillna("other")
meta["check_kind"] = np.where(meta.check_model.eq("local_override"), "local_override recheck", "model check")
P = P.merge(meta[["issue", "first_model", "first_lane", "check_kind"]], left_on="issue_f", right_on="issue", how="left").drop(columns="issue")
P.to_csv(f"{OUT}/pairs.csv.gz", index=False)
print(P.cls.value_counts(), flush=True)
# unmatched rows
F.assign(side="first_unmatched").to_csv(f"{OUT}/unmatched_first.csv.gz", index=False)
C.assign(side="check_unmatched").to_csv(f"{OUT}/unmatched_check.csv.gz", index=False)
print("unmatched first", len(F), "check", len(C))
