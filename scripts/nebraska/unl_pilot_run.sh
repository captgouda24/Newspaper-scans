#!/bin/bash
# Run the UNL pilot title by title; after each title: pack, upload images+text to HF, commit regions/manifest to git.
cd "$(dirname "$0")/../.."
for l in "$@"; do
  nice -n 19 python3 -I scripts/nebraska/unl_pilot.py --lccns "$l" || { echo "stopped at $l"; exit 1; }
  nice -n 19 python3 -I scripts/nebraska/unl_pilot.py --lccns "$l" --pack
  python3 -I scripts/nebraska/unl_upload.py "$l" || { echo "upload failed $l"; exit 1; }
done
echo "pilot finished"
