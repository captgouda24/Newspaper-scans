#!/usr/bin/env python3
"""OCR crops with a small document VLM through Hugging Face transformers. Writes <out>/<stem>.txt (the model's raw text)
and <out>/_timing.json. Usage: ocr_vlm.py <model key> <crops_dir> <out_dir> [glob] [--prompt-file F]"""
import json, sys, time
from pathlib import Path
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor
PLAIN = ("Read all the text in the image. Directly output the content.\n\nRules:\n1. Preserve the original text exactly without "
         "translation, paraphrasing, correction, or completion.\n2. Follow the natural human reading order.\n3. Output plain text only. "
         "Use spaces and line breaks only to preserve text separation and reading order.\n4. Do not output Markdown, HTML, JSON, "
         "bounding boxes, category labels, explanations, or code fences.")
MODELS = {   # key: (hf id, prompt, extra chat-template kwargs)
    "ovis3": ("ATH-MaaS/OvisOCR3", PLAIN, {"enable_thinking": False}),
    "xiaomi": ("xiaomi-research/Xiaomi-OCR-0", PLAIN, {}),
    "paddlevl": ("PaddlePaddle/PaddleOCR-VL-1.6", "OCR:", {}),
    "glm": ("zai-org/GLM-OCR", "Text Recognition:", {}),
    "tele": ("XingChen-AGI/TeleOCR", PLAIN, {}),
}
args = [a for a in sys.argv[1:] if not a.startswith("--")]
key, src, out = args[0], Path(args[1]), Path(args[2]); pat = args[3] if len(args) > 3 else "*.jpg"
mid, prompt, tk = MODELS[key]
if "--prompt-file" in sys.argv: prompt = Path(sys.argv[sys.argv.index("--prompt-file") + 1]).read_text()
out.mkdir(parents=True, exist_ok=True)
proc = AutoProcessor.from_pretrained(mid, trust_remote_code=True)
model = AutoModelForImageTextToText.from_pretrained(mid, dtype=torch.bfloat16, trust_remote_code=True).to("cuda").eval()
timing = {}
for f in sorted(src.glob(pat)):
    img = Image.open(f).convert("RGB")
    msgs = [{"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": prompt}]}]
    t = time.time()
    inp = proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt", **tk).to("cuda")
    with torch.inference_mode():
        o = model.generate(**inp, max_new_tokens=4096, do_sample=False)
    new = o[0, inp["input_ids"].shape[1]:]
    txt = proc.decode(new, skip_special_tokens=True)
    (out / (f.stem + ".txt")).write_text(txt)
    timing[f.name] = dict(sec=round(time.time() - t, 2), in_tok=int(inp["input_ids"].shape[1]), out_tok=int(len(new)))
    print(f.name, timing[f.name], flush=True)
json.dump(timing, open(out / "_timing.json", "w"), indent=1)
