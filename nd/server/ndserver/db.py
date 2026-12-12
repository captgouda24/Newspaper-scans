"""SQLite state: workers, chains, tasks, stretches, submissions. Plain sqlite3, WAL, no ORM."""
import csv
import hashlib
import json
import random
import secrets
import sqlite3
import time
from collections import defaultdict
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS workers (
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, token_hash TEXT UNIQUE NOT NULL,
  created_at REAL NOT NULL, revoked_at REAL, last_seen REAL, version TEXT, gpu TEXT, vram_gb REAL);
CREATE TABLE IF NOT EXISTS chains (
  id INTEGER PRIMARY KEY, edition_date TEXT NOT NULL, loc_id TEXT NOT NULL, state_hint TEXT,
  n_tasks INTEGER NOT NULL, next_index INTEGER NOT NULL DEFAULT 0, carry_town TEXT, carry_city TEXT);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, task_id TEXT UNIQUE NOT NULL, chain_id INTEGER NOT NULL REFERENCES chains(id),
  idx INTEGER NOT NULL, first_image INTEGER NOT NULL, last_image INTEGER NOT NULL);
-- status: queued | leased | done | parked. kind: main | verify.
CREATE TABLE IF NOT EXISTS stretches (
  id INTEGER PRIMARY KEY, chain_id INTEGER NOT NULL REFERENCES chains(id), start_idx INTEGER NOT NULL,
  end_idx INTEGER NOT NULL, kind TEXT NOT NULL DEFAULT 'main', verify_of INTEGER, exclude_worker INTEGER,
  status TEXT NOT NULL DEFAULT 'queued', worker_id INTEGER, lease_until REAL, claimed_at REAL,
  attempts INTEGER NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0, carry_town TEXT, carry_city TEXT,
  tasks_done INTEGER NOT NULL DEFAULT 0, note TEXT, last_error TEXT);
CREATE INDEX IF NOT EXISTS stretches_chain ON stretches(chain_id, start_idx);
CREATE INDEX IF NOT EXISTS stretches_status ON stretches(status);
CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY, stretch_id INTEGER NOT NULL, attempt INTEGER NOT NULL, worker_id INTEGER NOT NULL,
  submitted_at REAL NOT NULL, path TEXT NOT NULL, summary TEXT, rows INTEGER, hard_errors INTEGER,
  review_lines INTEGER, seconds REAL, agreement REAL);
CREATE TABLE IF NOT EXISTS task_results (
  submission_id INTEGER NOT NULL, task_id TEXT NOT NULL, rows INTEGER, hard_errors INTEGER, review_lines INTEGER,
  sec REAL);
CREATE TABLE IF NOT EXISTS checks (
  item TEXT NOT NULL, reviewer TEXT NOT NULL, answer TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (item, reviewer));
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, at REAL NOT NULL, stretch_id INTEGER, worker_id INTEGER, kind TEXT, detail TEXT);
"""


def now() -> float:
    return time.time()


def connect() -> sqlite3.Connection:
    d = config.data_dir()
    d.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(d / "nd.sqlite3", isolation_level=None, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    if "correction" not in {r[1] for r in con.execute("PRAGMA table_info(checks)")}:   # added after the first version
        con.execute("ALTER TABLE checks ADD COLUMN correction TEXT")
    return con


@contextmanager
def tx(con: sqlite3.Connection):
    """A write transaction that takes the lock up front, so claim decisions cannot race."""
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def log(con, kind, stretch_id=None, worker_id=None, detail=""):
    con.execute("INSERT INTO events(at, stretch_id, worker_id, kind, detail) VALUES (?,?,?,?,?)",
                (now(), stretch_id, worker_id, kind, detail))


# ---------------------------------------------------------------- workers

def add_worker(con, name: str) -> str:
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO workers(name, token_hash, created_at) VALUES (?,?,?)", (name, hash_token(token), now()))
    return token


def revoke_worker(con, name: str) -> bool:
    with tx(con):
        w = con.execute("SELECT id FROM workers WHERE name=? AND revoked_at IS NULL", (name,)).fetchone()
        if not w:
            return False
        con.execute("UPDATE workers SET revoked_at=? WHERE id=?", (now(), w["id"]))
        # Its leases go straight back to the queue.
        con.execute("UPDATE stretches SET status='queued', worker_id=NULL, lease_until=NULL "
                    "WHERE status='leased' AND worker_id=?", (w["id"],))
        log(con, "revoke", worker_id=w["id"])
    return True


def worker_by_token(con, token: str):
    if not token:
        return None
    return con.execute("SELECT * FROM workers WHERE token_hash=? AND revoked_at IS NULL",
                       (hash_token(token),)).fetchone()


def touch_worker(con, worker_id, version=None, gpu=None, vram_gb=None):
    con.execute("UPDATE workers SET last_seen=?, version=COALESCE(?, version), gpu=COALESCE(?, gpu), "
                "vram_gb=COALESCE(?, vram_gb) WHERE id=?", (now(), version, gpu, vram_gb, worker_id))


# ---------------------------------------------------------------- tasks and chains

def build_chains(tasks_csv: str, editions: set[str]):
    """Return [(edition, loc_id, state_hint, [(task_id, first_image, last_image), ...]), ...].

    Rows of type dun_refbook_pages for the given editions; replicate tasks (params.replicate_of set) are skipped
    because they repeat images of another task. Tasks are grouped by loc_id, sorted by first image and split where
    images stop being consecutive or state_hint changes."""
    by_loc = defaultdict(list)
    with open(tasks_csv, newline="") as f:
        for row in csv.DictReader(f):
            if row["type"] != "dun_refbook_pages":
                continue
            p = json.loads(row["params"])
            if p["edition_date"] not in editions or p.get("replicate_of"):
                continue
            imgs = [int(i) for i in p["images"]]
            by_loc[(p["edition_date"], p["loc_id"])].append((min(imgs), max(imgs), p.get("state_hint"), row["task_id"]))
    chains = []
    for (edition, loc), ts in sorted(by_loc.items()):
        ts.sort()
        cur = None
        for first, last, state, tid in ts:
            if cur and (first != cur[3][-1][2] + 1 or state != cur[2]):
                chains.append(cur)
                cur = None
            if cur is None:
                cur = (edition, loc, state, [])
            cur[3].append((tid, first, last))
        if cur:
            chains.append(cur)
    return chains


def load_tasks(con, tasks_csv: str, editions: set[str], stretch_tasks: int) -> dict:
    """Add chains and their stretches. An edition that already has tasks loaded is skipped as a whole."""
    loaded = {r[0] for r in con.execute("SELECT DISTINCT edition_date FROM chains")}
    skip = editions & loaded
    chains = build_chains(tasks_csv, editions - skip)
    n_tasks = n_stretches = 0
    with tx(con):
        for edition, loc, state, tasks in chains:
            cid = con.execute("INSERT INTO chains(edition_date, loc_id, state_hint, n_tasks) VALUES (?,?,?,?)",
                              (edition, loc, state, len(tasks))).lastrowid
            for i, (tid, first, last) in enumerate(tasks):
                con.execute("INSERT INTO tasks(task_id, chain_id, idx, first_image, last_image) VALUES (?,?,?,?,?)",
                            (tid, cid, i, first, last))
            for s in range(0, len(tasks), stretch_tasks):
                con.execute("INSERT INTO stretches(chain_id, start_idx, end_idx) VALUES (?,?,?)",
                            (cid, s, min(s + stretch_tasks, len(tasks))))
                n_stretches += 1
            n_tasks += len(tasks)
    return {"chains": len(chains), "tasks": n_tasks, "stretches": n_stretches, "skipped_editions": sorted(skip)}


def stretch_tasks_list(con, stretch) -> list:
    return con.execute("SELECT * FROM tasks WHERE chain_id=? AND idx>=? AND idx<? ORDER BY idx",
                       (stretch["chain_id"], stretch["start_idx"], stretch["end_idx"])).fetchall()


# ---------------------------------------------------------------- queue

def _version_tuple(v: str):
    try:
        return tuple(int(x) for x in str(v).split("+")[0].split("-")[0].split("."))
    except ValueError:
        return (0,)


def version_ok(v) -> bool:
    return _version_tuple(v or "0") >= _version_tuple(config.worker_version_min())


def _claim_payload(con, s) -> dict:
    ch = con.execute("SELECT * FROM chains WHERE id=?", (s["chain_id"],)).fetchone()
    ts = stretch_tasks_list(con, s)
    return {"stretch_id": s["id"], "loc_id": ch["loc_id"], "edition_date": ch["edition_date"],
            "state_hint": ch["state_hint"], "first_image": ts[0]["first_image"], "last_image": ts[-1]["last_image"],
            "per_task": config.PER_TASK, "carry_town": s["carry_town"], "carry_city": s["carry_city"],
            "lease_seconds": config.lease_seconds()}


AVAILABLE = "(s.status='queued' OR (s.status='leased' AND s.lease_until < :now))"


def claim(con, worker_id: int) -> dict:
    t = now()
    lease = t + config.lease_seconds()
    with tx(con):
        # 1. The worker still holds a stretch: give it back (and renew).
        s = con.execute("SELECT * FROM stretches WHERE status='leased' AND worker_id=? ORDER BY id LIMIT 1",
                        (worker_id,)).fetchone()
        if s:
            con.execute("UPDATE stretches SET lease_until=? WHERE id=?", (lease, s["id"]))
            return _claim_payload(con, s)
        # 2. Verification stretches, never to the worker who did the original.
        s = con.execute(f"SELECT s.* FROM stretches s WHERE s.kind='verify' AND {AVAILABLE} "
                        "AND s.exclude_worker != :w ORDER BY s.id LIMIT 1", {"now": t, "w": worker_id}).fetchone()
        if s is None:
            # 3. The next stretch of a chain (only the one at the chain's position can be out).
            s = con.execute(f"SELECT s.* FROM stretches s JOIN chains c ON c.id=s.chain_id WHERE s.kind='main' "
                            f"AND {AVAILABLE} AND s.start_idx=c.next_index ORDER BY c.id LIMIT 1",
                            {"now": t}).fetchone()
            if s is None:
                return {"wait_seconds": config.WAIT_SECONDS, "reason": "no work available right now"}
            ch = con.execute("SELECT carry_town, carry_city FROM chains WHERE id=?", (s["chain_id"],)).fetchone()
            con.execute("UPDATE stretches SET carry_town=?, carry_city=? WHERE id=?",
                        (ch["carry_town"], ch["carry_city"], s["id"]))
        if s["status"] == "leased":
            log(con, "expired", s["id"], s["worker_id"])
        con.execute("UPDATE stretches SET status='leased', worker_id=?, lease_until=?, claimed_at=?, "
                    "attempts=attempts+1, tasks_done=0, note=NULL WHERE id=?", (worker_id, lease, t, s["id"]))
        log(con, "claim", s["id"], worker_id)
        return _claim_payload(con, con.execute("SELECT * FROM stretches WHERE id=?", (s["id"],)).fetchone())


def holds(con, stretch_id: int, worker_id: int):
    """The stretch if this worker holds its lease (an expired lease nobody else took still counts)."""
    return con.execute("SELECT * FROM stretches WHERE id=? AND status='leased' AND worker_id=?",
                       (stretch_id, worker_id)).fetchone()


def heartbeat(con, stretch_id: int, worker_id: int, tasks_done=None, note=None) -> bool:
    """Extend the lease. Returns False if the worker no longer holds the stretch (it should cancel)."""
    with tx(con):
        if not holds(con, stretch_id, worker_id):
            return False
        con.execute("UPDATE stretches SET lease_until=?, tasks_done=COALESCE(?, tasks_done), note=COALESCE(?, note) "
                    "WHERE id=?", (now() + config.lease_seconds(), tasks_done, note, stretch_id))
    return True


def fail(con, stretch_id: int, worker_id: int, reason: str) -> None:
    with tx(con):
        s = holds(con, stretch_id, worker_id)
        if not s:
            return
        failures = s["failures"] + 1
        status = "parked" if failures >= config.MAX_FAILURES else "queued"
        con.execute("UPDATE stretches SET status=?, failures=?, worker_id=NULL, lease_until=NULL, last_error=? "
                    "WHERE id=?", (status, failures, (reason or "")[:2000], stretch_id))
        log(con, "fail" if status == "queued" else "parked", stretch_id, worker_id, reason)


def requeue(con, stretch_id: int) -> bool:
    with tx(con):
        s = con.execute("SELECT * FROM stretches WHERE id=?", (stretch_id,)).fetchone()
        if not s or s["status"] == "done":
            return False
        con.execute("UPDATE stretches SET status='queued', worker_id=NULL, lease_until=NULL, failures=0 WHERE id=?",
                    (stretch_id,))
        log(con, "requeue", stretch_id)
    return True


def accept_submission(con, stretch, worker_id, attempt, path, summary, task_counts, agreement) -> int:
    """Record a submission inside an open transaction, advance the chain (main) and maybe queue a verification.

    task_counts: {task_id: rows counted from rows.csv}."""
    per_task = {t.get("task"): t for t in summary.get("tasks", []) if isinstance(t, dict)}
    rows = sum(task_counts.values())
    hard = sum(int(per_task.get(t, {}).get("hard_errors") or 0) for t in task_counts)
    review = sum(int(per_task.get(t, {}).get("review_lines") or 0) for t in task_counts)
    sid = con.execute("INSERT INTO submissions(stretch_id, attempt, worker_id, submitted_at, path, summary, rows, "
                      "hard_errors, review_lines, seconds, agreement) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (stretch["id"], attempt, worker_id, now(), path, json.dumps(summary), rows, hard, review,
                       summary.get("seconds"), agreement)).lastrowid
    for t, n in task_counts.items():
        pt = per_task.get(t, {})
        con.execute("INSERT INTO task_results VALUES (?,?,?,?,?,?)",
                    (sid, t, n, pt.get("hard_errors"), pt.get("review_lines"), pt.get("sec")))
    con.execute("UPDATE stretches SET status='done', lease_until=NULL, tasks_done=? WHERE id=?",
                (len(task_counts), stretch["id"]))
    if stretch["kind"] == "main":
        con.execute("UPDATE chains SET next_index=?, carry_town=?, carry_city=? WHERE id=?",
                    (stretch["end_idx"], summary.get("carry_town"), summary.get("carry_city"), stretch["chain_id"]))
        if random.random() < config.verify_rate():
            con.execute("INSERT INTO stretches(chain_id, start_idx, end_idx, kind, verify_of, exclude_worker, "
                        "carry_town, carry_city) VALUES (?,?,?,'verify',?,?,?,?)",
                        (stretch["chain_id"], stretch["start_idx"], stretch["end_idx"], stretch["id"], worker_id,
                         stretch["carry_town"], stretch["carry_city"]))
    log(con, "submit", stretch["id"], worker_id, f"rows={rows}")
    return sid


def accepted_submission(con, stretch_id: int):
    return con.execute("SELECT * FROM submissions WHERE stretch_id=? ORDER BY id DESC LIMIT 1",
                       (stretch_id,)).fetchone()
