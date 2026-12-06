"""Merge the lean image pass, the text-only pass and carried-forward decisions into ads_page/v2 records.

python3 -I scripts/efficiency/live_merge.py PARAMS.json PASS1_DIR PASS2.jsonl CARRY.json OUT_DIR
PASS1_DIR/<page_id>.jsonl: lean records + page_summary line. PASS2.jsonl: structured fields per ad_id.
CARRY.json: {"<ad_id>": "<earlier ad_id it carries forward>"} for ads judged SAME as in the previous issue; their
structured fields are copied from the earlier ad (following chains) and flagged in notes.
"""
import json, os, sys

params, p1, p2, carry, out = sys.argv[1:6]
P = {p["page_id"]: p for p in json.load(open(params))["pages"]}
S = {}
for l in open(p2):
    if l.strip():
        d = json.loads(l); S[d["ad_id"]] = d
C = json.load(open(carry)) if os.path.exists(carry) else {}


def struct(aid, seen=()):
    if aid in S:
        return S[aid]
    if aid in C and aid not in seen:
        return struct(C[aid], seen + (aid,))
    return None


for fn in sorted(os.listdir(p1)):
    pid = fn[:-6]
    if pid not in P:
        continue
    lines = [json.loads(l) for l in open(os.path.join(p1, fn)) if l.strip()]
    ads = [x for x in lines if not x.get("page_summary")]
    summ = next((x for x in lines if x.get("page_summary")), {})
    pg = P[pid]; od = os.path.join(out, pid); os.makedirs(od, exist_ok=True)
    for k, a in enumerate(ads, 1):
        st = struct(a["ad_id"]) or {}
        note = a.get("notes", "") or ""
        if a["ad_id"] in C:
            note = (note + "; " if note else "") + f"carried forward from {C[a['ad_id']]} (image check: same); structured fields not re-read"
        if not st:
            note = (note + "; " if note else "") + "text pass produced no fields"
        rec = {"schema": "ads_page/v2", "page_id": pid, "ad_id": a["ad_id"], "lccn": pg["lccn"], "pub_date": pg["pub_date"],
               "page_seq": pg["page_seq"], "bbox": a["bbox"], "columns": a.get("columns") or [1, 1], "format": a["format"],
               "section_heading": a.get("section_heading"), "full_text": a["full_text"], "found_in": a.get("found_in", "overview"),
               "legible": a.get("legible", "yes"), "cut_off": a.get("cut_off", False),
               "ad_kind": st.get("ad_kind", "other"), "contains_market_table": st.get("contains_market_table", False),
               "has_prices": st.get("has_prices", False), "advertiser": st.get("advertiser") or {"name": None, "address_text": None,
               "town": None, "state": None, "branch_or_chain": False, "phone_text": None},
               "sale_dates_text": st.get("sale_dates_text"), "items": st.get("items", []), "rates": st.get("rates", []),
               "notes": note, "transcriber": {"who": "live test B", "model_note": "Opus medium; lean image pass + text pass", "zoom_used": False}}
        json.dump(rec, open(os.path.join(od, f"a{k:03d}.json"), "w"), indent=1)
    cc = [0] * int(summ.get("n_columns") or 1)
    page = {"schema": "ads_page/v2", "page_id": pid, "lccn": pg["lccn"], "pub_date": pg["pub_date"], "page_seq": pg["page_seq"],
            "fetch_failed": False, "n_columns": summ.get("n_columns", 1), "n_ads": len(ads),
            "column_counts_overview": summ.get("column_counts_overview", cc), "column_counts_records": summ.get("column_counts_records", cc),
            "tiles_viewed": summ.get("tiles_viewed", 0), "zooms": summ.get("zooms", 0), "page_notes": summ.get("page_notes", ""),
            "transcriber": {"who": "live test B", "model_note": "Opus medium"}}
    json.dump(page, open(os.path.join(od, "page.json"), "w"), indent=1)
print("merged")
