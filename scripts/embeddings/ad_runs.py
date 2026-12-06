"""Link ads week to week into runs (same ad reprinted), for a full year of weekly issues; anchor-plan statistics.

python3 -I scripts/embeddings/ad_runs.py SUBSET.jsonl OUTDIR
Uses the rerun rule of rerun_ads.py (cos >= 0.9, or >= 0.7 with box size within 5%). Each ad links to its best match
in the previous GAP weeks (gap tolerance, because the NN detector misses some ads in some weeks); a match is used
by at most one later ad. Writes runs.csv (one row per run) and members.csv (one row per ad), and anchor statistics.
"""
import collections, csv, datetime as dt, json, os, sys
import numpy as np

PAPERS = {"sn85042354": "Evening Journal (daily)", "sn83016348": "Cecil Whig (weekly)", "sn85038292": "Democratic Advocate (weekly)"}
YEAR, GAP = 1910, 3


def main():
    src, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    rows = [json.loads(l) for l in open(src)]
    by = collections.defaultdict(list)
    for r in rows:
        if r["lccn"] in PAPERS:
            by[(r["lccn"], r["pub_date"])].append(r)
    start = dt.date(YEAR, 1, 5)   # first Wednesday
    ads = []
    weeks_have = collections.defaultdict(set)
    for l in PAPERS:
        dates = sorted({d for (x, d) in by if x == l})
        for w in range(52):
            t = start + dt.timedelta(weeks=w)
            near = [d for d in dates if abs((dt.date.fromisoformat(d) - t).days) <= 3]
            if near:
                d = min(near, key=lambda d: abs((dt.date.fromisoformat(d) - t).days))
                weeks_have[l].add(w)
                for r in by[(l, d)]:
                    r["week"] = w; ads.append(r)
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    E = m.encode([" ".join(r["ocr"])[:2000] for r in ads], normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    for i, r in enumerate(ads):
        r["i"] = i
        x0, y0, x1, y1 = r["box"]; r["area"] = (x1 - x0) * (y1 - y0)
    run_of = {}
    runs = []
    for l in PAPERS:
        A = [r for r in ads if r["lccn"] == l]
        byw = collections.defaultdict(list)
        for r in A:
            byw[r["week"]].append(r)
        for w in sorted(byw):
            prev = [q for q in A if w - GAP <= q["week"] < w]
            used = set()
            cur = byw[w]
            if prev:
                S = E[[r["i"] for r in cur]] @ E[[q["i"] for q in prev]].T
                cand = []
                for a, r in enumerate(cur):
                    for b, q in enumerate(prev):
                        s = S[a, b]
                        if s < 0.7:
                            continue
                        wa = (r["box"][2] - r["box"][0]) / max(1e-6, q["box"][2] - q["box"][0])
                        ha = (r["box"][3] - r["box"][1]) / max(1e-6, q["box"][3] - q["box"][1])
                        size = max(wa, 1 / wa, ha, 1 / ha)
                        if s >= 0.9 or size <= 1.05:
                            cand.append((-(s - 0.02 * (w - q["week"] - 1)), a, b))
                cand.sort()
                takenA = set()
                for _, a, b in cand:
                    q = prev[b]
                    rid = run_of[q["i"]]
                    if a in takenA or rid in used:
                        continue
                    if runs[rid]["last_week"] >= w:
                        continue
                    takenA.add(a); used.add(rid)
                    run_of[cur[a]["i"]] = rid
                    runs[rid]["members"].append(cur[a]); runs[rid]["last_week"] = w
            for r in cur:
                if r["i"] not in run_of:
                    run_of[r["i"]] = len(runs)
                    runs.append({"lccn": l, "members": [r], "first_week": w, "last_week": w})
    with open(os.path.join(out, "runs.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["run", "lccn", "first_week", "last_week", "span_weeks", "n_appearances", "mean_area", "text"])
        for k, R in enumerate(runs):
            wr.writerow([k, R["lccn"], R["first_week"], R["last_week"], R["last_week"] - R["first_week"] + 1,
                         len(R["members"]), round(float(np.mean([x["area"] for x in R["members"]])), 5),
                         " ".join(R["members"][0]["ocr"])[:200]])
    with open(os.path.join(out, "members.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["run", "lccn", "week", "pub_date", "page", "area", "url"])
        for k, R in enumerate(runs):
            for x in R["members"]:
                wr.writerow([k, x["lccn"], x["week"], x["pub_date"], x["page_seq_num"], round(x["area"], 5), x["iiif_region_url"]])
    L = []
    for l, name in PAPERS.items():
        L.append(f"{name}: weekly issues {len(weeks_have[l])}, ads {sum(len(R['members']) for R in runs if R['lccn']==l)}, runs {sum(1 for R in runs if R['lccn']==l)}")
    # a) run-length distribution, by appearances (count of ad printings) and area
    L.append("a) run span (first to last week), share of runs / of ad printings / of ad area (printings x area):")
    bins = [(1, 1), (2, 3), (4, 7), (8, 15), (16, 31), (32, 52)]
    tot_r = len(runs); tot_p = sum(len(R["members"]) for R in runs); tot_a = sum(x["area"] for R in runs for x in R["members"])
    for lo, hi in bins:
        S = [R for R in runs if lo <= R["last_week"] - R["first_week"] + 1 <= hi]
        L.append(f"   {lo}-{hi} weeks: runs {len(S)/tot_r:.0%}, printings {sum(len(R['members']) for R in S)/tot_p:.0%}, "
                 f"area {sum(x['area'] for R in S for x in R['members'])/tot_a:.0%}")
    # c) runs falling entirely between anchors, for spacing k (averaged over offsets); also first appearance missed
    L.append("c) runs with no printing in an anchor week (would be missed by anchors alone), averaged over offsets:")
    for k in (4, 8, 16):
        fr = fa = fp = 0.0
        for o in range(k):
            miss = [R for R in runs if not any((x["week"] - o) % k == 0 for x in R["members"])]
            fr += len(miss) / tot_r; fp += sum(len(R["members"]) for R in miss) / tot_p
            fa += sum(x["area"] for R in miss for x in R["members"]) / tot_a
        L.append(f"   spacing {k}: {fr/k:.0%} of runs, {fp/k:.0%} of printings, {fa/k:.0%} of area")
    open(os.path.join(out, "runs_summary.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
