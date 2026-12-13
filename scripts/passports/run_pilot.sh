#!/bin/bash
# Pilot driver: one polite downloader at a time over the rolls; processing follows each download (frame by frame),
# then upload to HF and gzip the roll's jsonl outputs into data/passports/rolls/ (commit + push is done by hand per roll). usage: run_pilot.sh SCRATCH "ROLL:NFRAMES ..."
S=$1; ROLLS=$2
REPO=$(cd "$(dirname "$0")/../.." && pwd)
cd "$REPO"
(
  for rn in $ROLLS; do r=${rn%%:*}; n=${rn##*:}
    mkdir -p $S/raw/$r
    nice -n 19 python3 scripts/passports/download_roll.py $r $n $S/raw/$r >> $S/dl_$r.log 2>&1 || { echo "download $r failed" >> $S/pilot.log; exit 1; }
  done
) &
for rn in $ROLLS; do r=${rn%%:*}; n=${rn##*:}
  mkdir -p $S/raw/$r $S/out/$r
  python3 scripts/passports/disk_free_check.py >> $S/pilot.log 2>&1 || { echo "low disk, stopping" >> $S/pilot.log; exit 1; }
  nice -n 19 python3 scripts/passports/process_roll.py $r $n $S/raw/$r $S/out/$r 70 >> $S/proc_$r.log 2>&1
  nice -n 19 python3 scripts/passports/finalize_roll.py $r $S/out/$r $S/raw/$r >> $S/pilot.log 2>&1 || { echo "finalize $r failed" >> $S/pilot.log; exit 1; }
  rm -rf $S/raw/$r
  echo "roll $r done $(date)" >> $S/pilot.log
done
wait
echo "ALL DONE $(date)" >> $S/pilot.log
