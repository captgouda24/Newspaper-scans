#!/usr/bin/env python3
"""Give every transcribed Dun firm row its town from the town-heading index (town_index.py), not from the worker.

Each row is placed on the page by finding its firm name among the OCR lines of its column (cached by
town_index.py); a row whose name is not found, or is found out of order, takes the position of the row before it.
The row's town is the last trusted heading before it in reading order (image, side, band, column, height).
Trusted: headings in alphabetical order (alpha_ok=1, including repaired readings), city headings, and towns
whose name could not be read (town "?"). Where the index's name is "?", the worker's town is used if it sorts
between the neighbouring headings; where the index and the worker name the same town with OCR-level spelling
differences (85% similar), the worker's spelling is kept. Rows where the worker's town differs are flagged.

Usage:
  python3 scripts/dun/assign_towns.py <rows.csv> <index.csv> [--out FILE] [--cache DIR] [--crops DIR]
Adds: town_index, county_index, town_source (index / index_worker_spelling / worker_name / none), town_pos (found / carried),
town_disagree (1 where the worker's town differs from the index's).
With --replace (the Dun task step): the final town goes into `town` and `county` (population and banking note
follow from the worker's heading of that town), and the worker's reading is kept in `town_worker`, `county_worker`.
Rows where the index has no town (town_source none) keep the worker's town.
"""
import argparse, csv, difflib, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import town_index as T


def key_name(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rows"); ap.add_argument("index"); ap.add_argument("--out"); ap.add_argument("--crops")
    ap.add_argument("--replace", action="store_true", help="write the final town into town/county")
    ap.add_argument("--cache", default=os.environ.get("DUN_ALTO_CACHE", "/tmp/dun_alto"))
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.rows)))
    idx = list(csv.DictReader(open(a.index)))
    loc_id = idx[0]["loc_id"]
    trusted = sorted([h for h in idx if h["kind"] == "wide" or h["kind"] == "missing_name"
                      or (h["kind"] == "town" and h["alpha_ok"] == "1")], key=T.order_key)
    named = [h for h in trusted if h["town"] != "?"]
    cuts = {}
    for h in idx:
        if h["kind"] in ("wide", "rule"):
            cuts.setdefault((int(h["image"]), h["side"]), []).append(int(h["y"]))

    pages = {}
    def lines_for(img):
        if img not in pages:
            lines, _, _, _ = T.page_lines(loc_id, img, a.cache, a.crops)
            by = {}
            for l in lines:
                by.setdefault((l["side"], l["col"]), []).append(l)
            pages[img] = by
        return pages[img]

    rows.sort(key=lambda r: (int(r["image"]), r["side"], int(r["column"]), int(r["segment"]), int(r["line"])))
    last_y, since = {}, {}
    for r in rows:
        img, side, col = int(r["image"]), r["side"], int(r["column"])
        n = key_name(r["firm_name"])
        k = (img, side, col)
        best, br = None, 0.0
        if len(n) >= 4:
            for l in lines_for(img).get((side, col), []):
                if l["y"] < last_y.get(k, -1) - 60:
                    continue  # rows are in page order: never jump back up the column
                t = key_name(l["text"])
                t = t[1:] if t[:1] in "0123456789" else t
                sc = difflib.SequenceMatcher(None, n, t[: len(n)]).ratio()
                # a far jump down the column needs a near-exact name: a short name read loosely ("Harris J. T." for
                # "Harris J. S", 2 inches lower) would otherwise push every later row of the column past its town
                if k in last_y and l["y"] > last_y[k] + 600 + 60 * since.get(k, 0) and sc < 0.95:
                    continue
                if sc > br:
                    best, br = l, sc
        if best is not None and br >= 0.8:
            y, how = best["y"], "found"
            since[k] = 0
        else:
            y, how = last_y.get(k, 0) + 1, "carried"
            since[k] = since.get(k, 0) + 1
        last_y[k] = max(y, last_y.get(k, 0))
        band = sum(1 for c in cuts.get((img, side), []) if c <= y)
        rk = (img, side, band, col, y)
        before = [h for h in trusted if T.order_key(h) <= rk]
        h = before[-1] if before else None
        wt = r.get("town", "")
        if h is None:
            r["town_index"], r["county_index"], r["town_source"] = "", "", "none"
        elif h["town"] == "?":
            # name unreadable in the OCR: take the worker's name if it sorts between the neighbouring headings
            prev = [x for x in named if T.order_key(x) < T.order_key(h)]
            nxt = [x for x in named if T.order_key(x) > T.order_key(h)]
            lo = T.norm(prev[-1]["town"]) if prev else ""
            hi = T.norm(nxt[0]["town"]) if nxt else "~"
            ok = wt and not wt.startswith("(") and wt != "?" and lo <= T.norm(wt) <= hi
            r["town_index"], r["county_index"] = (wt if ok else "?"), ""
            r["town_source"] = "worker_name" if ok else "none"
        else:
            r["town_index"], r["county_index"], r["town_source"] = h["town"], h["county"], "index"
        r["town_pos"] = how
        same = difflib.SequenceMatcher(None, T.norm(wt), T.norm(r["town_index"])).ratio() >= 0.85
        if r["town_source"] == "index" and same and T.norm(wt) != T.norm(r["town_index"]):
            # the same town, spelt differently by the OCR: the worker read the print, so keep its spelling
            r["town_index"], r["town_source"] = wt, "index_worker_spelling"
        r["town_disagree"] = int(r["town_source"] == "index" and not wt.startswith("(") and wt != "?" and not same)
    if a.replace:
        heads = {}
        for r in rows:
            heads.setdefault(T.norm(r["town"]), (r.get("town_population_if_given", ""), r.get("banking_note", "")))
        for r in rows:
            r["town_worker"], r["county_worker"] = r["town"], r["county"]
            if r["town_source"] != "none" and r["town_index"] != "?" and T.norm(r["town_index"]) != T.norm(r["town"]):
                r["town"] = r["town_index"]
                r["county"] = r["county_index"] or r["county"]
                pop, bank = heads.get(T.norm(r["town"]), ("", ""))
                r["town_population_if_given"], r["banking_note"] = pop, bank
    out = open(a.out, "w", newline="") if a.out else sys.stdout
    w = csv.DictWriter(out, list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} rows; position found for {sum(r['town_pos'] == 'found' for r in rows)}; "
          f"town from index {sum(r['town_source'] == 'index' for r in rows)}, from worker name "
          f"{sum(r['town_source'] == 'worker_name' for r in rows)}, none {sum(r['town_source'] == 'none' for r in rows)}; "
          f"worker town differs on {sum(r['town_disagree'] for r in rows)}", file=sys.stderr)


if __name__ == "__main__":
    main()
