#!/usr/bin/env bash
# Re-download the Historical Census of Manufactures microdata (1850-1880) from cmfdata.org.
# Usage: scripts/census_manufactures/fetch_cmfdata.sh OUTDIR [sample|docs|all]
#   sample : docs + first ~1.5 MB of the 1880 general schedule and ~300 KB of 1880 SS7 (flour mills)
#   docs   : codebook, readme, special-schedule variable list, documentation PDF
#   all    : docs + all_data.zip (44 MB; every year and schedule). Store on HF, not git.
set -euo pipefail
OUT=${1:?outdir}; MODE=${2:-sample}
B=https://pub-9228e653a45040598db0c86ec1d93b3c.r2.dev/website_materials
mkdir -p "$OUT"; cd "$OUT"
curl -sSfLO $B/codebook_readme.zip && unzip -oq codebook_readme.zip
curl -sSfLO $B/ss_variables.csv
curl -sSfLO $B/cmf_documentation.pdf
case $MODE in
  sample)
    curl -sSf -r 0-1500000 $B/cmf_1880_general_schedule.csv | head -n -1 > cmf_1880_general_schedule_sample.csv
    curl -sSf -r 0-300000  $B/cmf_1880_ss7.csv            | head -n -1 > cmf_1880_ss7_flour_sample.csv ;;
  all) curl -sSfLO $B/all_data.zip ;;
esac
sha256sum * > SHA256SUMS
