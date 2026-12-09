"""Analysis D: printer (compositor) errors in first readings. Flags only; nothing in the data is changed.

D1 leading-zero rule, D2 adjacent transpositions, D3 other compositor errors (6/9, 3/8, 1/7, doubled/dropped digit),
all tested against (a) the band reference, (b) the same paper's series neighbours, (c) the same issue's other rows.
"""
import re, sys, math
import numpy as np, pandas as pd

S = "/tmp/claude-0/s/621309755768/scratchpad"
OUT = f"{S}/typos"
sys.path.insert(0, f"{S}/panel/code/scripts/markets")
import commodities as C  # noqa: E402

r = pd.read_parquet(f"{S}/panel/rows.parquet", columns=[
    "task_id", "issue", "lccn", "date", "page_seq", "report", "row", "place_key", "market_place", "commodity_text",
    "grade_text", "price_text", "product", "group", "variety", "grade", "form", "key_unit", "v", "usd", "f_key",
    "in_band", "in_scope", "dev", "tol", "ref_ext", "ref_town", "ref_issue", "repaired_std", "repair_confidence",
    "repair_type", "decade", "paper_title", "check_price_text"])
r = r[r["product"].notna() & r.price_text.notna()].copy()
r["price_text"] = r.price_text.astype(str)
r["dt"] = pd.to_datetime(r.date, errors="coerce")
r = r[r.dt.notna()].reset_index(drop=True)
r["rid"] = np.arange(len(r))
r["place"] = r.place_key.fillna(r.market_place).fillna("")
for c in ["variety", "grade", "form"]:
    r[c] = r[c].fillna("")
skey = ["lccn", "place", "product", "variety", "grade", "form", "key_unit"]
r = r.sort_values(["issue", "page_seq", "report", "row"])
r["occ"] = r.groupby(["issue"] + skey).cumcount()
skey = skey + ["occ"]
good = r.in_band | (r.repaired_std.notna() & r.repair_confidence.isin(["high", "medium"]))
r["gval"] = np.where(r.in_band, r.v, np.where(good, r.repaired_std, np.nan))

# ---- series neighbours from good values (nearest earlier and later issue within 42 days)
G = r[r.gval > 0][skey + ["dt", "gval"]].copy()
G["sk"] = G[skey].astype(str).agg("|".join, axis=1)
r["sk"] = r[skey].astype(str).agg("|".join, axis=1)
G = G.sort_values("dt"); rr = r[["rid", "sk", "dt"]].sort_values("dt")
tol = pd.Timedelta(days=42)
b = pd.merge_asof(rr, G[["sk", "dt", "gval"]].rename(columns={"gval": "nb_prev", "dt": "dt_prev"}).assign(dt=lambda x: x.dt_prev),
                  on="dt", by="sk", direction="backward", allow_exact_matches=False, tolerance=tol)
f = pd.merge_asof(rr, G[["sk", "dt", "gval"]].rename(columns={"gval": "nb_next", "dt": "dt_next"}).assign(dt=lambda x: x.dt_next),
                  on="dt", by="sk", direction="forward", allow_exact_matches=False, tolerance=tol)
r = r.merge(b[["rid", "nb_prev"]], on="rid").merge(f[["rid", "nb_next"]], on="rid")
r["nb"] = np.exp(np.nanmean(np.log(r[["nb_prev", "nb_next"]].to_numpy()), axis=1)) if True else None
print("rows", len(r), "with a series neighbour", r.nb.notna().sum(), flush=True)

def _mid(text, typ):
    try:
        lo, hi, flag = C.parse_price(text, typ)
    except Exception:
        return np.nan
    return np.nan if lo is None else (lo + hi) / 2

def val(text, row, base_text=None, base_v=None):
    """value of an altered price text in the pipeline's own units: the row's value times the ratio of the altered to
    the printed text, both parsed against the printed reading itself (so cents/dollars choices stay put)"""
    base_text = base_text if base_text is not None else row.price_text.replace("[", "").replace("]", "")
    base_v = row.v if base_v is None else base_v
    if not (base_v == base_v and base_v and row.usd == row.usd and row.usd):
        return np.nan
    a, p = _mid(text, row.usd), _mid(base_text, row.usd)
    return base_v * a / p if a == a and p == p and p > 0 else np.nan

LN = lambda a, b: abs(math.log(a / b)) if a and b and a == a and b == b and a > 0 and b > 0 else np.nan

# ================= D1: leading zero =================
LZ = re.compile(r"(?<![\d.,])0(\d+)")
def lz_tokens(t):
    """leading-zero whole-number tokens; returns list of (start, end, kind)"""
    s = t.replace("[", "").replace("]", "")
    out = []
    for m in LZ.finditer(s):
        if set(m.group(1)) == {"0"}:
            continue                                   # '00' lone / '15@00': missing print, separate rule
        pre = s[:m.start()]
        if re.search(r"\d[ ,.]\s*$", pre) or re.search(r"\d\s+$", pre):
            continue                                   # '1 05', '1,05', '1.05': dollars and cents
        if m.end() < len(s) and s[m.end()] in "./" and s[m.end():m.end() + 2] != ". ":
            if re.match(r"\.\d", s[m.end():]):
                continue                               # '05.50'? treat '0x.yy' as a decimal, not a whole number
        kind = "after_cents_side" if re.search(r"\d[ .,]\d\d\D*$", pre) else "whole"
        out.append((m.start(), m.end(), kind, s))
    return out

rows = []
for row in r.itertuples():
    toks = lz_tokens(row.price_text)
    if not toks:
        continue
    for (a, e, kind, s) in toks:
        tok = s[a:e]
        alts = {"swap": tok[1] + tok[0] + tok[2:], "zero_to_end": tok[1:] + "0"}
        rec = dict(rid=row.rid, task_id=row.task_id, issue=row.issue, paper=row.paper_title, lccn=row.lccn,
                   date=row.date, decade=row.decade, product=row.product, group=row.group,
                   commodity_text=row.commodity_text, grade_text=row.grade_text, price_text=row.price_text,
                   check_price_text=row.check_price_text, token=tok, kind=kind, in_band=row.in_band,
                   ref_ext=row.ref_ext, tol=row.tol, nb=row.nb, ref_issue=row.ref_issue, v=row.v,
                   in_scope=row.in_scope)
        for nm, at in alts.items():
            if nm == "zero_to_end" and len(tok) == 2:
                continue                               # same as swap for 2-digit tokens
            alt_text = s[:a] + at + s[e:]
            rec[f"alt_{nm}"] = alt_text
            rec[f"v_{nm}"] = val(alt_text, row, s)
        rows.append(rec)
L = pd.DataFrame(rows)
LT = math.log(1.25)
def fits(v, ref, kind, tolv=None):
    d = np.abs(np.log(v / ref))
    if kind == "band":
        return d <= tolv * math.log(10)
    if kind == "nb":
        return d <= math.log(1.20)
    return d <= math.log(1.5)
for rn in ["band", "nb", "issue"]:
    ref = {"band": L.ref_ext, "nb": L.nb, "issue": L.ref_issue}[rn]
    has = ref.notna() & L.v.notna() & L.v_swap.notna() & (L.v > 0) & (L.v_swap > 0)
    if rn == "band":
        has &= L.in_scope.astype(bool)
    L[f"has_{rn}"] = has
    L[f"print_fits_{rn}"] = np.where(has, fits(L.v, ref, rn, L.tol), np.nan)
    L[f"swap_fits_{rn}"] = np.where(has, fits(L.v_swap, ref, rn, L.tol), np.nan)
def verdict(row):
    out = []
    for rn in ["nb", "issue", "band"]:
        if row[f"has_{rn}"]:
            p, s_ = row[f"print_fits_{rn}"], row[f"swap_fits_{rn}"]
            out.append("swap" if (s_ and not p) else "print" if (p and not s_) else "both" if (p and s_) else "neither")
    return out
L["tests"] = L.apply(lambda x: ",".join(verdict(x)), axis=1)
def overall(row):
    v = [x for x in row.tests.split(",") if x]
    if not v: return "untestable"
    # the most specific test available decides: neighbours, else same issue, else band
    return v[0]
L["verdict"] = L.apply(overall, axis=1)
L.to_csv(f"{OUT}/leading_zero_flags.csv", index=False)
print("D1 leading-zero tokens", len(L), L.kind.value_counts().to_dict(), L.verdict.value_counts().to_dict(), flush=True)

# ================= D2/D3: neighbour test on spikes =================
r["val_any"] = np.where(r.gval > 0, r.gval, r.v)
lv = np.log(r.val_any)
lp, ln_ = np.log(r.nb_prev), np.log(r.nb_next)
elig = r.nb_prev.notna() & r.nb_next.notna() & (np.abs(lp - ln_) <= math.log(1.05)) & (r.val_any > 0)
up = (lv - lp > math.log(1.2)) & (lv - ln_ > math.log(1.2))
dn = (lv - lp < -math.log(1.2)) & (lv - ln_ < -math.log(1.2))
r["eligible"] = elig
r["spike"] = elig & (up | dn)
print("eligible", int(elig.sum()), "spikes (any band)", int(r.spike.sum()), "in band", int((r.spike & r.in_band).sum()),
      flush=True)

SUBS = {"6": "9", "9": "6", "3": "8", "8": "3", "1": "7", "7": "1"}
def alternatives(t):
    s = t.replace("[", "").replace("]", "")
    out = []
    for m in re.finditer(r"\d+", s):
        a, e, tok = m.start(), m.end(), m.group()
        put = lambda new, kind: out.append((kind, s[:a] + new + s[e:]))
        for i in range(len(tok) - 1):
            if tok[i] != tok[i + 1]:
                put(tok[:i] + tok[i + 1] + tok[i] + tok[i + 2:], "transposition")
        for i, ch in enumerate(tok):
            if ch in SUBS:
                put(tok[:i] + SUBS[ch] + tok[i + 1:], f"sub_{min(ch, SUBS[ch])}{max(ch, SUBS[ch])}")
            for d in "0123456789":
                if d != ch:
                    put(tok[:i] + d + tok[i + 1:], "any_one_digit")
            put(tok[:i] + ch + tok[i:], "doubled_digit")
            if len(tok) > 1:
                put(tok[:i] + tok[i + 1:], "dropped_digit")
    return out

sp = []
for row in r[r.spike].itertuples():
    lo, hi = row.nb_prev * 0.95, row.nb_next * 0.95
    hits = {}
    tried = {}
    for kind, at in alternatives(row.price_text):
        tried[kind] = tried.get(kind, 0) + 1
        va = val(at, row, base_v=row.val_any)
        if va == va and LN(va, row.nb_prev) <= math.log(1.05) and LN(va, row.nb_next) <= math.log(1.05):
            hits.setdefault(kind, at)
    sp.append(dict(rid=row.rid, task_id=row.task_id, issue=row.issue, paper=row.paper_title, date=row.date,
                   decade=row.decade, product=row.product, group=row.group, commodity_text=row.commodity_text,
                   grade_text=row.grade_text, price_text=row.price_text, check_price_text=row.check_price_text,
                   v=row.val_any, nb_prev=row.nb_prev, nb_next=row.nb_next, in_band=row.in_band,
                   page_seq=row.page_seq, report=row.report, row=row.row,
                   **{f"hit_{k}": hits.get(k) for k in ["transposition", "sub_69", "sub_38", "sub_17", "doubled_digit",
                                                        "dropped_digit", "any_one_digit"]},
                   **{f"n_{k}": v for k, v in tried.items()}))
SP = pd.DataFrame(sp)
SP.to_csv(f"{OUT}/spike_alternatives.csv", index=False)
print("spikes tested", len(SP), {c: int(SP[c].notna().sum()) for c in SP.columns if c.startswith("hit_")}, flush=True)
r[["rid", "task_id", "page_seq", "report", "row", "nb_prev", "nb_next", "nb", "val_any", "eligible", "spike",
   "in_band", "decade", "product", "group"]].to_parquet(f"{OUT}/_rows_nb.parquet")
