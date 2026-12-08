#!/bin/bash
# One Dun pilot task, the dun_refbook_pages steps end to end (crops, Sonnet reader + Opus fix, rows, towns).
# usage: pilot_task.sh TASKDIR VOL EDITION STATE IMG [IMG ...]     (pre-1900 volumes: set PRE1900=1 and LINES=<ocr dir>)
set -u
W=$1; VOL=$2; ED=$3; ST=$4; shift 4; IMGS="$@"
cd "$(dirname "$0")/../.."; mkdir -p $W/crops
export LOC_RATE_FILE=${LOC_RATE_FILE:-$PWD/work/loc-rate.json} OMP_THREAD_LIMIT=1
for i in $IMGS; do
  if [ "${PRE1900:-0}" = 1 ]; then python3 scripts/dun_near/crops_single.py $VOL $i $W/crops --lines $LINES ${NCOL:+--ncol $NCOL}
  else ls $W/crops/${VOL}_$(printf %04d $i)_crops.json >/dev/null 2>&1 || python3 scripts/dun/crops.py $VOL $i $W/crops; fi
done
EXTRA=""; [ "${PRE1900:-0}" = 1 ] && EXTRA="--extra-rules scripts/dun_near/dun_prompt_pre1900.md"
python3 scripts/dun/read_images.py --task-dir $W --loc-id $VOL --edition $ED --images $IMGS --par ${PAR:-2} $EXTRA || exit $?
python3 scripts/dun/build_rows.py $W --edition $ED --loc-id $VOL --state $ST --towns-from-index
if [ "${PRE1900:-0}" != 1 ]; then
  first=$(echo $IMGS | awk '{print $1-1}'); last=$(echo $IMGS | awk '{print $NF}')
  python3 scripts/dun/town_index.py $VOL $first $last --crops $W/crops --cache $W/ocr --out $W/town_index.csv
  python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
fi
echo "TASK DONE $W"
