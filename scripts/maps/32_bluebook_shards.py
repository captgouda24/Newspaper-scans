"""Cut every open Blue Book / Goodrich route-book volume into bluebook_routes shards (5-8 core pages + up to 3 extra
pages to finish the last route), tiered for the queue. No network: reads the archive.org per-leaf OCR saved locally.

  python3 -I scripts/maps/32_bluebook_shards.py <ocr dir> data/maps/bluebook_inventory_focus.csv data/maps/bluebook_shards.csv

<ocr dir> holds {id}_hocr_searchtext.txt.gz + {id}_hocr_pageindex.json.gz (fetched from
https://archive.org/download/<id>/<id>_hocr_searchtext.txt.gz etc.). Route headers are found with
scripts/maps/30_bluebook_state_ranges.py's regex; each shard's core pages start at a page that has a route header
where possible, so a reader rarely starts mid-route. Leaves are 0-based archive.org page indices
(https://archive.org/download/<id>/page/n<leaf>_w1600.jpg).

Tiers (strict order on the queue): 1 = shards whose routes start or end mostly in the focus states (IA NE KS OH MI);
2 = the other shards of the volumes that hold focus routes (at least 20 and 10% of their route headers); 3 = every other Blue Book volume (by year); 4 = Goodrich
route books and volumes without a per-page OCR index (cut into plain 6-page chunks; readers close pages without
routes). Of two copies of one year and volume, only the one whose OCR shows more route headers is queued.
"""
import csv, gzip, importlib.util, json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("bbranges", os.path.join(HERE, "30_bluebook_state_ranges.py"))
BR = importlib.util.module_from_spec(spec); spec.loader.exec_module(BR)
FOCUS = {"IA", "NE", "KS", "OH", "MI"}
CORE_MIN, CORE_TARGET, CORE_MAX, EXTRA, GAP = 5, 6, 8, 3, 8
GOODRICH_HDR = re.compile(r"\bRoute\s+(\d{1,3})\b[\s—–-]*(?:Continued)?\s*([A-Z][A-Z\.' ]{2,40}\s+TO\s+[A-Z])")
SKIP = {"OfficialAutomobileBlueBook": "single 138 MB PDF upload, no per-page images or OCR",
        "automobileblueb01unkngoog": "Google scan without per-page OCR; year and volume not verified",
        "automobileblueb00unkngoog": "Google scan of a New England volume, year not verified (likely duplicates 1917 v2)",
        "case_gv1024_a92_1918_vol_8": "136-leaf fragment",
        "19141925IowaHistoricHighwayMap": "a map, not a route book",
        "mendenhallsguide00unse": "a map guide (50 leaves), not running directions"}


def leaves_with_headers(ocr, i):
    if not os.path.exists(f"{ocr}/{i}_hocr_searchtext.txt.gz"):
        return None, 0
    pages, terr, hdrs, secs = BR.parse(ocr, i)
    seen, out = set(), []
    for h in hdrs:
        k = (h["route"], h["origin"].lower()[:12])
        if k in seen:
            continue
        seen.add(k)
        out.append((h["leaf"], h["route"], h["ost"] or h["st"]))
    if len(out) < 5:        # Goodrich and other layouts: "Route 39 ONEONTA TO BINGHAMTON"
        for n, p in enumerate(pages):
            for m in GOODRICH_HDR.finditer(re.sub(r"\s+", " ", p)):
                k = (int(m.group(1)), "g")
                if k not in seen:
                    seen.add(k)
                    out.append((n, int(m.group(1)), None))
    return sorted(out, key=lambda x: (x[0], x[1])), len(pages)


def cut(hdr_leaves, n_pages):
    """[(core leaves, extra leaves)] over the route section"""
    hl = sorted(set(hdr_leaves))
    if not hl:
        return []
    hs, out, a = set(hl), [], hl[0]
    while a <= hl[-1]:
        nxt = [x for x in hl if x >= a]
        if not nxt:
            break
        if nxt[0] - a > GAP:        # a long stretch without route headers (maps, ads): jump to the next header
            a = nxt[0]
        ends = [e for e in range(a + CORE_MIN - 1, a + CORE_MAX) if e + 1 in hs]
        e = min(ends, key=lambda e: abs(e - (a + CORE_TARGET - 1))) if ends else a + CORE_TARGET - 1
        e = min(e, n_pages - 1)
        core = list(range(a, e + 1))
        if any(x in hs for x in core):
            out.append((core, list(range(e + 1, min(e + 1 + EXTRA, n_pages)))))
        a = e + 1
    return out


def main(ocr, inv_csv, out_csv):
    inv = {r["identifier"]: r for r in csv.DictReader(open(inv_csv, encoding="utf-8")) if r["source"] == "archive.org"}
    extra_ids = {"goodrichrouteboo00nati": ("Goodrich Route Book", 1916, "", "New York"),
                 "goodroute00unse": ("Goodrich Route Book", 1915, "", "Northern California"),
                 "cua_000459": ("Goodrich Route Book", 1915, "", "California (northern routes)"),
                 "baskes_gv1024_a92_1920b_vol_1": ("Automobile Blue Book", 1920, "1", "New York State and Adjacent Canada")}
    vols = []
    for i, r in inv.items():
        if r["series"] != "Automobile Blue Book" or i in SKIP:
            continue
        vols.append((i, r["series"], int(r["year"]), r["volume"], r["territory"], int(r["pages"] or 0)))
    for i, (ser, y, v, t) in extra_ids.items():
        if i not in [x[0] for x in vols]:
            vols.append((i, ser, y, v, t, int((inv.get(i) or {}).get("pages") or 0)))
    parsed = {}
    for i, ser, y, v, t, npg in vols:
        h, n = leaves_with_headers(ocr, i)
        parsed[i] = (h, n or npg)
    # one copy per year and volume
    best = {}
    for i, ser, y, v, t, npg in vols:
        k = (ser, y, v)
        nh = len(parsed[i][0] or [])
        if v and (k not in best or nh > best[k][1]):
            best[k] = (i, nh)
    rows, skipped = [], []
    for i, ser, y, v, t, npg in sorted(vols, key=lambda x: (x[2], x[3].zfill(3))):
        if v and best[(ser, y, v)][0] != i:
            skipped.append((i, f"second copy of {y} vol. {v} (fewer route headers in its OCR)"))
            continue
        h, n = parsed[i]
        if not h:
            if not n:
                skipped.append((i, "no OCR index and no page count"))
                continue
            core_lo, core_hi = int(n * 0.06), int(n * 0.92)        # plain chunks over the body of the book
            shards = [(list(range(a, min(a + CORE_TARGET, core_hi))), list(range(min(a + CORE_TARGET, core_hi),
                       min(a + CORE_TARGET + EXTRA, n)))) for a in range(core_lo, core_hi, CORE_TARGET)]
            hst = {}
        else:
            shards = cut([x[0] for x in h], n)
            hst = collections.defaultdict(list)
            for lf, rt, s in h:
                hst[lf].append(s)
        allst = [s for lst in hst.values() for s in lst if s]
        vol_focus = sum(1 for s in allst if s in FOCUS) >= max(20, 0.1 * len(allst))   # a volume FOR focus states
        for core, extra in shards:
            states = [s for lf in core for s in hst.get(lf, []) if s]
            nh = sum(len(hst.get(lf, [])) for lf in core)
            fshare = sum(1 for s in states if s in FOCUS) / max(len(states), 1)
            if ser != "Automobile Blue Book" or not h:
                tier = 4
            elif fshare >= 0.5:
                tier = 1
            elif vol_focus:
                tier = 2
            else:
                tier = 3
            sc = collections.Counter(states).most_common(4)
            rows.append(dict(task_id=f"BB_{i}_n{core[0]:04d}", tier=tier, archive_id=i, series=ser, year=y, volume=v,
                             region=t[:120], leaf=core[0], leaves=";".join(map(str, core)),
                             extra_leaves=";".join(map(str, extra)), n_headers=nh,
                             states=";".join(s for s, _ in sc), focus_share=round(fshare, 2)))
    rows.sort(key=lambda r: (r["tier"], r["year"], str(r["volume"]).zfill(3), r["archive_id"], r["leaf"]))
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    c = collections.Counter(r["tier"] for r in rows)
    pages = collections.Counter()
    for r in rows:
        pages[r["tier"]] += len(r["leaves"].split(";"))
    print("shards by tier:", dict(sorted(c.items())), "core pages by tier:", dict(sorted(pages.items())))
    print("volumes:", len({r["archive_id"] for r in rows}))
    for i, why in skipped:
        print("skipped", i, "-", why)


if __name__ == "__main__":
    main(*sys.argv[1:4])
