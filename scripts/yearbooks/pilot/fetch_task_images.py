#!/usr/bin/env python3
"""Fetch one yearbook_seniors task's images: download the book's crops tar from the public HF dataset (cached by
huggingface_hub) and extract only the unit and page images the task lists into <outdir>.
Usage: python3 -I fetch_task_images.py <params.json> <outdir>"""
import json, sys, tarfile
from pathlib import Path
from huggingface_hub import hf_hub_download

P = json.loads(Path(sys.argv[1]).read_text())
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
tar = hf_hub_download(P["hf_repo"], P["hf_tar"], repo_type="dataset")
want = {f"{P['book_id']}/{u['unit_image']}" for u in P["units"]} | {f"{P['book_id']}/{p['page_image']}" for p in P["pages"]}
n = 0
with tarfile.open(tar) as tf:
    for m in tf.getmembers():
        if m.name in want and m.isfile():
            dest = out / m.name.split("/", 1)[1]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tf.extractfile(m).read()); n += 1
print(json.dumps({"extracted": n, "wanted": len(want), "dir": str(out)}))
