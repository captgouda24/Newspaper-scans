#!/bin/bash
# Service loop for setup_downloader.sh: update the code, run one round of the downloader, repeat.
# Waits (rather than fails) while the downloader is not on main yet.
cd "$(dirname "$0")/../.." || exit 1
PY=/home/loc/venv/bin/python
while true; do
  git pull -q --ff-only || echo "git pull failed; using the code already here"
  git fetch -q origin queue-state:queue-state 2>/dev/null || git fetch -q origin queue-state 2>/dev/null || true
  if [ -f scripts/markets/bulk_images.py ]; then
    $PY -u scripts/markets/bulk_images.py --hours 6 ${LOC_DOWNLOAD_ARGS:-}
    rc=$?
    if grep -q "nothing left to do" work/bulk/images_log.txt 2>/dev/null; then echo "all done"; sleep 86400; fi
    [ $rc -eq 0 ] || { echo "round ended with code $rc; retrying in 5 minutes"; sleep 300; }
  else
    echo "downloader not on main yet; checking again in 10 minutes"; sleep 600
  fi
done
