#!/usr/bin/env python3
"""Compare ads_transcribe outputs from several effort levels on the same ads.
Usage: python3 compare.py <effort_dir> [adjudications.json]
<effort_dir>/<level>/out/<ad_id>.json for level in LEVELS.
Reference per ad and field = majority across levels (ties broken by adjudications.json, which maps "ad_id|field" -> value).
Fields: ad_kind, has_prices, advertiser (normalised), n_items, prices (sorted multiset of price_cents of priced items), n_rates.
Prints per-level agreement with the reference, and a list of contested cells for adjudication."""
import json, re, sys, collections
from pathlib import Path
D = Path(sys.argv[1]); ADJ = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
LEVELS = ["low", "medium", "high", "xhigh", "max", "sonnet", "haiku"]
def norm(s): return re.sub(r"[^a-z0-9]", "", (s or "").lower())
def feats(r):
    items = r.get("items") or []
    return {"ad_kind": r.get("ad_kind"), "has_prices": r.get("has_prices"),
            "advertiser": norm((r.get("advertiser") or {}).get("name")),
            "n_items": len(items),
            "prices": tuple(sorted(float(i["price_cents"]) for i in items if i.get("priced") and i.get("price_cents") is not None)),
            "n_rates": len(r.get("rates") or [])}
ads = sorted(p.stem for p in (D / "max" / "out").glob("*.json"))
F = {L: {a: feats(json.load(open(D / L / "out" / f"{a}.json"))) for a in ads if (D / L / "out" / f"{a}.json").exists()} for L in LEVELS}
fields = ["ad_kind", "has_prices", "advertiser", "prices", "n_items", "n_rates"]
score = {L: collections.Counter() for L in LEVELS}; contested = []
for a in ads:
    for f in fields:
        vals = {L: F[L][a][f] for L in LEVELS if a in F[L]}
        c = collections.Counter(vals.values()); top = c.most_common()
        key = f"{a}|{f}"
        if key in ADJ: ref = ADJ[key] if f != "prices" else tuple(sorted(float(x) for x in ADJ[key]))
        elif len(top) == 1 or top[0][1] > top[1][1]: ref = top[0][0]
        else: ref = None
        if len(top) > 1: contested.append((a, f, {L: v for L, v in vals.items()}, ref))
        for L, v in vals.items():
            score[L][f + "_n"] += 1
            if ref is not None and (v == ref or (f == "n_items" and abs(v - ref) <= max(1, 0.1 * ref))): score[L][f] += 1
print("level   " + "  ".join(f"{f[:10]:>10}" for f in fields))
for L in LEVELS:
    print(f"{L:7} " + "  ".join(f"{score[L][f]:>4}/{score[L][f+'_n']:<5}" for f in fields))
print(f"\ncontested cells: {len(contested)} (unresolved: {sum(1 for c in contested if c[3] is None)})")
json.dump([{"ad": a, "field": f, "values": {k: list(v) if isinstance(v, tuple) else v for k, v in vals.items()}, "ref": list(r) if isinstance(r, tuple) else r} for a, f, vals, r in contested],
          open(D / "contested.json", "w"), indent=1)
