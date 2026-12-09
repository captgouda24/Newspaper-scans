"""Compare two price_repair runs row by row: before and after the commodities.py parser fixes (2026-12-09).

  python3 scripts/markets/parser_fix_compare.py DIR OUT
DIR holds base_all.csv.gz and new_all.csv.gz (price_repair.py --all-rows, old and new parser, same results snapshot).
Writes OUT/parser_fix_changes.csv.gz (every row whose dollars or unit changed, with in-band flags before and after:
prev_in_ref_band / new_in_ref_band = price_repair's reference band; prev_in_02_2 / new_in_02_2 = 0.2-2x Chicago) and
OUT/parser_fix_summary.json (counts quoted in notes/price_repair.md, "After parser fixes").
"""
import json, re, sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import commodities as C
import numpy as np, pandas as pd
S = sys.argv[1]; OUT = sys.argv[2]
key = ["task_id", "report", "row"]
cols = key + ["issue", "lccn", "date", "page_seq", "commodity_text", "grade_text", "price_text", "per_text", "product",
              "unit", "unit_source", "usd", "key_unit", "v", "chi", "ref_ext", "tol", "in_band", "in_scope",
              "repair_type", "repair_confidence", "repaired_std", "drop_02_2", "rescued_02_2", "price_flag"]
b = pd.read_csv(f"{S}/base_all.csv.gz", usecols=cols, low_memory=False)
n = pd.read_csv(f"{S}/new_all.csv.gz", usecols=cols, low_memory=False)
assert len(b) == len(n), (len(b), len(n))
m = b.merge(n, on=key, suffixes=("_old", "_new"))
assert len(m) == len(b)
def fam(t):
    t = t if isinstance(t, str) else ""
    return "unit_mismatch" if t.startswith("unit_") else t
res = {}
for s in ("old", "new"):
    rep = m[m[f"repaired_std_{s}"].notna()]
    res[s] = {"rows": len(m), "in_band": int(m[f"in_band_{s}"].sum()),
              "repaired": len(rep),
              "repaired_by_family": rep[f"repair_type_{s}"].map(fam).value_counts().to_dict(),
              "repaired_by_conf": rep[f"repair_confidence_{s}"].value_counts().to_dict(),
              "outcome_oob": m[m[f"ref_ext_{s}"].notna() & ~m[f"in_band_{s}"].astype(bool)][f"repair_type_{s}"].map(fam).value_counts().to_dict()}
    r = m[f"v_{s}"] / m[f"chi_{s}"]
    ok = m[f"chi_{s}"].notna() & m[f"v_{s}"].notna()
    res[s]["bench_rows"] = int(ok.sum())
    res[s]["in_02_2"] = int((ok & r.between(.2, 2)).sum())
    res[s]["out_02_2"] = int((ok & ~r.between(.2, 2)).sum())
    res[s]["rescued_02_2"] = int(m[f"rescued_02_2_{s}"].astype(bool).sum())
# band transitions, benchmarked rows
ro, rn = m.v_old / m.chi_old, m.v_new / m.chi_new
io, inn = ro.between(.2, 2), rn.between(.2, 2)
okb = (m.chi_old.notna() & m.v_old.notna()) | (m.chi_new.notna() & m.v_new.notna())
res["band_02_2"] = {"out_to_in": int((okb & ~io & inn).sum()), "in_to_out": int((okb & io & ~inn).sum()),
                    "in_to_in_changed": int((okb & io & inn & ~np.isclose(m.v_old, m.v_new, rtol=.005)).sum())}
res["band_02_2_out_to_in_by_product"] = m[okb & ~io & inn]["product_new"].value_counts().to_dict()
res["band_02_2_in_to_out_by_product"] = m[okb & io & ~inn]["product_new"].value_counts().to_dict()
# reference band (price_repair tolerance)
bo, bn = m.in_band_old.astype(bool), m.in_band_new.astype(bool)
res["ref_band"] = {"out_to_in": int((~bo & bn).sum()), "in_to_out": int((bo & ~bn).sum())}
# repairs that disappear: old repaired, new in band as parsed
gone = m[m.repaired_std_old.notna() & bn]
res["old_repairs_now_in_band_as_parsed"] = gone.repair_type_old.map(fam).value_counts().to_dict()
res["old_repairs_now_in_band_as_parsed_n"] = len(gone)
# agreement of the new parse with the old repair
g2 = m[m.repaired_std_old.notna() & m.v_new.notna()]
agree = np.isclose(g2.repaired_std_old, g2.v_new, rtol=.02)
res["old_repairs_new_value_equals_repair"] = g2.assign(a=agree).groupby(g2.repair_type_old.map(fam)).a.agg(["sum", "size"]).to_dict("index")
# changed rows
chg = ~(np.isclose(m.usd_old.fillna(-1), m.usd_new.fillna(-1), rtol=.001) & (m.unit_old.fillna("") == m.unit_new.fillna("")))
vchg = ~np.isclose(m.v_old.fillna(-1), m.v_new.fillna(-1), rtol=.005)
c = m[chg].copy()
def why(r):
    w = []
    if r.unit_source_new == "cents_lb": w.append("livestock_cents_lb")
    if r.unit_source_old == "grade" and r.unit_source_new != "grade": w.append("weight_class_unit")
    t = str(r.price_text_new)
    if C.PAIR_DC.fullmatch(t.lower().strip()): w.append("two_prices")
    if any(g in t for g in "½¼¾⅛⅜⅝⅞") or re.search(r"\d\s*[/-]\s*[1-7]\b", t): w.append("fraction")
    if r.usd_old == r.usd_old and r.usd_new == r.usd_new and r.usd_old > 0 and r.usd_new / r.usd_old < .2 and not w: w.append("range")
    return "+".join(w) or "other"
c["fix"] = c.apply(why, axis=1)
c["prev_in_ref_band"] = c.in_band_old.astype(bool)
c["prev_in_02_2"] = io[chg]
c["new_in_ref_band"] = c.in_band_new.astype(bool)
c["new_in_02_2"] = inn[chg]
c["v_changed"] = vchg[chg]
res["changed_rows"] = len(c)
res["changed_by_fix"] = c.fix.value_counts().to_dict()
pv = c[c.prev_in_ref_band & c.v_changed]
res["prev_in_ref_band_value_changed"] = len(pv)
res["prev_in_ref_band_value_changed_by_fix"] = pv.fix.value_counts().to_dict()
pv2 = c[c.prev_in_02_2 & c.v_changed]
res["prev_in_02_2_value_changed"] = len(pv2)
res["prev_in_02_2_value_changed_by_fix"] = pv2.fix.value_counts().to_dict()
keep = ["task_id", "issue_new", "lccn_new", "date_new", "page_seq_new", "report", "row", "commodity_text_new",
        "grade_text_new", "price_text_new", "per_text_new", "product_new", "fix", "unit_old", "unit_new",
        "unit_source_old", "unit_source_new", "usd_old", "usd_new", "key_unit_new", "v_old", "v_new", "chi_new",
        "ref_ext_new", "prev_in_ref_band", "new_in_ref_band", "prev_in_02_2", "new_in_02_2", "v_changed",
        "repair_type_old", "repaired_std_old", "repair_type_new", "repair_confidence_new"]
c = c[keep].rename(columns=lambda x: x[:-4] if x.endswith("_new") and x not in ("unit_new", "unit_source_new", "usd_new", "v_new", "repair_type_new", "repair_confidence_new", "new_in_ref_band", "new_in_02_2") else x)
c.to_csv(f"{OUT}/parser_fix_changes.csv.gz", index=False, compression="gzip", float_format="%.6g")
json.dump(res, open(f"{OUT}/parser_fix_summary.json", "w"), indent=1, default=int)
print(json.dumps(res, indent=1, default=int))
