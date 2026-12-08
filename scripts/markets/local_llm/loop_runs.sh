#!/bin/bash
# Re-run each model until every eval issue has a reply (the image fetch fills issues in over time).
# usage: loop_runs.sh "MODEL1 MODEL2 ..." BUDGET_EACH
cd "$(dirname "$0")"
for i in $(seq 1 40); do
  for m in $1; do python3 -I run_transcribe.py "$m" --par 6 --budget "$2" > /dev/null 2>&1 & done
  wait
  n=$(ls ../../../data/markets/local_llm_eval/issues/*/zooms.json 2>/dev/null | wc -l)
  [ "$n" -ge 210 ] && [ "$i" -gt 1 ] && break
  sleep 120
done
for m in $1; do python3 -I run_transcribe.py "$m" --par 6 --budget "$2"; done | grep -v " cached" | tail -20
