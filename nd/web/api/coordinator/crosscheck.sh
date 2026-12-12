#!/usr/bin/env bash
# Cross-check the Bun coordinator against the Python one on the same database file and data folder.
#   1. Python creates the database (admin CLI: load-tasks, add-worker); the Bun server (server.ts, ND_COORDINATOR=1)
#      then serves claim -> heartbeat -> submit with that token; Python reads the result back and exports it.
#   2. Bun creates the database (admin_cli.ts); the Python server (uvicorn) serves the first stretch, the Bun server the
#      second, on the same file; both exports are compared.
# Requests are made with the worker's own client code (nd_worker.Api and nd_worker.multipart).
# Needs /tmp/qs/tasks/tasks.csv and /tmp/sm/e2e (the ten finished Kansas tasks). Everything runs in a temporary folder;
# tokens are kept in shell variables and never printed.
#   bash nd/web/api/coordinator/crosscheck.sh [port-base]       (default 3910: uses 3910 and 3911)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
SERVER="$ROOT/nd/server"; WEB="$ROOT/nd/web"; WORKER="$ROOT/nd/worker"
PORT_BUN=${1:-3910}; PORT_PY=$((PORT_BUN + 1))
TMP=$(mktemp -d /tmp/nd-crosscheck.XXXXXX)
PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null || true; done; rm -rf "$TMP"; }
trap cleanup EXIT

PY() { (cd "$SERVER" && PYTHONPATH="$SERVER" uv run --quiet --with-requirements requirements.txt python -W ignore "$@"); }
say() { printf '\n== %s\n' "$*"; }
wait_up() { for _ in $(seq 1 100); do curl -fs "http://127.0.0.1:$1/healthz" >/dev/null 2>&1 && return 0; sleep 0.2; done; echo "server on :$1 did not start"; exit 1; }

# The Kansas tasks only (one chain of ten tasks, two stretches of five), as conftest.kansas_csv builds it.
python3 -I - "$TMP/kansas.csv" <<'EOF'
import csv, sys
K = {f"Djan1910v167p1_{i:04d}" for i in range(331, 350, 2)}
with open("/tmp/qs/tasks/tasks.csv", newline="") as f, open(sys.argv[1], "w", newline="") as g:
    r = csv.DictReader(f); w = csv.DictWriter(g, r.fieldnames); w.writeheader()
    for row in r:
        if row["task_id"] in K: w.writerow(row)
EOF

# A worker run: claim, heartbeat, submit, for N stretches, with archives built from /tmp/sm/e2e.
cat > "$TMP/drive.py" <<'EOF'
import csv, io, json, sys, tarfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import nd_worker
server, token, n = sys.argv[2], sys.argv[3], int(sys.argv[4])
E2E = Path("/tmp/sm/e2e")
api = nd_worker.Api({"server": server, "token": token})
print("hello:", {k: v for k, v in api.json("GET", "/api/hello").items() if k != "worker"})
for _ in range(n):
    s = api.json("POST", "/api/claim", {"worker_version": nd_worker.VERSION, "gpu": "crosscheck", "vram_gb": 12})
    print("claim:", s)
    sid = s["stretch_id"]
    print("heartbeat:", api.json("POST", "/api/heartbeat", {"stretch_id": sid, "tasks_done": 1, "note": "task 2 of 5 running"}))
    names = [n for n, _ in nd_worker.task_names(s)]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for top in ("run_log.jsonl", "city_headings.json"): tf.add(E2E / top, arcname=top)
        for t in names:
            for f in ("rows.csv", "review.csv", "check_report.txt", "carry.json"): tf.add(E2E / t / f, arcname=f"{t}/{f}")
    carry = json.loads((E2E / names[-1] / "carry.json").read_text())
    tasks = [{"task": t, "rows": sum(1 for _ in csv.reader(open(E2E / t / "rows.csv", newline=""))) - 1,
              "hard_errors": 1, "review_lines": 10, "sec": 100.0} for t in names]
    summ = {"tasks": tasks, "carry_town": carry["carry_town"], "carry_city": carry["carry_city"],
            "worker_version": nd_worker.VERSION, "gpu": "crosscheck", "seconds": 500.0}
    body, ct = nd_worker.multipart({"summary": json.dumps(summ)}, {"results": (f"stretch-{sid}.tar.gz", buf.getvalue(), "application/gzip")})
    print("submit:", api.raw("POST", f"/api/submit/{sid}", body, {"Content-Type": ct}).decode())
print("claim:", api.json("POST", "/api/claim", {"worker_version": nd_worker.VERSION, "gpu": "crosscheck", "vram_gb": 12}))
EOF

# What the Python code sees in a data folder: queue state, submissions, and its own export.
cat > "$TMP/inspect.py" <<'EOF'
import csv, io, zipfile
from ndserver import db, export
con = db.connect()
print("chains:", [tuple(r) for r in con.execute("SELECT loc_id, n_tasks, next_index, carry_town IS NOT NULL FROM chains")])
print("stretches:", [tuple(r) for r in con.execute("SELECT id, kind, status, attempts, worker_id IS NULL FROM stretches ORDER BY id")])
print("submissions:", [tuple(r) for r in con.execute("SELECT stretch_id, attempt, path, rows, hard_errors, review_lines, seconds FROM submissions ORDER BY id")])
print("events:", [r[0] for r in con.execute("SELECT kind FROM events ORDER BY id")])
z = zipfile.ZipFile(io.BytesIO(b"".join(export.stream_zip())))
assert z.testzip() is None
man = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode())))
print("python export:", len(z.namelist()), "files;", len(man), "manifest rows; tasks", man[0]["task"], "..", man[-1]["task"])
EOF

schema() { python3 -I -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print('\n'.join(r[0] for r in c.execute(\"SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name\")))" "$1"; }

# ------------------------------------------------------------------ 1. Python creates, Bun serves
say "1. database made by Python, served by Bun"
export ND_DATA="$TMP/py"
PY -m ndserver.admin load-tasks "$TMP/kansas.csv" --editions 1910-01
TOKEN_A=$(PY -m ndserver.admin add-worker alice | tail -1)
echo "worker alice added by Python (token kept in a variable)"
ND_COORDINATOR=1 ND_DATA="$TMP/py" ND_ADMIN_TOKEN=xadmin PORT=$PORT_BUN bun run "$WEB/server.ts" > "$TMP/bun1.log" 2>&1 &
PIDS+=($!); wait_up "$PORT_BUN"
python3 -I "$TMP/drive.py" "$WORKER" "http://127.0.0.1:$PORT_BUN" "$TOKEN_A" 2
kill "${PIDS[-1]}"; wait "${PIDS[-1]}" 2>/dev/null || true
say "1. read back by Python"
PY "$TMP/inspect.py"
ls "$TMP/py/results/1/1" | head -3

# ------------------------------------------------------------------ 2. Bun creates, Python and Bun serve
say "2. database made by Bun, first stretch served by Python, second by Bun"
export ND_DATA="$TMP/bun"
(cd "$WEB" && bun run api/coordinator/admin_cli.ts load-tasks "$TMP/kansas.csv" --editions 1910-01)
TOKEN_B=$(cd "$WEB" && bun run api/coordinator/admin_cli.ts add-worker bob | tail -1)
echo "worker bob added by Bun (token kept in a variable)"
(cd "$SERVER" && ND_DATA="$TMP/bun" uv run --quiet --with-requirements requirements.txt uvicorn ndserver.api:app --port "$PORT_PY" --log-level warning) > "$TMP/py.log" 2>&1 &
PIDS+=($!); wait_up "$PORT_PY"
python3 -I "$TMP/drive.py" "$WORKER" "http://127.0.0.1:$PORT_PY" "$TOKEN_B" 1 | grep -v '^claim: {.wait'
kill "${PIDS[-1]}"; wait "${PIDS[-1]}" 2>/dev/null || true
ND_COORDINATOR=1 ND_DATA="$TMP/bun" ND_ADMIN_TOKEN=xadmin PORT=$PORT_BUN bun run "$WEB/server.ts" > "$TMP/bun2.log" 2>&1 &
PIDS+=($!); wait_up "$PORT_BUN"
python3 -I "$TMP/drive.py" "$WORKER" "http://127.0.0.1:$PORT_BUN" "$TOKEN_B" 1
curl -fs -H "Authorization: Bearer xadmin" "http://127.0.0.1:$PORT_BUN/admin/export.zip" -o "$TMP/bun-export.zip"
kill "${PIDS[-1]}"; wait "${PIDS[-1]}" 2>/dev/null || true
say "2. read back by Python"
PY "$TMP/inspect.py"
PY -m ndserver.admin status
python3 -I - "$TMP/bun-export.zip" <<'EOF'
import csv, io, sys, zipfile
from pathlib import Path
z = zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None
man = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode())))
names = [n for n in z.namelist() if n != "manifest.csv"]
same = all(z.read(f"{t['task']}/rows.csv") == (Path("/tmp/sm/e2e") / t["task"] / "rows.csv").read_bytes() for t in man)
print("bun export:", len(z.namelist()), "files;", len(man), "manifest rows; workers", sorted({m["worker"] for m in man}),
      "; rows.csv identical to the sources:", same)
EOF
say "export layouts (Python vs Bun) on the same database"
(cd "$SERVER" && ND_DATA="$TMP/bun" uv run --quiet --with-requirements requirements.txt python -W ignore -c "
import sys; from ndserver import export; sys.stdout.buffer.write(b''.join(export.stream_zip()))") > "$TMP/py-export.zip"
python3 -I - "$TMP/py-export.zip" "$TMP/bun-export.zip" <<'EOF'
import sys, zipfile
a, b = (zipfile.ZipFile(p) for p in sys.argv[1:])
print("same names in the same order:", a.namelist() == b.namelist(), f"({len(a.namelist())} entries)")
print("same contents:", all(a.read(n) == b.read(n) for n in a.namelist()))
print("same entry flags/versions/attrs:", [(i.flag_bits, i.create_version, i.extract_version, i.external_attr, i.date_time if i.filename != "manifest.csv" else None) for i in a.infolist()]
      == [(i.flag_bits, i.create_version, i.extract_version, i.external_attr, i.date_time if i.filename != "manifest.csv" else None) for i in b.infolist()])
EOF

say "schema: Python-made and Bun-made files"
if diff <(schema "$TMP/py/nd.sqlite3") <(schema "$TMP/bun/nd.sqlite3") >/dev/null; then echo "sqlite_master identical ($(schema "$TMP/bun/nd.sqlite3" | grep -c '^CREATE') CREATE statements)"; else echo "SCHEMA DIFFERS"; diff <(schema "$TMP/py/nd.sqlite3") <(schema "$TMP/bun/nd.sqlite3"); exit 1; fi
python3 -I -c "import sqlite3,sys; print('journal_mode:', [sqlite3.connect(p).execute('PRAGMA journal_mode').fetchone()[0] for p in sys.argv[1:]])" "$TMP/py/nd.sqlite3" "$TMP/bun/nd.sqlite3"
grep -i "error" "$TMP"/bun*.log "$TMP/py.log" || echo "no errors in the server logs"
say "crosscheck passed"
