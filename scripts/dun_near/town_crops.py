#!/usr/bin/env python3
"""Crops that cover only the target towns' listings, instead of whole page sides.

A town's listing runs from its heading to the next heading in reading order (column by column, page side by page side).
The heading index (book_index.py) gives every heading's image, side, column and height; the compact LoC OCR gives the
column edges and text box (town_index.compact_geometry, crops_single.text_box); IIIF info.json gives the scale from
OCR pixels to image pixels. For each target town this cuts the listing into strips, padded by PAD text lines above and
below so a slightly misplaced heading loses nothing, and splits strips taller than a normal crop segment (a third of a
column) into overlapping pieces. Overlapping strips in one column are merged.

Names follow crops.py (<vol>_<img>_<side>_c<col>_s<n>.jpg, n = 1..9 top to bottom within the column), so
read_images.py and build_rows.py work unchanged; the reader transcribes whatever towns are in the strips and
filter_rows (below) keeps the target towns' rows afterwards.

  python3 scripts/dun_near/town_crops.py VOL --images 336 345 --town-pages data/dun_near/town_pages.csv.gz \
      --index data/dun_near/book_index --lines LINES_DIR --out TASKDIR/crops [--bands 0 15] [--states KANSAS]
Writes the crops, <vol>_<img>_crops.json per image, and targets.csv (the target headings and their strips).
"""
import argparse, csv, gzip, json, sys
from collections import defaultdict
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE)); sys.path.insert(0, str(HERE.parent / "dun_geo"))
import loc  # noqa: E402
import town_index as T  # noqa: E402
from crops_single import text_box  # noqa: E402

PAD = 1.5          # text lines of padding above and below a listing
MAXSEG = 0.36      # longest strip, as a share of the column height (a normal segment is 1/3 + 8% overlap)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vol"); ap.add_argument("--images", type=int, nargs="+", required=True)
    ap.add_argument("--town-pages", required=True); ap.add_argument("--index", required=True)
    ap.add_argument("--lines", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--bands", nargs="+", default=["0", "15"]); ap.add_argument("--states", nargs="*", default=None)
    ap.add_argument("--dry-run", action="store_true", help="fetch no crops; report the strips' share of the text area")
    ap.add_argument("--names-from", nargs="*", default=[], help="more town_pages files (other editions): a heading is also "
                    "a target if its name, in its state, is a target town there (a city whose heading did not match GNIS "
                    "in this edition, or whose heading OCR failed, is still read)")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    op = gzip.open if a.town_pages.endswith(".gz") else open
    target = set()
    for r in csv.DictReader(op(a.town_pages, "rt")):
        if r["vol"] == a.vol and r["band"] in a.bands and (not a.states or r["state"] in a.states):
            target.add((int(r["image"]), r["side"], int(r["column"]), int(float(r["y"]))))
    import re as _re
    nm = lambda x: _re.sub(r"[^A-Z]", "", (x or "").upper())
    names = set()
    for f in [a.town_pages] + a.names_from:
        o = gzip.open if f.endswith(".gz") else open
        for r in csv.DictReader(o(f, "rt")):
            if r["band"] in a.bands and (not a.states or r["state"] in a.states):
                names.add((r["state"], nm(r["dun_town"])))
    heads = [r for r in csv.DictReader(gzip.open(Path(a.index) / f"{a.vol}_headings.csv.gz", "rt"))
             if r["kind"] in ("town", "wide", "missing_name")]
    for r in heads:
        if (r["state"], nm(r["town"])) in names and (not a.states or r["state"] in a.states) and r.get("section") != "banks":
            target.add((int(r["image"]), r["side"], int(r["column"]), int(float(r["y"]))))
    # a target town whose heading this edition's OCR missed sits inside the listing of the heading just before it
    # alphabetically (e.g. Pittsburg 1909 under Piqua): read that listing too
    by_state = defaultdict(list)
    for r in heads:
        if r.get("section") != "banks" and r["town"] and r.get("alpha_ok", "1") == "1":
            by_state[r["state"]].append((nm(r["town"]), r))
    n_missed = 0; nocap = set()     # listings read for a missed name: no length cap (they hold the missed town)
    for st, lst in by_state.items():
        lst.sort(key=lambda x: x[0]); found = {x[0] for x in lst}; keys = [x[0] for x in lst]
        import bisect
        for (st2, t) in names:
            if st2 != st or t in found:
                continue
            i = bisect.bisect_left(keys, t) - 1
            if 0 <= i < len(lst):
                r = lst[i][1]; k_ = (int(r["image"]), r["side"], int(r["column"]), int(float(r["y"])))
                target.add(k_); nocap.add(k_); n_missed += 1
                # and the unnamed headings right after it in reading order (a population line whose name the OCR
                # lost, e.g. Topeka 1909 after Tonganoxie)
                j = heads.index(r) + 1
                while j < len(heads) and heads[j]["kind"] == "missing_name" and j - heads.index(r) <= 2:
                    q = heads[j]; kq = (int(q["image"]), q["side"], int(q["column"]), int(float(q["y"])))
                    target.add(kq); nocap.add(kq); j += 1
    print(f"{n_missed} target names not found as headings here: the listing before each is read")
    lo, hi = min(a.images) - 1, max(a.images) + 1
    heads = [h for h in heads if lo <= int(h["image"]) <= hi]
    order = lambda h: (int(h["image"]), h["side"], int(h.get("band") or 0), int(h["column"]), int(float(h["y"])))
    heads.sort(key=order)
    colheads = defaultdict(list)    # (img, side, col) -> heading heights, filled as pages are loaded
    rules = defaultdict(list)       # (img, side) -> heights of full-width rules and city headings (band breaks)
    for r in csv.DictReader(gzip.open(Path(a.index) / f"{a.vol}_headings.csv.gz", "rt")):
        if r["kind"] in ("rule", "wide") and lo <= int(r["image"]) <= hi:
            rules[(int(r["image"]), r["side"])].append(int(float(r["y"])))

    geo, box, scale, dims = {}, {}, {}, {}
    def page(img):
        if img in geo:
            return
        d = json.load(gzip.open(Path(a.lines) / a.vol / f"{img:04d}.json.gz", "rt"))
        g = T.compact_geometry(d)
        import numpy as np
        for sd, e in g.items():     # the outer columns' credit codes can fall outside the OCR runs: stretch to the furthest words
            xs = [(w[0], w[0] + w[2]) for ln in d["lines"] for w in ln[4]
                  if w[4].strip() and d["H"] * .06 < w[1] < d["H"] * .97 and e[0] - 0.5 * (e[1] - e[0]) < w[0] < e[-1] + 0.5 * (e[1] - e[0])]
            if xs:
                e[0] = min(e[0], float(np.percentile([x[0] for x in xs], 0.5)))
                e[-1] = max(e[-1], float(np.percentile([x[1] for x in xs], 99.5)))
        geo[img] = g
        box[img] = {s: text_box(d, e) for s, e in g.items()}
        if a.dry_run:                   # shares of area do not depend on the scale: no LoC request
            scale[img] = 1.0; dims[img] = (d["W"], d["H"])
        else:
            inf = json.load(open(loc.get(loc.IIIF.format(id=a.vol, img=img) + "/info.json", out / f"{a.vol}_{img:04d}_info.json")))
            scale[img] = inf["width"] / d["W"]; dims[img] = (inf["width"], inf["height"])
        nc = {sd: len(e) - 1 for sd, e in g.items()}
        for hh in heads:
            if int(hh["image"]) == img and nc.get(hh["side"], 0) >= 1:
                c_ = min(max(int(hh["column"]), 1), nc[hh["side"]])
                colheads[(img, hh["side"], c_)].append(int(float(hh["y"])))
        hs = sorted(w[3] for ln in d["lines"] for w in ln[4] if w[4].strip())
        box[img]["lh"] = hs[len(hs) // 2] if hs else 25

    # walk the listings: a target heading's listing runs until the next heading of any town
    spans = defaultdict(list)        # (img, side, col) -> [(y0, y1, town)]
    rows_t = []
    for i, h in enumerate(heads):
        img, side, col, y = int(h["image"]), h["side"], int(h["column"]), int(float(h["y"]))
        if (img, side, col, y) not in target or img not in a.images:
            continue
        nxt = heads[i + 1] if i + 1 < len(heads) else None
        page(img)
        lh = box[img]["lh"]; ncol = len(geo[img].get(side, [])) - 1
        if ncol < 1:
            continue
        col = min(max(col, 1), ncol)     # headings just outside the text box are indexed as column 0 or ncol+1
        if h["kind"] == "wide":
            col = 1                       # a full-width city heading: its listing fills every column of the band below
        cur = (img, side, col); ystart = y - PAD * lh; before = {k: list(v) for k, v in spans.items()}
        # bands: full-width rules and city headings split a page side into bands; a listing that moves to the next
        # column restarts at the top of its band, and a band that ends above the page bottom ends the listing
        rl = rules.get((img, side), [])
        btop = max([r for r in rl if r <= y + 1] or [box[img][side][0]])
        bbot = min([r for r in rl if r > y + 10 * lh] or [box[img][side][1]])   # (a city heading has its own rule ~6 lines below)
        while True:
            ci, cs, cc = cur
            page(ci)
            top, bot = box[ci].get(cs, (0, 0)); end = min(bot, bbot)
            # end at the first heading physically below in this column, whatever its name (sort order can differ:
            # city bands, bank lists, misread headings)
            below = [hy for hy in colheads.get(cur, []) if ystart + PAD * lh + 1 < hy < end]
            if below:
                spans[cur].append((max(top, ystart), min(below) + PAD * lh, h["town"])); break
            spans[cur].append((max(top, ystart), end + (PAD * lh if end < bot else 0), h["town"]))
            got = sum((y1_ - y0_) / lh for k_, v in spans.items() for (y0_, y1_, t_) in v[len(before.get(k_, [])):])
            bounded = bbot < bot - 2 * lh          # inside a band with a known bottom: no cap needed
            # a runaway (the next heading was not read): only once the listing has left its own page side
            if not bounded and (ci, cs) != (img, side) and (img, side, int(h["column"]), y) not in nocap \
                    and got > max(3 * int(h["n_lines"] or 0), 60):
                break       # the next heading was not read: stop at 3x the town's OCR line count (60 lines at least)
            sides = sorted(geo[ci]); nc = len(geo[ci][cs]) - 1
            if cc < nc:
                cur = (ci, cs, cc + 1); ystart = btop; continue
            if bbot < bot - 2 * lh:
                break       # a band in the middle of the page (a city): its last column ends the listing
            if sides.index(cs) + 1 < len(sides): cur = (ci, sides[sides.index(cs) + 1], 1)
            else:
                if ci + 1 not in a.images: break
                page(ci + 1)
                if not geo[ci + 1]: break        # a map or blank spread: the listing does not continue there
                cur = (ci + 1, sorted(geo[ci + 1])[0], 1)
            # a new page side: its first band
            btop = box[cur[0]][cur[1]][0]; ystart = btop; hgt_ = box[cur[0]][cur[1]][1] - btop
            rl = rules.get((cur[0], cur[1]), [])
            bbot = min([r for r in rl if r > btop + 0.05 * hgt_] or [box[cur[0]][cur[1]][1]])
            # no rule read, but every column's first heading is far below the top: one listing (a city whose heading
            # sits on the previous page, or was missed) fills the top band of all columns down to the first of them
            nc_ = len(geo[cur[0]][cur[1]]) - 1
            firsts = [min([hy for hy in colheads.get((cur[0], cur[1], c_), []) if hy > btop + lh] or [box[cur[0]][cur[1]][1]])
                      for c_ in range(1, nc_ + 1)]
            if nc_ > 1 and min(firsts) > btop + 0.15 * hgt_:
                bbot = min(bbot, min(firsts))
        span_lines = sum((y1 - y0) / lh for k_, v in spans.items() for (y0, y1, t_) in v[len(before.get(k_, [])):])
        rows_t.append(dict(image=img, side=side, column=col, y=y, town=h["town"], county=h["county"], state=h["state"],
                           span_lines=round(span_lines), n_lines=h["n_lines"], next_town=nxt["town"] if nxt else ""))

    meta = defaultdict(list); n = 0; area = [0]
    for (img, side, col), ss in sorted(spans.items()):
        ss.sort(); merged = []
        for y0, y1, t in ss:            # merge overlapping strips
            if merged and y0 <= merged[-1][1]: merged[-1] = [merged[-1][0], max(merged[-1][1], y1)]
            else: merged.append([y0, y1])
        top, bot = box[img][side]; mx = MAXSEG * (bot - top); pieces = []
        for y0, y1 in merged:           # split tall strips into overlapping pieces
            k = max(1, int((y1 - y0) / mx + 0.999)); hgt = (y1 - y0) / k
            for j in range(k):
                pieces.append((y0 + j * hgt - (0.04 * mx if j else 0), y0 + (j + 1) * hgt + (0.04 * mx if j < k - 1 else 0)))
        if len(pieces) > 9:
            sys.exit(f"{img} {side} c{col}: {len(pieces)} pieces (>9)")
        e = geo[img][side]; k = scale[img]; W, H = dims[img]
        cw = e[col] - e[col - 1]
        x0, x1 = max(0, int((e[col - 1] - 0.08 * cw) * k)), min(W, int((e[col] + 0.10 * cw) * k))
        for s, (y0, y1) in enumerate(pieces, 1):
            Y0, Y1 = max(0, int(y0 * k)), min(H, int(y1 * k))
            name = f"{a.vol}_{img:04d}_{side}_c{col}_s{s}.jpg"
            u = f"{loc.IIIF.format(id=a.vol, img=img)}/{x0},{Y0},{x1 - x0},{Y1 - Y0}/full/0/default.jpg"
            area[0] += (x1 - x0) * (Y1 - Y0)
            if not a.dry_run and not (out / name).exists():
                raw = out / (name + ".raw")
                if not loc.get(u, raw):
                    sys.exit(f"crop fetch failed: {u}")
                Image.open(raw).convert("L").save(out / name, quality=90); raw.unlink()
            # the town in effect at the top of this piece: the latest listing that covers it (a strip that starts
            # mid-listing, e.g. under a city heading centred over other columns, does not show its town)
            cov = [t for (a0, a1, t) in ss if a0 <= y0 + 2 * box[img]["lh"] and a1 > y0]
            lh_ = box[img]["lh"]
            meta[img].append(dict(file=name, side=side, column=col, segment=s, iiif_full_res=u,
                                  town_hint=cov[-1] if cov else "",
                                  at_top=int(y0 <= top + 3 * lh_), at_bottom=int(y1 >= bot - 3 * lh_),
                                  joins_prev=int(s > 1 and y0 <= pieces[s - 2][1] + 1))); n += 1
    for img in a.images:
        json.dump(meta.get(img, []), open(out / f"{a.vol}_{img:04d}_crops.json", "w"), indent=1)
    with open(out.parent / "target_names.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["state", "town"]); w.writerows(sorted(names))
    with open(out.parent / "targets.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["image", "side", "column", "y", "town", "county", "state", "span_lines", "n_lines", "next_town"]); w.writeheader(); w.writerows(rows_t)
    for i in a.images:
        page(i)
    full = sum(len(geo[i][s]) - 1 for i in a.images if i in geo for s in geo[i]) * 3
    fa = 0
    for i in a.images:
        for s_, e in geo[i].items():
            t_, b_ = box[i][s_]; fa += (e[-1] - e[0]) * 1.12 * (b_ - t_) * 1.08 * scale[i] ** 2
    print(f"strip area {area[0] / max(fa, 1):.0%} of the full text area")
    print(f"{a.vol} {a.images}: {len(rows_t)} target towns, {n} strip crops (whole pages: ~{full} crops)")


if __name__ == "__main__":
    main()
