#!/usr/bin/env python3
"""Fine-tune a small text model to turn OCR text of a clipping into the project's compact lines (market reports).
Usage: ft_text.py <train.jsonl> <out dir> [--model Qwen/Qwen3.5-4B] [--epochs 2] [--lr 1e-5] [--accum 4] [--mem-frac 0.5]
                  [--max-in 3500] [--max-out 3000]
Each row of <train.jsonl>: {"prompt": instruction with the OCR text, "target": lines to write}. Full fine-tune, bf16,
batch 1 with gradient accumulation; loss on the target only. The chat template is used with thinking switched off."""
import argparse, json, math, random, time
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
ap = argparse.ArgumentParser(); ap.add_argument("train"); ap.add_argument("out"); ap.add_argument("--model", default="Qwen/Qwen3.5-4B")
ap.add_argument("--epochs", type=float, default=2); ap.add_argument("--lr", type=float, default=1e-5); ap.add_argument("--accum", type=int, default=4)
ap.add_argument("--mem-frac", type=float, default=None); ap.add_argument("--max-in", type=int, default=3500); ap.add_argument("--max-out", type=int, default=3000); ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args(); random.seed(a.seed); torch.manual_seed(a.seed)
if a.mem_frac: torch.cuda.set_per_process_memory_fraction(a.mem_frac)
rows = [json.loads(l) for l in open(a.train)]
tok = AutoTokenizer.from_pretrained(a.model); model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16).to("cuda"); model.train(); model.config.use_cache = False
def encode(r):
    try: p = tok.apply_chat_template([{"role": "user", "content": r["prompt"]}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError: p = tok.apply_chat_template([{"role": "user", "content": r["prompt"]}], tokenize=False, add_generation_prompt=True)
    pi = tok(p, add_special_tokens=False, return_tensors="pt")["input_ids"]
    ti = tok(r["target"], add_special_tokens=False, return_tensors="pt")["input_ids"][:, :a.max_out]
    end = tok("<|im_end|>", add_special_tokens=False, return_tensors="pt")["input_ids"] if "<|im_end|>" in tok.get_vocab() else torch.tensor([[tok.eos_token_id]])
    ids = torch.cat([pi, ti, end], 1); lab = ids.clone(); lab[:, :pi.shape[1]] = -100
    return ids.to("cuda"), lab.to("cuda")
params = [p for p in model.parameters() if p.requires_grad]; opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01)
total = int(len(rows) * a.epochs); warm = max(10, total // 30)
def lr_at(s): return a.lr * (s / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, total - warm))))
order = []
while len(order) < total: e = list(range(len(rows))); random.shuffle(e); order += e
order = order[:total]; t0 = time.time(); run = 0.0; nrun = 0; print("examples", len(rows), "steps", total, flush=True)
for s, i in enumerate(order):
    try:
        ids, lab = encode(rows[i])
        with torch.autocast("cuda", dtype=torch.bfloat16): loss = model(input_ids=ids, labels=lab).loss
        (loss / a.accum).backward(); run += loss.item(); nrun += 1
    except RuntimeError as e:
        if "out of memory" not in str(e).lower(): raise
        print("OOM skip", i, flush=True); opt.zero_grad(set_to_none=True); del e; torch.cuda.empty_cache(); continue
    if (s + 1) % a.accum == 0 or s + 1 == total:
        for g in opt.param_groups: g["lr"] = lr_at(s)
        torch.nn.utils.clip_grad_norm_(params, 1.0); opt.step(); opt.zero_grad(set_to_none=True)
    if (s + 1) % 50 == 0:
        el = time.time() - t0; print(f"step {s+1}/{total} loss {run/max(1,nrun):.4f} {el/(s+1):.2f}s/it eta {el/(s+1)*(total-s-1)/60:.0f}min", flush=True); run = 0.0; nrun = 0
model.save_pretrained(a.out); tok.save_pretrained(a.out); print("saved", a.out, flush=True)
