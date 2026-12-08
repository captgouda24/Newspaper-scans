"""Second opinion on pages the re-screen flagged as carrying a local report (rescreen.py output).

  python3 -I scripts/markets/local_llm/verify_rescreen.py QUEUE_WORKTREE [--model opus] [--par 4]

For each page Qwen4 called local/both: (1) what the finished reading had for that page (did the reader get a region
or overview of it; did it record a distant report there), from queue-state results/market_local/<id>/; (2) the same
screen question to Claude through our own CLI (haiku_screen.classify with MARKET_SCREEN_MODEL), on the kept views.
Writes data/markets/local_llm_eval/rescreen/verify_<model>.jsonl and prints a summary.
"""
import argparse, collections, concurrent.futures as cf, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import ROOT, EVAL  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("qs"); ap.add_argument("--model", default="opus")
ap.add_argument("--par", type=int, default=4)
a = ap.parse_args()
os.environ["MARKET_SCREEN_MODEL"] = a.model
import haiku_screen as hs  # noqa: E402  (reads MARKET_SCREEN_MODEL at import)

RS = EVAL / "rescreen" / "qwen_qwen4-35b-a3b"
WORK = ROOT / "work" / "local_llm" / "rescreen"
out_f = EVAL / "rescreen" / f"verify_{a.model}.jsonl"
done = {(j["issue"], j["page_seq"]) for j in map(json.loads, open(out_f))} if out_f.exists() else set()
flag = []
for f in sorted(RS.glob("*.json")):
    r = json.load(open(f))
    v = r.get("verdict") or {}
    if v.get("market_report") in ("local", "both") and (r["issue"], r["page_seq"]) not in done:
        flag.append(r)


def one(r):
    tid, seq = r["issue"], r["page_seq"]
    R = os.path.join(a.qs, "results", "market_local", tid)
    reg = json.load(open(os.path.join(R, "regions.json"))) if os.path.exists(os.path.join(R, "regions.json")) else {}
    iss = json.load(open(os.path.join(R, "issue.json")))
    seen = any(x["page_seq"] == seq for x in reg.get("regions") or []) or seq in (reg.get("pages_without_ocr") or [])
    dist = [x.get("heading") or x.get("market_place") for x in iss.get("reports") or [] if x.get("page_seq") == seq and x.get("distant")]
    d = WORK / tid / r["page_id"] / "screen"
    paths = [str(d / n) for n in ["overview.jpg", "q_r1c1.jpg", "q_r1c2.jpg", "q_r2c1.jpg", "q_r2c2.jpg"]]
    prm = json.load(open(os.path.join(a.qs, "tasks", "params", f"{tid}.json")))
    pg = next(p for p in prm["pages"] if p["page_seq"] == seq)
    c = hs.classify(paths, pg) if all(os.path.exists(p) for p in paths) else None
    return {"issue": tid, "page_seq": seq, "page_id": r["page_id"], "qwen4": r["verdict"], "reader_saw_page": seen,
            "reader_distant_here": dist, "claude": c, "views": str(d)}


with cf.ThreadPoolExecutor(a.par) as ex, open(out_f, "a") as fo:
    for res in ex.map(one, flag):
        fo.write(json.dumps(res, ensure_ascii=False) + "\n"); fo.flush()
rows = [json.loads(l) for l in open(out_f)]
C = collections.Counter()
for x in rows:
    cv = (x["claude"] or {}).get("market_report", "no answer")
    C[("claude agrees local" if cv in ("local", "both") else f"claude says {cv}",
       "reader saw page" if x["reader_saw_page"] else "reader never saw page",
       "reader logged distant here" if x["reader_distant_here"] else "")] += 1
print(len(rows), "flagged pages checked")
for k, v in C.most_common():
    print(f"{v:5d}  " + " / ".join(s for s in k if s))
