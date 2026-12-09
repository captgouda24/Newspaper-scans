"""Which already-read single-shot issues should be read again with the larger zooms (notes/crop_headnote_fix.md)?

The method of notes/crop_errors.md (claude/hand-grade, hand_grade_crops.py `survey`), applied to the single-shot
readings: each non-distant report with rows, is its box at least 90% inside the zooms the reader got
(prefetch_zooms.plan before the fix: MIN_W = MIN_BELOW = 0, from the issue's stored regions.json)? A single-shot
reader draws its box from the zooms it saw, so a report cut at a zoom's edge usually gets a box that ends at that
edge; reports whose box reaches an old zoom's bottom, left or right edge (within 0.015) where the new plan's zoom
reaches at least 0.03 further (`edge`) are counted too, but listed only with --edge (most reports simply fill their
zoom: a weak signal). Writes work/crop_requeue_list.txt (candidates; scripts/markets/crop_requeue.py lists turns them
into data/markets/rescreen/requeue_crop*.txt, which scripts/queue.py reads) and prints counts and the cost estimate.

  python3 scripts/experiments/crop_requeue_list.py [--write] [--edge]
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms as pz  # noqa: E402

QS = "origin/queue-state"
OUT = ROOT / "work" / "crop_requeue_list.txt"       # candidates for scripts/markets/crop_requeue.py lists
HEADNOTE = ["ML_sn87052143_18760527e1", "ML_sn87052143_18850418e1", "ML_sn87052143_18870122e1",
            "ML_sn93060412_18870618e1", "ML_sn82016419_18710505e1"]     # notes/headnote_columns.md
PER_ISSUE = 0.0313      # $/issue of the new reader on the gold set (crop_headnote_test.py, 3 runs)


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


def cover(b, zs, n=10):
    """share of box b covered by the union of boxes zs (grid sampling), as crop_errors.md's survey"""
    hit = 0
    for i in range(n):
        for j in range(n):
            x, y = b[0] + (i + 0.5) * (b[2] - b[0]) / n, b[1] + (j + 0.5) * (b[3] - b[1]) / n
            hit += any(z[0] <= x <= z[2] and z[1] <= y <= z[3] for z in zs)
    return hit / n / n


def plan_old(regions):
    old = pz.MIN_W, pz.MIN_BELOW
    pz.MIN_W = pz.MIN_BELOW = 0
    try:
        return pz.plan(regions)
    finally:
        pz.MIN_W, pz.MIN_BELOW = old


def at_edge_grown(b, old, new):
    """the report's box reaches an old zoom's bottom / left / right edge, and a new zoom holding its centre reaches at
    least 0.03 further on that side"""
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    for z in old:
        if not (z[0] <= cx <= z[2] and z[1] <= cy <= z[3]):
            continue
        for w in new:
            if not (w[0] <= cx <= w[2] and w[1] <= cy <= w[3]):
                continue
            if (b[3] >= z[3] - 0.015 and z[3] < 1 and w[3] >= z[3] + 0.03) or \
               (b[2] >= z[2] - 0.015 and z[2] < 1 and w[2] >= z[2] + 0.03) or \
               (b[0] <= z[0] + 0.015 and z[0] > 0 and w[0] <= z[0] - 0.03):
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--edge", action="store_true", help="also list the edge readings (a much weaker signal)")
    a = ap.parse_args()
    ls = subprocess.run(["git", "ls-tree", "--name-only", QS, "done/"], cwd=ROOT, capture_output=True, text=True).stdout
    tids = [l[5:-5] for l in ls.split() if l.startswith("done/ML_")]
    dn = cat_batch([f"done/{t}.json" for t in tids])
    single = [t for t in tids if dn.get(f"done/{t}.json") and "single" in (dn[f"done/{t}.json"].get("notes") or "")]
    print("single-shot readings:", len(single), "(rescue _R:", sum(t.endswith("_R") for t in single), ")", flush=True)
    res = cat_batch([f"results/market_local/{t}/{f}" for t in single for f in ("issue.json", "regions.json")])
    n_local, cut, edge, area_old, area_new = 0, set(), set(), 0.0, 0.0
    for t in single:
        I, R = res.get(f"results/market_local/{t}/issue.json"), res.get(f"results/market_local/{t}/regions.json")
        if not I or not R or not R.get("regions"):
            continue
        reps = [r for r in I.get("reports") or [] if not r.get("distant") and r.get("rows")
                and isinstance(r.get("bbox"), list) and len(r["bbox"]) == 4]
        if not reps:
            continue
        n_local += 1
        zo, zn = plan_old(R["regions"]), pz.plan(R["regions"])
        area_old += sum((z["box"][2] - z["box"][0]) * (z["box"][3] - z["box"][1]) for z in zo)
        area_new += sum((z["box"][2] - z["box"][0]) * (z["box"][3] - z["box"][1]) for z in zn)
        for r in reps:
            on = [z["box"] for z in zo if z["page_seq"] == r["page_seq"]]
            nw = [z["box"] for z in zn if z["page_seq"] == r["page_seq"]]
            try:
                b = [float(v) for v in r["bbox"]]
            except (TypeError, ValueError):
                continue
            if cover(b, on) < 0.9 and cover(b, nw) > cover(b, on):
                cut.add(t)
            elif at_edge_grown(b, on, nw):
                edge.add(t)
    pick = sorted(cut | edge) if a.edge else sorted(cut)
    print(f"single-shot readings with a non-distant report: {n_local}")
    print(f"  a report < 90% inside the old zooms (and more inside the new): {len(cut)} ({100 * len(cut) / n_local:.1f}%)")
    print(f"  else a report at an old zoom's edge that the new zoom passes: {len(edge)} ({100 * len(edge) / n_local:.1f}%)")
    print(f"  zoom area per issue: old {area_old / n_local:.3f}, new {area_new / n_local:.3f} page")
    ids = sorted(set(pick) | set(HEADNOTE))
    print(f"list: {len(ids)} readings (incl. {len(HEADNOTE)} headnote issues); at ${PER_ISSUE}/issue about "
          f"${len(ids) * PER_ISSUE:.0f}; with the edge readings too {len(cut | edge | set(HEADNOTE))}: "
          f"${len(cut | edge | set(HEADNOTE)) * PER_ISSUE:.0f}")
    if a.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with open(OUT, "w") as f:
            f.write("# Single-shot readings to read again with the larger zooms (notes/crop_headnote_fix.md), and the 5\n"
                    "# headnote-column issues (notes/headnote_columns.md). Candidates: crop_requeue.py lists makes the\n"
                    "# requeue lists. Columns: task id as read (an _R id is a rescue re-read), reason\n"
                    f"# (cut: a report < 90% inside the old zooms; edge: a report at an old zoom's edge the new zoom passes;\n"
                    f"# headnote). Made by scripts/experiments/crop_requeue_list.py from {QS}.\n")
            for t in ids:
                f.write(f"{t}\t{'headnote' if t in HEADNOTE else 'cut' if t in cut else 'edge'}\n")
        print("wrote", OUT)


if __name__ == "__main__":
    main()
