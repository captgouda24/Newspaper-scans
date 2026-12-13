#!/usr/bin/env python3
"""Build fine-tuning pairs (crop image -> pipe-format transcription) from finished dun_refbook_pages tasks.
Usage: dun_make_ft_data.py <queue-state results/dun_refbook_pages dir> <crops root> <out.jsonl> [--keep-cont-towns] [--holdout TASK ...]
--keep-cont-towns keeps the worker's name on continuation town lines (T|COUNCIL BLUFFS|||||cont) instead of T|?|||||cont.
<crops root>/<loc>_<img4>/<crop>.jpg as written by scripts/dun/crops.py. Targets are the collaborators' .txt files with:
continuation town lines set to T|?|||||cont (towns come from the town index, not the reader), X| notes dropped.
Writes train rows to <out.jsonl> and held-out rows to <out>.holdout.jsonl."""
import json, re, sys
from pathlib import Path
args = sys.argv[1:]; hold = set(); KEEP = "--keep-cont-towns" in args
args = [x for x in args if x != "--keep-cont-towns"]
if "--holdout" in args: i = args.index("--holdout"); hold = set(args[i + 1:]); args = args[:i]
res, crops, out = Path(args[0]), Path(args[1]), Path(args[2])
def target(txt):
    L = []
    for l in txt.splitlines():
        l = l.rstrip()
        if not l or l.startswith("X|") or l.startswith("#"): continue
        if l.startswith("T|"):
            p = l.split("|") + [""] * 7
            if p[6].strip().lower() == "cont":
                if "no listing" in p[1].lower(): l = "T|(no listings)|||||cont"
                elif not KEEP or "continued" in p[1].lower() or not p[1].strip(): l = "T|?|||||cont"
                else: l = f"T|{p[1].strip()}|||||cont"
        L.append(l)
    return "\n".join(L)
tr, ho, miss = [], [], 0
for d in sorted(res.iterdir()):
    for f in sorted(d.glob("*_c?_s?.txt")):
        m = re.match(r"(.+)_(\d{4})_[LR]_c\d_s\d$", f.stem)
        img = crops / f"{m.group(1)}_{m.group(2)}" / (f.stem + ".jpg")
        if not img.exists(): miss += 1; continue
        t = target(f.read_text(encoding="utf-8"))
        (ho if d.name in hold else tr).append(dict(task=d.name, image=str(img.relative_to(crops)), target=t))
out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in tr))
Path(str(out).replace(".jsonl", ".holdout.jsonl")).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ho))
print(len(tr), "train", len(ho), "holdout", miss, "transcriptions without a crop image")
