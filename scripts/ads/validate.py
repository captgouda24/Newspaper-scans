"""Validate ads_transcribe outputs against the task params. Exit 1 if any error.
python3 -I scripts/ads/validate.py PARAMS.json OUTDIR
"""
import json, os, sys, re
KINDS = set("retail_store mail_order manufacturer_brand patent_medicine services real_estate transport_travel bank_finance entertainment auction_or_public_sale legal_notice classified other not_an_ad".split())
UNITS = set("lb oz doz each pair yd gal qt pt bu bbl sack can pkg box bar bottle loaf ton cwt set suit pc week month year other".split())
params, out = sys.argv[1:3]
P = json.load(open(params))
errs, warns = [], []
ids = [a["ad_id"] for a in P["ads"]]
files = {f[:-5] for f in os.listdir(out) if f.endswith(".json")}
for m in sorted(set(ids) - files): errs.append(f"{m}: missing output file")
for x in sorted(files - set(ids)): errs.append(f"{x}: output file not in params")
for aid in sorted(set(ids) & files):
    try:
        d = json.load(open(os.path.join(out, aid + ".json")))
    except Exception as e:
        errs.append(f"{aid}: invalid JSON ({e})"); continue
    e = lambda s: errs.append(f"{aid}: {s}")
    ver = d.get("schema")
    if ver not in ("ads_transcribe/v1", "ads_transcribe/v2"): e("schema must be 'ads_transcribe/v2'")
    if d.get("ad_id") != aid: e("ad_id mismatch")
    if d.get("legible") not in ("yes", "partly", "no"): e("legible must be yes|partly|no")
    if d.get("ad_kind") not in KINDS: e(f"bad ad_kind {d.get('ad_kind')!r}")
    items = d.get("items")
    if not isinstance(items, list): e("items must be a list"); continue
    if ver == "ads_transcribe/v1":
        if bool(d.get("has_prices")) != (len(items) > 0): e("has_prices must equal (items non-empty)")
    else:
        if bool(d.get("has_prices")) != any(it.get("priced") for it in items): e("has_prices must equal (some item has priced: true)")
        if d.get("ad_kind") != "not_an_ad" and d.get("legible") != "no" and not items:
            warns.append(f"{aid}: no items - does the ad really name no product or service?")
    if not isinstance(d.get("advertiser"), dict): e("advertiser must be an object")
    if not isinstance(d.get("transcriber"), dict) or not d["transcriber"].get("who"): e("transcriber.who missing")
    for j, it in enumerate(items):
        w = lambda s: e(f"item {j}: {s}")
        if ver == "ads_transcribe/v2" and not isinstance(it.get("priced"), bool): w("priced must be true/false")
        if it.get("priced", True) and not it.get("price_text") and not it.get("discount_text"): w("priced item needs price_text or discount_text")
        if it.get("priced") is False and any(it.get(k) is not None for k in ("price_cents", "price_high_cents", "regular_price_cents")):
            w("unpriced item must have null price fields")
        if not it.get("text") and not it.get("product"): w("item needs text or product")
        pc = it.get("price_cents")
        if pc is not None:
            if not isinstance(pc, (int, float)) or pc < 0: w("price_cents must be a non-negative number or null")
            elif pc > 100000: warns.append(f"{aid} item {j}: price_cents={pc} (> $1,000) - check decimal point")
            pt = (it.get("price_text") or "").replace(",", "")
            digits = re.findall(r"\d+(?:\.\d+)?", pt)
            if digits and "?" not in pt:
                vals = {float(x) for x in digits} | {float(x) * 100 for x in digits}
                if not any(abs(v - pc) < 0.51 for v in vals) and not re.search(r"[½¼¾/]", pt):
                    warns.append(f"{aid} item {j}: price_cents={pc} not obviously derived from price_text {pt!r}")
        q = it.get("qty_for_price")
        if q is not None and (not isinstance(q, (int, float)) or q <= 0): w("qty_for_price must be > 0 or null")
        if it.get("unit") is not None and it.get("unit") not in UNITS: w(f"unit {it.get('unit')!r} not in vocabulary")
        if not isinstance(it.get("branded"), bool): w("branded must be true/false")
        if it.get("branded") and not it.get("brand"): w("branded=true but brand is empty")
    for j, rt in enumerate(d.get("rates") or []):
        if rt.get("kind") not in ("freight", "express", "passenger"): e(f"rate {j}: bad kind {rt.get('kind')!r}")
        if rt.get("mode") not in ("rail", "steamboat", "express", "interurban", "other"): e(f"rate {j}: bad mode {rt.get('mode')!r}")
        if not rt.get("rate_text"): e(f"rate {j}: rate_text required")
        if rt.get("unit") not in ("per_100lb", "per_ton", "per_car", "per_bbl", "per_bu", "per_head", "per_trip", "other", None): e(f"rate {j}: bad unit")
    if "rates" in d and not isinstance(d["rates"], list): e("rates must be a list")
print(f"{len(files & set(ids))}/{len(ids)} ads present; {len(errs)} errors; {len(warns)} warnings")
for x in errs: print("ERROR  ", x)
for x in warns: print("WARN   ", x)
sys.exit(1 if errs else 0)
