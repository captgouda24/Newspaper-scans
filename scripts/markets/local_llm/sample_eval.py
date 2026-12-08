"""Draw the transcription evaluation sample from the catalogue (catalog.py output).

  python3 -I scripts/markets/local_llm/sample_eval.py CATALOG.csv OUT.csv [--pos 170] [--neg 40] [--seed 7]

pos: issues whose reference has >=1 local report with rows; neg: issues with regions but no local report (tests
hallucinated rows). Stratified by state x decade (proportional, at least 1 per non-empty cell), reader family
mixed (Claude issues over-sampled to ~1/3 of positives so both reference families can be compared), at most 2 issues
per newspaper (lccn), only issues with 1-4 OCR regions and no Haiku-screen quarter regions (the zooms are then exactly
what the reader got).
"""
import argparse, collections, csv, random

ap = argparse.ArgumentParser()
ap.add_argument("catalog"); ap.add_argument("out")
ap.add_argument("--pos", type=int, default=170); ap.add_argument("--neg", type=int, default=40)
ap.add_argument("--seed", type=int, default=7)
a = ap.parse_args()
rng = random.Random(a.seed)
rows = [r for r in csv.DictReader(open(a.catalog)) if 1 <= int(r["regions"]) <= 4 and r["haiku_screen"] == "0"
        and int(r["pages_without_ocr"]) == 0]
pos = [r for r in rows if int(r["local_rows"]) > 0]
neg = [r for r in rows if int(r["local_reports"]) == 0]


def draw(pool, n, claude_share=0.0):
    rng.shuffle(pool)
    per_paper = collections.Counter()
    cells = collections.defaultdict(list)
    for r in pool:
        cells[(r["state"], r["year"][:3])].append(r)
    quota = {k: max(1, round(n * len(v) / len(pool))) for k, v in cells.items()}
    out = []
    want_claude = round(n * claude_share)
    # Claude references first (scarce), then the rest
    for phase in ("claude", "any"):
        for k, v in sorted(cells.items()):
            for r in v:
                if sum(1 for x in out if (x["state"], x["year"][:3]) == k) >= quota[k] or len(out) >= n:
                    break
                if r in out or per_paper[r["lccn"]] >= 2:
                    continue
                if phase == "claude" and (r["reader"] != "claude" or sum(x["reader"] == "claude" for x in out) >= want_claude):
                    continue
                out.append(r); per_paper[r["lccn"]] += 1
    rest = [r for r in pool if r not in out and per_paper[r["lccn"]] < 2]
    while len(out) < n and rest:
        r = rest.pop(); out.append(r); per_paper[r["lccn"]] += 1
    return out[:n]


P = draw(pos, a.pos, claude_share=0.33)
N = draw(neg, a.neg)
for r in P: r["set"] = "pos"
for r in N: r["set"] = "neg"
S = sorted(P + N, key=lambda r: r["task_id"])
with open(a.out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(S[0])); w.writeheader(); w.writerows(S)
c = collections.Counter
print(len(P), len(N), c(r["reader"] for r in P), c(r["state"] for r in S), c(r["year"][:3] for r in S),
      "rows", sum(int(r["local_rows"]) for r in P))
