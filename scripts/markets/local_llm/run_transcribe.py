"""Run one model on the transcription eval set (single shot: all zooms of an issue in one request).

  python3 -I scripts/markets/local_llm/run_transcribe.py MODEL [--url URL] [--set pos,neg] [--limit N] [--par 8]
      [--budget DOLLARS] [--extra JSON] [--tag TAG]

MODEL is an OpenRouter id (default URL) or the model name of a local OpenAI-compatible server (--url
http://127.0.0.1:8080/v1/chat/completions). Replies are cached in data/markets/local_llm_eval/runs/<tag or model>/<id>.json;
a rerun sends only missing or failed issues. --budget stops when summed usage.cost passes it.
"""
import argparse, concurrent.futures as cf, csv, json, threading
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, RUNS, OPENROUTER, chat, clean, slug, transcribe_messages

ap = argparse.ArgumentParser()
ap.add_argument("model"); ap.add_argument("--url", default=OPENROUTER)
ap.add_argument("--set", default="pos,neg"); ap.add_argument("--limit", type=int)
ap.add_argument("--par", type=int, default=8); ap.add_argument("--budget", type=float, default=10.0)
ap.add_argument("--extra", default="{}"); ap.add_argument("--tag"); ap.add_argument("--max-tokens", type=int, default=16000)
ap.add_argument("--ids"); ap.add_argument("--prompt", default="v1")
ap.add_argument("--per-zoom", action="store_true", help="one request per zoom, replies concatenated")
ap.add_argument("--split", help="dev or test (data/markets/local_llm_eval/split.csv)")
a = ap.parse_args()
sets = set(a.set.split(","))
ids = [r["task_id"] for r in csv.DictReader(open(EVAL / "sample.csv")) if r["set"] in sets]
if a.ids:
    want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
from common import ISSUES
ids = [i for i in ids if (ISSUES / i / "zooms.json").exists()]
if a.split:
    sp = {r["task_id"]: r["split"] for r in csv.DictReader(open(EVAL / "split.csv"))}
    ids = [i for i in ids if sp.get(i) == a.split]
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
    if a.per_zoom:
        n = len(json.load(open(ISSUES / tid / "zooms.json")))
        parts = [chat(a.url, a.model, transcribe_messages(tid, a.prompt, only={k}), max_tokens=a.max_tokens, extra=extra)
                 for k in range(n)]
        r = {"ok": all(p["ok"] for p in parts), "seconds": round(sum(p.get("seconds") or 0 for p in parts), 2),
             "cost": sum(p.get("cost") or 0 for p in parts), "provider": parts[0].get("provider"),
             "usage": {"prompt_tokens": sum((p.get("usage") or {}).get("prompt_tokens") or 0 for p in parts),
                       "completion_tokens": sum((p.get("usage") or {}).get("completion_tokens") or 0 for p in parts)},
             "text": "\n".join(l for i, p in enumerate(parts) for l in clean(p.get("text") or "").splitlines()
                               if not (i and l.startswith("P\t"))),
             "error": "; ".join(p.get("error") or "" for p in parts if not p["ok"]) or None}
    else:
        r = chat(a.url, a.model, transcribe_messages(tid, a.prompt), max_tokens=a.max_tokens, extra=extra)
    r.update(model=a.model, id=tid, extra=extra, prompt=a.prompt, per_zoom=a.per_zoom)
    with lock:
        spent[0] += r.get("cost") or 0
    json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
    return tid, ("ok" if r["ok"] else "FAIL " + (r.get("error") or "")[:150]) + f" {r.get('seconds')}s ${r.get('cost')}"


with cf.ThreadPoolExecutor(a.par) as ex:
    for tid, msg in ex.map(one, ids):
        print(tid, msg, flush=True)
print(f"spent ${spent[0]:.3f}")
