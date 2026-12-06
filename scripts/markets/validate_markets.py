"""Validate market_tables outputs against the task params. Exit 1 if any error.
python3 -I scripts/markets/validate_markets.py PARAMS.json OUTDIR

Expects OUTDIR/<page_id>/page.json for every page in params and OUTDIR/<page_id>/mNNN.json per report;
see work/types/market_tables.md.
"""
import json, os, re, sys

SCHEMA = "market_tables/v1"
REPORT_TYPES = set("local_produce city_grain_provisions futures live_stock cotton tobacco money_gold_exchange "
                   "securities retail_prices prose_report other".split())
MONEY = {"cents", "dollars", "shillings", "pence", "other"}
PER = set("bu lb cwt ton doz bbl head bale gal sack box crate each pair cord other".split())
SIDES = {"buying", "selling", "bid", "asked", "sales", "unspecified"}
FRAC = {"1/8": .125, "1/4": .25, "3/8": .375, "1/2": .5, "5/8": .625, "3/4": .75, "7/8": .875,
        "½": .5, "¼": .25, "¾": .75, "⅛": .125, "⅜": .375, "⅝": .625, "⅞": .875, "1/3": 1 / 3, "2/3": 2 / 3}


def numbers_in(text):
    """Every number a price text could mean, including mixed fractions ('1.02 1/4' -> 1.0225, '12 1/2' -> 12.5)."""
    t = (text or "").replace(",", "")
    vals = set()
    for m in re.finditer(r"(\d+(?:\.\d+)?)(?:\s*-?\s*(\d/\d|[½¼¾⅛⅜⅝⅞]))?", t):
        base = float(m.group(1))
        vals.add(base)
        f = m.group(2)
        if f and f in FRAC:
            if "." in m.group(1):              # 1.02 1/4 -> 1.0225 (fraction of the last decimal place)
                places = len(m.group(1).split(".")[1])
                vals.add(round(base + FRAC[f] / 10 ** places, 6))
            vals.add(base + FRAC[f])
    for m in re.finditer(r"(\d+) (\d{2})(?![\d/])", t):   # "$28 50": dollars and cents printed with a space
        vals.add(float(m.group(1) + "." + m.group(2)))
    for f, v in FRAC.items():                  # a bare fraction: "1/2" or "½"
        if re.search(r"(?<![\d/])" + re.escape(f) + r"(?![\d/])", t):
            vals.add(v)
    return vals


def check_report(d, page, e, warn):
    if d.get("schema") != SCHEMA: e(f"schema must be {SCHEMA}")
    for k in ("lccn", "pub_date", "page_seq"):
        if str(d.get(k)) != str(page.get(k)): e(f"{k} {d.get(k)!r} does not match params {page.get(k)!r}")
    b = d.get("bbox")
    if not (isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)
            and 0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1):
        e("bbox must be [x0, y0, x1, y1] page fractions with x0 < x1, y0 < y1")
    c = d.get("columns")
    if not (isinstance(c, list) and len(c) == 2 and all(isinstance(v, int) and v >= 1 for v in c) and c[0] <= c[1]):
        e("columns must be [first, last], integers from 1")
    if d.get("report_type") not in REPORT_TYPES: e(f"report_type {d.get('report_type')!r} not allowed")
    if d.get("legible") not in ("yes", "partly", "no"): e("legible must be yes, partly or no")
    if not isinstance(d.get("cut_off"), bool): e("cut_off must be true/false")
    if not isinstance(d.get("deferred"), bool): e("deferred must be true/false")
    full = d.get("full_text") or ""
    if not full.strip() and d.get("legible") != "no": e("full_text is required")
    rows = d.get("rows")
    if not isinstance(rows, list): e("rows must be a list"); return 0
    if d.get("deferred"):
        if d.get("report_type") != "securities": e("deferred is allowed only for securities tables")
        if (d.get("n_lines") or 0) < 150: warn("deferred table with n_lines < 150: transcribe it instead")
        return 0
    if not rows and d.get("legible") != "no": warn("report has no rows: does it really print no prices?")
    fullnums = numbers_in(full)
    for j, r in enumerate(rows):
        w = lambda s: e(f"row {j}: {s}")
        if not r.get("commodity_text"): w("commodity_text required")
        if not r.get("commodity"): w("commodity required")
        if not r.get("price_text"): w("price_text required (use the printed words, e.g. 'nominal')")
        lo, hi = r.get("price_low"), r.get("price_high")
        if (lo is None) != (hi is None): w("price_low and price_high must both be numbers or both null")
        if lo is not None:
            if not all(isinstance(v, (int, float)) and v >= 0 for v in (lo, hi)): w("prices must be non-negative numbers")
            elif lo > hi: w("price_low > price_high")
            else:
                pt = r.get("price_text") or ""
                if "?" in pt: w("price_text has '?' but prices are filled: leave them null")
                vals = numbers_in(pt)
                for v in sorted({lo, hi}):
                    if not any(abs(v - x) < 1e-6 for x in vals):
                        warn(f"row {j}: {v} not found in price_text {pt!r}")
                    elif not any(abs(v - x) < 1e-6 for x in fullnums):
                        warn(f"row {j}: {v} not found in full_text")
            if r.get("money_unit") not in MONEY: w(f"money_unit {r.get('money_unit')!r} not in {sorted(MONEY)}")
        elif r.get("money_unit") not in MONEY | {None}: w("bad money_unit")
        if r.get("per_unit") not in PER | {None}: w(f"per_unit {r.get('per_unit')!r} not in vocabulary")
        if r.get("per_unit") and not r.get("per_text"): w("per_unit set but per_text empty: don't fill in a customary unit")
        if r.get("side") not in SIDES: w(f"side {r.get('side')!r} not in {sorted(SIDES)}")
        if r.get("legible") not in ("yes", "partly"): w("legible must be yes or partly")
        # plausibility, in cents per customary unit, only when units are unambiguous
        com, pu, mu = (r.get("commodity") or "").lower(), r.get("per_unit"), r.get("money_unit")
        if lo is not None and mu in ("cents", "dollars"):
            cents = hi * (100 if mu == "dollars" else 1)
            rng = None
            if com.startswith(("wheat", "corn", "oats", "rye", "barley")) and pu == "bu": rng = (5, 400)
            if com.startswith("hogs") and pu == "cwt": rng = (150, 3000)
            if com.startswith("eggs") and pu == "doz": rng = (3, 120)
            if com.startswith("cotton") and pu == "lb": rng = (3, 60)
            if rng and not rng[0] <= cents <= rng[1]:
                warn(f"row {j}: {com} at {cents:g} cents per {pu} is outside {rng}: check the decimal point and money_unit")
    return len(rows)


def main():
    params, out = sys.argv[1], sys.argv[2]
    P = json.load(open(params))
    errors, warnings, nq = [], [], 0
    for page in P["pages"]:
        pid = page["page_id"]
        pdir = os.path.join(out, pid)
        e = lambda s, f="page.json": errors.append(f"{pid}/{f}: {s}")
        pj = os.path.join(pdir, "page.json")
        if not os.path.exists(pj):
            e("missing (every page needs a page.json, even with no reports)"); continue
        try:
            pg = json.load(open(pj))
        except Exception as x:
            e(f"not valid JSON: {x}"); continue
        if pg.get("schema") != SCHEMA: e(f"schema must be {SCHEMA}")
        if str(pg.get("page_id")) != pid: e("page_id does not match params")
        files = sorted(f for f in os.listdir(pdir) if re.fullmatch(r"m\d{3}\.json", f))
        if pg.get("n_reports") != len(files): e(f"n_reports={pg.get('n_reports')} but {len(files)} report files")
        if not pg.get("fetch_failed") and not pg.get("checked_overview"): e("checked_overview must be true (look at every page)")
        if files and not pg.get("detail_fetched"): warnings.append(f"{pid}: reports recorded but detail_fetched is false")
        for f in files:
            try:
                d = json.load(open(os.path.join(pdir, f)))
            except Exception as x:
                e(f"not valid JSON: {x}", f); continue
            if d.get("report_id") != f"{pid}_{f[:-5]}": e(f"report_id must be {pid}_{f[:-5]}", f)
            nq += check_report(d, page, lambda s, f=f: e(s, f), lambda s, f=f: warnings.append(f"{pid}/{f}: {s}"))
    for w in warnings:
        print("WARN ", w)
    for x in errors:
        print("ERROR", x)
    print(f"{len(P['pages'])} pages, {nq} quotations, {len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
