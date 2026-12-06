"""Cost of the anchor-plus-bisection plan per paper-year, from the runs of ad_runs.py.

python3 -I scripts/embeddings/anchor_cost.py RUNS_DIR CHECK_COST P_CHANGE
Units: one full transcription of one ad printing = 1. CHECK_COST = cost of one 'same or different?' look, in the same
units. P_CHANGE = probability that a run present at two consecutive anchors has changed in between (from reading runs).
Plan: anchor issues every k weeks read in full; runs never printed in an anchor week are transcribed once, at first
printing (found by scanning in-between issues with detector boxes and embeddings: CPU, display ads only);
runs present at consecutive anchors get one check per gap, plus log2(k) checks and one transcription when changed.
Printings in between that are carried forward are flagged 'carried forward, not read'.
"""
import collections, csv, math, os, sys

d, c, p = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
M = list(csv.DictReader(open(os.path.join(d, "members.csv"))))
runs = collections.defaultdict(list)
for x in M:
    runs[(x["lccn"], x["run"])].append(int(x["week"]))
papers = sorted({x["lccn"] for x in M})
P = len(M) / len(papers)
print(f"per paper-year (mean of {len(papers)} papers): {P:.0f} ad printings, {len(runs)/len(papers):.0f} distinct runs")
print(f"  read every issue: {P:.0f} units (100%)")
print(f"  today's 4 issues a year, read in full: {4/52*P:.0f} units ({4/52:.0%}), covering 4 of 52 weeks")
for k in (4, 8, 16):
    tot = collections.Counter()
    for o in range(k):
        for (l, r), ws in runs.items():
            anchors = sorted({w for w in ws if (w - o) % k == 0})
            tot["anchor_reads"] += len([w for w in ws if (w - o) % k == 0])
            if not anchors:
                tot["between_only"] += 1
                continue
            gaps = len(anchors) - 1
            tot["checks"] += gaps * (1 + p * math.log2(k))
            tot["new_versions"] += gaps * p
            tot["carried"] += len([w for w in ws if (w - o) % k != 0])
    n = k * len(papers)
    trans = (tot["anchor_reads"] + tot["between_only"] + tot["new_versions"]) / n
    chk = tot["checks"] / n * c
    print(f"  spacing {k}: transcriptions {trans:.0f} + checks {chk:.0f} = {trans+chk:.0f} units ({(trans+chk)/P:.0%} of every issue, "
          f"{(trans+chk)/(4/52*P):.1f}x today); printings carried forward unread: {tot['carried']/n:.0f} ({tot['carried']/n/P:.0%})")
print(f"  lower bound (each distinct run transcribed once, nothing else): {len(runs)/len(papers):.0f} units "
      f"({len(runs)/len(papers)/P:.0%} of every issue)")
