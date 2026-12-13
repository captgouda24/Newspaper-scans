#!/bin/bash
# One town-strip task: crops of the target towns only (town_crops.py), Sonnet reader + Opus fix, towns from the index
# for strips that start mid-listing (patch_towns.py), rows (build_rows.py).
# usage: strip_task.sh TASKDIR VOL EDITION STATE TOWN_PAGES INDEX_DIR LINES_DIR FIRST_IMG LAST_IMG [extra town_crops args]
set -u
W=$1; VOL=$2; ED=$3; ST=$4; TP=$5; IDX=$6; LINES=$7; A=$8; B=$9; shift 9
cd "$(dirname "$0")/../.."; mkdir -p $W/crops
export LOC_RATE_FILE=${LOC_RATE_FILE:-$PWD/work/loc-rate.json}
python3 scripts/dun_near/town_crops.py $VOL --images $(seq $A $B) --town-pages $TP --index $IDX --lines $LINES --out $W/crops --states $ST "$@" || exit 1
IMGS=$(python3 -c "import json,glob,sys;print(' '.join(str(int(f.split('_')[-2])) for f in sorted(glob.glob('$W/crops/*_crops.json')) if json.load(open(f))))")
python3 scripts/dun/read_images.py --task-dir $W --loc-id $VOL --edition $ED --images $IMGS --par ${PAR:-2} || exit $?
python3 scripts/dun_near/patch_towns.py $W
python3 scripts/dun/build_rows.py $W --edition $ED --loc-id $VOL --state $ST
echo "STRIP TASK DONE $W"
