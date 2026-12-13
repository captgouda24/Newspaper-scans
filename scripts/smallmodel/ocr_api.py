#!/usr/bin/env python3
"""Send images to an OpenAI-compatible vision endpoint (vLLM, llama.cpp, ...) and save the replies as text.
Usage: ocr_api.py <images dir or list.txt> <out dir> --model NAME [--url http://127.0.0.1:8101/v1] [--prompt TEXT | --prompt-file F]
       [--glob '*.jpg'] [--workers 16] [--max-tokens 4096] [--skip-done] [--api-key K] [--logprobs] [--loop-cut 6]
--loop-cut N: the reply is streamed and cut off when one line comes N times in a row (a looping model); 0 turns
streaming off.
--logprobs also writes <name>.conf.json: for each output line, the lowest and the mean token probability (the model's own
confidence in that line; used to pick lines for a second look).
Standard library only. Writes <out>/<relative image path with .txt> and <out>/_timing.json (wall time, tokens)."""
import argparse, base64, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--model", required=True)
ap.add_argument("--url", default="http://127.0.0.1:8101/v1"); ap.add_argument("--prompt", default="Text Recognition:"); ap.add_argument("--prompt-file")
ap.add_argument("--glob", default="*.jpg"); ap.add_argument("--workers", type=int, default=16); ap.add_argument("--max-tokens", type=int, default=4096)
ap.add_argument("--skip-done", action="store_true"); ap.add_argument("--api-key", default=None); ap.add_argument("--logprobs", action="store_true"); ap.add_argument("--rep-penalty", type=float, default=None); ap.add_argument("--loop-cut", type=int, default=6)
a = ap.parse_args()
src, out = Path(a.src), Path(a.out); out.mkdir(parents=True, exist_ok=True)
prompt = Path(a.prompt_file).read_text() if a.prompt_file else a.prompt
HDR = {"Content-Type": "application/json"}
if a.api_key: HDR["Authorization"] = "Bearer " + a.api_key
if src.is_dir(): root, files = src, sorted(src.rglob(a.glob))
else: root = src.parent; files = [root / l.strip() for l in src.read_text().splitlines() if l.strip()]
def read_stream(resp):
    """Read a streamed reply and hang up as soon as the model is plainly looping: the same line --loop-cut times in a
    row, or that many firm lines in a row with nothing in them (F|||...). The server stops generating when the
    connection closes, so a loop costs a few dozen tokens instead of the whole token limit. Returns a dict shaped like
    a non-streamed reply; finish_reason is "loop" when it was cut."""
    text, toks, finish, usage = [], [], None, {}
    last, run, empty_run, cut = None, 0, 0, False
    pending = ""
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"): continue
        data = line[5:].strip()
        if data == "[DONE]": break
        ev = json.loads(data)
        if ev.get("usage"): usage = ev["usage"]
        ch = (ev.get("choices") or [{}])[0]
        delta = (ch.get("delta") or {}).get("content") or ""
        toks += (ch.get("logprobs") or {}).get("content") or []
        if ch.get("finish_reason"): finish = ch["finish_reason"]
        if not delta: continue
        text.append(delta); pending += delta
        while "\n" in pending:
            ln, pending = pending.split("\n", 1); ln = ln.strip()
            if not ln: continue
            run = run + 1 if ln == last else 1; last = ln
            p_ = ln.split("|")
            empty_run = empty_run + 1 if (p_[0] == "F" and not "".join(p_[1:3]).strip() and len(ln) < 14) else 0
            if run >= a.loop_cut or empty_run >= a.loop_cut: cut = True; break
        if cut: break
    try: resp.close()
    except Exception: pass
    if cut: finish = "loop"
    if not usage: usage = dict(prompt_tokens=None, completion_tokens=len(toks) or None)
    return dict(choices=[dict(message=dict(content="".join(text)), logprobs=dict(content=toks), finish_reason=finish)], usage=usage)


def one(f):
    dst = out / f.relative_to(root).with_suffix(".txt")
    if a.skip_done and dst.exists(): return f, None
    b64 = base64.b64encode(f.read_bytes()).decode()
    body = dict(model=a.model, temperature=0, max_tokens=a.max_tokens,
                messages=[{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}, {"type": "text", "text": prompt}]}])
    if a.rep_penalty: body["repetition_penalty"] = a.rep_penalty
    if a.logprobs: body["logprobs"] = True; body["top_logprobs"] = 1   # only the chosen token's probability is used (llama.cpp sends 20 alternatives per token otherwise)
    t = time.time(); err = None
    if a.loop_cut:
        body["stream"] = True; body["stream_options"] = {"include_usage": True}
    for attempt in range(3):
        try:
            resp = urllib.request.urlopen(urllib.request.Request(a.url + "/chat/completions", json.dumps(body).encode(), HDR), timeout=900)
            r = read_stream(resp) if a.loop_cut else json.load(resp)
            break
        except Exception as e: err = e; time.sleep(2 * (attempt + 1))
    else: return f, dict(error=str(err))
    dst.parent.mkdir(parents=True, exist_ok=True); dst.write_text(r["choices"][0]["message"]["content"] or "", encoding="utf-8")
    if a.logprobs:
        import math
        lines, cur = [], []
        for tk in ((r["choices"][0].get("logprobs") or {}).get("content") or []):
            parts = tk["token"].split("\n")
            for k, part in enumerate(parts):
                if k > 0:
                    lines.append(cur); cur = []
                if part: cur.append(tk["logprob"])
        if cur: lines.append(cur)
        conf = [dict(min_p=round(math.exp(min(l)), 4), mean_p=round(math.exp(sum(l) / len(l)), 4), n=len(l)) if l else None for l in lines]
        dst.with_suffix(".conf.json").write_text(json.dumps(conf))
    u = r.get("usage", {})
    return f, dict(sec=round(time.time() - t, 2), in_tok=u.get("prompt_tokens"), out_tok=u.get("completion_tokens"), finish=r["choices"][0].get("finish_reason"))
t0 = time.time(); timing = {}
with ThreadPoolExecutor(a.workers) as ex:
    for f, t in ex.map(one, files):
        if t: timing[str(f.relative_to(root))] = t
wall = time.time() - t0; ok = [t for t in timing.values() if "sec" in t]
summ = dict(images=len(ok), errors=len(timing) - len(ok), wall_sec=round(wall, 1), images_per_sec=round(len(ok) / wall, 3) if wall else None,
            out_tok=sum(t["out_tok"] or 0 for t in ok), in_tok=sum(t["in_tok"] or 0 for t in ok), truncated=sum(1 for t in ok if t["finish"] == "length"), loops_cut=sum(1 for t in ok if t["finish"] == "loop"))
json.dump(dict(summary=summ, files=timing), open(out / "_timing.json", "w"), indent=1); print(json.dumps(summ))
