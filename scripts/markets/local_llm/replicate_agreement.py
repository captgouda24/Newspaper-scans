"""Agreement between two production readers on the same issue (queue replicates <id> and <id>_R), with the same row
metric as score_transcribe.py: the ceiling a model can reach when scored against one reader.

  python3 -I scripts/markets/local_llm/replicate_agreement.py QUEUE_WORKTREE [--out OUT.json]
"""
import argparse, collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from score_transcribe import rows  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("qs"); ap.add_argument("--out")
a = ap.parse_args()
R = os.path.join(a.qs, "results", "market_local")


def fam(tid):
    try:
        w = json.load(open(os.path.join(a.qs, "done", tid + ".json"))).get("who", "").lower()
    except Exception:
        return "?"
    return "claude" if any(k in w for k in ("claude", "opus", "sonnet", "haiku")) else ("codex" if any(k in w for k in ("gpt", "codex")) else "other")


pairs = []
for d in sorted(os.listdir(R)):
    if not d.endswith("_R") or not os.path.isdir(os.path.join(R, d[:-2])):
        continue
    try:
        A = json.load(open(os.path.join(R, d[:-2], "issue.json"))); B = json.load(open(os.path.join(R, d, "issue.json")))
    except Exception:
        continue
    ra, rb = rows(A), rows(B)
    if not ra and not rb:
        pairs.append({"id": d[:-2], "fa": fam(d[:-2]), "fb": fam(d), "na": 0, "nb": 0, "ex": 0, "jn": 0, "cm": 0, "loc_a": False, "loc_b": False})
        continue
    ka = collections.Counter((x["c"], x["p"]) for x in ra); kb = collections.Counter((x["c"], x["p"]) for x in rb)
    ja = collections.Counter((x["j"], x["p"]) for x in ra); jb = collections.Counter((x["j"], x["p"]) for x in rb)
    ca = collections.Counter(x["c"] for x in ra); cb = collections.Counter(x["c"] for x in rb)
    pairs.append({"id": d[:-2], "fa": fam(d[:-2]), "fb": fam(d), "na": len(ra), "nb": len(rb),
                  "ex": sum((ka & kb).values()), "jn": sum((ja & jb).values()), "cm": sum((ca & cb).values()), "loc_a": bool(ra), "loc_b": bool(rb)})


def summ(P):
    na = sum(p["na"] for p in P); nb = sum(p["nb"] for p in P); ex = sum(p["ex"] for p in P)
    both = [p for p in P if p["loc_a"] or p["loc_b"]]
    return {"pairs": len(P), "pairs_with_local": len(both), "rows_a": na, "rows_b": nb,
            "recall_b_vs_a": ex / na if na else None, "precision_b_vs_a": ex / nb if nb else None,
            "f1": 2 * ex / (na + nb) if na + nb else None,
            "f1_joined": 2 * sum(p["jn"] for p in P) / (na + nb) if na + nb else None,
            "issue_local_disagree": sum(p["loc_a"] != p["loc_b"] for p in P),
            "identical_issues": sum(1 for p in both if p["ex"] == p["na"] == p["nb"])}


def boot(P, n=1000):
    rng = random.Random(1); v = sorted(summ([P[rng.randrange(len(P))] for _ in P])["f1"] or 0 for _ in range(n))
    return v[25], v[975]


out = {"all": summ(pairs), "all_f1_ci": boot(pairs)}
by = collections.defaultdict(list)
for p in pairs:
    by["-".join(sorted((p["fa"], p["fb"])))].append(p)
for k, P in sorted(by.items()):
    out[k] = summ(P)
print(json.dumps(out, indent=1))
if a.out:
    json.dump({"summary": out, "pairs": pairs}, open(a.out, "w"), indent=1)
