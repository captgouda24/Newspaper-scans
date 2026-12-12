// SQLite state: workers, chains, tasks, stretches, submissions. A port of nd/server/ndserver/db.py: the same schema
// text (so sqlite_master is identical whichever side created the file), WAL, BEGIN IMMEDIATE around every write that
// Python wraps in tx(). bun:sqlite calls are synchronous, so a transaction never spans an await.
import { Database } from "bun:sqlite";
import { createHash, randomBytes } from "node:crypto";
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import * as config from "./config";
import { csvDicts, isDict, pyInt, pyJsonDumps, pyStr, truthy } from "./py";

export const SCHEMA = `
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
`;

export type Row = Record<string, any>;
export const now = () => Date.now() / 1000;

// One connection per database file for the life of the process (Python opens one per request; see the report).
const cons = new Map<string, Database>();

export function connect(): Database {
  const d = config.dataDir();
  mkdirSync(d, { recursive: true });
  const path = join(d, "nd.sqlite3");
  const have = cons.get(path);
  if (have) return have;
  const con = new Database(path, { create: true, readwrite: true });
  con.exec("PRAGMA journal_mode=WAL");
  con.exec("PRAGMA busy_timeout=30000");
  con.exec("PRAGMA foreign_keys=ON");
  con.exec(SCHEMA);
  const cols = (con.query("PRAGMA table_info(checks)").all() as Row[]).map((r) => r.name);
  if (!cols.includes("correction")) con.exec("ALTER TABLE checks ADD COLUMN correction TEXT");   // added after the first version
  cons.set(path, con);
  return con;
}

/** Close every cached connection (tests, and the CLI before it exits). */
export function closeAll() {
  for (const c of cons.values()) c.close();
  cons.clear();
}

/** A write transaction that takes the lock up front, so claim decisions cannot race. */
export function tx<T>(con: Database, fn: () => T): T {
  con.exec("BEGIN IMMEDIATE");
  try {
    const r = fn();
    con.exec("COMMIT");
    return r;
  } catch (e) {
    con.exec("ROLLBACK");
    throw e;
  }
}

// Values bound like Python's sqlite3 would: bool as int, whole numbers past 2^53 as bigint; containers refused.
function bindable(v: unknown): any {
  if (v === undefined) return null;
  if (typeof v === "boolean") return v ? 1 : 0;
  if (typeof v === "object" && v !== null && !(v instanceof Uint8Array)) throw new Error("Error binding parameter: type not supported");
  return v;
}
export const run = (con: Database, sql: string, ...args: unknown[]) => con.query(sql).run(...(args.map(bindable) as any[]));
export const get = (con: Database, sql: string, ...args: unknown[]) => con.query(sql).get(...(args.map(bindable) as any[])) as Row | null;
export const all = (con: Database, sql: string, ...args: unknown[]) => con.query(sql).all(...(args.map(bindable) as any[])) as Row[];

export const hashToken = (token: string) => createHash("sha256").update(token, "utf8").digest("hex");

export function log(con: Database, kind: string, stretchId: unknown = null, workerId: unknown = null, detail: unknown = "") {
  run(con, "INSERT INTO events(at, stretch_id, worker_id, kind, detail) VALUES (?,?,?,?,?)", now(), stretchId, workerId, kind, detail);
}

// ---------------------------------------------------------------- workers

/** secrets.token_urlsafe(32) */
export const newToken = () => randomBytes(32).toString("base64url");

export function addWorker(con: Database, name: string): string {
  const token = newToken();
  run(con, "INSERT INTO workers(name, token_hash, created_at) VALUES (?,?,?)", name, hashToken(token), now());
  return token;
}

export function revokeWorker(con: Database, name: string): boolean {
  return tx(con, () => {
    const w = get(con, "SELECT id FROM workers WHERE name=? AND revoked_at IS NULL", name);
    if (!w) return false;
    run(con, "UPDATE workers SET revoked_at=? WHERE id=?", now(), w.id);
    // Its leases go straight back to the queue.
    run(con, "UPDATE stretches SET status='queued', worker_id=NULL, lease_until=NULL WHERE status='leased' AND worker_id=?", w.id);
    log(con, "revoke", null, w.id);
    return true;
  });
}

export function workerByToken(con: Database, token: string): Row | null {
  if (!token) return null;
  return get(con, "SELECT * FROM workers WHERE token_hash=? AND revoked_at IS NULL", hashToken(token));
}

export function touchWorker(con: Database, workerId: number, version: string | null = null, gpu: string | null = null,
                            vramGb: number | null = null) {
  run(con, "UPDATE workers SET last_seen=?, version=COALESCE(?, version), gpu=COALESCE(?, gpu), " +
           "vram_gb=COALESCE(?, vram_gb) WHERE id=?", now(), version, gpu, vramGb, workerId);
}

// ---------------------------------------------------------------- tasks and chains

type ChainSpec = [edition: string, loc: string, state: string | null, tasks: [string, number, number][]];

// Python's sort order for the tuples build_chains sorts (None before any str only where Python would raise).
function cmp(a: unknown, b: unknown): number {
  if (a === b) return 0;
  if (a === null) return -1;
  if (b === null) return 1;
  return (a as any) < (b as any) ? -1 : 1;
}
const cmpTuple = (a: unknown[], b: unknown[]) => {
  for (let i = 0; i < Math.min(a.length, b.length); i++) { const c = cmp(a[i], b[i]); if (c) return c; }
  return a.length - b.length;
};

/** Rows of type dun_refbook_pages for the given editions, grouped into chains (see db.py build_chains). */
export function buildChains(tasksCsv: string, editions: Set<string>): ChainSpec[] {
  const byLoc = new Map<string, { key: [string, string]; ts: [number, number, string | null, string][] }>();
  for (const row of csvDicts(readFileSync(tasksCsv, "utf8"))) {
    if (!("type" in row)) throw new Error("KeyError: 'type'");
    if (row.type !== "dun_refbook_pages") continue;
    const p = JSON.parse(row.params as string);
    if (!("edition_date" in p)) throw new Error("KeyError: 'edition_date'");
    if (!editions.has(p.edition_date) || truthy(p.replicate_of)) continue;
    const imgs = (p.images as unknown[]).map(pyInt);
    const k = JSON.stringify([p.edition_date, p.loc_id]);
    if (!byLoc.has(k)) byLoc.set(k, { key: [p.edition_date, p.loc_id], ts: [] });
    byLoc.get(k)!.ts.push([Math.min(...imgs), Math.max(...imgs), p.state_hint ?? null, row.task_id as string]);
  }
  const chains: ChainSpec[] = [];
  for (const { key: [edition, loc], ts } of [...byLoc.values()].sort((a, b) => cmpTuple(a.key, b.key))) {
    ts.sort(cmpTuple);
    let cur: ChainSpec | null = null;
    for (const [first, last, state, tid] of ts) {
      if (cur && (first !== cur[3][cur[3].length - 1][2] + 1 || state !== cur[2])) { chains.push(cur); cur = null; }
      if (cur === null) cur = [edition, loc, state, []];
      cur[3].push([tid, first, last]);
    }
    if (cur) chains.push(cur);
  }
  return chains;
}

/** Add chains and their stretches. An edition that already has tasks loaded is skipped as a whole. */
export function loadTasks(con: Database, tasksCsv: string, editions: Set<string>, stretchTasks: number) {
  const loaded = new Set(all(con, "SELECT DISTINCT edition_date FROM chains").map((r) => r.edition_date));
  const skip = [...editions].filter((e) => loaded.has(e));
  const chains = buildChains(tasksCsv, new Set([...editions].filter((e) => !loaded.has(e))));
  let nTasks = 0, nStretches = 0;
  tx(con, () => {
    for (const [edition, loc, state, tasks] of chains) {
      const cid = run(con, "INSERT INTO chains(edition_date, loc_id, state_hint, n_tasks) VALUES (?,?,?,?)",
                      edition, loc, state, tasks.length).lastInsertRowid;
      tasks.forEach(([tid, first, last], i) =>
        run(con, "INSERT INTO tasks(task_id, chain_id, idx, first_image, last_image) VALUES (?,?,?,?,?)", tid, cid, i, first, last));
      for (let s = 0; s < tasks.length; s += stretchTasks) {
        run(con, "INSERT INTO stretches(chain_id, start_idx, end_idx) VALUES (?,?,?)", cid, s, Math.min(s + stretchTasks, tasks.length));
        nStretches++;
      }
      nTasks += tasks.length;
    }
  });
  return { chains: chains.length, tasks: nTasks, stretches: nStretches, skipped_editions: skip.sort() };
}

export const stretchTasksList = (con: Database, s: Row) =>
  all(con, "SELECT * FROM tasks WHERE chain_id=? AND idx>=? AND idx<? ORDER BY idx", s.chain_id, s.start_idx, s.end_idx);

// ---------------------------------------------------------------- queue

/** db.py _version_tuple: "0.3.6+x" -> [0, 3, 6]; anything unparsable -> [0]. */
export function versionTuple(v: unknown): number[] {
  const parts = pyStr(v).split("+")[0].split("-")[0].split(".");
  const out: number[] = [];
  for (const p of parts) {
    try { out.push(pyInt(p)); } catch { return [0]; }
  }
  return out;
}

const cmpVersion = (a: number[], b: number[]) => {
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  return a.length - b.length;
};

export const versionOk = (v: unknown) => cmpVersion(versionTuple(truthy(v) ? v : "0"), versionTuple(config.workerVersionMin())) >= 0;

function claimPayload(con: Database, s: Row) {
  const ch = get(con, "SELECT * FROM chains WHERE id=?", s.chain_id)!;
  const ts = stretchTasksList(con, s);
  return {
    stretch_id: s.id, loc_id: ch.loc_id, edition_date: ch.edition_date, state_hint: ch.state_hint,
    first_image: ts[0].first_image, last_image: ts[ts.length - 1].last_image, per_task: config.PER_TASK,
    carry_town: s.carry_town, carry_city: s.carry_city, lease_seconds: config.leaseSeconds(),
  };
}

const AVAILABLE = "(s.status='queued' OR (s.status='leased' AND s.lease_until < $now))";

export function claim(con: Database, workerId: number): object {
  const t = now();
  const lease = t + config.leaseSeconds();
  return tx(con, () => {
    // 1. The worker still holds a stretch: give it back (and renew).
    let s = get(con, "SELECT * FROM stretches WHERE status='leased' AND worker_id=? ORDER BY id LIMIT 1", workerId);
    if (s) {
      run(con, "UPDATE stretches SET lease_until=? WHERE id=?", lease, s.id);
      return claimPayload(con, s);
    }
    // 2. Verification stretches, never to the worker who did the original.
    s = con.query(`SELECT s.* FROM stretches s WHERE s.kind='verify' AND ${AVAILABLE} AND s.exclude_worker != $w ORDER BY s.id LIMIT 1`)
      .get({ $now: t, $w: workerId }) as Row | null;
    // 3. A finished stretch queued to be read again (reread): it keeps the town/city it was first given, and the chain
    //    is not looked at. (Scanning submissions, which is small next to the stretches, finds them without an index.)
    if (s === null)
      s = con.query(`SELECT s.* FROM submissions sub JOIN stretches s ON s.id=sub.stretch_id WHERE s.kind='main' AND ${AVAILABLE} ` +
                    "ORDER BY s.id LIMIT 1").get({ $now: t }) as Row | null;
    if (s === null) {
      // 4. The next stretch of a chain (only the one at the chain's position can be out).
      s = con.query(`SELECT s.* FROM stretches s JOIN chains c ON c.id=s.chain_id WHERE s.kind='main' AND ${AVAILABLE} ` +
                    "AND s.start_idx=c.next_index ORDER BY c.id LIMIT 1").get({ $now: t }) as Row | null;
      if (s === null) return { wait_seconds: config.WAIT_SECONDS, reason: "no work available right now" };
      const ch = get(con, "SELECT carry_town, carry_city FROM chains WHERE id=?", s.chain_id)!;
      run(con, "UPDATE stretches SET carry_town=?, carry_city=? WHERE id=?", ch.carry_town, ch.carry_city, s.id);
    }
    if (s.status === "leased") log(con, "expired", s.id, s.worker_id);
    run(con, "UPDATE stretches SET status='leased', worker_id=?, lease_until=?, claimed_at=?, " +
             "attempts=attempts+1, tasks_done=0, note=NULL WHERE id=?", workerId, lease, t, s.id);
    log(con, "claim", s.id, workerId);
    return claimPayload(con, get(con, "SELECT * FROM stretches WHERE id=?", s.id)!);
  });
}

/** The stretch if this worker holds its lease (an expired lease nobody else took still counts). */
export const holds = (con: Database, stretchId: number | bigint, workerId: number) =>
  get(con, "SELECT * FROM stretches WHERE id=? AND status='leased' AND worker_id=?", stretchId, workerId);

/** Extend the lease. Returns false if the worker no longer holds the stretch (it should cancel). */
export function heartbeat(con: Database, stretchId: number | bigint, workerId: number, tasksDone: number | null = null,
                          note: string | null = null): boolean {
  return tx(con, () => {
    if (!holds(con, stretchId, workerId)) return false;
    run(con, "UPDATE stretches SET lease_until=?, tasks_done=COALESCE(?, tasks_done), note=COALESCE(?, note) WHERE id=?",
        now() + config.leaseSeconds(), tasksDone, note, stretchId);
    return true;
  });
}

export function fail(con: Database, stretchId: number | bigint, workerId: number, reason: string) {
  tx(con, () => {
    const s = holds(con, stretchId, workerId);
    if (!s) return;
    const failures = s.failures + 1;
    const status = failures >= config.MAX_FAILURES ? "parked" : "queued";
    run(con, "UPDATE stretches SET status=?, failures=?, worker_id=NULL, lease_until=NULL, last_error=? WHERE id=?",
        status, failures, [...(reason || "")].slice(0, 2000).join(""), stretchId);
    log(con, status === "queued" ? "fail" : "parked", stretchId, workerId, reason);
  });
}

export function requeue(con: Database, stretchId: number | bigint): boolean {
  return tx(con, () => {
    const s = get(con, "SELECT * FROM stretches WHERE id=?", stretchId);
    if (!s || s.status === "done") return false;
    run(con, "UPDATE stretches SET status='queued', worker_id=NULL, lease_until=NULL, failures=0 WHERE id=?", stretchId);
    log(con, "requeue", stretchId);
    return true;
  });
}

/** dict.get on a JSON value that may not be a dict (Python would raise AttributeError: a 500). */
function dget(d: unknown, k: string, dflt: unknown = null): unknown {
  if (!isDict(d)) throw new Error(`AttributeError: object has no attribute 'get'`);
  return k in d ? d[k] : dflt;
}

/** Record a submission inside an open transaction, advance the chain (main) and maybe queue a verification.
 *  taskCounts: task id -> rows counted from rows.csv (in task order). */
export function acceptSubmission(con: Database, stretch: Row, workerId: number, attempt: number, path: string,
                                 summary: Record<string, unknown>, taskCounts: Map<string, number>, agreement: number | null): number {
  // {t.get("task"): t for t in summary.get("tasks", []) if isinstance(t, dict)}
  const tasksVal = "tasks" in summary ? summary.tasks : [];
  let items: unknown[];
  if (Array.isArray(tasksVal)) items = tasksVal;
  else if (typeof tasksVal === "string" || isDict(tasksVal)) items = [];          // iterating gives str: none are dicts
  else throw new Error("TypeError: summary tasks is not iterable");
  const perTask = new Map<unknown, Record<string, unknown>>();
  for (const t of items) if (isDict(t)) perTask.set("task" in t ? t.task : null, t);
  const pt = (t: string) => perTask.get(t) ?? {};
  let rows = 0, hard = 0, review = 0;
  for (const [t, n] of taskCounts) {
    rows += n;
    const h = dget(pt(t), "hard_errors"), r = dget(pt(t), "review_lines");
    hard += truthy(h) ? pyInt(h) : 0;
    review += truthy(r) ? pyInt(r) : 0;
  }
  // A main stretch that already has a submission is being read again (reread): the earlier reading already moved the
  // chain on and may have had a verification, so neither happens again.
  const isReread = stretch.kind === "main" && get(con, "SELECT 1 FROM submissions WHERE stretch_id=? LIMIT 1", stretch.id) !== null;
  const sid = run(con, "INSERT INTO submissions(stretch_id, attempt, worker_id, submitted_at, path, summary, rows, " +
                       "hard_errors, review_lines, seconds, agreement) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  stretch.id, attempt, workerId, now(), path, pyJsonDumps(summary), rows, hard, review,
                  dget(summary, "seconds"), agreement).lastInsertRowid;
  for (const [t, n] of taskCounts) {
    const p = pt(t);
    run(con, "INSERT INTO task_results VALUES (?,?,?,?,?,?)", sid, t, n, dget(p, "hard_errors"), dget(p, "review_lines"), dget(p, "sec"));
  }
  run(con, "UPDATE stretches SET status='done', lease_until=NULL, tasks_done=? WHERE id=?", taskCounts.size, stretch.id);
  if (stretch.kind === "main" && !isReread) {
    run(con, "UPDATE chains SET next_index=?, carry_town=?, carry_city=? WHERE id=?",
        stretch.end_idx, dget(summary, "carry_town"), dget(summary, "carry_city"), stretch.chain_id);
    if (Math.random() < config.verifyRate())
      run(con, "INSERT INTO stretches(chain_id, start_idx, end_idx, kind, verify_of, exclude_worker, carry_town, carry_city) " +
               "VALUES (?,?,?,'verify',?,?,?,?)",
          stretch.chain_id, stretch.start_idx, stretch.end_idx, stretch.id, workerId, stretch.carry_town, stretch.carry_city);
  }
  log(con, "submit", stretch.id, workerId, isReread ? `rows=${rows} reread` : `rows=${rows}`);
  return Number(sid);
}

export const acceptedSubmission = (con: Database, stretchId: number) =>
  get(con, "SELECT * FROM submissions WHERE stretch_id=? ORDER BY id DESC LIMIT 1", stretchId);

// ---------------------------------------------------------------- reading finished stretches again

export interface RereadItem {
  id: number; start_idx: number; end_idx: number; tasks: string[]; first_image: number; last_image: number;
  status: string; worker: string | null; attempts: number;
  /** The accepted (latest) submission until now. */
  accepted_attempt: number | null; accepted_submission: number | null;
  /** Why it was picked: its place in book order, named tasks, or both. */
  picked_by: string[];
  queued: boolean; skip_reason: string | null;
}
export interface RereadResult { loc: string; total: number; items: RereadItem[]; error: string | null }

/** Put finished main stretches of volume `loc` back in the queue to be read again (see the admin CLI's reread).
 *  Picks every `every`th stretch in book order from position `offset` (0-based; all when neither is given and no tasks
 *  are named) plus every stretch holding one of `tasks`. Only finished stretches are queued; others are listed with a
 *  reason. The earlier submissions, their files, the stretch's carried-in town/city and the chain are left alone.
 *  dryRun: work out the same list and change nothing. */
export function reread(con: Database, loc: string, opts: { every?: number; offset?: number; tasks?: string[]; dryRun?: boolean }): RereadResult {
  return tx(con, () => {
    const out: RereadResult = { loc, total: 0, items: [], error: null };
    const ss = all(con, `SELECT s.*, w.name AS worker,
                           (SELECT MIN(first_image) FROM tasks WHERE chain_id=s.chain_id AND idx>=s.start_idx AND idx<s.end_idx) AS first_image,
                           (SELECT MAX(last_image) FROM tasks WHERE chain_id=s.chain_id AND idx>=s.start_idx AND idx<s.end_idx) AS last_image
                         FROM stretches s JOIN chains c ON c.id=s.chain_id LEFT JOIN workers w ON w.id=s.worker_id
                         WHERE c.loc_id=? AND s.kind='main' ORDER BY first_image, s.id`, loc);
    out.total = ss.length;
    if (!ss.length) { out.error = `no stretches for volume ${loc}`; return out; }
    const picked = new Map<number, string[]>();
    const pick = (id: number, why: string) => { if (!picked.has(id)) picked.set(id, []); picked.get(id)!.push(why); };
    const named = opts.tasks ?? [];
    if (opts.every !== undefined || opts.offset !== undefined || !named.length) {
      const n = opts.every ?? 1, k = opts.offset ?? 0;
      ss.forEach((s, i) => { if (i >= k && (i - k) % n === 0) pick(s.id, `position ${i}`); });
    }
    for (const t of named) {
      const tr = get(con, "SELECT t.chain_id, t.idx, c.loc_id FROM tasks t JOIN chains c ON c.id=t.chain_id WHERE t.task_id=?", t);
      if (!tr) { out.error = `no task ${t}`; return out; }
      if (tr.loc_id !== loc) { out.error = `task ${t} is in volume ${tr.loc_id}, not ${loc}`; return out; }
      const s = ss.find((x) => x.chain_id === tr.chain_id && x.start_idx <= tr.idx && tr.idx < x.end_idx);
      if (!s) { out.error = `no main stretch holds task ${t}`; return out; }
      pick(s.id, `task ${t}`);
    }
    for (const s of ss) {
      if (!picked.has(s.id)) continue;
      const sub = get(con, "SELECT id, attempt FROM submissions WHERE stretch_id=? ORDER BY id DESC LIMIT 1", s.id);
      const item: RereadItem = {
        id: s.id, start_idx: s.start_idx, end_idx: s.end_idx, tasks: stretchTasksList(con, s).map((t) => t.task_id),
        first_image: s.first_image, last_image: s.last_image, status: s.status, worker: s.worker, attempts: s.attempts,
        accepted_attempt: s.status === "done" && sub ? sub.attempt : null, accepted_submission: s.status === "done" && sub ? sub.id : null,
        picked_by: picked.get(s.id)!, queued: false, skip_reason: null,
      };
      const expired = s.status === "leased" && s.lease_until < now();
      if (s.status === "leased") item.skip_reason = `it is out now (${expired ? "lease run out, " : ""}held by ${s.worker ?? "?"})`;
      else if (s.status === "queued") item.skip_reason = sub ? "it is already queued for a re-read" : "it is queued (not read yet)";
      else if (s.status === "parked") item.skip_reason = "it is parked (requeue it first)";
      else if (s.status !== "done") item.skip_reason = `its status is ${s.status}`;
      else if (!sub) item.skip_reason = "it has no stored submission";
      if (!item.skip_reason) {
        item.queued = true;
        if (!opts.dryRun) {
          run(con, "UPDATE stretches SET status='queued', worker_id=NULL, lease_until=NULL, failures=0, tasks_done=0, note=NULL, " +
                   "last_error=NULL WHERE id=? AND status='done'", s.id);
          log(con, "reread", s.id, null, `accepted until now: attempt ${sub!.attempt} (submission ${sub!.id}); next: attempt ${s.attempts + 1}`);
        }
      }
      out.items.push(item);
    }
    return out;
  });
}
