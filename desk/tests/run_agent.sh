#!/usr/bin/env bash
# One real agent against a local desk: `claude -p` gets only the one-line join (the desk URL), and may use curl,
# mkdir, sleep, Read and Write. No real queue, no loc.gov (fixture queue copy and pre-fetched fixture images).
#   desk/tests/run_agent.sh TMPDIR [N_ISSUES]
# Writes TMPDIR/agent.jsonl (stream-json) and prints desk/tests/agent_stats.py's summary.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
TMP="$(realpath -m "$1")"; N="${2:-2}"
python3 "$HERE/setup_fixture_queue.py" "$TMP" --ids ML_sn82016419_18810527e1 ML_sn85038088_18820622e1 \
  ML_sn84022835_18840517e1 >/dev/null
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
eval "$(python3 -c "import json;[print(f'export {k}={v}') for k,v in json.load(open('$TMP/env.json'))['env'].items()]")"
PORT=$PORT DESK_PUBLIC=0 DESK_BATCH=3 DESK_LOW_WATER=1 python3 "$ROOT/desk/server.py" > "$TMP/server.log" 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null || true' EXIT
for i in $(seq 50); do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 0.2; done
mkdir -p "$TMP/agent-cwd"; cd "$TMP/agent-cwd"
PROMPT="Read http://127.0.0.1:$PORT/join (curl it) and follow it. My name is Desk Tester. Do $N issues, then stop."
echo "PROMPT: $PROMPT"
claude -p "$PROMPT" --output-format stream-json --verbose --max-turns 80 \
  --allowedTools "Bash(curl:*)" "Bash(mkdir:*)" "Bash(sleep:*)" "Read" "Write" > "$TMP/agent.jsonl" 2> "$TMP/agent.err" || true
sleep 15   # let the desk record the last submit
curl -s "http://127.0.0.1:$PORT/status" > "$TMP/status.json"
python3 "$HERE/agent_stats.py" "$TMP/agent.jsonl"
