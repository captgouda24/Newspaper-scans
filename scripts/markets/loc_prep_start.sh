#!/bin/bash
# Idempotent start of the LoC download-and-prepare chain (scripts/markets/loc_prep.py) under a supervisor that
# restarts it after any exit (30 s, doubling to 10 min after quick crashes) and survives the shell that started it.
#
#   scripts/markets/loc_prep_start.sh            start the supervisor unless it is already running (safe hourly)
#   scripts/markets/loc_prep_start.sh --status   print pid, heartbeat, last log lines
#   touch work/loc_prep/restart                 reload the code after the current batch
#   scripts/markets/loc_prep_start.sh --stop     stop supervisor and chain (whole process group)
#
# Files (work/loc_prep/): supervisor.pid (pid = process group id), supervisor.lock (flock while it runs),
# heartbeat (JSON from loc_prep.py, every 60 s), supervisor.log, chain.log, chain.out, steps.tsv.
# LOC_PREP_ARGS (e.g. "--no-images") is passed to loc_prep.py.
cd "$(dirname "$0")/../.." || exit 1
ROOT=$(pwd); W=$ROOT/work/loc_prep; mkdir -p "$W"
# one LoC limiter file for every process on this machine (scripts/loc_rate.py); the readers' checkout uses this one
export LOC_RATE_FILE=${LOC_RATE_FILE:-/home/user/ns-main/work/loc-rate.json}
PIDF=$W/supervisor.pid; LOCK=$W/supervisor.lock

running() { [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }

case "$1" in
  --supervise)
    exec 9>"$LOCK"
    flock -n 9 || { echo "$(date '+%F %T') another supervisor holds the lock" >> "$W/supervisor.log"; exit 0; }
    echo $$ > "$PIDF"
    trap 'trap "" TERM INT; echo "$(date "+%F %T") supervisor stopping" >> "$W/supervisor.log"; kill -TERM 0; exit 0' TERM INT
    back=30
    while true; do
      echo "$(date '+%F %T') starting loc_prep.py $LOC_PREP_ARGS" >> "$W/supervisor.log"
      t0=$(date +%s)
      nice -n 19 python3 -I scripts/markets/loc_prep.py $LOC_PREP_ARGS >> "$W/chain.out" 2>&1 &
      wait $!; rc=$?
      el=$(( $(date +%s) - t0 ))
      [ $el -gt 600 ] && back=30
      echo "$(date '+%F %T') loc_prep.py exited $rc after ${el}s; restarting in ${back}s" >> "$W/supervisor.log"
      sleep $back & wait $!
      back=$(( back * 2 )); [ $back -gt 600 ] && back=600
    done ;;
  --stop)
    if running; then kill -TERM -- "-$(cat "$PIDF")"; echo "stopped process group $(cat "$PIDF")"; rm -f "$PIDF"
    else echo "not running"; fi ;;
  --status)
    running && echo "running: supervisor pid/pgid $(cat "$PIDF")" || echo "not running"
    cat "$W/heartbeat" 2>/dev/null; tail -5 "$W/chain.log" 2>/dev/null ;;
  *)
    if running; then echo "already running (pgid $(cat "$PIDF"))"; exit 0; fi
    setsid nohup "$0" --supervise < /dev/null >> "$W/supervisor.log" 2>&1 &
    sleep 2
    running && echo "started (pgid $(cat "$PIDF")); heartbeat $W/heartbeat" || { echo "failed to start; see $W/supervisor.log"; exit 1; } ;;
esac
