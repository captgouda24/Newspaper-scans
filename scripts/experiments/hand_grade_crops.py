"""Are the hand-grade items' gold rows inside the crops the production reader saw? (owner, 2026-12-09)

For each missed-row and digit item of output/hand_grade/items.json: the item's page zooms (prefetch_zooms.plan at
production settings, as the test's reader first got them), the gold row's OCR line (hand_grade_build.locate) and the
gold report's box. Class:
  a  the row (OCR line) is inside a crop; without a line: the whole report box is inside the crops
  b  the row's line is partly inside a crop (cut at an edge)
  c  outside every crop (line, or the whole report box when no line)
  d  unknown (no line, report box partly outside)
Cause of b/c/d: which side of the report box lies beyond the padded region (zoom) and by how much, and whether the
region found is only part of the report (e.g. its heading).
Also, per item, in how many of the runs that missed it the reader asked for an enlargement (MORE / "cut off").

  HAND_GRADE_DIR=... COST_LEVERS_DIR=... python3 scripts/experiments/hand_grade_crops.py items   -> output/hand_grade/crops.csv
  python3 scripts/experiments/hand_grade_crops.py survey   reports of stored readings vs the production zoom plan
"""
import argparse, collections, csv, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "experiments"), str(ROOT / "scripts" / "markets")]
import hand_grade_build as hb  # noqa: E402
import prefetch_zooms as pz  # noqa: E402

OUT = ROOT / "output" / "hand_grade"


def cover(b, zs, n=20):
    """share of box b covered by the union of boxes zs (grid sampling)"""
    if not b:
        return 0.0
    hit = 0
    for i in range(n):
        for j in range(n):
            x = b[0] + (i + 0.5) * (b[2] - b[0]) / n
            y = b[1] + (j + 0.5) * (b[3] - b[1]) / n
            hit += any(z[0] <= x <= z[2] and z[1] <= y <= z[3] for z in zs)
    return hit / n / n


def beyond(b, zs):
    """how far box b reaches past the union of zooms zs, per side (0 if within)"""
    if not zs:
        return {}
    u = [min(z[0] for z in zs), min(z[1] for z in zs), max(z[2] for z in zs), max(z[3] for z in zs)]
    out = {"left": u[0] - b[0], "top": u[1] - b[1], "right": b[2] - u[2], "bottom": b[3] - u[3]}
    return {k: round(v, 3) for k, v in out.items() if v > 0.003}


def classify(it, zs):
    on = [z["box"] for z in zs if z["page_seq"] == it["page"]]
    L = it.get("line")
    if not on:
        return "c", "no crop of the page"
    if L:
        c = cover(L, on)
        if c >= 0.97:
            return "a", "line inside"
        if c > 0.02:
            return "b", f"line {c:.0%} inside"
        return "c", "line outside"
    c = cover(it["bbox"], on)
    if c >= 0.97:
        return "a", "report box inside (no line)"
    if c <= 0.02:
        return "c", "report box outside (no line)"
    return "d", f"no line; report box {c:.0%} inside"


def items(a):
    S = hb.H / "site"
    D = json.load(open(S / "items.json"))
    G = Path(os.environ.get("COST_LEVERS_DIR", ""))
    rows = []
    for it in D["items"]:
        if it["type"] == "extra":
            continue
        W = hb.kit(it["issue"])
        zs = json.load(open(W / "zooms.json"))
        reg = json.load(open(W / "regions.json")).get("regions") or []
        cls, why = classify(it, zs)
        on = [z["box"] for z in zs if z["page_seq"] == it["page"]]
        rg = [r["box"] for r in reg if r["page_seq"] == it["page"]]
        enl = []
        for k in map(int, it["runs"].split(",")):
            f = G / "runs" / f"s0.75_medium_r{k}" / f"{it['issue']}.json"
            if f.exists():
                r = json.load(open(f))
                enl.append(int(bool(r.get("enlarged"))))
        rb = it["bbox"] or [0, 0, 0, 0]
        rows.append(dict(id=it["id"], issue=it["issue"], type=it["type"], page=it["page"], commodity=it["commodity"],
                         gold=it["gold"], runs=it["run_count"], weight=it["weight"], cls=cls, why=why,
                         report_box=rb, zooms=on, regions=rg, line=it.get("line"),
                         report_beyond_zooms=beyond(rb, on), report_in_regions=round(cover(rb, rg), 2),
                         report_h=round(rb[3] - rb[1], 3), region_h=round(max((r[3] - r[1] for r in rg), default=0), 3),
                         runs_enlarged=f"{sum(enl)}/{len(enl)}"))
    with open(OUT / "crops.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for t in ("missed", "digit"):
        R = [r for r in rows if r["type"] == t]
        n = collections.Counter(r["cls"] for r in R)
        wt = collections.Counter()
        for r in R:
            wt[r["cls"]] += r["weight"] * r["runs"] / 5
        tot = sum(wt.values())
        print(t, len(R), dict(sorted(n.items())), "per run:", {k: round(v, 1) for k, v in sorted(wt.items())},
              "of", round(tot, 1))
    return rows



# ---------------------------------------------------------------- survey: stored readings vs the zoom plan
QS = "origin/queue-state"


def cat_batch(paths):
    inp = "".join(f"{QS}:{p}\n" for p in paths).encode()
    data = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=inp, capture_output=True).stdout
    out, i = {}, 0
    for p in paths:
        nl = data.index(b"\n", i)
        h = data[i:nl].split()
        if h[-1] == b"missing":
            out[p], i = None, nl + 1
            continue
        n = int(h[2])
        try:
            out[p] = json.loads(data[nl + 1:nl + 1 + n])
        except ValueError:
            out[p] = None
        i = nl + 2 + n
    return out


def plan_with(regions, min_w=0.0, min_h=0.0):
    """prefetch_zooms.plan, with each region first widened to min_w (about its centre) and extended down so the zoom
    reaches at least min_h below the region's top: the variants tested here"""
    rs = []
    for r in regions:
        x0, y0, x1, y1 = r["box"]
        if x1 - x0 < min_w:
            c = (x0 + x1) / 2
            x0, x1 = max(0.0, c - min_w / 2), min(1.0, c + min_w / 2)
        y1 = max(y1, min(1.0, y0 + min_h - pz.PAD_Y))
        rs.append(dict(r, box=[x0, y0, x1, y1]))
    return pz.plan(rs)


VARIANTS = {"production": (0, 0), "min width 0.17": (0.17, 0), "min height 0.40": (0, 0.40),
            "both": (0.17, 0.40)}


def survey(a):
    """Opus-era first readings (done before 2026-12-08, not single-shot; their readers could fetch more zooms): each
    local report with rows, is its box inside the production zoom plan made from the same regions.json?"""
    import re
    blobs = subprocess.run(["git", "ls-tree", "-r", QS, "done/"], cwd=ROOT, capture_output=True, text=True).stdout
    tids = [l.split("\t")[1][5:-5] for l in blobs.splitlines() if "\tdone/ML_" in l and not l.endswith("_R.json")]
    dn = cat_batch([f"done/{t}.json" for t in tids])
    pick = [t for t in tids if dn.get(f"done/{t}.json") and (dn[f"done/{t}.json"].get("done_at") or "") < "2026-12-08"
            and "single" not in (dn[f"done/{t}.json"].get("notes") or "")]
    print("Opus/agent-era first readings:", len(pick), flush=True)
    res = cat_batch([f"results/market_local/{t}/{f}" for t in pick for f in ("issue.json", "regions.json")])
    stat = {v: collections.Counter() for v in VARIANTS}
    bad_issues = {v: 0 for v in VARIANTS}
    n_iss = 0
    for t in pick:
        I, R = res.get(f"results/market_local/{t}/issue.json"), res.get(f"results/market_local/{t}/regions.json")
        if not I or not R or not R.get("regions"):
            continue
        reps = [r for r in I.get("reports") or [] if not r.get("distant") and r.get("rows") and len(r.get("bbox") or []) == 4]
        if not reps:
            continue
        n_iss += 1
        for v, (mw, mh) in VARIANTS.items():
            zs = plan_with(R["regions"], mw, mh)
            stat[v]["area"] += sum((z["box"][2] - z["box"][0]) * (z["box"][3] - z["box"][1]) for z in zs)
            bad = False
            for r in reps:
                on = [z["box"] for z in zs if z["page_seq"] == r["page_seq"]]
                b = r["bbox"]
                stat[v]["reports"] += 1
                stat[v]["rows"] += len(r["rows"])
                c = cover(b, on, 10)
                if c < 0.9:
                    stat[v]["cut"] += 1
                    stat[v]["cut_rows"] += len(r["rows"])
                    bad = True
                    if c <= 0.02:
                        stat[v]["outside"] += 1
            bad_issues[v] += bad
    print("issues with a local report:", n_iss)
    for v, s in stat.items():
        print(f"{v:16} reports {s['reports']}, under 90% inside {s['cut']} ({100 * s['cut'] / s['reports']:.1f}%), "
              f"wholly outside {s['outside']}; their rows {s['cut_rows']} of {s['rows']} "
              f"({100 * s['cut_rows'] / s['rows']:.1f}%); issues {bad_issues[v]} ({100 * bad_issues[v] / n_iss:.1f}%); "
              f"zoom area {s['area'] / n_iss:.3f} page/issue")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("items").set_defaults(f=items)
    sp.add_parser("survey").set_defaults(f=survey)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
