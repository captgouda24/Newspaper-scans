"""Analysis B: one-quote spikes within paper x place x product x grade x unit series of first readings."""
import numpy as np, pandas as pd

S = "/tmp/claude-0/s/621309755768/scratchpad"
OUT = f"{S}/typos"
r = pd.read_parquet(f"{S}/panel/rows.parquet", columns=[
    "task_id", "issue", "lccn", "date", "page_seq", "report", "row", "place_key", "market_place", "commodity_text",
    "grade_text", "price_text", "product", "group", "variety", "grade", "form", "key_unit", "std", "v", "in_band",
    "in_scope", "repaired_std", "repair_confidence", "repair_type", "has_check_issue", "check_price_text", "check_usd",
    "f_key", "decade"])
r["val"] = np.where(r.in_band, r.v, np.nan)
rep = r.repaired_std.notna() & r.repair_confidence.isin(["high", "medium"])
r.loc[rep, "val"] = r.loc[rep, "repaired_std"]
r["val_src"] = np.where(r.in_band, "in_band", np.where(rep, "repaired", "none"))
r = r[r.val.notna() & (r.val > 0) & r["product"].notna()].copy()
r["dt"] = pd.to_datetime(r.date, errors="coerce")
r = r[r.dt.notna()]
skey = ["lccn", "place", "product", "variety", "grade", "form", "key_unit"]
r["place"] = r.place_key.fillna(r.market_place).fillna("")
for c in ["variety", "grade", "form"]:
    r[c] = r[c].fillna("")
# k-th quote of the same series in an issue (first-listed, second-listed ...) is its own series
r = r.sort_values(["issue", "page_seq", "report", "row"])
r["occ"] = r.groupby(["issue"] + skey).cumcount()
skey = skey + ["occ"]
r = r.sort_values(skey + ["dt"])
g = r.groupby(skey, sort=False)
lv = np.log(r.val)
r["lp"] = g.val.shift(1).pipe(np.log); r["ln"] = g.val.shift(-1).pipe(np.log)
r["dp"] = (r.dt - g.dt.shift(1)).dt.days; r["dn"] = (g.dt.shift(-1) - r.dt).dt.days
r["eligible"] = (r.dp <= 42) & (r.dn <= 42) & (r.dp > 0) & (r.dn > 0)
a, b, nb = lv - r.lp, lv - r.ln, (r.ln - r.lp).abs()
def flag(big, tight):
    return r.eligible & (nb <= np.log(1 + tight)) & (((a > np.log(1 + big)) & (b > np.log(1 + big))) |
                                                     ((a < -np.log(1 + big)) & (b < -np.log(1 + big))))
r["spike20"] = flag(0.20, 0.05)
r["spike10"] = flag(0.10, 0.03)
r["spike_size"] = np.where(r.eligible, lv - (r.lp + r.ln) / 2, np.nan)
out = r[["task_id", "issue", "lccn", "date", "page_seq", "report", "row", "place", "commodity_text", "grade_text",
         "price_text", "product", "group", "key_unit", "occ", "val", "val_src", "decade", "dp", "dn", "lp", "ln",
         "eligible", "spike20", "spike10", "spike_size", "has_check_issue", "check_price_text", "check_usd", "f_key"]]
out.to_csv(f"{OUT}/spike_flags.csv.gz", index=False)
e = out[out.eligible]
print("quotes with value", len(out), "eligible", len(e), "spike20", int(e.spike20.sum()), "spike10", int(e.spike10.sum()))
