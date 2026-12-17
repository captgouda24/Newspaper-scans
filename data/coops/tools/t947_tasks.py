"""coop_cards tasks from the T947 frame index (t947_frames.py): card groups (a front and the frames filmed after it, up
to the next front, at most 4 frames) batched CARDS_PER_TASK to a task, by priority tier, in reel order.

  python3 -I data/coops/tools/t947_tasks.py data/coops/t947_frames.csv.gz data/coops/t947_tasks.csv

Tiers (the queue claims them strictly in order; the state and line of business are NARA's OCR guesses, so a few
cards land in the wrong tier, never out of the queue):
  1  grain, store and farm-supply purchasing co-ops in IA, KS, NE, OH, MI, MN, ND, SD
  2  the same lines in WI, IL, IN, MO
  3  every other line (livestock shipping, creameries ...) in the 8 focus states
  4  every other line in WI, IL, IN, MO
  5  other states (written to the CSV; scripts/coops/coop_seed_queue.py leaves them out unless --tiers says so)
"""
import collections, csv, gzip, json, sys

FOCUS = {"IA", "KS", "NE", "OH", "MI", "MN", "ND", "SD"}
EXTRA = {"WI", "IL", "IN", "MO"}
CORE_LINES = {"grain", "store", "purchasing"}
CARDS_PER_TASK = 12
MAX_GROUP = 4


def tier(state, line):
    core = line in CORE_LINES or line == ""
    if state in FOCUS:
        return 1 if core else 3
    if state in EXTRA:
        return 2 if core else 4
    return 5


def groups(rows):
    """[(reel, [frame ids], state, line)] card groups in reel order"""
    out = []
    for r in rows:
        fid = f"T947-{int(r['reel']):04d}-{int(r['frame']):05d}"
        new = r["kind"] == "front" or not out or out[-1][0] != int(r["reel"]) or len(out[-1][1]) >= MAX_GROUP
        if new:
            out.append([int(r["reel"]), [fid], r["state_run"], r["line"]])
        else:
            out[-1][1].append(fid)
    return out


def main(frames, out):
    rows = list(csv.DictReader(gzip.open(frames, "rt", encoding="utf-8")))
    rows.sort(key=lambda r: (int(r["reel"]), int(r["frame"])))
    titles = {int(r["reel"]): r["fileunit_title"] for r in rows}
    G = groups(rows)
    by = collections.defaultdict(list)          # (tier, reel) -> groups
    for reel, fids, st, line in G:
        by[(tier(st, line), reel)].append((fids, st, line))
    T = []
    for (t, reel), gs in sorted(by.items()):
        for i in range(0, len(gs), CARDS_PER_TASK):
            chunk = gs[i:i + CARDS_PER_TASK]
            first = chunk[0][0][0]
            T.append({"task_id": f"CC_{first[5:]}".replace("-", "_"), "tier": t, "reel": reel,
                      "fileunit_title": titles[reel], "first_frame": first, "n_cards": len(chunk),
                      "n_frames": sum(len(g[0]) for g in chunk),
                      "states": ";".join(sorted({g[1] for g in chunk if g[1]})),
                      "lines": ";".join(sorted({g[2] for g in chunk if g[2]})),
                      "cards": json.dumps([g[0] for g in chunk], separators=(",", ":"))})
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(T[0]))
        w.writeheader()
        w.writerows(T)
    c = collections.Counter(x["tier"] for x in T)
    cc = collections.Counter()
    for x in T:
        cc[x["tier"]] += x["n_cards"]
    print(len(T), "tasks;", {k: (c[k], cc[k]) for k in sorted(c)}, "(tasks, card groups) by tier")


if __name__ == "__main__":
    main(*sys.argv[1:3])
