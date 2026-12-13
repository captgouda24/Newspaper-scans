#!/bin/bash
# Stages 2-5 for every pilot book, one book at a time, at nice 19:
# download (IA jp2.zip + OCR files) -> upload pages to HF -> OCR parse -> page numbers -> structure (faces + VLM)
# Usage: scripts/yearbooks/pilot/run_pilot.sh [book_id ...]   (default: all of data/yearbooks/pilot/pilot_books.csv)
cd "$(dirname "$0")"
ids="$@"
[ -z "$ids" ] && ids=$(python3 -c "import csv;print(' '.join(r['id'] for r in csv.DictReader(open('../../../data/yearbooks/pilot/pilot_books.csv'))))")
for b in $ids; do
  echo "=== $b $(date +%T)"
  t0=$(date +%s)
  nice -n 19 python3 download_books.py $b || { echo "DOWNLOAD FAILED $b"; continue; }
  t1=$(date +%s)
  nice -n 19 python3 ocr_pages.py $b
  nice -n 19 python3 page_numbers.py $b
  t2=$(date +%s)
  nice -n 19 python3 structure.py $b 2>&1 | grep -v -i "warn\|find model\|set det-size\|Applied providers\|model ignore"
  t3=$(date +%s)
  echo "TIMING $b download=$((t1-t0)) ocr_pagenum=$((t2-t1)) structure=$((t3-t2))"
  nice -n 19 python3 upload_hf.py pages $b > /dev/null 2>&1 && echo "UPLOADED pages $b" || echo "UPLOAD FAILED $b"
done
echo "=== ALL DONE $(date +%T)"
