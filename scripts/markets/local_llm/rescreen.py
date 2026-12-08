"""Re-screen finished market_local issues for local reports the readers never saw (read-only on the queue).

Target: finished issues on queue-state with NO local report, whose paper prints a local report in other finished
issues (the likeliest misses: most finished issues were pre-located by OCR only, which found 21/26 local pages in the
screen test). Every page gets the production screen views (haiku_screen.page_views: one LoC request, the overview and
four quarters) and ONE Qwen4-35B-A3B request with the production screen prompt (run_screen.messages / parse).

  python3 -I scripts/markets/local_llm/rescreen.py QUEUE_WORKTREE [--model qwen/qwen4-35b-a3b] [--fetch 3] [--par 8]
      [--budget 30] [--limit N]

Replies: data/markets/local_llm_eval/rescreen/<model slug>/<issue>_p<seq>.json (verdict, usage, cost). Page images
go to work/local_llm/rescreen/ and are deleted after the call unless the verdict is local/both (kept for checking).
Nothing is written to the queue.
"""
import argparse, collections, concurrent.futures as cf, csv, json, os, random, re, shutil, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import ROOT, EVAL, OPENROUTER, chat, slug  # noqa: E402
import haiku_screen as hs  # noqa: E402
import run_screen as rs  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("qs"); ap.add_argument("--model", default="qwen/qwen4-35b-a3b")
ap.add_argument("--fetch", type=int, default=3); ap.add_argument("--par", type=int, default=8)
ap.add_argument("--budget", type=float, default=30); ap.add_argument("--limit", type=int)
a = ap.parse_args()
cat = list(csv.DictReader(open(EVAL / "catalog.csv")))
prints = collections.Counter(x["lccn"] for x in cat if int(x["local_rows"]) > 0)
ids = [x["task_id"] for x in cat if int(x["local_reports"]) == 0 and prints[x["lccn"]] > 0 and not x["task_id"].endswith("_R")]
random.Random(3).shuffle(ids)          # spread over papers and years, so partial results are representative
ids = ids[:a.limit] if a.limit else ids
OUT = EVAL / "rescreen" / slug(a.model); OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / "work" / "local_llm" / "rescreen"
spent = [sum((json.load(open(f)).get("cost") or 0) for f in OUT.glob("*.json"))]
lock = threading.Lock(); stop = threading.Event()
pages = []
for tid in ids:
    prm = json.load(open(os.path.join(a.qs, "tasks", "params", f"{tid}.json")))
    for pg in prm["pages"]:
        pages.append((tid, pg))
print(len(ids), "issues,", len(pages), "pages", flush=True)


def fetch(item):
    tid, pg = item
    f = OUT / f"{tid}_p{pg['page_seq']}.json"
    if f.exists() and json.load(open(f)).get("verdict"):
        return None
    d = WORK / tid
    d.mkdir(parents=True, exist_ok=True)
    try:
        paths = hs.page_views(pg, str(d))
    except Exception as e:
        paths = None
    return (tid, pg, paths, f)


def classify(job):
    tid, pg, paths, f = job
    if stop.is_set():
        return
    if not paths:
        json.dump({"issue": tid, "page_seq": pg["page_seq"], "ok": False, "error": "no page image", "verdict": None},
                  open(f, "w"))
        return
    with lock:
        if spent[0] > a.budget:
            stop.set(); return
    msgs = rs.messages(paths, pg, False)
    for k in range(5):
        r = chat(OPENROUTER, a.model, msgs, max_tokens=8000, timeout=600)
        if not re.match(r"HTTP (429|5\d\d)", r.get("error") or ""):
            break
        time.sleep(10 * 2 ** k)
    if (r.get("error") or "").startswith("HTTP 402"):
        stop.set()
    r["verdict"] = rs.parse(r.get("text")) if r.get("ok") else None
    r.update(issue=tid, page_seq=pg["page_seq"], page_id=pg["page_id"], model=a.model)
    with lock:
        spent[0] += r.get("cost") or 0
    json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
    v = r["verdict"]
    if not (v and v["market_report"] in ("local", "both")):
        shutil.rmtree(os.path.join(WORK, tid, pg["page_id"]), ignore_errors=True)
    print(f.name, v["market_report"] if v else "FAIL " + (r.get("error") or "")[:100], f"${spent[0]:.2f}", flush=True)


with cf.ThreadPoolExecutor(a.fetch) as fx, cf.ThreadPoolExecutor(a.par) as cx:
    futs = []
    for job in fx.map(fetch, pages):
        if stop.is_set():
            break
        if job:
            futs.append(cx.submit(classify, job))
    for fu in futs:
        fu.result()
print(f"done; spent ${spent[0]:.2f}" + (" (stopped: budget or 402)" if stop.is_set() else ""))
