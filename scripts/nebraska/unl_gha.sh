#!/bin/bash
# One UNL pilot title per run (each takes <= ~2.5 h): the first title not yet on HF nebraska/unl/regions/.
# Writes work/portal/unl/ALL_DONE when every title is there.
cd "$(dirname "$0")/../.."
mkdir -p work/portal/unl
TITLES="sn94055309 sn84022825 2016270200 2016270201 2016270202 2016270207 2016270204 2016270205 2016270206 sn95069354 sn96080292 sn99067057"
next=$(python3 -I - $TITLES <<'P'
import sys
from huggingface_hub import HfApi
have = {f.path.rsplit("/", 1)[-1].split(".")[0] for f in
        HfApi().list_repo_tree("captgouda24/newspaper-ads-data", path_in_repo="nebraska/unl/regions", repo_type="dataset")}
print(next((t for t in sys.argv[1:] if t not in have), ""))
P
)
if [ -z "$next" ]; then echo "UNL pilot: all titles on HF"; touch work/portal/unl/ALL_DONE; exit 0; fi
echo "UNL pilot: title $next"
python3 -I scripts/nebraska/unl_pilot.py --lccns "$next" || exit $?
python3 -I scripts/nebraska/unl_pilot.py --lccns "$next" --pack
python3 -I scripts/nebraska/unl_upload.py "$next"
