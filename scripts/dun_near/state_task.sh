#!/bin/bash
# Read one state's whole firm list in one 1900-24 Dun volume (all-firms panel), end to end:
# sides from the running heads (state_sides.py) -> crops -> Sonnet reader (script realignment, Opus only for real
# misreads) -> rows with the reader's own towns -> band-aware city relabelling -> output/dun_panel/<edition>/<STATE>.
# usage: state_task.sh TASKDIR VOL EDITION STATE FIRST LAST     (FIRST/LAST: the locator's rough image range)
# env: LINES (cached OCR dir), CROPS_FROM (space-separated crop dirs to reuse), PAR (parallel reader calls, default 2)
set -u
W=$1; VOL=$2; ED=$3; ST=$4; FIRST=$5; LAST=$6
cd "$(dirname "$0")/../.."; mkdir -p $W/crops
export LOC_RATE_FILE=${LOC_RATE_FILE:-$PWD/work/loc-rate.json} OMP_THREAD_LIMIT=1
python3 scripts/dun_near/state_sides.py $LINES $VOL $ST $FIRST $LAST --pad 6 --out $W/sides.csv || exit 1
IMGS=$(python3 -c "import csv;print(' '.join(sorted({r['image'] for r in csv.DictReader(open('$W/sides.csv'))},key=int)))")
for i in $IMGS; do
  j=${VOL}_$(printf %04d $i)
  [ -e $W/crops/${j}_crops.json ] && continue
  for d in ${CROPS_FROM:-}; do
    if [ -e $d/${j}_crops.json ] && [ $(ls $d/${j}_*_c*_s*.jpg 2>/dev/null | wc -l) -ge 30 ]; then cp $d/${j}_* $W/crops/; break; fi
  done
  for try in 1 2 3; do   # a dropped LoC download (IncompleteRead) just retries
    [ -e $W/crops/${j}_crops.json ] && break
    python3 scripts/dun/crops.py $VOL $i $W/crops > /dev/null 2>>$W/crops_errors.log || sleep 30
  done
done
ONLY=$(python3 -c "
import csv,json,glob
s={(int(r['image']),r['side']) for r in csv.DictReader(open('$W/sides.csv'))}
print(' '.join(c['file'] for f in sorted(glob.glob('$W/crops/*_crops.json')) for c in json.load(open(f)) if (int(c['file'].split('_')[-4]),c['side']) in s))")
python3 scripts/dun/read_images.py --task-dir $W --loc-id $VOL --edition $ED --images $IMGS --par ${PAR:-2} --only-crops $ONLY || exit $?
python3 scripts/dun/build_rows.py $W --edition $ED --loc-id $VOL --state $ST
python3 scripts/dun_near/fix_city_towns.py $W
O=output/dun_panel/${ED:0:4}/$ST; mkdir -p $O
gzip -c $W/rows.csv > $O/${VOL}_rows.csv.gz
cp $W/reader.json $O/${VOL}_reader.json; cp $W/sides.csv $O/${VOL}_sides.csv
[ -e $W/check_report.txt ] && cp $W/check_report.txt $O/${VOL}_check_report.txt
[ -e $W/fix_city_towns.csv ] && cp $W/fix_city_towns.csv $O/${VOL}_fix_city_towns.csv
echo "STATE TASK DONE $ST $VOL -> $O"
