"""Run a Hugging Face transformers VLM on CPU on the transcription eval set (same prompt as run_transcribe.py).

  VENV/bin/python -I scripts/markets/local_llm/run_hf_local.py MODEL [--tag TAG] [--set pos,neg] [--limit N]
      [--ids a,b] [--max-pixels N] [--dtype bf16|fp32] [--threads 4] [--max-new-tokens 2000] [--gemma-budget N]

MODEL is a HF repo id (e.g. Qwen/Qwen3-VL-2B-Instruct). The prompt is common.transcribe_messages(tid) with each
data: URL image turned into a PIL image. Every image is downscaled (aspect kept) so width*height <= --max-pixels
before the processor sees it; for Qwen-VL the processor's own pixel cap is set to the same value so it does not
resize again. Gemma 4 has a fixed soft-token budget per image instead (--gemma-budget, processor default if unset).

Greedy decoding, max_new_tokens 2000, plus a stop when the output degenerates into a loop (the last 48 generated
tokens already occurred verbatim earlier in the output); such replies are marked finish="loop".

Writes data/markets/local_llm_eval/runs/<tag>/<id>.json (default tag cpu_<model slug>[_<maxpix>]) with the keys of
run_transcribe.py (ok, text, usage{prompt_tokens, completion_tokens}, seconds, cost=0, model, id) plus
ttft_s (prefill + first token), decode_tok_s, prefill_tok_s, rss_peak_gb (process peak so far), settings.
"""
import argparse, base64, csv, io, json, os, resource, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, ISSUES, RUNS, slug, transcribe_messages  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("model"); ap.add_argument("--tag"); ap.add_argument("--set", default="pos,neg")
ap.add_argument("--limit", type=int); ap.add_argument("--ids"); ap.add_argument("--npos", type=int)
ap.add_argument("--nneg", type=int)
ap.add_argument("--max-pixels", type=int, default=1_100_000)
ap.add_argument("--dtype", default="bf16", choices=["bf16", "fp32"]); ap.add_argument("--threads", type=int, default=4)
ap.add_argument("--max-new-tokens", type=int, default=2000); ap.add_argument("--gemma-budget", type=int)
ap.add_argument("--redo", action="store_true"); ap.add_argument("--cache", default="dynamic", choices=["dynamic", "static"])
a = ap.parse_args()

import torch  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import AutoModelForImageTextToText, AutoProcessor, StoppingCriteria, StoppingCriteriaList  # noqa: E402

torch.set_num_threads(a.threads)
DT = torch.bfloat16 if a.dtype == "bf16" else torch.float32

rows = list(csv.DictReader(open(EVAL / "sample.csv")))
ready = [r for r in rows if (ISSUES / r["task_id"] / "zooms.json").exists()]
if a.ids:
    want = a.ids.split(","); ids = [i for i in want if (ISSUES / i / "zooms.json").exists()]
elif a.npos is not None or a.nneg is not None:
    ids = [r["task_id"] for r in ready if r["set"] == "pos"][:a.npos or 0] + \
          [r["task_id"] for r in ready if r["set"] == "neg"][:a.nneg or 0]
else:
    sets = set(a.set.split(",")); ids = [r["task_id"] for r in ready if r["set"] in sets]
ids = ids[:a.limit] if a.limit else ids
tag = a.tag or f"cpu_{slug(a.model.split('/')[-1])}"
out = RUNS / slug(tag)
out.mkdir(parents=True, exist_ok=True)


def rss_peak_gb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def to_pil(url):
    im = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGB")
    w, h = im.size
    if w * h > a.max_pixels:
        s = (a.max_pixels / (w * h)) ** 0.5
        im = im.resize((max(28, int(w * s)), max(28, int(h * s))), Image.LANCZOS)
    return im


def convert(messages):
    """OpenAI content parts -> HF chat-template parts (text / PIL image)."""
    conv, sizes = [], []
    for m in messages:
        parts = []
        for p in m["content"]:
            if p["type"] == "text":
                parts.append({"type": "text", "text": p["text"]})
            else:
                im = to_pil(p["image_url"]["url"]); sizes.append(im.size)
                parts.append({"type": "image", "image": im})
        conv.append({"role": m["role"], "content": parts})
    return conv, sizes


class Watch(StoppingCriteria):
    """Records time of the first generated token; stops on a verbatim 48-token loop."""
    def __init__(self, n0, win=48):
        self.n0, self.win, self.t_first, self.loop = n0, win, None, False

    def __call__(self, input_ids, scores, **kw):
        if self.t_first is None:
            self.t_first = time.time()
        g = input_ids[0, self.n0:].tolist()
        if len(g) >= 2 * self.win and len(g) % 8 == 0:
            tail = g[-self.win:]
            s = " ".join(map(str, tail)); body = " " + " ".join(map(str, g[:-self.win])) + " "
            if " " + s + " " in body:
                self.loop = True
                return torch.tensor([True])
        return torch.tensor([False])


t0 = time.time()
proc_kw = {}
is_qwen = "qwen" in a.model.lower()
if is_qwen:   # let our pre-resize decide; processor must not upscale/downscale further
    proc_kw["max_pixels"] = max(a.max_pixels, 256 * 32 * 32)
proc = AutoProcessor.from_pretrained(a.model, trust_remote_code=True, **proc_kw)
if is_qwen:
    ip = proc.image_processor
    try:
        ip.size = {"longest_edge": max(a.max_pixels, 256 * 32 * 32) * 2, "shortest_edge": 32 * 32 * 4}
        ip.max_pixels = a.max_pixels * 2; ip.min_pixels = 32 * 32 * 4
    except Exception as e:
        print("could not set qwen pixel cap:", e)
if a.gemma_budget and hasattr(proc, "image_processor"):
    for k in ("max_soft_tokens", "image_seq_length"):
        if hasattr(proc.image_processor, k):
            setattr(proc.image_processor, k, a.gemma_budget)
    if hasattr(proc, "image_seq_length"):
        proc.image_seq_length = a.gemma_budget
model = AutoModelForImageTextToText.from_pretrained(a.model, dtype=DT, trust_remote_code=True).eval()
load_s = time.time() - t0
print(f"loaded {a.model} in {load_s:.0f}s, rss peak {rss_peak_gb():.1f} GB, threads {torch.get_num_threads()}", flush=True)
settings = {"dtype": a.dtype, "threads": a.threads, "max_pixels": a.max_pixels, "max_new_tokens": a.max_new_tokens,
            "gemma_budget": a.gemma_budget, "cache": a.cache, "decoding": "greedy", "torch": torch.__version__,
            "load_s": round(load_s, 1)}

for tid in ids:
    f = out / f"{tid}.json"
    if f.exists() and not a.redo and json.load(open(f)).get("ok"):
        print(tid, "cached", flush=True); continue
    conv, sizes = convert(transcribe_messages(tid))
    t1 = time.time()
    try:
        inp = proc.apply_chat_template(conv, add_generation_prompt=True, tokenize=True, return_dict=True,
                                       return_tensors="pt")
        inp = {k: (v.to(DT) if torch.is_floating_point(v) else v) for k, v in inp.items()}
        n0 = inp["input_ids"].shape[1]
        w = Watch(n0)
        with torch.inference_mode():
            gen = model.generate(**inp, max_new_tokens=a.max_new_tokens, do_sample=False,
                                 stopping_criteria=StoppingCriteriaList([w]),
                                 **({"cache_implementation": "static"} if a.cache == "static" else {}))
        t2 = time.time()
        new = gen[0, n0:]
        text = proc.decode(new, skip_special_tokens=True)
        nc = int(new.shape[0])
        ttft = (w.t_first or t2) - t1
        r = {"ok": bool(text.strip()), "text": text, "error": None if text.strip() else "empty reply",
             "usage": {"prompt_tokens": int(n0), "completion_tokens": nc},
             "finish": "loop" if w.loop else ("length" if nc >= a.max_new_tokens else "stop"),
             "seconds": round(t2 - t1, 1), "ttft_s": round(ttft, 1),
             "prefill_tok_s": round(n0 / ttft, 1) if ttft > 0 else None,
             "decode_tok_s": round((nc - 1) / (t2 - t1 - ttft), 2) if nc > 1 and t2 - t1 > ttft else None}
    except Exception as e:  # keep going; record the failure
        import traceback; traceback.print_exc()
        r = {"ok": False, "text": "", "error": f"{type(e).__name__}: {e}"[:400], "seconds": round(time.time() - t1, 1),
             "usage": {}}
    r.update(cost=0, model=a.model, id=tid, provider="cpu-transformers", image_sizes=sizes,
             rss_peak_gb=round(rss_peak_gb(), 2), settings=settings)
    json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
    print(tid, "ok" if r["ok"] else "FAIL " + (r.get("error") or ""), f"{r['seconds']}s",
          f"in={r['usage'].get('prompt_tokens')} out={r['usage'].get('completion_tokens')}",
          f"ttft={r.get('ttft_s')} dec={r.get('decode_tok_s')}t/s fin={r.get('finish')} rss={r['rss_peak_gb']}GB",
          flush=True)
