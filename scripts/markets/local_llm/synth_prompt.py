"""Re-ask the synthetic repeat-check pairs (repeat_synth.json images) with another prompt.
  python synth_prompt.py v2 [--par 12]   -> data/markets/local_llm_eval/repeat_synth_<v>.json"""
import json, os, sys, argparse
from concurrent.futures import ThreadPoolExecutor
import cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import synth_repeat as R, samecheck as S
from common import chat, OPENROUTER
P = {
 "v1": R.Q,
 "v2": ('Two printings of the same newspaper market report: IMAGE A (earlier) and IMAGE B (later). Newspapers often reprint '
        'last week\'s prices unchanged, but sometimes change only one or two figures, so check every figure. '
        'Step 1: list every priced line of A as "item: price", top to bottom. Step 2: do the same for B. '
        'Step 3: compare the two lists line by line, digit by digit. Ignore the date line and heading. '
        'End with ONE JSON line: {"identical_prices": true|false, "changed": ["<item>: <A price> -> <B price>", ...]}'),
}
def run(z, v, rows):
    x = rows[z["a"]]
    ga = cv2.imread(S.crop_path(x[5], x[9], x[7]), 0)
    gb = cv2.imread(os.path.join(R.IMG, z["id"] + ".jpg"), 0)
    R.Q = P[v]
    if MODEL.startswith("claude:"):
        import run_claude_cli as C, re as _re
        C.SYSTEM = "You compare two scans of a newspaper market report. Answer exactly as asked."
        m = [{"role": "user", "content": [{"type": "text", "text": "IMAGE A (earlier):"}, {"type": "image_url", "image_url": {"url": R.enc(ga)}},
              {"type": "text", "text": "IMAGE B (later):"}, {"type": "image_url", "image_url": {"url": R.enc(gb)}}, {"type": "text", "text": R.Q}]}]
        r = C.call(MODEL.split(":", 1)[1], C.to_anthropic(m), "medium"); t = r.get("text") or ""
        try: p = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception: p = None
        q = {"reply": t, "parsed": p, "cost": r.get("cost")}
    else:
        q = R.ask(ga, gb, MODEL)
    return {"id": z["id"], "kind": z["kind"], "truth": z["truth"], **q}
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("v"); ap.add_argument("--par", type=int, default=12); ap.add_argument("--model", default="qwen/qwen4-35b-a3b"); a = ap.parse_args()
    MODEL = a.model
    root = os.path.join(R.ROOT, "data/markets/local_llm_eval")
    src = list({z["id"]: z for z in json.load(open(os.path.join(root, "repeat_synth.json")))}.values())
    rows = {x[5]: x for x in json.load(open(R.ROWS))}
    with ThreadPoolExecutor(a.par) as ex:
        res = list(ex.map(lambda z: run(z, a.v, rows), src))
    json.dump(res, open(os.path.join(root, f"repeat_synth_{a.v}_{a.model.replace('/', '_').replace(':', '_')}.json"), "w"), indent=1)
    for k in ("null", "swap"):
        z = [r for r in res if r["kind"] == k]
        print(k, sum(1 for r in z if r["parsed"] and r["parsed"].get("identical_prices") == (k == "null")), "/", len(z),
              "unparsed", sum(1 for r in z if not r["parsed"]), f"${sum(r['cost'] or 0 for r in z):.3f}")
