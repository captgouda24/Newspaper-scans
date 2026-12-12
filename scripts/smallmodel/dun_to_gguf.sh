#!/bin/bash
# usage: dun_to_gguf.sh <llama.cpp checkout> <python with torch, transformers, gguf> <HF model folder> <out stem>
# Writes <out stem>.gguf and <out stem>.mmproj.gguf (8-bit) for llama.cpp from a fine-tuned GLM-OCR or OvisOCR3 folder.
# GLM-OCR: the fine-tune did not keep the multi-token-prediction head, so the copy's config says 0 such layers.
# OvisOCR3 (qwen3_5): converted with --no-mtp.
set -e
L=$1; PY=$2; M=$(readlink -f "$3"); O=$4; T=$(mktemp -d)
for f in "$M"/*; do ln -s "$f" "$T/"; done
rm "$T/config.json"
flags=$("$PY" - "$M/config.json" "$T/config.json" <<'P'
import json, sys
c = json.load(open(sys.argv[1])); flags = ""
if c.get("model_type") == "glm_ocr": c.setdefault("text_config", {})["num_nextn_predict_layers"] = 0
else: flags = "--no-mtp"
json.dump(c, open(sys.argv[2], "w"), indent=1); print(flags)
P
)
"$PY" "$L/convert_hf_to_gguf.py" "$T" $flags --outfile "$O.gguf" --outtype q8_0 > "$O.conv.log" 2>&1
"$PY" "$L/convert_hf_to_gguf.py" "$T" --mmproj --outfile "$O.mmproj.gguf" --outtype q8_0 > "$O.mmproj.log" 2>&1
rm -rf "$T"; ls -la "$O.gguf" "$O.mmproj.gguf"
