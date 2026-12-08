#!/bin/bash
# Read the cities' page sides in full (city_sides.py output) with the standard 1900-24 pipeline and towns step.
# usage: city_task.sh TASKDIR VOL EDITION STATE CITY_SIDES.csv
set -u
W=$1; VOL=$2; ED=$3; ST=$4; CS=$5
cd "$(dirname "$0")/../.."; mkdir -p $W/crops
export LOC_RATE_FILE=${LOC_RATE_FILE:-$PWD/work/loc-rate.json} OMP_THREAD_LIMIT=1
python3 -c "
import csv
s=sorted({(int(r['image']),r['side']) for r in csv.DictReader(open('$CS')) if r['vol']=='$VOL'})
w=csv.writer(open('$W/sides.csv','w')); w.writerow(['image','side']); w.writerows(s)"
IMGS=$(python3 -c "import csv;print(' '.join(sorted({r['image'] for r in csv.DictReader(open('$W/sides.csv'))},key=int)))")
for i in $IMGS; do ls $W/crops/${VOL}_$(printf %04d $i)_crops.json >/dev/null 2>&1 || python3 scripts/dun/crops.py $VOL $i $W/crops > /dev/null; done
ONLY=$(python3 -c "
import csv,json,glob
s={(int(r['image']),r['side']) for r in csv.DictReader(open('$W/sides.csv'))}
print(' '.join(c['file'] for f in sorted(glob.glob('$W/crops/*_crops.json')) for c in json.load(open(f)) if (int(c['file'].split('_')[-4]),c['side']) in s))")
python3 scripts/dun/read_images.py --task-dir $W --loc-id $VOL --edition $ED --images $IMGS --par ${PAR:-2} --only-crops $ONLY || exit $?
python3 scripts/dun/build_rows.py $W --edition $ED --loc-id $VOL --state $ST --towns-from-index
first=$(echo $IMGS | awk '{print $1-1}'); last=$(echo $IMGS | awk '{print $NF}')
python3 scripts/dun/town_index.py $VOL $first $last --crops $W/crops --cache $W/ocr --out $W/town_index.csv
python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
echo "CITY TASK DONE $W"
