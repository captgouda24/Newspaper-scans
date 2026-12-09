"""Add analysis_default and side_labelled (price_side.py at main d1c1f98b53+) to the repaired all-rows file, write parquet + csv.gz, print a summary as JSON."""
import json, sys
from pathlib import Path
import pandas as pd

P = Path(sys.argv[1])
sys.path.insert(0, str(P / "code" / "scripts" / "markets"))
import price_side  # noqa: E402

p = pd.read_csv(P / "rows_repaired.csv.gz", low_memory=False, dtype={"lccn": str})
_side = p[["good_class", "price_side", "price_side_conf", "price_side_source", "product"]].astype(object)
_side = _side.where(_side.notna(), None).to_dict("records")
p["analysis_default"] = [price_side.analysis_default(r) for r in _side]
p["side_labelled"] = [bool(price_side.side_labelled(r)) for r in _side]
t = pd.read_csv(P / "code" / "data" / "raw" / "ca_titles.csv", dtype=str)
t = t.drop_duplicates("lccn").set_index("lccn")
p["paper_state"] = p.lccn.map(t.state)
p["paper_city"] = p.lccn.map(t.city)
p["paper_title"] = p.lccn.map(t.title)
for c in p.columns:
    if p[c].dtype == object:
        p[c] = p[c].astype("string")
p.to_parquet(P / "rows.parquet", index=False)

s = {}
s["rows"] = len(p)
s["issues"] = int(p.issue.nunique())
s["reports"] = int(p[["issue", "report"]].drop_duplicates().shape[0])
s["papers_lccn"] = int(p.lccn.nunique())
st = p.place_key.str.extract(r",\s*([A-Z]{2})$")[0] if "place_key" in p else None
s["schema"] = p["schema"].value_counts(dropna=False).to_dict()
s["schema_issues"] = p.groupby("schema", dropna=False).issue.nunique().to_dict()
s["distinct_products"] = int(p["product"].nunique())
s["rows_with_product"] = int(p["product"].notna().sum())
s["rows_with_usd"] = int(p.usd.notna().sum())
s["top15_products"] = p["product"].value_counts().head(15).to_dict()
s["place_keys"] = int(p.place_key.nunique())
s["rows_by_place_tier"] = p.place_tier.value_counts(dropna=False).to_dict()
s["year_min"], s["year_max"] = int(p.year.min()), int(p.year.max())
s["rows_by_decade"] = p.decade.value_counts().sort_index().to_dict()
for c in ("state", "paper_state"):
    if c in p:
        s["rows_by_" + c] = p[c].value_counts(dropna=False).to_dict()
s["in_band_as_parsed"] = int(p.in_band.sum())
s["share_in_band"] = round(float(p.in_band.mean()), 4)
s["with_reference"] = int(p.ref_ext.notna().sum())
s["share_in_band_of_referenced"] = round(float(p.in_band.sum() / p.ref_ext.notna().sum()), 4)
s["repaired"] = int(p.repaired_std.notna().sum())
s["repaired_by_conf"] = p.loc[p.repaired_std.notna(), "repair_confidence"].value_counts().to_dict()
s["repair_type_all"] = p.repair_type.fillna("").value_counts().to_dict()
s["repair_confidence_all"] = p.repair_confidence.fillna("").value_counts().to_dict()
s["price_side"] = p.price_side.value_counts(dropna=False).to_dict()
s["price_side_conf"] = p.price_side_conf.value_counts(dropna=False).to_dict()
s["side_x_conf"] = {f"{a}/{b}": int(n) for (a, b), n in p.groupby(["price_side", "price_side_conf"], dropna=False).size().items()}
s["good_class"] = p.good_class.value_counts(dropna=False).to_dict()
s["analysis_default"] = p.analysis_default.value_counts().to_dict()
s["side_labelled"] = {str(k): int(v) for k, v in p.side_labelled.value_counts().items()}
dflt = p.analysis_default == 1
s["analysis_default_labelled_only"] = int((dflt & (p.price_side_source != "report_goods")).sum())
s["analysis_default_report_goods"] = int((dflt & (p.price_side_source == "report_goods")).sum())
s["analysis_default_by_product_bep"] = {g: {"default": int((dflt & (p["product"] == g)).sum()),
                                           "report_goods": int((dflt & (p["product"] == g) & (p.price_side_source == "report_goods")).sum())}
                                       for g in sorted(price_side.LIST_DEFAULT)}
s["default_x_labelled"] = {f"{a}/{b}": int(n) for (a, b), n in p.groupby(["analysis_default", "side_labelled"]).size().items()}
s["report_goods_buy_rows"] = int((p.price_side_source == "report_goods").sum())
s["drop_02_2"] = int(p.drop_02_2.sum()); s["rescued_02_2"] = int(p.rescued_02_2.sum())
s["columns"] = list(p.columns)
print(json.dumps(s, indent=1, default=str))
(P / "rows_summary.json").write_text(json.dumps(s, indent=1, default=str))
