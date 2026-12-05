"""Validate ads_page outputs against the task params. Exit 1 if any error.
python3 -I scripts/ads/validate_page.py PARAMS.json OUTDIR

Expects OUTDIR/<page_id>/page.json and OUTDIR/<page_id>/aNNN.json (one per ad); see work/types/ads_page.md.
"""
import json, os, re, sys

KINDS = set("retail_store mail_order manufacturer_brand patent_medicine services real_estate transport_travel bank_finance "
            "entertainment auction_or_public_sale legal_notice classified other not_an_ad".split())
FORMATS = {"display", "card", "classified", "legal", "reading_notice"}
UNITS = set("lb oz doz each pair yd gal qt pt bu bbl sack can pkg box bar bottle loaf ton cwt set suit pc week month year other".split())
SCHEMA = "ads_page/v2"
SCHEMAS = ("ads_page/v1", "ads_page/v2")


def check_items(d, e, warn):
    items = d.get("items")
    if not isinstance(items, list):
        e("items must be a list"); return
    if bool(d.get("has_prices")) != any(it.get("priced") for it in items):
        e("has_prices must equal (some item has priced: true)")
    if d.get("ad_kind") != "not_an_ad" and d.get("legible") != "no" and not items and not d.get("rates"):
        warn("no items - does the ad really name no product or service?")
    for j, it in enumerate(items):
        w = lambda s: e(f"item {j}: {s}")
        if not isinstance(it.get("priced"), bool): w("priced must be true/false")
        if it.get("priced") and not it.get("price_text") and not it.get("discount_text"): w("priced item needs price_text or discount_text")
        if it.get("priced") is False and any(it.get(k) is not None for k in ("price_cents", "price_high_cents", "regular_price_cents")):
            w("unpriced item must have null price fields")
        if not it.get("text") and not it.get("product"): w("item needs text or product")
        pc = it.get("price_cents")
        if pc is not None:
            if not isinstance(pc, (int, float)) or pc < 0: w("price_cents must be a non-negative number or null")
            elif pc > 100000 and d.get("ad_kind") != "bank_finance": warn(f"item {j}: price_cents={pc} (> $1,000) - check decimal point")
            pt = (it.get("price_text") or "").replace(",", "")
            digits = re.findall(r"\d+(?:\.\d+)?", pt)
            if digits and "?" not in pt:
                vals = {float(x) for x in digits} | {float(x) * 100 for x in digits}
                if not any(abs(v - pc) < 0.51 for v in vals) and not re.search(r"[½¼¾/]", pt):
                    warn(f"item {j}: price_cents={pc} not obviously derived from price_text {pt!r}")
        q = it.get("qty_for_price")
        if q is not None and (not isinstance(q, (int, float)) or q <= 0): w("qty_for_price must be > 0 or null")
        if it.get("unit") is not None and it.get("unit") not in UNITS: w(f"unit {it.get('unit')!r} not in vocabulary")
        if not isinstance(it.get("branded"), bool): w("branded must be true/false")
        if it.get("branded") and not it.get("brand"): w("branded=true but brand is empty")
    rates = d.get("rates", [])
    if not isinstance(rates, list):
        e("rates must be a list"); return
    for j, rt in enumerate(rates):
        if rt.get("kind") not in ("freight", "express", "passenger"): e(f"rate {j}: bad kind {rt.get('kind')!r}")
        if rt.get("mode") not in ("rail", "steamboat", "express", "interurban", "other"): e(f"rate {j}: bad mode {rt.get('mode')!r}")
        if not rt.get("rate_text"): e(f"rate {j}: rate_text required")
        if rt.get("unit") not in ("per_100lb", "per_ton", "per_car", "per_bbl", "per_bu", "per_head", "per_trip", "other", None):
            e(f"rate {j}: bad unit")


def overlap_frac(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    sm = min(area(a), area(b))
    return ix * iy / sm if sm > 0 else 0


def main():
    params, out = sys.argv[1:3]
    P = json.load(open(params))
    errs, warns = [], []
    n_ads_total = 0
    pages = {p["page_id"]: p for p in P["pages"]}
    present = {d for d in os.listdir(out) if os.path.isdir(os.path.join(out, d))} if os.path.isdir(out) else set()
    for x in sorted(present - set(pages)): errs.append(f"{x}: output folder not in params")
    for pid, p in pages.items():
        pdir = os.path.join(out, pid)
        E = lambda s, pid=pid: errs.append(f"{pid}: {s}")
        if not os.path.isdir(pdir) or not os.path.exists(os.path.join(pdir, "page.json")):
            E("missing page.json"); continue
        try:
            pg = json.load(open(os.path.join(pdir, "page.json")))
        except Exception as ex:
            E(f"page.json invalid JSON ({ex})"); continue
        if pg.get("schema") not in SCHEMAS: E(f"page.json schema must be {SCHEMA!r}")
        if pg.get("page_id") != pid: E("page.json page_id mismatch")
        if not isinstance(pg.get("transcriber"), dict) or not pg["transcriber"].get("who"): E("page.json transcriber.who missing")
        files = sorted(f for f in os.listdir(pdir) if f != "page.json" and f.endswith(".json"))
        bad = [f for f in files if not re.fullmatch(r"a\d{3}\.json", f)]
        for f in bad: E(f"unexpected file {f} (ad files are aNNN.json)")
        files = [f for f in files if f not in bad]
        if pg.get("fetch_failed"):
            if files: E("fetch_failed page has ad files")
            continue
        if pg.get("n_ads") != len(files): E(f"n_ads={pg.get('n_ads')} but {len(files)} ad files")
        ncol = pg.get("n_columns")
        if not isinstance(ncol, int) or ncol < 1: E("n_columns must be a positive integer"); ncol = None
        recs = []
        for f in files:
            aid = f"{pid}_{f[:-5]}"
            e = lambda s, aid=aid: errs.append(f"{aid}: {s}")
            warn = lambda s, aid=aid: warns.append(f"{aid}: {s}")
            try:
                d = json.load(open(os.path.join(pdir, f)))
            except Exception as ex:
                e(f"invalid JSON ({ex})"); continue
            if d.get("schema") not in SCHEMAS: e(f"schema must be {SCHEMA!r}")
            if d.get("schema") == "ads_page/v2":
                ft = d.get("full_text")
                if d.get("legible") != "no" and not (isinstance(ft, str) and ft.strip()):
                    e("full_text required (the whole ad, verbatim)")
                elif isinstance(ft, str):
                    norm = re.sub(r"\s+", "", ft)
                    for it in d.get("items") or []:
                        pt = it.get("price_text")
                        if pt and re.sub(r"\s+", "", pt) not in norm:
                            warn(f"price_text {pt!r} not found in full_text")
                if "section_heading" not in d: e("section_heading missing (use null if none)")
            if d.get("ad_id") != aid: e(f"ad_id must be {aid!r}")
            if d.get("page_id") != pid: e("page_id mismatch")
            for k in ("lccn", "pub_date", "page_seq"):
                if k in p and str(d.get(k)) != str(p[k]): e(f"{k} differs from params")
            b = d.get("bbox")
            if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)
                    and 0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1):
                e("bbox must be [x0, y0, x1, y1] page fractions with x0 < x1, y0 < y1"); b = None
            elif (b[2] - b[0]) * (b[3] - b[1]) < 0.0002:
                warn(f"bbox very small ({b}) - check it")
            c = d.get("columns")
            if not (isinstance(c, list) and len(c) == 2 and all(isinstance(v, int) for v in c) and 1 <= c[0] <= c[1]
                    and (ncol is None or c[1] <= ncol)):
                e("columns must be [first, last] within 1..n_columns"); c = None
            if d.get("format") not in FORMATS: e(f"bad format {d.get('format')!r}")
            if d.get("found_in") not in ("overview", "sweep"): e("found_in must be overview|sweep")
            if d.get("legible") not in ("yes", "partly", "no"): e("legible must be yes|partly|no")
            if d.get("ad_kind") not in KINDS: e(f"bad ad_kind {d.get('ad_kind')!r}")
            if d.get("ad_kind") == "not_an_ad": warn("ad_kind not_an_ad: delete the record unless there's a reason to keep it")
            if d.get("format") == "legal" and d.get("ad_kind") not in ("legal_notice", "bank_finance", "auction_or_public_sale", "real_estate"):
                warn(f"format legal with ad_kind {d.get('ad_kind')!r}")
            if not isinstance(d.get("advertiser"), dict): e("advertiser must be an object")
            if not isinstance(d.get("transcriber"), dict) or not d["transcriber"].get("who"): e("transcriber.who missing")
            check_items(d, e, warn)
            recs.append((aid, b, c, d))
            n_ads_total += 1
        # duplicates: heavily overlapping boxes
        for i in range(len(recs)):
            for j in range(i + 1, len(recs)):
                bi, bj = recs[i][1], recs[j][1]
                if bi and bj:
                    o = overlap_frac(bi, bj)
                    if o > 0.5:
                        warns.append(f"{recs[i][0]} and {recs[j][0]}: boxes overlap {o:.0%} of the smaller - same ad recorded twice?")
                    elif o > 0.15:
                        warns.append(f"{recs[i][0]} and {recs[j][0]}: boxes overlap {o:.0%} of the smaller - check the boxes")
        # column self-check
        if ncol:
            counts = [0] * ncol
            for _, _, c, _ in recs:
                if c: counts[c[0] - 1] += 1
            cr, co = pg.get("column_counts_records"), pg.get("column_counts_overview")
            if cr != counts: E(f"column_counts_records {cr} != counts from records {counts}")
            if not (isinstance(co, list) and len(co) == ncol): E("column_counts_overview must list one count per column")
            elif co != counts and not pg.get("page_notes"):
                E(f"overview counts {co} differ from records {counts}: fix records or explain in page_notes")
            elif co != counts:
                warns.append(f"{pid}: overview counts {co} differ from records {counts} (explained in page_notes?)")
        for k in ("tiles_viewed", "zooms"):
            if not isinstance(pg.get(k), int): E(f"page.json {k} must be an integer")
    print(f"{len(pages)} pages; {n_ads_total} ads; {len(errs)} errors; {len(warns)} warnings")
    for x in errs: print("ERROR  ", x)
    for x in warns: print("WARN   ", x)
    sys.exit(1 if errs else 0)


main()
