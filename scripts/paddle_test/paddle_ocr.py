"""Run PaddleOCR-VL-1.8 (0.9B, Hugging Face transformers 5.25.0, CPU) element-level OCR on image files.

venv/bin/python scripts/paddle_test/paddle_ocr.py MODEL_DIR OUT.jsonl IMG [IMG ...]   (skips images already in OUT.jsonl)
Prompt "OCR:" as in the model card. An image over the processor's pixel budget (1280*28*28 px) is cut into horizontal
bands at the emptiest pixel row near each cut (no overlap, so no line is read twice), keeping the text at native size.
Writes {"img", "text", "secs", "tokens", "bands"}. bfloat16 (this CPU has AMX: 3x faster prefill than float32, same text).
NB the checkpoint's generation_config sets use_cache=false: without use_cache=True decoding is ~75x slower on CPU.
Env: PADDLE_THREADS (torch threads, default 3), PADDLE_MAXPIX (default 1280*28*28), PADDLE_DTYPE (default bfloat16).
"""
import json, os, sys, time
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

torch.set_num_threads(int(os.environ.get("PADDLE_THREADS", "3")))
MAXPIX = int(os.environ.get("PADDLE_MAXPIX", str(1280 * 28 * 28)))


def bands(im):
    import numpy as np
    w, h = im.size
    if w * h <= MAXPIX * 1.1:
        return [im]
    n = -(-w * h // MAXPIX)
    ink = (255 - np.asarray(im.convert("L"), dtype=np.float32)).mean(axis=1)
    cuts, y = [0], 0
    for k in range(1, n):
        t = k * h // n
        lo, hi = max(y + 50, t - h // (6 * n)), min(h - 50, t + h // (6 * n))
        y = lo + int(np.argmin(ink[lo:hi])) if hi > lo else t
        cuts.append(y)
    cuts.append(h)
    return [im.crop((0, a, w, b)) for a, b in zip(cuts, cuts[1:])]


def main():
    mdir, outp, imgs = sys.argv[1], sys.argv[2], sys.argv[3:]
    done = set()
    if os.path.exists(outp):
        done = {json.loads(l)["img"] for l in open(outp)}
    model = AutoModelForImageTextToText.from_pretrained(mdir, dtype=getattr(torch, os.environ.get("PADDLE_DTYPE", "bfloat16"))).eval()
    proc = AutoProcessor.from_pretrained(mdir)
    for ip in imgs:
        if ip in done:
            continue
        im = Image.open(ip).convert("RGB")
        t0, texts, ntok = time.time(), [], 0
        for b in bands(im):
            msgs = [{"role": "user", "content": [{"type": "image", "image": b}, {"type": "text", "text": "OCR:"}]}]
            inp = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
                                           processor_kwargs={"images_kwargs": {"size": {
                                               "shortest_edge": proc.image_processor.size["shortest_edge"], "longest_edge": MAXPIX}}})
            with torch.inference_mode():
                o = model.generate(**inp, max_new_tokens=int(os.environ.get("PADDLE_MAXTOK", "1500")), do_sample=False, use_cache=True)
            g = o[0, inp["input_ids"].shape[-1]:].tolist()
            if g[-1:] == [proc.tokenizer.eos_token_id]:
                g.pop()
            ntok += len(g)
            texts.append(proc.decode(g))
        rec = dict(img=ip, text="\n".join(texts), secs=round(time.time() - t0, 1), tokens=ntok, bands=len(texts),
                   size=list(im.size))
        with open(outp, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"{os.path.basename(os.path.dirname(ip))}/{os.path.basename(ip)} {rec['secs']}s {ntok} tok {len(texts)} bands", flush=True)


if __name__ == "__main__":
    main()
