#!/bin/bash
# Stages 5b-6 for each pilot book whose structure stage has finished: units -> transcription test -> crops to HF.
# Loops until every book in pilot_books.csv is done (marker $YB_PILOT_CACHE/post_done/<id>).
cd "$(dirname "$0")"
C=${YB_PILOT_CACHE:-/home/user/yb_cache/pilot}
mkdir -p $C/post_done
ids=$(python3 -c "import csv;print(' '.join(r['id'] for r in csv.DictReader(open('../../../data/yearbooks/pilot/pilot_books.csv'))))")
while true; do
  left=0
  for b in $ids; do
    [ -f $C/post_done/$b ] && continue
    left=1
    [ -f $C/struct/$b/pages.json ] || continue
    pgrep -f "structure.py $b" > /dev/null && continue
    echo "=== $b $(date +%T)"
    t0=$(date +%s)
    nice -n 19 python3 units.py $b || continue
    t1=$(date +%s)
    python3 transcribe.py $b --workers 6
    t2=$(date +%s)
    nice -n 19 python3 upload_hf.py units $b > /dev/null 2>&1 && echo "UPLOADED crops $b" || echo "UPLOAD FAILED crops $b"
    echo "TIMING_POST $b units=$((t1-t0)) transcribe=$((t2-t1))"
    touch $C/post_done/$b
  done
  [ $left = 0 ] && break
  sleep 60
done
echo "=== POST ALL DONE $(date +%T)"
