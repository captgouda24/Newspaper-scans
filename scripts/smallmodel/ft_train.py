#!/usr/bin/env python3
"""Fine-tune a small document VLM (default GLM-OCR, 0.9B) to write the project's line format straight from a crop.
Usage: ft_train.py <train.jsonl> <images root> <out dir> [--model ID] [--prompt TEXT] [--epochs 3] [--lr 2e-5] [--accum 4] [--mem-frac 0.25] [--freeze-vision] [--grad-ckpt]
A row of <train.jsonl> may carry its own "prompt" (used in place of --prompt), e.g. to tell the model which town a clipping is from.
Full fine-tune, bf16 autocast, batch 1 with gradient accumulation. Saves the model and processor to <out dir>."""
import argparse, json, math, random, time
from pathlib import Path
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor
ap = argparse.ArgumentParser(); ap.add_argument("train"); ap.add_argument("root"); ap.add_argument("out")
ap.add_argument("--model", default="zai-org/GLM-OCR"); ap.add_argument("--prompt", default="Text Recognition:")
ap.add_argument("--epochs", type=float, default=3); ap.add_argument("--lr", type=float, default=2e-5); ap.add_argument("--accum", type=int, default=4)
ap.add_argument("--max-target-tokens", type=int, default=3000); ap.add_argument("--mem-frac", type=float, default=None); ap.add_argument("--freeze-vision", action="store_true"); ap.add_argument("--grad-ckpt", action="store_true"); ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args(); random.seed(a.seed); torch.manual_seed(a.seed)
rows = [json.loads(l) for l in open(a.train)]; root = Path(a.root)
if a.mem_frac: torch.cuda.set_per_process_memory_fraction(a.mem_frac)   # shared machine: cap this process's GPU memory
proc = AutoProcessor.from_pretrained(a.model)
model = AutoModelForImageTextToText.from_pretrained(a.model, dtype=torch.bfloat16).to("cuda")
model.train(); model.config.use_cache = False
if a.grad_ckpt:                                   # trades speed for memory (24 GB cards)
    try: model.gradient_checkpointing_enable()
    except Exception as e: print("gradient checkpointing not available:", e)
if a.freeze_vision:                               # train the language side only
    n = 0
    for name, p_ in model.named_parameters():
        if any(k in name.lower() for k in ("vision", "visual", "image_encoder")): p_.requires_grad = False; n += 1
    print("frozen vision tensors:", n, flush=True)
tok = proc.tokenizer
def encode(r):
    img = Image.open(root / r["image"]).convert("RGB")
    user = {"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": r.get("prompt") or a.prompt}]}
    p = proc.apply_chat_template([user], tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt")
    t = tok(r["target"], add_special_tokens=False, return_tensors="pt")["input_ids"][:, :a.max_target_tokens]
    eos = torch.tensor([[tok.eos_token_id if tok.eos_token_id is not None else tok.convert_tokens_to_ids("<|user|>")]])
    ids = torch.cat([p["input_ids"], t, eos], 1)
    labels = ids.clone(); labels[:, :p["input_ids"].shape[1]] = -100
    n0 = p["input_ids"].shape[1]; extra = ids.shape[1] - n0
    b = {}
    for k, v in p.items():
        if k in ("input_ids", "attention_mask"): continue
        # per-token side inputs (e.g. mm_token_type_ids) must cover the appended answer tokens too (0 = text)
        if hasattr(v, "shape") and v.dim() == 2 and v.shape[1] == n0 and v.dtype in (torch.long, torch.int, torch.bool):
            v = torch.cat([v, torch.zeros((v.shape[0], extra), dtype=v.dtype)], 1)
        b[k] = v
    b.update(input_ids=ids, attention_mask=torch.ones_like(ids), labels=labels)
    return {k: (v.to("cuda") if hasattr(v, "to") else v) for k, v in b.items()}
params = [p for p in model.parameters() if p.requires_grad]
opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01)
total = int(len(rows) * a.epochs); warm = max(10, total // 30)
def lr_at(s): return a.lr * (s / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, total - warm))))
order = []; 
while len(order) < total: e = list(range(len(rows))); random.shuffle(e); order += e
order = order[:total]; t0 = time.time(); run = 0.0; nrun = 0
print("examples", len(rows), "steps", total, "eos", tok.eos_token, flush=True)
for s, i in enumerate(order):
    try:
        b = encode(rows[i])
        with torch.autocast("cuda", dtype=torch.bfloat16):
            loss = model(**b).loss
        (loss / a.accum).backward(); run += loss.item(); nrun += 1
    except RuntimeError as e:                    # torch.OutOfMemoryError is a RuntimeError; some paths raise the plain one
        if "out of memory" not in str(e).lower(): raise
        print("OOM skip", rows[i]["image"], flush=True); opt.zero_grad(set_to_none=True); del e; torch.cuda.empty_cache(); continue
    if (s + 1) % a.accum == 0 or s + 1 == total:
        for g in opt.param_groups: g["lr"] = lr_at(s)
        torch.nn.utils.clip_grad_norm_(params, 1.0); opt.step(); opt.zero_grad(set_to_none=True)
    if (s + 1) % 50 == 0:
        el = time.time() - t0
        print(f"step {s+1}/{total} loss {run/nrun:.4f} lr {lr_at(s):.2e} {el/(s+1):.2f}s/it eta {el/(s+1)*(total-s-1)/60:.0f}min", flush=True); run = 0.0; nrun = 0
model.save_pretrained(a.out); proc.save_pretrained(a.out); print("saved", a.out, flush=True)
