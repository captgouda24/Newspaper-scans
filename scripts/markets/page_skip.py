"""Page skip: when an issue has market regions on two or more pages and the first page read already holds a local
market report, could the reader skip the other flagged pages? Measured from finished market_local readings
(notes/page_skip.md, output/page_skip/).

  python3 -I scripts/markets/page_skip.py extract --results QUEUE/results/market_local --done QUEUE/done --out PAGES.csv.gz
      one line per (issue, flagged page): the page's images and estimated image tokens, its pre-read signals (OCR
      candidates, region area, Haiku local verdict, strong local cue) and what the reading found there (local rows,
      products, places, reports by tier)
  python3 -I scripts/markets/page_skip.py simulate --pages PAGES.csv.gz --outdir output/page_skip
      the skip rules x page orderings: share of reading cost saved, issues sped up, local rows and commodity cells lost

"Local" = a report whose market place resolves to tier home or nearby (market_place_lookup.resolve). A commodity
cell = issue x product (commodities.classify_name), the unit the price analysis uses.
"""
import argparse, collections, csv, gzip, json, math, os, re, sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# ---------------------------------------------------------------- image cost model
# A pre-fetched zoom is the page box at native size, capped at fetch_page_tiles.MAX_PX (2000) on its long side, then
# saved at prefetch_zooms.SCALE (0.75): at most 1500 px long. Overviews: OVERVIEW_PX 1600 x 0.75 = 1200 px. Claude
# bills an image at about w*h/750 tokens after fitting it in ~1.15 megapixels. Chronicling America page scans are about
# 5,600 x 7,600 px (300-400 dpi of a 17 x 23 in page); the boxes are page fractions.
PAGE_W, PAGE_H = 5600, 7600
LONG_MAX, OVERVIEW_LONG = 1500, 1200
MP_CAP = 1.15e6


def image_tokens(box=None, overview=False):
    if overview:
        w, h = OVERVIEW_LONG * PAGE_W / PAGE_H, OVERVIEW_LONG
    else:
        x0, y0, x1, y1 = box
        w, h = max(1.0, (x1 - x0) * PAGE_W), max(1.0, (y1 - y0) * PAGE_H)
        f = min(1.0, LONG_MAX / max(w, h))
        w, h = w * f, h * f
    a = w * h
    if a > MP_CAP:
        a = MP_CAP
    return a / 750.0


LOCAL_TIERS = ("home", "nearby")
GROUP4 = {"grain": "grain", "mill_products": "grain", "feed": "grain", "seeds": "grain",
          "livestock": "livestock", "meat": "livestock", "hides_wool": "livestock",
          "produce": "produce", "dairy": "produce", "poultry": "produce",
          "groceries": "store goods", "fuel_building": "store goods", "other": "store goods", "": "unclassified"}


def group4(g):
    return GROUP4.get(g or "", "unclassified")


# ---------------------------------------------------------------- extract
def done_tokens(done):
    """{task_id: (tokens, who, notes)} from the queue's done records (tokens 0 when not reported)"""
    out = {}
    if not done or not os.path.isdir(done):
        return out
    for f in Path(done).glob("ML_*.json"):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (ValueError, OSError):
            continue
        out[f.stem] = (int(d.get("tokens") or 0), d.get("who") or "", d.get("notes") or "")
    return out


def page_costs(reg):
    """{page_seq: (images, est_tokens)} of what prefetch_zooms would hand the reader for these regions"""
    import prefetch_zooms as pz
    cost = collections.defaultdict(lambda: [0, 0.0])
    try:
        zs = pz.plan(reg.get("regions") or [])
    except Exception:
        zs = [{"page_seq": r["page_seq"], "box": r["box"]} for r in reg.get("regions") or []]
    for z in zs:
        c = cost[z["page_seq"]]
        c[0] += 1
        c[1] += image_tokens(z["box"])
    for s in reg.get("pages_without_ocr") or []:
        c = cost[s]
        c[0] += 1
        c[1] += image_tokens(overview=True)
    return cost


def cmd_extract(a):
    import commodities as C
    import distant_filter as DF
    toks = done_tokens(a.done)
    rows_by_issue = collections.defaultdict(list)
    for r in C.iter_rows(a.results):
        if r["reading"] != "first":
            continue
        rows_by_issue[r["task_id"]].append(r)
    print(f"rows read: {sum(map(len, rows_by_issue.values()))} in {len(rows_by_issue)} issues", file=sys.stderr)
    cols = ["issue", "lccn", "date", "schema", "n_pages", "n_flagged", "page_seq", "images", "est_tokens",
            "ocr_candidates", "region_area", "haiku_screened", "haiku_local", "haiku_all_pages", "strong_cue",
            "distant_hint_only", "ocr_hint_words", "issue_tokens", "who",
            "local_rows", "local_reports", "home_reports", "local_products", "local_places", "local_groups",
            "nonlocal_rows", "nonlocal_reports", "wire_reports", "all_rows"]
    out = gzip.open(a.out, "wt", encoding="utf-8", newline="")
    w = csv.writer(out)
    w.writerow(cols)
    n = 0
    for p in sorted(Path(a.results).glob("ML_*/issue.json")):
        tid = p.parent.name
        if tid.endswith("_R"):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
            reg = json.load(open(p.parent / "regions.json", encoding="utf-8"))
        except (ValueError, OSError):
            continue
        cost = page_costs(reg)
        flagged = sorted(cost)
        if not flagged:
            continue
        m = re.match(r"ML_(\w+?)_(\d{8})e(\d+)", tid)
        lccn, date = (m.group(1), m.group(2)) if m else ("", "")
        hs = reg.get("haiku_screen") or {}
        hl = set(hs.get("local_pages") or [])
        scr = set(hs.get("screened") or [])
        cand = {pg["page_seq"]: pg.get("candidates") for pg in reg.get("pages") or []}
        area = collections.Counter()
        strong = collections.Counter()
        dist_only = {}
        hintw = collections.Counter()
        for r in reg.get("regions") or []:
            b = r["box"]
            area[r["page_seq"]] += (b[2] - b[0]) * (b[3] - b[1])
            h = r.get("ocr_hint") or ""
            hintw[r["page_seq"]] += len(h.split())
            if r.get("source") == "local_override" or DF.STRONG_CUE.search(h):
                strong[r["page_seq"]] += 1
            dist_only[r["page_seq"]] = dist_only.get(r["page_seq"], True) and bool(r.get("distant_hint"))
        # what the reading found, page by page
        pr = collections.defaultdict(lambda: dict(local_rows=0, local_reports=0, home_reports=0, local_products=set(),
                                                  local_places=set(), local_groups=set(), nonlocal_rows=0,
                                                  nonlocal_reports=0, wire_reports=0, all_rows=0))
        rws = rows_by_issue.get(tid, [])
        rep_rows = collections.defaultdict(list)
        for r in rws:
            rep_rows[(r["page_seq"], r["report"])].append(r)
        for (s, _), rr in rep_rows.items():
            t = rr[0]["place_tier"]
            x = pr[s]
            x["all_rows"] += len(rr)
            if t in LOCAL_TIERS:
                x["local_rows"] += len(rr)
                x["local_reports"] += 1
                x["home_reports"] += t == "home"
                x["local_products"] |= {r["product"] for r in rr if r.get("product")}
                x["local_places"].add(rr[0]["place_key"])
                x["local_groups"] |= {group4(r.get("group")) for r in rr if r.get("product")}
            else:
                x["nonlocal_rows"] += len(rr)
                x["nonlocal_reports"] += 1
        for rep in d.get("reports") or []:
            if rep.get("distant"):
                pr[rep.get("page_seq")]["wire_reports"] += 1
        tk, who, _ = toks.get(tid, (0, "", ""))
        for s in sorted(set(flagged) | {k for k in pr if k is not None}):
            x = pr[s]
            c = cost.get(s, (0, 0.0))
            w.writerow([tid, lccn, date, d.get("schema") or "", len(reg.get("pages") or []), len(flagged), s, c[0],
                        round(c[1]), cand.get(s), round(area[s], 4), int(s in scr), int(s in hl),
                        int(bool(hs.get("all_pages"))), strong[s], int(dist_only.get(s, False)), hintw[s], tk, who,
                        x["local_rows"], x["local_reports"], x["home_reports"], "|".join(sorted(x["local_products"])),
                        "|".join(sorted(x["local_places"])), "|".join(sorted(x["local_groups"])), x["nonlocal_rows"],
                        x["nonlocal_reports"], x["wire_reports"], x["all_rows"]])
        n += 1
    out.close()
    print(f"{n} issues with flagged pages -> {a.out}", file=sys.stderr)


# ---------------------------------------------------------------- simulate
ORDERS = {
    "page_order": lambda p: (p["page_seq"],),
    "most_ocr_candidates": lambda p: (-(p["ocr_candidates"] or 0), p["page_seq"]),
    "largest_region": lambda p: (-p["region_area"], p["page_seq"]),
    "haiku_local_then_candidates": lambda p: (-p["haiku_local"], -p["strong_cue"], -(p["ocr_candidates"] or 0),
                                              p["page_seq"]),
    "strong_cue_then_candidates": lambda p: (-p["strong_cue"], -p["haiku_local"], -(p["ocr_candidates"] or 0),
                                             p["page_seq"]),
    "last_page_first": lambda p: (-p["page_seq"],),
    "oracle_most_local_rows": lambda p: (-p["local_rows"], p["page_seq"]),
}


def _rule(name, k):
    """a 'definitely local' test on the first page's reading"""
    if name == "local_rows":
        return lambda p: p["local_rows"] >= k
    if name == "local_products":
        return lambda p: len(p["local_products"]) >= k
    if name == "home_report_rows":
        return lambda p: p["home_reports"] > 0 and p["home_rows"] >= k
    if name == "home_products":
        return lambda p: p["home_reports"] > 0 and len(p["local_products"]) >= k
    if name == "groups":
        return lambda p: len(p["local_groups"]) >= k
    raise ValueError(name)


RULES = [("local_rows", k) for k in (1, 5, 10, 20)] + [("local_products", k) for k in (3, 5, 8, 12)] + \
        [("home_report_rows", k) for k in (1, 5, 10)] + [("home_products", k) for k in (5, 8)] + \
        [("groups", k) for k in (2, 3)]


def load_pages(f):
    iss = collections.OrderedDict()
    with gzip.open(f, "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            for k in ("n_pages", "n_flagged", "page_seq", "images", "est_tokens", "region_area", "haiku_screened",
                      "haiku_local", "haiku_all_pages", "strong_cue", "distant_hint_only", "ocr_hint_words",
                      "issue_tokens", "local_rows", "local_reports", "home_reports", "nonlocal_rows",
                      "nonlocal_reports", "wire_reports", "all_rows"):
                r[k] = float(r[k]) if k == "region_area" else int(float(r[k] or 0))
            r["ocr_candidates"] = int(r["ocr_candidates"]) if r["ocr_candidates"] not in ("", "None") else 0
            for k in ("local_products", "local_places", "local_groups"):
                r[k] = set(filter(None, r[k].split("|")))
            r["home_rows"] = r["local_rows"] if r["home_reports"] else 0
            iss.setdefault(r["issue"], []).append(r)
    return iss


def product_groups():
    g = {}
    f = Path(HERE).parents[1] / "data" / "ref" / "commodity_products.csv"
    with open(f, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            g[r["product"]] = group4(r["group"])
    return g


def simulate(iss, order, rule, flagged_only=True):
    """totals for one (ordering, rule): returns a dict of sums"""
    P2G = product_groups()
    T = collections.Counter()
    lostg, allg = collections.Counter(), collections.Counter()
    for tid, pages in iss.items():
        fl = [p for p in pages if p["images"] > 0]
        cost = sum(p["est_tokens"] for p in fl)
        T["issues"] += 1
        T["cost"] += cost
        T["images"] += sum(p["images"] for p in fl)
        lp = set().union(*[p["local_products"] for p in pages])
        T["local_rows"] += sum(p["local_rows"] for p in pages)
        T["cells"] += len(lp)
        for pr in lp:
            allg[P2G.get(pr, "unclassified")] += 1
        if len(fl) < 2:
            continue
        T["multi"] += 1
        T["multi_cost"] += cost
        first = sorted(fl, key=ORDERS[order])[0]
        T["multi_nonfirst_cost"] += cost - first["est_tokens"]
        if not rule(first):
            continue
        T["skipped_issues"] += 1
        rest = [p for p in pages if p is not first]
        T["saved_cost"] += sum(p["est_tokens"] for p in rest if p["images"] > 0)
        T["saved_images"] += sum(p["images"] for p in rest if p["images"] > 0)
        T["lost_rows"] += sum(p["local_rows"] for p in rest)
        kept = first["local_products"]
        lost = set().union(*[p["local_products"] for p in rest]) - kept
        T["lost_cells"] += len(lost)
        for pr in lost:
            lostg[P2G.get(pr, "unclassified")] += 1
        T["issues_losing_cells"] += bool(lost)
        T["issues_losing_rows"] += any(p["local_rows"] for p in rest)
        T["lost_places"] += len(set().union(*[p["local_places"] for p in rest]) - first["local_places"])
        T["issues_losing_place"] += bool(set().union(*[p["local_places"] for p in rest]) - first["local_places"])
    return T, lostg, allg


def cmd_simulate(a):
    iss = load_pages(a.pages)
    od = Path(a.outdir)
    od.mkdir(parents=True, exist_ok=True)
    out = []
    groups_out = []
    for order in ORDERS:
        for rn, k in RULES:
            T, lg, ag = simulate(iss, order, _rule(rn, k))
            row = {"order": order, "rule": f"{rn}>={k}",
                   "issues": T["issues"], "multi_page_issues": T["multi"],
                   "pct_issues_sped_up": round(100 * T["skipped_issues"] / T["issues"], 2),
                   "pct_multi_issues_skipped": round(100 * T["skipped_issues"] / max(T["multi"], 1), 1),
                   "pct_image_tokens_saved": round(100 * T["saved_cost"] / T["cost"], 2),
                   "pct_images_saved": round(100 * T["saved_images"] / T["images"], 2),
                   "pct_local_rows_lost": round(100 * T["lost_rows"] / max(T["local_rows"], 1), 2),
                   "pct_local_cells_lost": round(100 * T["lost_cells"] / max(T["cells"], 1), 2),
                   "issues_losing_cells": T["issues_losing_cells"], "issues_losing_rows": T["issues_losing_rows"],
                   "issues_losing_a_local_place": T["issues_losing_place"],
                   "lost_rows": T["lost_rows"], "lost_cells": T["lost_cells"]}
            for g in ("grain", "livestock", "produce", "store goods", "unclassified"):
                row[f"pct_cells_lost_{g.replace(' ', '_')}"] = round(100 * lg[g] / max(ag[g], 1), 2)
            out.append(row)
            groups_out.append({"order": order, "rule": f"{rn}>={k}",
                               **{f"lost_{g}": lg[g] for g in ag}, **{f"all_{g}": ag[g] for g in ag}})
    with open(od / "rules.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} rule x order rows -> {od / 'rules.csv'}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("extract")
    e.add_argument("--results", required=True)
    e.add_argument("--done")
    e.add_argument("--out", required=True)
    s = sp.add_parser("simulate")
    s.add_argument("--pages", required=True)
    s.add_argument("--outdir", default="output/page_skip")
    a = ap.parse_args()
    {"extract": cmd_extract, "simulate": cmd_simulate}[a.cmd](a)


if __name__ == "__main__":
    main()
