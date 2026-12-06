"""Reruns over every consecutive issue (dailies included): how many ad printings could be carried forward?

python3 -I scripts/embeddings/ad_runs_issues.py SUBSET.jsonl OUT.txt
For each paper, issues in date order (all editions, keyed by the date-edition folder). Each ad links to its best
match among ads in the previous GAP issues of the same paper (rule of rerun_ads.py: cos >= 0.9, or >= 0.7 with box
size within 5%; one-to-one). A printing that links is a candidate to carry forward; the first printing of each run
must be transcribed. Reports, per paper and overall, the share of printings (and of ad area) that are reruns.
"""
import collections, json, sys
import numpy as np

GAP = 3


def main():
    src, out = sys.argv[1:3]
    rows = [json.loads(l) for l in open(src)]
    by = collections.defaultdict(list)
    names = {}
    for r in rows:
        dateed = r["filepath"].split("/")[4]
        by[(r["lccn"], dateed)].append(r); names[r["lccn"]] = r.get("name", r["lccn"])
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    L = []
    tot = collections.Counter()
    for lccn in sorted(names):
        issues = sorted(d for (l, d) in by if l == lccn)
        ads = [r for d in issues for r in by[(lccn, d)]]
        E = m.encode([" ".join(r["ocr"])[:1500] for r in ads], normalize_embeddings=True, batch_size=128, show_progress_bar=False)
        k = 0
        for d in issues:
            for r in by[(lccn, d)]:
                r["e"] = E[k]; k += 1
                x0, y0, x1, y1 = r["box"]; r["area"] = (x1 - x0) * (y1 - y0)
        rer = area_r = area = 0
        for i, d in enumerate(issues):
            cur = by[(lccn, d)]
            prev = [q for dd in issues[max(0, i - GAP):i] for q in by[(lccn, dd)]]
            for r in cur:
                area += r["area"]
            if not prev:
                continue
            S = np.stack([r["e"] for r in cur]) @ np.stack([q["e"] for q in prev]).T
            cand = []
            for a in range(len(cur)):
                for b in np.where(S[a] >= 0.7)[0]:
                    r, q = cur[a], prev[b]
                    wa = (r["box"][2] - r["box"][0]) / max(1e-6, q["box"][2] - q["box"][0])
                    ha = (r["box"][3] - r["box"][1]) / max(1e-6, q["box"][3] - q["box"][1])
                    if S[a, b] >= 0.9 or max(wa, 1 / wa, ha, 1 / ha) <= 1.05:
                        cand.append((-S[a, b], a, b))
            cand.sort()
            ta, tb = set(), set()
            for _, a, b in cand:
                if a in ta or b in tb:
                    continue
                ta.add(a); tb.add(b); rer += 1; area_r += cur[a]["area"]
        n = len(ads)
        freq = len(issues) / 52
        L.append(f"{names[lccn][:45]:45s} {lccn}: {len(issues):3d} issues ({freq:.1f}/wk), {n:5d} printings, "
                 f"reruns {rer/n:.0%} of printings, {area_r/area:.0%} of area")
        tot["n"] += n; tot["r"] += rer; tot["a"] += area; tot["ar"] += area_r
        kind = "daily" if freq >= 4 else "weekly/semiweekly"
        tot[kind + "_n"] += n; tot[kind + "_r"] += rer
    L.append(f"ALL: {tot['n']} printings; reruns {tot['r']/tot['n']:.0%} of printings, {tot['ar']/tot['a']:.0%} of area")
    for kind in ("daily", "weekly/semiweekly"):
        if tot[kind + "_n"]:
            L.append(f"  {kind}: reruns {tot[kind+'_r']/tot[kind+'_n']:.0%} of {tot[kind+'_n']} printings")
    open(out, "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
