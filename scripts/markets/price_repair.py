#!/usr/bin/env python3
"""Repair misread local prices after the fact: dropped decimal points, cents/dollars, unit mix-ups, fractions,
ranges and '?' digits. A prototype; nothing transcribed is changed.

Input: the flattened market_local rows (scripts/markets/commodities.py flatten -> prices.csv.gz) and the Chicago /
New York monthly benchmarks (claude/rail-price-regs: data/rail_price_regs/chicago_benchmarks.csv).

For every row we put the as-parsed dollars (usd) into the product's standard unit (v_std) and compare it with an
external reference for that product and month:
  ref_ext   Chicago (or NY) price that month x the product's typical local/Chicago ratio (by decade); for products
            without a benchmark, the median across all towns of that product, unit and year (else decade).
  ref_town  same paper, same product, other issues within 6 months: median of its in-band prices.
  ref_issue same issue, same product, other rows (other grades, other columns of a multi-town table): median of
            in-band prices.
A row is in band when |log10(value / ref_ext)| <= the product's tolerance T (2.5 robust SDs of the in-band spread,
clipped to 0.25..0.40 log10, i.e. a factor 1.8..2.5).

Rows out of band (or not parsed at all) get candidate readings:
  scale x100 / /100   dropped_decimal ("275" -> 2.75) when the text is 3+ bare digits, else cents_dollars
                      (for livestock, lb<->cwt: unit_lb_cwt)
  scale x10 / /10     decimal_shift
  other units         unit_<from>_<to>: lb, cwt, ton, bu, bbl, each (head), case (30 doz), doz
  text re-reads       range ("18 22" read as 18.22 -> 18@22c), fraction ("4 1/2c", "3 77 1/2", "11/2" -> 1 1/2),
                      illegible_digit ("3?c": only a '?' in the LAST digit is filled, with a round digit: 5 after
                      2 or 7 (25/75), else 0; confidence 'inferred'. Leading/middle '?' -> flagged 'illegible'),
  a printed lone 0 (a digit that failed to print, e.g. Dried Apples "0") -> flagged 'missing_print', never repaired.
  Every candidate is fixed by the text (a factor 10/100, a unit conversion, or a deterministic re-parse); nothing is
  ever adjusted toward the reference: the reference only chooses among these discrete readings.
                      unparsed (a bare number the parser could not place: cents or dollars by the reference)
A candidate is taken only when it is the single in-band reading (readings within 10% of each other count as one),
the next reading is at least MARGIN log10 further away, and neither ref_town nor ref_issue contradicts it. Then
repaired_value (dollars per the row's printed/assigned unit), repaired_std (per standard unit), repair_type and
repair_confidence (high: town or issue reference agrees, or 2+ rows of the same report need the same repair; medium:
external reference only) are filled; otherwise repair_type says why not (ambiguous, conflict, no_candidate).

  python3 scripts/markets/price_repair.py --prices prices.csv.gz --chicago chicago_benchmarks.csv --out DIR
writes DIR/repaired_rows.csv.gz (out-of-band and repaired rows, all columns), DIR/prevalence_*.csv, DIR/summary.json.
"""
import argparse, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commodities as C  # noqa: E402

CHI_STD = {"wheat": "bu", "corn": "bu", "oats": "bu", "potatoes": "bu", "hogs_live": "cwt", "cattle": "cwt",
           "butter": "lb", "eggs": "doz"}
LIVESTOCK = {"hogs_live", "cattle", "sheep", "calves", "lambs", "hogs_dressed"}
HEAD_LB = {"hogs_live": 220, "cattle": 1000, "sheep": 100, "calves": 200, "lambs": 80}
# prior penalty (log10) by reading: text re-reads and the as-parsed value first, factor-10 shifts last
PRIOR = {"as_parsed": 0, "fraction": 0, "range": 0, "illegible_digit": 0, "unparsed": 0, "dropped_decimal": .05,
         "cents_dollars": .10, "unit_lb_cwt": .10, "decimal_shift": .30}
UNIT_PRIOR = .15
# products too heterogeneous for a cross-town reference (mixed goods, grades or units under one name)
HETERO = {"other", "dry_goods", "junk_scrap", "hardware_supplies", "canned_goods", "other_grocery", "fish", "furs",
          "pelts", "hides", "buffalo_hides", "deerskins", "calfskins", "field_seed", "lumber", "liquor", "spices",
          "fruit_imported", "nuts", "livestock_other", "horses_mules", "calves", "veal", "game_birds", "wool",
          "broomcorn", "lime_cement", "paint_oil", "tobacco", "baking_supplies", "crackers_bread", "pickles", "candles",
          "meat_other", "fruit_dried_other", "vegetables_other", "fruit_fresh_other", "grain_other", "chop_feed",
          "feathers", "beans_green", "sweet_corn", "firewood", "coal", "soap", "apples", "starch", "tea", "coffee"}
MARGIN = 0.30          # log10: the runner-up must be at least 2x further from the reference than the best
MERGE = math.log10(1.10)


# ------------------------------------------------------------------ units

def lb_per(unit, product):
    if unit == "each" and product in HEAD_LB:
        return HEAD_LB[product]
    return C.lb_per_unit(unit, product)


def eggs_doz(unit):
    return {"doz": 1, "pack": 30, "case": 30, "each": 1 / 12}.get(unit)


def to_std(unit, product, std):
    """Factor f: dollars per `unit` * f = dollars per `std`. None if no conversion."""
    if not unit or not std:
        return None
    if unit == std:
        return 1.0
    if product == "eggs":
        a, b = eggs_doz(unit), eggs_doz(std)
        return b / a if a and b else None
    a, b = lb_per(unit, product), lb_per(std, product)
    return b / a if a and b else None


def alt_units(product, std):
    if product == "eggs":
        return ["doz", "case", "each"]
    out = [u for u in ("lb", "cwt", "ton", "bu", "bbl", "each") if lb_per(u, product)]
    return out if std in out else []


# ------------------------------------------------------------------ text re-reads

def fix_fractions(t):
    """Alternative texts for fractions the parser misses: '4 1/2c', '3 77 1/2', '11/2' (1 1/2), '621/2' (62 1/2)."""
    out = []
    s = str(t)
    if not re.search(r"\d\s*/\s*\d|[½¼¾⅛⅜⅝⅞⅓⅔]", s):
        return out
    # 'a b/c' attached to a letter: give the glyph the parser knows
    g = {(1, 2): "½", (1, 4): "¼", (3, 4): "¾", (1, 8): "⅛", (3, 8): "⅜", (5, 8): "⅝", (7, 8): "⅞"}
    a = re.sub(r"(\d)\s+(\d)/(\d)", lambda m: m.group(1) + g.get((int(m.group(2)), int(m.group(3))), m.group(0)[1:]), s)
    if a != s:
        out.append(("fraction", a))
    b = re.sub(r"(?<![\d ])(\d+)(\d)/(\d)\b", lambda m: m.group(1) + g.get((int(m.group(2)), int(m.group(3))), "/"), s)
    if b != s and "/" not in b:
        out.append(("fraction", b))
    # '3 77½' (dollars, cents and a fraction of a cent) -> 3.775 ; '4 22½@4 30' likewise on each side
    gl = "½¼¾⅛⅜⅝⅞"
    c = re.sub(r"(?<![\d.])\$?(\d{1,2})\s+(\d\d)\s*([%s])" % gl,
               lambda m: f"${int(m.group(1)) + (int(m.group(2)) + C.FRACS[m.group(3)]) / 100:.4f}", a)
    # '.12½' / '0.06½' -> .125 / 0.065 (the parser adds ½ dollar, not ½ of the last place)
    c = re.sub(r"(\d*)\.(\d+)\s*([%s])" % gl,
               lambda m: f"{(int(m.group(1) or 0) + (int(m.group(2)) + C.FRACS[m.group(3)]) / 10 ** len(m.group(2))):.5f}"
               + ("" if "$" in a or m.group(1) else ""), c)
    if c != a:
        out.append(("fraction", c))
    return out


def range_reads(t):
    """'18 22' (read as 18.22), '2530', '25 30c' -> a range."""
    s = str(t).strip()
    m = re.fullmatch(r"\$?(\d{1,3})\s+(\d{2,3})(c|¢| ?cts?\.?)?\.?", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 0 < a < b <= a * 1.6:
            return [("range", f"{a}@{b}{m.group(3) or ''}")]
    m = re.fullmatch(r"\$?(\d{1,2})[ ,.](\d\d)\s+\$?(\d{1,2})[ ,.](\d\d)", s)     # '1 50 1 60' (no 'to')
    if m:
        a, b = int(m.group(1)) + int(m.group(2)) / 100, int(m.group(3)) + int(m.group(4)) / 100
        if 0 < a < b <= a * 1.6:
            return [("range", f"${a:.2f}@{b:.2f}")]
    m = re.fullmatch(r"(\d{2})(\d{2})", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 0 < a < b <= a * 1.6:
            return [("range", f"{a}@{b}")]
    return []


def qmark_fill(t):
    """A '?' that is the LAST digit of its number is filled with a round digit (after 2 or 7: 5, giving 25/75;
    otherwise 0, giving 00/50/x0). Any other '?' (a leading or middle digit, or a lone '?') -> None: flag it, since
    choosing that digit would only be fitting the value to the reference."""
    s = str(t)
    if "?" not in s:
        return None
    if re.search(r"(?<!\d)\?|\?(?=\s*[\d½¼¾⅛⅜⅝⅞/])", s):
        return None
    # after a run of 2+ digits that is a whole number (not cents after '$1 ' or '.'), the doubtful place is a
    # fraction ('12?c' is 12½c, not 125c); otherwise a round last digit
    def fill(m):
        run, pre = m.group(2), m.group(1)
        if len(run) >= 2 and not re.search(r"[.,]$|\d\s$", pre):
            return pre + run + "½"
        return pre + run + ("5" if run[-1] in "27" else "0")
    f = re.sub(r"(^|.*?[^\d])(\d+)\?", fill, s) if re.match(r"\d", s) is None else re.sub(
        r"(^|[^\d]*?)(\d+)\?", fill, s)
    if missing_print(f):
        return None
    # the filled range must still be a range (low <= high <= 1.6 x low): '7to7?' is 7 to 7 3/4, not 7 to 75
    sides = [x for x in re.split(r"@|to|\ba\b|-|—|–", f.replace("$", "")) if x.strip()]
    if len(sides) == 2:
        try:
            lo, hi = (float(x.strip().replace(" ", ".").replace(",", ".").rstrip("c.")) for x in sides)
        except ValueError:
            return f
        if not (lo <= hi <= 1.6 * lo):
            return None
    return f


MISSING = re.compile(r"(?:^|[@\-—–]|\bto\b|\ba\b)\s*\$?\s*\.?0+\s*c?\.?\s*(?=$|[@\-—–]|\bto\b|\ba\b)")


def missing_print(t):
    """A lone '0' (or '00', '.0', '$0') standing for a price or one side of a range: a digit that failed to print
    (e.g. Dried Apples '0'). Flagged as missing, never repaired."""
    return bool(MISSING.search(str(t).strip().lower())) if isinstance(t, str) else False


# ------------------------------------------------------------------ references

def load(prices, chicago):
    p = pd.read_csv(prices, low_memory=False, dtype={"lccn": str})
    p = p[p.reading == "first"].reset_index(drop=True)
    prods = C.PRODUCTS
    p["std"] = [CHI_STD.get(pr) or (prods.get(pr, {}).get("default_unit") if isinstance(pr, str) else None) or u
                for pr, u in zip(p["product"], p["unit"])]
    p["unit_qty"] = pd.to_numeric(p.unit_qty, errors="coerce").fillna(1).replace(0, 1)
    f = [to_std(u, pr, s) if isinstance(u, str) else None for u, pr, s in zip(p.unit, p["product"], p["std"])]
    p["f_std"] = np.array([x if x is not None else np.nan for x in f]) / p.unit_qty
    # unit not convertible: compare within the printed unit
    p["key_unit"] = np.where(p.f_std.notna(), p["std"], p.unit)
    p["f_key"] = p.f_std.fillna(1 / p.unit_qty)
    p["v"] = p.usd * p.f_key
    p["ym"] = p.date.str[:7]
    p["year"] = p.date.str[:4].astype(int)
    p["decade"] = p.year // 10 * 10
    p["t"] = pd.to_datetime(p.date, errors="coerce")
    c = pd.read_csv(chicago)
    p = p.merge(c[["product", "ym", "usd"]].rename(columns={"usd": "chi"}), on=["product", "ym"], how="left")
    p.loc[p.key_unit != p["product"].map(CHI_STD), "chi"] = np.nan
    return p


def references(p):
    """ref_ext and the product tolerance T. Two passes: the first reference is robust medians of as-parsed values;
    the in-band flag from it selects the values for town / issue references."""
    lr = np.log10(p.v / p.chi)
    ok = lr.between(-1, 1)
    k = (p[ok].assign(lr=lr[ok]).groupby(["product", "decade"]).lr.median().rename("k"))
    p = p.join(k, on=["product", "decade"])
    kp = p[ok].assign(lr=lr[ok]).groupby("product").lr.median()
    p["k"] = p.k.fillna(p["product"].map(kp))
    ref_chi = p.chi * 10 ** p.k
    # cross-town median by product x key unit x year, else decade (only rows with a value)
    have = p[p.v > 0]
    def med(keys, n=8):
        g = have.groupby(keys).v.agg(["median", "size"])
        return g["median"].where(g["size"] >= n)
    my = p.join(med(["product", "key_unit", "year"]).rename("ry"), on=["product", "key_unit", "year"])["ry"]
    md = p.join(med(["product", "key_unit", "decade"]).rename("rd"), on=["product", "key_unit", "decade"])["rd"]
    p["ref_ext"] = ref_chi.fillna(my).fillna(md)
    p["ref_src"] = np.where(ref_chi.notna(), "chicago", np.where(my.notna(), "towns_year",
                                                                  np.where(md.notna(), "towns_decade", "")))
    p["dev"] = np.log10(p.v / p.ref_ext)
    # tolerance by product: 2.5 robust SD of in-band deviations, clipped
    T = {}
    for pr, g in p[p.dev.abs() < 0.5].groupby("product"):
        d = g.dev
        mad = 1.4826 * (d - d.median()).abs().median()
        T[pr] = float(np.clip(2.5 * mad, 0.25, 0.40))
    p["tol"] = p["product"].map(T).fillna(0.35)
    # a cross-town reference must agree with the product's typical price (commodity_products.csv) within 3x, and
    # the product must be homogeneous enough; otherwise the row is out of scope for repair (prevalence still counted)
    typ = {k: float(v["typical_usd"]) for k, v in C.PRODUCTS.items() if v.get("typical_usd")}
    tu = [typ.get(pr, np.nan) * (to_std(C.PRODUCTS[pr]["default_unit"], pr, ku) or np.nan)
          if isinstance(pr, str) and pr in typ and isinstance(ku, str) else np.nan
          for pr, ku in zip(p["product"], p["key_unit"])]
    agree = (np.abs(np.log10(p.ref_ext / np.array(tu, dtype=float))) <= math.log10(3))
    p["in_scope"] = (p.ref_src == "chicago") | ((p.ref_src != "") & agree & ~p["product"].isin(HETERO))
    p["in_band"] = p.dev.abs() <= p["tol"]
    return p


def local_refs(p):
    """ref_town: same paper/product/unit, other issues within 183 days, in-band values. ref_issue: same issue,
    product, unit, other rows, in-band values."""
    p["ref_town"] = np.nan
    p["ref_issue"] = np.nan
    good = p[p.in_band & p.t.notna()]
    gi = good.groupby(["lccn", "product", "key_unit"])
    for key, idx in p[p["product"].notna()].groupby(["lccn", "product", "key_unit"]).groups.items():
        if key not in gi.groups:
            continue
        g = good.loc[gi.groups[key]]
        tv, vv, iss = g.t.values.astype("datetime64[D]").astype(np.int64), g.v.values, g.issue.values
        for i in idx:
            t = p.at[i, "t"]
            if pd.isna(t):
                continue
            ti = np.datetime64(t, "D").astype(np.int64)
            m = (np.abs(tv - ti) <= 183) & (iss != p.at[i, "issue"])
            if m.sum() >= 2:
                p.at[i, "ref_town"] = float(np.median(vv[m]))
    gg = p[p.in_band].groupby(["issue", "product", "key_unit"])
    for key, idx in p[p["product"].notna()].groupby(["issue", "product", "key_unit"]).groups.items():
        if key not in gg.groups or len(idx) < 2:
            continue
        g = p.loc[gg.groups[key]]
        for i in idx:
            vals = g.v[g.index != i]
            if len(vals):
                p.at[i, "ref_issue"] = float(vals.median())
    return p


# ------------------------------------------------------------------ candidates

def bare_digits(t):
    return bool(re.fullmatch(r"\s*\d{3,}\s*\.?", str(t)))


def candidates(r):
    """List of (type, value per key unit, value per row unit)."""
    out = []
    pr, v, fk = r["product"], r["v"], r["f_key"]
    txt = r["price_text"] if isinstance(r["price_text"], str) else ""
    ref_row = r["ref_ext"] / fk if r["ref_ext"] > 0 and fk > 0 else None   # reference in the row's unit
    if v > 0:
        out.append(("as_parsed", v))
        for f in (100, 0.01):
            if pr in LIVESTOCK and r["key_unit"] == "cwt":
                ty = "unit_lb_cwt"
            elif f == 0.01 and bare_digits(txt):
                ty = "dropped_decimal"
            else:
                ty = "cents_dollars"
            out.append((ty, v * f))
        for f in (10, 0.1):
            out.append(("decimal_shift", v * f))
        cur = r["unit"] if isinstance(r["unit"], str) else None
        for u in alt_units(pr, r["key_unit"]) if cur else []:
            if u == cur:
                continue
            a = to_std(u, pr, r["key_unit"])
            if a:
                out.append((f"unit_{cur}_{u}", r["usd"] / r["unit_qty"] * a))
    # text re-reads (parse with the reference as the typical price, so bare numbers resolve to cents or dollars)
    if txt and ref_row:
        reads = fix_fractions(txt) + range_reads(txt)
        for ty, alt in reads:
            lo, hi, fl = C.parse_price(alt, ref_row)
            if lo is not None:
                out.append((ty, (lo + hi) / 2 * fk))
        if "?" in txt:
            alt = qmark_fill(txt)
            lo, hi, fl = C.parse_price(alt, ref_row) if alt else (None, None, None)
            if lo is not None:
                out.append(("illegible_digit", (lo + hi) / 2 * fk))
        if not (v > 0) and r["price_flag"] == "unparsed":
            lo, hi, fl = C.parse_price(txt, ref_row)
            if lo is not None:
                out.append(("unparsed", (lo + hi) / 2 * fk))
    return out


def decide(r, cands):
    """-> (type, value per key unit, confidence, note)."""
    ref, T = r["ref_ext"], r["tol"]
    sc = sorted(((abs(math.log10(c / ref)), ty, c) for ty, c in cands if c > 0), key=lambda x: x[0] + prior(x[1]))
    if not sc:
        return "no_candidate", None, "", ""
    # merge readings within 10% of each other; a group scores its best (deviation + prior)
    groups = []
    for d, ty, c in sc:
        for g in groups:
            if abs(math.log10(c / g["c"])) <= MERGE:
                g["types"].append(ty)
                break
        else:
            groups.append({"d": d, "c": c, "types": [ty], "s": d + prior(ty)})
    groups.sort(key=lambda g: g["s"])
    inb = [g for g in groups if g["d"] <= T]
    note = "; ".join(f"{'/'.join(sorted(set(g['types'])))}={g['c']:.4g}({g['d']:+.2f})" for g in groups[:4])
    if not inb:
        return "no_candidate", None, "", note
    best = inb[0]
    types = list(best["types"])
    if len(inb) > 1 or (len(groups) > 1 and groups[1]["s"] - best["s"] < MARGIN) or (
            best["s"] - best["d"] >= PRIOR["decimal_shift"] - 1e-9 and not any(
                x > 0 and abs(math.log10(best["c"] / x)) <= T for x in (r["ref_town"], r["ref_issue"]))):
        # (a factor-10 shift is taken only when the town or issue reference confirms it)
        # second in-band reading: try the local references to break the tie
        loc = [x for x in (r["ref_town"], r["ref_issue"]) if x > 0]
        if loc:
            fits = [g for g in inb if all(abs(math.log10(g["c"] / x)) <= T for x in loc)]
            if len(fits) == 1:
                g = fits[0]
                ty = sorted(set(g["types"]), key=_prio)[0]
                return ty, g["c"], "low", note + " | tie broken by town/issue"
        return "ambiguous", None, "", note
    if not types:
        return "ambiguous", None, "", note
    ty = sorted(set(types), key=_prio)[0]
    loc = [x for x in (r["ref_town"], r["ref_issue"]) if x > 0]
    if loc and any(abs(math.log10(best["c"] / x)) > T for x in loc):
        return "conflict", None, "", note + " | town/issue reference disagrees"
    conf = "high" if loc else "medium"
    return ty, best["c"], conf, note


def prior(t):
    return UNIT_PRIOR if t.startswith("unit_") and t != "unit_lb_cwt" else PRIOR.get(t, 0.1)


def _prio(t):
    order = ["as_parsed", "illegible_digit", "unparsed", "fraction", "range", "dropped_decimal", "unit_lb_cwt",
             "cents_dollars", "unit", "decimal_shift"]
    return order.index("unit" if t.startswith("unit_") and t != "unit_lb_cwt" else t) if (
        t in order or t.startswith("unit_")) else len(order)


def family(t):
    if t.startswith("unit_"):
        return "unit_mismatch"
    return t


# ------------------------------------------------------------------ main

def run(a):
    p = load(a.prices, a.chicago)
    p = references(p)
    print(f"rows {len(p):,}; with a reference {p.ref_ext.notna().sum():,}; in band {p.in_band.sum():,}", flush=True)
    p = local_refs(p)
    print("local references done", flush=True)
    cols = {"repair_type": [], "repaired_std": [], "repair_confidence": [], "repair_note": []}
    need = (~p.in_band) & p.ref_ext.notna() & p["product"].notna() & p.price_text.notna() & p.in_scope
    for i, r in p.iterrows():
        if not need[i]:
            ty = "" if r.in_band else ("no_reference" if pd.isna(r.ref_ext) else
                                       "out_of_scope" if not r.in_scope else "")
            cols["repair_type"].append(ty); cols["repaired_std"].append(np.nan)
            cols["repair_confidence"].append(""); cols["repair_note"].append("")
            continue
        if missing_print(r["price_text"]):
            ty, val, conf, note = "missing_print", None, "", "a printed 0 (digit failed to print): not repaired"
        elif "?" in str(r["price_text"]) and not qmark_fill(r["price_text"]):
            ty, val, conf, note = "illegible", None, "", "'?' in a leading or middle digit: not repaired"
        else:
            ty, val, conf, note = decide(r, candidates(r))
            if ty == "illegible_digit" and val is not None:
                conf = "inferred"
            elif ty == "decimal_shift" and val is not None:
                conf = "low"        # hand check: 2 of 6 right (product misclassified, fraction+unit combos)
        if ty == "as_parsed":        # cannot happen (out of band) but keep it safe
            ty, val, conf = "ambiguous", None, ""
        cols["repair_type"].append(ty); cols["repaired_std"].append(val if val is not None else np.nan)
        cols["repair_confidence"].append(conf); cols["repair_note"].append(note)
    for k, v in cols.items():
        p[k] = v
    # dollars per repaired_unit: the row's unit, or for a unit repair the unit the number is really quoted in
    ru, rv = [], []
    for ty, rs, v, u, pr, ku, fk in zip(p.repair_type, p.repaired_std, p.v, p.unit, p["product"], p.key_unit, p.f_key):
        if not rs > 0:
            ru.append(""); rv.append(np.nan); continue
        if isinstance(ty, str) and ty.startswith("unit_"):
            y = ("lb" if not v > 0 or rs > v else "cwt") if ty == "unit_lb_cwt" else ty.split("_")[-1]
            f = to_std(y, pr, ku)
            ru.append(y); rv.append(rs / f if f else np.nan)
        else:
            ru.append(u if isinstance(u, str) else ""); rv.append(rs / fk)
    p["repaired_unit"], p["repaired_value"] = ru, rv
    # report consistency: 2+ other rows of the same report with the same repair -> high
    rep = p[p.repaired_std.notna()].groupby(["issue", "report", "repair_type"]).size().rename("n_same")
    p = p.join(rep, on=["issue", "report", "repair_type"])
    p.loc[(p.n_same >= 3) & (p.repair_confidence == "medium"), "repair_confidence"] = "high"
    # a printed 0 standing for a price is flagged even when the other side of the range is in band
    mp = p.price_text.map(missing_print)
    p.loc[mp, ["repair_type", "repair_note"]] = ["missing_print", "a printed 0 (digit failed to print)"]
    p.loc[mp, ["repaired_std", "repair_confidence"]] = [np.nan, ""]
    p["repair_family"] = p.repair_type.map(lambda t: family(t) if isinstance(t, str) else "")
    # the current analysis filter: town price outside 0.2-2x Chicago (benchmark products, standard unit)
    raw = p.v / p.chi
    p["chi_ratio"] = raw
    p["drop_02_2"] = p.chi.notna() & p.v.notna() & ~raw.between(0.2, 2.0)
    rr = p.repaired_std / p.chi
    p["rescued_02_2"] = p.drop_02_2 & rr.between(0.2, 2.0)
    return attach_check(p, a.prices)


def attach_check(p, prices):
    """The independent second reading of the same issue (task *_R), where one exists: its as-parsed dollars for the
    same commodity + grade (k-th occurrence in the issue). check_usd agreeing with repaired_value means the first
    reader mis-transcribed and the repair recovers the print; agreeing with usd means the print itself reads so."""
    c = pd.read_csv(prices, low_memory=False, usecols=["issue", "reading", "commodity_text", "grade_text", "price_text",
                                                        "usd"])
    c = c[c.reading == "check"].copy()
    key = ["issue", "commodity_text", "grade_text"]
    for d in (c, p):
        for k in key[1:]:
            d[k + "_k"] = d[k].fillna("").astype(str).str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
        d["occ"] = d.groupby(["issue", "commodity_text_k", "grade_text_k"]).cumcount()
    m = c.rename(columns={"usd": "check_usd", "price_text": "check_price_text"})[
        ["issue", "commodity_text_k", "grade_text_k", "occ", "check_usd", "check_price_text"]]
    has = set(c.issue)
    p = p.merge(m, on=["issue", "commodity_text_k", "grade_text_k", "occ"], how="left")
    p["has_check_issue"] = p.issue.isin(has)
    return p.drop(columns=["commodity_text_k", "grade_text_k", "occ"])


def summarize(p, out):
    out.mkdir(parents=True, exist_ok=True)
    s = {}
    s["rows_first_reading"] = len(p)
    s["rows_with_reference"] = int(p.ref_ext.notna().sum())
    s["rows_with_value"] = int((p.v > 0).sum())
    s["rows_in_band_as_parsed"] = int(p.in_band.sum())
    oob = p[p.ref_ext.notna() & ~p.in_band & p.price_text.notna() & p["product"].notna()]
    s["rows_out_of_band_or_unparsed"] = len(oob)
    rep = p[p.repaired_std.notna()]
    s["rows_repaired"] = len(rep)
    s["repaired_by_confidence"] = rep.repair_confidence.value_counts().to_dict()
    s["out_of_band_by_outcome"] = oob.repair_family.value_counts().to_dict()
    b = p[p.chi.notna() & p.v.notna()]
    s["benchmark_rows"] = len(b)
    s["dropped_by_0.2_2x_filter"] = int(p.drop_02_2.sum())
    s["rescued_of_dropped"] = int(p.rescued_02_2.sum())
    s["rescued_of_dropped_high"] = int((p.rescued_02_2 & (p.repair_confidence == "high")).sum())
    (out / "summary.json").write_text(json.dumps(s, indent=1, default=int))
    # prevalence: type x decade (all rows with a reference), shares of rows with a reference
    p2 = p[p.ref_ext.notna()].copy()
    p2["outcome"] = np.where(p2.in_band, "in_band", p2.repair_family.replace("", "not_attempted"))
    t = pd.crosstab(p2.outcome, p2.decade, margins=True)
    t.to_csv(out / "prevalence_by_decade.csv")
    t2 = pd.crosstab(p2.outcome, p2.ref_src, margins=True)
    t2.to_csv(out / "prevalence_by_reference.csv")
    t3 = pd.crosstab(p[p.drop_02_2].repair_family.replace("", "none"), p[p.drop_02_2]["product"], margins=True)
    t3.to_csv(out / "dropped_02_2_by_outcome_product.csv")
    t4 = pd.crosstab(rep.repair_type, rep.repair_confidence, margins=True)
    t4.to_csv(out / "repairs_by_type_confidence.csv")
    # text-shape prevalence (independent of the reference)
    txt = p.price_text.fillna("").astype(str)
    shp = {"question_mark_digit": txt.str.contains(r"\?"), "bracketed_guess": txt.str.contains(r"\["),
           "fraction_glyph_or_slash": txt.str.contains(r"[½¼¾⅛⅜⅝⅞⅓⅔]|\d/\d"),
           "range": txt.str.contains(r"\d\s*(?:@|to|a|-|—|–)\s*\$?\.?\d"),
           "bare_number_no_unit_mark": txt.str.fullmatch(r"\s*\d+\s*"),
           "bare_3plus_digits": txt.str.fullmatch(r"\s*\d{3,}\s*"),
           "space_separated_pair": txt.str.fullmatch(r"\s*\$?\d{1,3}\s+\d{2,3}\s*")}
    pd.DataFrame({k: [int(v.sum()), float(v.mean())] for k, v in shp.items()}, index=["rows", "share"]).T.to_csv(
        out / "text_shapes.csv")
    keep = ["task_id", "issue", "lccn", "date", "page_seq", "report", "row", "market_place", "commodity_text",
            "grade_text", "price_text", "per_text", "product", "unit", "unit_qty", "unit_source", "usd", "price_flag",
            "price_check", "key_unit", "v", "chi", "ref_ext", "ref_src", "ref_town", "ref_issue", "dev", "tol",
            "repaired_value", "repaired_unit", "repaired_std", "repair_type", "repair_confidence", "repair_note", "n_same",
            "chi_ratio", "drop_02_2", "rescued_02_2", "in_scope", "decade", "check_price_text", "check_usd"]
    sub = p[(~p.in_band & p.ref_ext.notna() & p.price_text.notna()) | p.repaired_std.notna()]
    sub[keep].to_csv(out / "repaired_rows.csv.gz", index=False, compression="gzip", float_format="%.5g")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prices", required=True)
    ap.add_argument("--chicago", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "output" / "price_repair"))
    ap.add_argument("--all-rows", help="also write every row with the repair columns here (csv.gz)")
    a = ap.parse_args()
    p = run(a)
    s = summarize(p, Path(a.out))
    if a.all_rows:
        p.drop(columns=["t"]).to_csv(a.all_rows, index=False, compression="gzip", float_format="%.6g")
    print(json.dumps(s, indent=1, default=int))


if __name__ == "__main__":
    main()
