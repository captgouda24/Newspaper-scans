"""Run one model on the transcription eval set (single shot: all zooms of an issue in one request).

  python3 -I scripts/markets/local_llm/run_transcribe.py MODEL [--url URL] [--set pos,neg] [--limit N] [--par 8]
      [--budget DOLLARS] [--extra JSON] [--tag TAG]

MODEL is an OpenRouter id (default URL) or the model name of a local OpenAI-compatible server (--url
http://127.0.0.1:8080/v1/chat/completions). Replies are cached in data/markets/local_llm_eval/runs/<tag or model>/<id>.json;
a rerun sends only missing or failed issues. --budget stops when summed usage.cost passes it.
"""
import argparse, concurrent.futures as cf, csv, json, threading
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, RUNS, OPENROUTER, chat, slug, transcribe_messages

ap = argparse.ArgumentParser()
ap.add_argument("model"); ap.add_argument("--url", default=OPENROUTER)
ap.add_argument("--set", default="pos,neg"); ap.add_argument("--limit", type=int)
ap.add_argument("--par", type=int, default=8); ap.add_argument("--budget", type=float, default=10.0)
ap.add_argument("--extra", default="{}"); ap.add_argument("--tag"); ap.add_argument("--max-tokens", type=int, default=16000)
ap.add_argument("--ids")
a = ap.parse_args()
sets = set(a.set.split(","))
ids = [r["task_id"] for r in csv.DictReader(open(EVAL / "sample.csv")) if r["set"] in sets]
if a.ids:
    want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
from common import ISSUES
ids = [i for i in ids if (ISSUES / i / "zooms.json").exists()]
ids = ids[:a.limit] if a.limit else ids
out = RUNS / slug(a.tag or a.model)
out.mkdir(parents=True, exist_ok=True)
extra = json.loads(a.extra)
spent = [0.0]; lock = threading.Lock()
for f in out.glob("*.json"):
    spent[0] += json.load(open(f)).get("cost") or 0


def one(tid):
    f = out / f"{tid}.json"
    if f.exists() and json.load(open(f)).get("ok"):
        return tid, "cached"
    with lock:
        if spent[0] > a.budget:
            return tid, "budget"
    r = chat(a.url, a.model, transcribe_messages(tid), max_tokens=a.max_tokens, extra=extra)
    r.update(model=a.model, id=tid, extra=extra)
    with lock:
        spent[0] += r.get("cost") or 0
    json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
    return tid, ("ok" if r["ok"] else "FAIL " + (r.get("error") or "")[:150]) + f" {r.get('seconds')}s ${r.get('cost')}"


with cf.ThreadPoolExecutor(a.par) as ex:
    for tid, msg in ex.map(one, ids):
        print(tid, msg, flush=True)
print(f"spent ${spent[0]:.3f}")
