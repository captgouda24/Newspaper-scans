"""Standardize quantities after transcription (transcribers record what is printed; this script converts).

python3 -I scripts/ads/normalize_units.py output/ads_pilot/pilot_items.csv output/ads_pilot/pilot_items_std.csv

Adds: std_unit, std_qty (quantity the price buys, in std_unit), cents_per_std_unit, std_rule, and for bushel
prices of known commodities lb_per_bu and cents_per_lb. Rules: data/ref/units.csv (pattern matched against
size_text, then unit, then text) and data/ref/bushel_weights.csv. Unmatched rows keep the transcribed unit.
Nothing is overwritten: the transcribed fields stay as they are.
"""
import csv, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = list(csv.DictReader(open(ROOT / "data/ref/units.csv")))
BUW = list(csv.DictReader(open(ROOT / "data/ref/bushel_weights.csv")))
BASE = {"lb": ("lb", 1), "oz": ("lb", 1 / 16), "ton": ("lb", 2000), "cwt": ("lb", 100), "bu": ("bu", 1),
        "qt": ("qt", 1), "pt": ("qt", 0.5), "gal": ("qt", 4), "doz": ("each", 12), "each": ("each", 1),
        "pair": ("pair", 1), "yd": ("yd", 1), "bbl": ("bbl", 1), "week": ("week", 1), "month": ("month", 1), "year": ("year", 1)}


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def mixed(t):
    """'28 1/2' or '87 1-2' -> '28.5'; '116 3-10' -> '116.3'; '1/2' alone -> '0.5'; also the ½ ¼ ¾ characters."""
    t = t.replace("\u00bd", " 1/2").replace("\u00bc", " 1/4").replace("\u00be", " 3/4")
    t = re.sub(r"(\d+)\s+(\d+)\s*[/-]\s*(\d+)\b", lambda m: f"{int(m.group(1)) + int(m.group(2)) / int(m.group(3)):g}"
               if 0 < int(m.group(2)) < int(m.group(3)) else m.group(0), t)
    t = re.sub(r"(?<![\d.])(\d+)/(\d+)\b", lambda m: f"{int(m.group(1)) / int(m.group(2)):g}"
               if 0 < int(m.group(1)) < int(m.group(2)) else m.group(0), t)
    return t


def match(textv):
    t = mixed((textv or "").lower())
    for r in RULES:
        m = re.search(r["pattern"], t)
        if m:
            n = next((g for g in m.groups() if g), None) if m.groups() else None
            f = r["factor"]
            if "{n}" in f:
                if n is None:
                    continue
                f = eval(f.replace("{n}", n), {"__builtins__": {}})
            return r["std_unit"], float(f), r["pattern"]
    return None


def match_per(textv):
    """In free item text, only trust a unit that follows 'per', 'a' or 'by the' ('$1.50 per half cord'), so product
    words like 'Cord Tires' or 'Corded Lawns' aren't read as units."""
    for m in re.finditer(r"\b(?:per|a|by the)\s+(.{1,25})", (textv or "").lower()):
        hit = match(m.group(1))
        if hit:
            return hit
    return None


def main(inp, out):
    rows = list(csv.DictReader(open(inp)))
    extra = ["std_unit", "std_qty", "cents_per_std_unit", "std_rule", "lb_per_bu", "cents_per_lb"]
    n_std = 0
    for r in rows:
        for k in extra:
            r[k] = ""
        cents, q = fnum(r.get("price_cents")), fnum(r.get("qty_for_price")) or 1.0
        unit = (r.get("unit") or "").strip()
        hit = None
        if unit in BASE:
            hit = (*BASE[unit], f"unit:{unit}")
            # a printed pack size (e.g. "24-lb sack") overrides a count unit
            if unit in ("each", "other", "") or not unit:
                hit = match(r.get("size_text")) or hit
        else:
            hit = match(r.get("size_text")) or match(unit) or match_per(r.get("text"))
        if not hit:
            continue
        su, f, rule = hit
        r["std_unit"], r["std_qty"], r["std_rule"] = su, round(q * f, 6), rule
        if cents is not None and q * f > 0:
            r["cents_per_std_unit"] = round(cents / (q * f), 4)
            n_std += 1
            if su == "bu":
                prod = (r.get("product") or "") + " " + (r.get("text") or "")
                w = next((b for b in BUW if re.search(b["commodity_pattern"], prod.lower())), None)
                if w:
                    r["lb_per_bu"] = w["lb_per_bu"]
                    r["cents_per_lb"] = round(float(r["cents_per_std_unit"]) / float(w["lb_per_bu"]), 4)
    with open(out, "w", newline="") as fh:
        wtr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wtr.writeheader(); wtr.writerows(rows)
    priced = sum(1 for r in rows if fnum(r.get("price_cents")) is not None)
    print(f"{len(rows)} items; {priced} with price_cents; {n_std} converted to a standard unit ({n_std/max(priced,1):.0%})")
    from collections import Counter
    print("std units:", Counter(r["std_unit"] for r in rows if r["cents_per_std_unit"] != "").most_common())


if __name__ == "__main__":
    main(*sys.argv[1:3])
