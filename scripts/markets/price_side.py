#!/usr/bin/env python3
"""Which side of the counter a transcribed price is on: paid TO farmers (buy) or charged BY stores (sell).

A country "market report" mixes two kinds of price. Dealers' and elevators' BUYING prices for grain, live stock and
produce ("Prices paid to farmers", "We pay", "Buying prices for country produce") are what farmers got; stores'
SELLING prices for coffee, sugar, salt, kerosene and for retail butter, eggs, flour and meat ("Retail prices",
"Selling", "Grocery market") are what townspeople paid. Pass-through and margin analyses of farm goods need the
first; selling prices measure store markups. This module labels every row, without changing any transcribed field:

  price_side        buy | sell | unknown
  price_side_source column      the reader's per-row side (a Buying | Selling column, or a row the print labels)
                    row_text    the row's own words ("SALT, per bbl. retail", "Timothy seed, selling")
                    section     the row's section label ("Retail prices", "Buying prices for country produce")
                    heading     the report's heading, or a phrase of its source / date line ("Prices paid by
                                our merchants", "Dealers pay the following prices"); never a dealer's trade
                                description ("J. Smith, retail grocer" says who corrected the list, not the side)
                    report      a dual good (butter, eggs, flour, meat...) in a report that is clearly one-sided:
                                its labelled rows are all on one side, nothing in it is labelled or defaults the
                                other way
                    report_goods  a dual good in a list with no label at all whose other rows are raw farm goods
                                (at least 2) and no store good: the classic dealer's list. Confidence low: nothing
                                printed says so. Butter, eggs and potatoes from such lists are in analysis_default
                                (their prices relative to Chicago match labelled buying prices, `check`); other
                                dual goods are not. side_labelled = 0 splits them out (notes/price_side.md)
                    commodity_default   no label: imported / manufactured goods -> sell; raw grain, live stock, hay,
                                wool, hides -> buy; dual goods stay unknown
  price_side_conf   high | medium | low
  price_side_level  farmgate | wholesale | retail (when a cue says so)
  price_side_cue    the cue text that decided it (for checking)
  price_side_flag   contradictions: label_conflict (row label vs section/heading), store_good_buy (coffee, sugar...
                    under a buying label), city_packed_buy (a buying column's "City", "S. C." or sugar-cured good: level
                    wholesale, low, out of analysis_default; a store good there gets level wholesale too), farm_good_sell (raw grain under a retail label), wholesale_farm (a farm
                    good under a "wholesale" label only: unknown, because in a country town "wholesale" is often
                    what merchants pay, in a city what jobbers charge)

Precedence: column > section > heading > report > commodity default. Weak cues (a "Groceries" or "Country produce"
section, "wanted") decide only dual goods, at low confidence. Prices relative to Chicago are a CHECK only (`check`
writes price_side_check: ok / high_for_buy / low_for_sell / pair_inverted); they never assign a side.

  python3 scripts/markets/price_side.py measure [--results DIR] [--out output/price_side]   cue coverage by decade/state
  python3 scripts/markets/price_side.py summary --prices prices.csv.gz [--out output/price_side]  shares per product
  python3 scripts/markets/price_side.py check --prices prices.csv.gz --chicago chicago_benchmarks.csv [--out ...]
  python3 scripts/markets/price_side.py sample --prices prices.csv.gz --n 60 [--seed 1] --out sample.csv
(prices.csv.gz from `commodities.py flatten`, which calls assign_report() for every report.)
"""
import argparse, collections, csv, gzip, json, math, os, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "price_side"

# ---------------------------------------------------------------- goods

# store goods: never bought from farmers in a market report; their price is a store's (retail or wholesale) price
STORE = {"coffee", "tea", "sugar", "molasses_syrup", "salt", "rice", "spices", "soap", "candles", "starch",
         "tobacco", "liquor", "vinegar", "canned_goods", "pickles", "crackers_bread", "baking_supplies",
         "fruit_imported", "other_grocery", "lard_oil", "oatmeal", "oleomargarine", "kerosene", "coal",
         "hardware_supplies", "lime_cement", "paint_oil", "lumber", "dry_goods"}
# raw farm goods: dealers, elevators, stock buyers and tanners buy them from farmers
FARM = {"wheat", "corn", "oats", "rye", "barley", "buckwheat", "grain_other", "hay", "straw", "cattle", "hogs_live",
        "hogs_dressed", "sheep", "calves", "livestock_other", "hides", "calfskins", "pelts", "wool", "tallow", "furs",
        "deerskins", "buffalo_hides", "feathers", "beeswax", "broomcorn", "hops", "junk_scrap", "butterfat"}
# mill products: dual, but in a country list nearly always what the mill or store charges; a report's buying label
# (on its grain) is not carried over to them (Brandywine Mills, Perrysburg: wheat bought, flour sold)
MILL = {"flour_wheat", "flour_rye", "flour_buckwheat", "flour_graham", "cornmeal", "millfeed", "chop_feed", "oil_meal"}
# everything else is DUAL: sold by farmers and retailed by stores (butter, eggs, lard, potatoes, flour, meat,
# poultry, cheese, apples, onions, beans, honey, dried fruit, field seed, feed, firewood, fish, horses...)


# raw cotton (the Charlotte, Raleigh cotton markets: "Good middling", "Strict low middling", "Cotton, seed") is filed
# under the product dry_goods with cloth; it is a farm good bought from growers
RAW_COTTON = re.compile(r"\b(?:middling|ordinary|lint|seed\s+cotton|cotton\s+seed|stains?|tinged|upland)\b|^\W*cotton\W*$|"
                        r"^\W*cotton\W+(?:good|strict|low|fair|new|old|receipts|middling|ordinary|per)\b", re.I)
CLOTH = re.compile(r"yarn|batting|flannel|sheeting|shirting|print|muslin|ging|denim|duck|jean|cottonade|tick|calico|"
                   r"cloth|thread|spool|warp|wadding", re.I)


def good_class(product, commodity=None, grade=None, section=None):
    if product == "dry_goods":
        t = " ".join(x for x in (commodity, grade) if x)
        if not CLOTH.search(t) and (RAW_COTTON.search(t) or re.search(r"cotton", section or "", re.I)):
            return "farm"
    if not product:
        return ""
    return "store" if product in STORE else "farm" if product in FARM else "dual"


# ---------------------------------------------------------------- cues

def _rx(*alts):
    return re.compile(r"(?<![a-zäöüß])(?:" + "|".join(alts) + r")(?![a-zäöüß])", re.I)


BUY = _rx(r"prices?\s+paid", r"paid(?:\s+(?:to|by|for|in|at|on|the|farmers|producers))?", r"pays?", r"paying",
          r"buying", r"buyers?'?s?", r"bought", r"we\s+pay", r"farmers'?\s*(?:prices?|get|receive)",
          r"producers?'?s?", r"in\s+exchange", r"in\s+trade", r"to\s+wagons?", r"wagon\s+prices?",
          r"street\s+prices?", r"delivered\s+at", r"first\s+hands?", r"elevator\s+prices?", r"prices?\s+to\s+farmers",
          r"bezahlt", r"bezahlen", r"zahlen", r"einkaufs?(?:preise)?", r"ankaufs?(?:preise)?", r"payés?")
RETAIL = _rx(r"retail(?:ing|ers?)?", r"selling", r"sells?", r"consumers?'?", r"asking", r"kleinverkaufs?",
             r"kleinhandels?", r"detail(?:preise)?", r"verkaufs?(?:preise)?", r"au\s+détail")
WHOLESALE = _rx(r"wholesale", r"jobbing", r"jobbers?'?", r"gro(?:ß|ss)verkaufs?", r"gro(?:ß|ss)handels?", r"engros",
                r"en\s+gros")
# "Farm produce" is a category, not a side (a Grand Rapids "Farm Produce" list prices radishes by the dozen bunches)
WEAK_BUY = _rx(r"country\s+produce", r"wanted")
WEAK_SELL = _rx(r"grocer(?:y|ies)", r"store\s+prices?")   # not "provisions": a category of goods
# who corrected the list, not which side: "Scott & Roads, wholesale and retail grocers and produce dealers"
IDENTITY = re.compile(r"\b(?:(?:wholesale|retail)\s*(?:and|&)?\s*)+(?:\w+\s+){0,2}?(?:grocers?|grocery|dealers?|"
                      r"merchants?|druggists?|butchers?|millers?|houses?|firms?|co\b|company|store)\b|\bdealers?\s+in\s+"
                      r"[\w ,&]+|\bgrocers?\b|\bgrocery\s+(?:co|company|store)\b", re.I)


CONSUMER_PAYS = _rx(r"consumers?'?\s+(?:should\s+|must\s+|will\s+)?pays?", r"retail\s+buyers?'?")
RETAILER_PAYS = _rx(r"retailers?'?\s+(?:should\s+|must\s+)?pays?", r"merchants?\s+sell")


# a firm named Buyers ("Corrected weekly by Buyers & Kennedy", Mifflintown 1879) is not a buying label
SURNAME = re.compile(r"\bBuyers?\s*(?:&|and)\s+[A-Z]|\b[A-Z]\.\s*Buyers?\b|\b(?:Mr|Mrs|Messrs)\.?\s+Buyers?\b")


def cues(text, kind="label"):
    """-> (class, level, cue): class buy | sell | wholesale | mixed | weak_buy | weak_sell | '' for one piece of text.
    A trade description ("retail grocers", "dealer in groceries") is removed first: it says who corrected the list.
    kind 'phrase' (source / date lines) uses no weak cues."""
    t = SURNAME.sub(" ", IDENTITY.sub(" ", (text or "").strip()))
    if not t.strip():
        return "", "", ""
    cp, rp = CONSUMER_PAYS.search(t), RETAILER_PAYS.search(t)
    if cp or rp:          # "Consumers pay" is a retail price, "Retailers pay" a jobber's: both are store prices
        return "sell", ("retail" if cp else "wholesale"), (cp or rp).group(0)
    b, r, w = BUY.search(t), RETAIL.search(t), WHOLESALE.search(t)
    if b and r:           # "Buying and selling prices", "Dealers pay / Retail": two sides in one label
        return "mixed", "", f"{b.group(0)} / {r.group(0)}"
    if b:                 # "Wholesale (prices paid producer)", "Wholesale prices. Grain and hay - street price"
        return "buy", "farmgate", b.group(0)
    if r and w:
        return "mixed", "", f"{w.group(0)} / {r.group(0)}"
    if r:
        return "sell", "retail", r.group(0)
    if w:
        return "wholesale", "wholesale", w.group(0)
    if kind == "label":
        wb, ws = WEAK_BUY.search(t), WEAK_SELL.search(t)
        if wb and not ws:
            return "weak_buy", "farmgate", wb.group(0)
        if ws and not wb:
            return "weak_sell", "retail", ws.group(0)
    return "", "", ""


def report_cue(rep):
    """the report-wide label: the heading first, then a phrase of its source and date lines"""
    h = cues(rep.get("heading"), "label")
    if h[0] in ("buy", "sell", "wholesale", "mixed"):
        return h + ("heading",)
    for k in ("source_text", "date_text"):
        c = cues(rep.get(k), "phrase")
        if c[0] in ("buy", "sell", "wholesale", "mixed"):
            return c + (k,)
    return h + ("heading",) if h[0] else ("", "", "", "")


ROW_SIDE = {"buying": "buy", "selling": "sell"}


def _resolve(cls, good):
    """a label class applied to a good -> (side, flag) or (None, '') when the label does not decide it"""
    if cls == "buy":
        return "buy", ("store_good_buy" if good == "store" else "")
    if cls == "sell":
        return "sell", ("farm_good_sell" if good == "farm" else "")
    if cls == "wholesale":
        return ("sell", "") if good == "store" else ("unknown", "wholesale_farm") if good else ("unknown", "")
    return None, ""


def assign_report(rep, rows):
    """Label every row of one report in place. rep: the report dict (heading, source_text, date_text); rows: dicts
    with 'side' (the reader's buying / selling / unspecified), 'section' and 'product' (commodities.classify_name).
    Adds price_side, price_side_source, price_side_conf, price_side_level, price_side_cue, price_side_flag and
    good_class. Returns rows."""
    rc, rl, rcue, rfield = report_cue(rep)
    first = []
    for w in rows:
        good = good_class(w.get("product"), w.get("commodity_text"), w.get("grade_text"), w.get("section"))
        sc, sl, scue = cues(w.get("section"), "label")
        col = ROW_SIDE.get((w.get("side") or "").strip().lower())
        out = None
        if col:
            other = sc if sc in ("buy", "sell") else rc if rc in ("buy", "sell") else ""
            conflict = other and other != col
            lvl = sl if sc == col else rl if rc == col else ("farmgate" if col == "buy" else "")
            if col == "sell" and sc == "wholesale" or (not sc and rc == "wholesale" and col == "sell"):
                lvl = "wholesale"
            flag = "label_conflict" if conflict else ("store_good_buy" if col == "buy" and good == "store" else
                                                      "farm_good_sell" if col == "sell" and good == "farm" else "")
            conf = "low" if conflict or flag == "store_good_buy" else "high"
            out = (col, "column", conf, lvl, w.get("side"), flag)
        if out is None:      # the row's own words: "SALT, per bbl. retail", "Timothy seed, selling", "Lard—Wholesale"
            tc, tl, tcue = cues(" ".join(str(w.get(k) or "") for k in ("commodity_text", "grade_text", "per_text")),
                                "phrase")
            if tc in ("buy", "sell", "wholesale"):
                side, flag = _resolve(tc, good)
                out = (side, "row_text", "high" if not flag else "low", tl, tcue, flag)
        if out is None and sc in ("buy", "sell", "wholesale"):
            side, flag = _resolve(sc, good)
            conf = "high" if not flag else "low"
            out = (side, "section", conf, sl, scue, flag)
        if out is None and rc in ("buy", "sell", "wholesale") and sc != "mixed":
            side, flag = _resolve(rc, good)
            conf = "high" if rc == "buy" and not flag else "medium" if not flag else "low"
            if rc == "sell" and rl == "retail" and not flag:
                conf = "high"
            out = (side, "heading", conf, rl, f"{rfield}: {rcue}", flag)
        w["good_class"] = good
        w["_weak"] = sc if sc in ("weak_buy", "weak_sell") else rc if rc in ("weak_buy", "weak_sell") and not sc else ""
        w["_weakcue"] = scue if sc in ("weak_buy", "weak_sell") else rcue
        w["_mixed"] = sc == "mixed" or (rc == "mixed" and sc not in ("buy", "sell", "wholesale"))
        first.append(out)
    # a lone per-row label in an otherwise unlabelled list of 3+ rows is often a grade read as a side ("Eggs, cash"
    # marked buying, Wellington 1897): medium confidence, and it does not label the rest of the report
    cols = [i for i, o in enumerate(first) if o and o[1] == "column"]
    lone = len(cols) == 1 and len(rows) >= 3 and not any(o and o[1] in ("section", "heading") for o in first)
    if lone:
        i = cols[0]
        o = first[i]
        first[i] = (o[0], o[1], "medium" if o[2] == "high" else o[2], o[3], o[4], o[5] or "lone_label")
    # a row's own words ("Salt, retail") label that row only, not the report
    labelled = collections.Counter(o[0] for o in first if o and o[1] in ("column", "section", "heading")
                                   and o[0] in ("buy", "sell") and not (lone and o[1] == "column"))
    unlab_default = collections.Counter("buy" if w["good_class"] == "farm" else "sell"
                                        for w, o in zip(rows, first) if o is None and w["good_class"] in ("farm", "store"))
    any_mixed = rc == "mixed" or any(w["_mixed"] for w in rows)
    one_side = None
    if len(labelled) == 1 and not any_mixed:
        s = next(iter(labelled))
        if not unlab_default.get("sell" if s == "buy" else "buy"):
            one_side = s
    # no label at all, and only farm and dual goods (at least 2 raw farm goods, no store good, no weak selling cue):
    # the classic country dealer's list ("Local Markets. Wheat 60, Corn 30, Butter 15, Eggs 10"). Its dual goods are
    # probably bought too, but nothing printed says so: confidence low, kept out of the default sample
    farm_only = (not labelled and not any_mixed and not rc and not unlab_default.get("sell")
                 and unlab_default.get("buy", 0) >= 2 and not any(w["_weak"] == "weak_sell" for w in rows)
                 and all(o is None or (lone and o[1] == "column") or (o[1] == "row_text" and o[0] == "buy")
                         for o in first))
    # a label covers the rows printed after it: rows above the first labelled row are the report's main body, and a
    # later "Retail Prices" part says nothing about them (Canfield 1913: butter 22c, then "Retail Prices" butter 24c)
    lab_idx = [i for i, o in enumerate(first) if o and o[1] in ("column", "section", "heading")
               and not (lone and o[1] == "column")]
    start = min(lab_idx) if lab_idx else len(rows)
    for i, (w, o) in enumerate(zip(rows, first)):
        good = w["good_class"]
        if o is None:
            if good == "dual" and one_side and i > start and not (one_side == "buy" and w.get("product") in MILL):
                o = (one_side, "report", "medium", "farmgate" if one_side == "buy" else "", f"report labelled {one_side}", "")
            elif good == "dual" and w["_weak"] and not w["_mixed"]:
                s = "buy" if w["_weak"] == "weak_buy" else "sell"
                o = (s, "section" if cues(w.get("section"))[0] == w["_weak"] else "heading", "low",
                     "farmgate" if s == "buy" else "retail", w["_weakcue"], "weak_cue")
            elif good == "dual" and farm_only and not w["_weak"] and w.get("product") not in MILL:
                o = ("buy", "report_goods", "low", "", "unlabelled list of farm goods", "")
            elif good == "store":
                o = ("sell", "commodity_default", "high", "", "", "")
            elif good == "farm":
                o = ("buy", "commodity_default", "medium", "", "", "")
            else:
                o = ("unknown", "", "", "", "", "")
        if o[0] == "unknown":
            o = ("unknown", o[1], "", o[3], o[4], o[5])
        if o[0] == "buy" and o[1] == "column" and (good == "store" or CITY_PACKED.search(
                " ".join(str(w.get(k) or "") for k in ("commodity_text", "grade_text")))):
            # a buying column's packer or store good ("City S. C. hams", salt): what merchants pay a packer or
            # jobber, not a farm price (Lexington, Mo.: left column = wholesale; notes/crop_headnote_fix.md)
            o = (o[0], o[1], "low", "wholesale", o[4], o[5] or "city_packed_buy")
        (w["price_side"], w["price_side_source"], w["price_side_conf"], w["price_side_level"], w["price_side_cue"],
         w["price_side_flag"]) = o
        for k in ("_weak", "_weakcue", "_mixed"):
            w.pop(k, None)
    return rows


# a city-packed good (a packer's product, not a farmer's): "City S. C. hams", "sugar cured", "S.C. shoulders"
CITY_PACKED = re.compile(r"\bcity\b|\bS\.\s*C\.|\bsugar[\s-]*cur", re.I)
FLAG_OUT = {"city_packed_buy", "store_good_buy"}      # buying-column rows kept out of analysis_default


# sides decided by something printed (a column, the row's words, a section, the heading, a one-sided report)
LABELLED = {"column", "row_text", "section", "heading", "report"}
# dual goods whose unlabelled-farm-list side (report_goods, low) joins the default sample (owner, 2026-12-09): their
# prices relative to Chicago / New York match labelled buying prices (notes/price_side.md)
LIST_DEFAULT = {"butter", "eggs", "potatoes"}


def side_labelled(r):
    """1 if the row's side comes from a printed label (LABELLED sources), 0 if from a rule (an unlabelled farm list,
    a commodity default) or unknown. Robustness check, labelled-only: analysis_default == 1 and (side_labelled == 1
    or good_class == 'farm') -- the default sample without the unlabelled-list butter, eggs and potatoes."""
    return int(r.get("price_side_source") in LABELLED)


def analysis_default(r):
    """1 if the row belongs in the default analysis sample (pass-through, trade costs): a farm or dual good on the
    BUY side at high or medium confidence, plus butter, eggs and potatoes bought in an unlabelled list of farm goods
    (report_goods, low). Store markups use price_side == 'sell' instead."""
    if r.get("price_side") != "buy" or r.get("good_class") not in ("farm", "dual") or r.get("price_side_flag") in FLAG_OUT:
        return 0
    return int(r.get("price_side_conf") in ("high", "medium") or
               (r.get("good_class") == "dual" and r.get("price_side_source") == "report_goods"
                and r.get("product") in LIST_DEFAULT))


SIDE_COLS = ["good_class", "price_side", "price_side_source", "price_side_conf", "price_side_level", "price_side_cue",
             "price_side_flag"]


# ---------------------------------------------------------------- measure: cue coverage on all readings

def queue_view_path(p):
    """A folder inside a queue folder, readable also when that folder is a sparse checkout (scripts/queue_view.py:
    results that are not checked out are read from git); any other folder unchanged."""
    import importlib.util
    name = "newspaper_queue_view"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).resolve().parents[2] / "scripts" / "queue_view.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name].view_path(p)


def _iter_results(results):
    ps = [p for p in sorted(queue_view_path(results).glob("*/issue.json")) if not p.parent.name.endswith("_R")]
    # in one batch: archived tasks are read one archive file at a time (scripts/queue_view.py)
    for p, t in zip(ps, sys.modules["newspaper_queue_view"].read_texts(ps, encoding="utf-8")):
        try:
            yield p.parent.name, json.loads(t)
        except (ValueError, TypeError):
            continue


def cmd_measure(a):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import market_place_lookup as mpl
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rep_stats = collections.defaultdict(collections.Counter)    # (dim, value) -> counter
    kinds = ["any_explicit", "heading_buy", "heading_sell", "heading_wholesale", "heading_mixed", "section_buy",
             "section_sell", "section_wholesale", "column_buy", "column_sell", "two_column", "weak_only", "none"]
    phr = collections.Counter()
    for tid, d in _iter_results(a.results):
        m = re.match(r"ML_(\w+?)_(\d{4})", tid)
        if not m:
            continue
        lccn, year = m.group(1), int(m.group(2))
        pp = mpl.paper_ll(lccn)
        state = pp[1] if pp else "?"
        for rep in d.get("reports") or []:
            rows = rep.get("rows") or []
            if rep.get("distant") or rep.get("report_type") == "securities" or not rows:
                continue
            f = set()
            rc = report_cue(rep)
            if rc[0] in ("buy", "sell", "wholesale", "mixed"):
                f.add("heading_" + rc[0])
                phr[(rc[3], rc[0], rc[2].lower())] += 1
            sec = collections.Counter(cues(w.get("section"))[0] for w in rows)
            for k in ("buy", "sell", "wholesale"):
                if sec[k]:
                    f.add("section_" + k)
            col = collections.Counter(ROW_SIDE.get(w.get("side")) for w in rows)
            for k in ("buy", "sell"):
                if col[k]:
                    f.add("column_" + k)
            if (col["buy"] and col["sell"]) or (sec["buy"] and (sec["sell"] or sec["wholesale"])) or \
                    rc[0] == "mixed" or sec["mixed"]:
                f.add("two_column")
            for w in rows:
                c = cues(w.get("section"))
                if c[0] in ("buy", "sell", "wholesale", "mixed"):
                    phr[("section", c[0], c[2].lower())] += 1
            if f:
                f.add("any_explicit")
            elif rc[0] or sec["weak_buy"] or sec["weak_sell"]:
                f.add("weak_only")
            else:
                f.add("none")
            for dim, val in (("all", "all"), ("decade", f"{year // 10 * 10}s"), ("state", state)):
                s = rep_stats[(dim, val)]
                s["reports"] += 1
                s["rows"] += len(rows)
                for k in f:
                    s[k] += 1
                    s["rows_" + k] += len(rows)
    with open(out / "cue_coverage.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["dim", "value", "reports", "rows"] + [f"pct_reports_{k}" for k in kinds] +
                   [f"pct_rows_{k}" for k in ("any_explicit", "two_column", "none")])
        for (dim, val), s in sorted(rep_stats.items(), key=lambda kv: (["all", "decade", "state"].index(kv[0][0]),
                                                                     kv[0][1])):
            w.writerow([dim, val, s["reports"], s["rows"]] + [round(100 * s[k] / s["reports"], 1) for k in kinds] +
                       [round(100 * s["rows_" + k] / s["rows"], 1) for k in ("any_explicit", "two_column", "none")])
    with open(out / "cue_phrases.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["field", "class", "cue", "n"])
        for (fld, c, cue), n in phr.most_common():
            if n >= 3:
                w.writerow([fld, c, cue, n])
    s = rep_stats[("all", "all")]
    print(f"{s['reports']} reports with rows, {s['rows']} rows")
    for k in kinds:
        print(f"  {k:18s} {s[k]:6d} reports {100 * s[k] / s['reports']:5.1f}%")
    print(f"wrote {out / 'cue_coverage.csv'}, {out / 'cue_phrases.csv'}")


# ---------------------------------------------------------------- summary of the flattened rows

def _read(prices):
    op = gzip.open if str(prices).endswith(".gz") else open
    with op(prices, "rt", encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def cmd_summary(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    by_prod = collections.defaultdict(collections.Counter)
    by_src = collections.Counter()
    by_class = collections.defaultdict(collections.Counter)
    flags = collections.Counter()
    dflt = collections.Counter()
    n = 0
    for r in _read(a.prices):
        if r["reading"] != "first":
            continue
        n += 1
        p = r["product"] or "(none)"
        s = r["price_side"]
        by_prod[p][s] += 1
        by_prod[p][f"{s}:{r['price_side_source']}"] += 1
        by_src[(r["price_side"], r["price_side_source"], r["price_side_conf"])] += 1
        by_class[r["good_class"] or "(none)"][s] += 1
        by_class[r["good_class"] or "(none)"]["rows"] += 1
        if r["price_side_flag"]:
            flags[r["price_side_flag"]] += 1
        if analysis_default(r):
            dflt[(r["good_class"], "labelled" if side_labelled(r) else "unlabelled")] += 1
    srcs = ["column", "row_text", "section", "heading", "report", "report_goods", "commodity_default"]
    with open(out / "side_by_product.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["product", "good_class", "rows", "pct_buy", "pct_sell", "pct_unknown"] +
                   [f"buy_{s}" for s in srcs] + [f"sell_{s}" for s in srcs])
        for p, c in sorted(by_prod.items(), key=lambda kv: -sum(kv[1][s] for s in ("buy", "sell", "unknown"))):
            t = c["buy"] + c["sell"] + c["unknown"]
            w.writerow([p, good_class(p if p != "(none)" else "") if p != "dry_goods" else "store/farm", t] +
                       [round(100 * c[s] / t, 1) for s in ("buy", "sell", "unknown")] +
                       [c[f"buy:{s}"] for s in srcs] + [c[f"sell:{s}"] for s in srcs])
    with open(out / "side_by_source.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["price_side", "source", "conf", "rows", "pct"])
        for (s, src, conf), k in sorted(by_src.items(), key=lambda kv: -kv[1]):
            w.writerow([s, src, conf, k, round(100 * k / n, 2)])
    summ = {"first_reading_rows": n,
            "by_good_class": {k: {s: v[s] for s in ("rows", "buy", "sell", "unknown")} for k, v in by_class.items()},
            "flags": dict(flags),
            "analysis_default_rows": {f"{g}_{k}": v for (g, k), v in sorted(dflt.items())}}
    dual = by_class.get("dual", collections.Counter())
    if dual["rows"]:
        summ["dual_unknown_pct"] = round(100 * dual["unknown"] / dual["rows"], 1)
    json.dump(summ, open(out / "side_summary.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))


# ---------------------------------------------------------------- the Chicago check (flags, never assigns)

def cmd_check(a):
    import numpy as np
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import price_repair as PR
    p = PR.load(a.prices, a.chicago)
    p["ratio"] = p.v / p.chi
    ok = p.ratio.between(0.2, 5) & p.price_check.eq("ok")
    lab = ok & p.price_side_source.isin(["column", "row_text", "section", "heading"])
    # each side's median log ratio by product and decade, from labelled rows only
    p["lr"] = np.log10(p.ratio.where(ok))
    med = (p[lab & p.price_side.isin(["buy", "sell"])].groupby(["product", "decade", "price_side"]).lr
           .agg(["median", "size"]).reset_index())
    med = med[med["size"] >= 20]
    mb = med[med.price_side == "buy"].set_index(["product", "decade"])["median"]
    ms = med[med.price_side == "sell"].set_index(["product", "decade"])["median"]
    k = list(zip(p["product"], p.decade))
    p["buy_med"] = [mb.get(x, np.nan) for x in k]
    p["sell_med"] = [ms.get(x, np.nan) for x in k]
    both = p.buy_med.notna() & p.sell_med.notna() & (p.sell_med > p.buy_med + 0.03)
    mid = (p.buy_med + p.sell_med) / 2
    p["price_side_check"] = ""
    p.loc[ok & p.chi.notna(), "price_side_check"] = "ok"
    # a buying price closer to the sell median than to the buy median, and above the sell median: contradiction
    p.loc[ok & both & p.price_side.eq("buy") & (p.lr > np.maximum(mid, p.sell_med)), "price_side_check"] = "high_for_buy"
    p.loc[ok & both & p.price_side.eq("sell") & (p.lr < np.minimum(mid, p.buy_med)), "price_side_check"] = "low_for_sell"
    # same report, same commodity words and grade, a buying price above the selling price but by less than 2x
    # (a larger gap is nearly always a unit left unprinted: potatoes bought per bushel, sold per peck)
    g = p[p.price_side.isin(["buy", "sell"]) & p.usd.notna()].copy()
    g["gk"] = (g.commodity_text.fillna("") + " " + g.grade_text.fillna("")).str.lower().str.replace(
        r"[^a-z0-9 ]+", " ", regex=True).str.split().str.join(" ")
    k = ["task_id", "report", "product", "gk", "unit"]
    piv = g.groupby(k + ["price_side"]).usd.median().unstack()
    if {"buy", "sell"} <= set(piv.columns):
        r = piv["buy"] / piv["sell"]
        inv = piv[(r > 1.001) & (r < 2)].reset_index()[k]
        inv["inv"] = True
        g = g.merge(inv, on=k, how="left")
        bad = set(zip(g.task_id[g.inv.eq(True)], g.report[g.inv.eq(True)], g.row[g.inv.eq(True)]))
        p.loc[[x in bad for x in zip(p.task_id, p.report, p.row)], "price_side_check"] = "pair_inverted"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    med.assign(ratio=10 ** med["median"]).to_csv(out / "chicago_ratio_by_side.csv", index=False)
    rows = []
    for (s, src, conf), d in p[p.price_side_check.ne("")].groupby(["price_side", "price_side_source", "price_side_conf"]):
        c = d.price_side_check.value_counts()
        rows.append({"price_side": s, "source": src, "conf": conf, "checked": len(d), "ok": int(c.get("ok", 0)),
                     "high_for_buy": int(c.get("high_for_buy", 0)), "low_for_sell": int(c.get("low_for_sell", 0)),
                     "pair_inverted": int(c.get("pair_inverted", 0))})
    r = pd.DataFrame(rows)
    r["pct_flagged"] = (100 * (1 - r.ok / r.checked)).round(1)
    r.to_csv(out / "check_by_source.csv", index=False)
    print(r.to_string(index=False))
    # the labelled and default sides' median ratio to Chicago, all decades (for the note)
    lr = p[ok & p.chi.notna()].groupby(["product", "price_side", "price_side_source"]).ratio.agg(["median", "size"])
    lr = lr[lr["size"] >= 30].round(3).reset_index()
    lr.to_csv(out / "chicago_ratio_by_source.csv", index=False)
    f = p[p.price_side_check.isin(["high_for_buy", "low_for_sell", "pair_inverted"])]
    f[["task_id", "report", "row", "date", "product", "commodity_text", "price_text", "usd", "unit", "price_side",
       "price_side_source", "price_side_cue", "ratio", "price_side_check"]].to_csv(out / "check_flags.csv.gz",
                                                                                   index=False)
    if a.write_rows:
        p[["task_id", "report", "row", "price_side_check"]].to_csv(a.write_rows, index=False)


# ---------------------------------------------------------------- sample for hand checks

def cmd_sample(a):
    """a stratified sample: rows of each (side, source) cell, spread over decades, one row per report"""
    rng = random.Random(a.seed)
    cells = collections.defaultdict(list)
    for r in _read(a.prices):
        if r["reading"] != "first" or not r["product"]:
            continue
        cells[(r["price_side"], r["price_side_source"])].append(r)
    want = {("buy", "column"): 6, ("sell", "column"): 6, ("buy", "section"): 5, ("sell", "section"): 5,
            ("buy", "heading"): 6, ("sell", "heading"): 6, ("buy", "report"): 6, ("sell", "report"): 4, ("buy", "report_goods"): 6,
            ("buy", "commodity_default"): 8, ("sell", "commodity_default"): 4, ("unknown", ""): 6}
    out = []
    for cell, n in want.items():
        pool = cells.get(cell, [])
        by_dec = collections.defaultdict(list)
        for r in pool:
            by_dec[r["date"][:3]].append(r)
        decs = sorted(by_dec)
        seen = set()
        i = 0
        while len([x for x in out if (x["price_side"], x["price_side_source"]) == cell]) < n and pool and i < 50 * n:
            d = decs[i % len(decs)]
            r = rng.choice(by_dec[d])
            i += 1
            if r["issue"] in seen:
                continue
            seen.add(r["issue"])
            out.append(r)
    cols = ["task_id", "page_seq", "report", "row", "date", "lccn", "heading", "section", "commodity_text",
            "grade_text", "price_text", "side", "product", "good_class", "price_side", "price_side_source",
            "price_side_conf", "price_side_cue", "price_side_flag"]
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    print(f"wrote {a.out}: {len(out)} rows")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    wt = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
    s = sub.add_parser("measure")
    s.add_argument("--results", default=str(wt / "results" / "market_local"))
    s.add_argument("--out", default=str(OUT))
    s = sub.add_parser("summary")
    s.add_argument("--prices", required=True)
    s.add_argument("--out", default=str(OUT))
    s = sub.add_parser("check")
    s.add_argument("--prices", required=True)
    s.add_argument("--chicago", required=True, help="chicago_benchmarks.csv (branch claude/rail-price-regs)")
    s.add_argument("--out", default=str(OUT))
    s.add_argument("--write-rows", help="also write every row's price_side_check here")
    s = sub.add_parser("sample")
    s.add_argument("--prices", required=True)
    s.add_argument("--n", type=int, default=60)
    s.add_argument("--seed", type=int, default=20261209)
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    {"measure": cmd_measure, "summary": cmd_summary, "check": cmd_check, "sample": cmd_sample}[a.cmd](a)


if __name__ == "__main__":
    main()
