import json, os
OUT = "/tmp/claude-0/s/359286754046/scratchpad/apt/out"
P = {p["page_id"]: p for p in json.load(open("/tmp/claude-0/s/359286754046/scratchpad/apt/params.json"))["pages"]}
WHO = {"who": "Claude (ads_page test)", "model_note": "claude-opus-5-5", "zoom_used": False}

def I(text, product, price=None, cents=None, q=None, unit=None, brand=None, reg=None, disc=None, hi=None, size=None, adv=None, leg="yes"):
    priced = price is not None or disc is not None
    it = {"text": text, "product": product, "brand": brand, "branded": brand is not None, "priced": priced,
          "price_text": price, "price_cents": cents if priced else None, "price_high_cents": hi if priced else None,
          "is_range": hi is not None, "qty_for_price": (q if q is not None else (1 if cents is not None else None)) if priced else None,
          "unit": unit, "size_text": size, "regular_price_cents": reg if priced else None, "discount_text": disc, "legible": leg}
    if adv: it["advertiser"] = adv
    return it

def R(text, mode, kind, rate_text, cents=None, unit="per_trip", origin=None, dest=None, comm=None, rt=False, valid=None):
    return {"text": text, "mode": mode, "kind": kind, "origin": origin, "destination": dest, "commodity": comm,
            "rate_text": rate_text, "rate_cents": cents, "unit": unit, "round_trip": rt, "valid_text": valid}

def page(pid, ncol, ads, overview_counts, tiles, zooms, notes=""):
    p = P[pid]; d = os.path.join(OUT, pid); os.makedirs(d, exist_ok=True)
    for f in os.listdir(d): os.remove(os.path.join(d, f))
    counts = [0] * ncol
    for k, a in enumerate(ads, 1):
        (bbox, cols, fmt, kind, adv, items), kw = a[:6], (a[6] if len(a) > 6 else {})
        name, addr, town, state = (list(adv) + [None] * 4)[:4]
        r = {"schema": "ads_page/v1", "page_id": pid, "ad_id": f"{pid}_a{k:03d}", "lccn": p["lccn"], "pub_date": p["pub_date"],
             "page_seq": p["page_seq"], "bbox": bbox, "columns": cols, "format": fmt, "found_in": kw.get("found", "overview"),
             "legible": kw.get("leg", "yes"), "cut_off": kw.get("cut", False), "ad_kind": kind,
             "contains_market_table": kw.get("mkt", False), "has_prices": any(i["priced"] for i in items),
             "advertiser": {"name": name, "address_text": addr, "town": town, "state": state,
                            "branch_or_chain": False, "phone_text": kw.get("phone")},
             "sale_dates_text": kw.get("dates"), "items": items, "rates": kw.get("rates", []),
             "notes": kw.get("notes", ""), "transcriber": dict(WHO, zoom_used=kw.get("zoom", False))}
        counts[cols[0] - 1] += 1
        json.dump(r, open(os.path.join(d, f"a{k:03d}.json"), "w"), indent=1)
    json.dump({"schema": "ads_page/v1", "page_id": pid, "lccn": p["lccn"], "pub_date": p["pub_date"], "page_seq": p["page_seq"],
               "fetch_failed": False, "n_columns": ncol, "n_ads": len(ads), "column_counts_overview": overview_counts,
               "column_counts_records": counts, "tiles_viewed": tiles, "zooms": zooms, "page_notes": notes,
               "transcriber": {"who": WHO["who"], "model_note": WHO["model_note"]}}, open(os.path.join(d, "page.json"), "w"), indent=1)
    print(pid, len(ads), counts, overview_counts)
