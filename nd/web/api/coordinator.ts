// The worker protocol, downloads and admin API: a port of the Python coordinator's api.py (nd/server/ndserver), on the
// same database file and data folder. Returns null when the path is not one of its own.
// Off unless ND_COORDINATOR=1: until the switch-over the Python coordinator answers these paths.
// Helpers live in api/coordinator/: config, db (schema, leases), results and tar (archive checks), export and zip,
// admin_page, admin_cli (bun run api/coordinator/admin_cli.ts ...), py (Python-compatible parsing and formatting).
import { timingSafeEqual } from "node:crypto";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, statSync } from "node:fs";
import { rm } from "node:fs/promises";
import { join, resolve, sep } from "node:path";
import * as config from "./coordinator/config";
import * as db from "./coordinator/db";
import { accepted, streamZip } from "./coordinator/export";
import { renderAdmin } from "./coordinator/admin_page";
import * as results from "./coordinator/results";
import { FormError, type FormValue, readForm } from "./coordinator/upload";
import { isDict, pyInt, pyJsonLoads, pyQuote, pySlice, pyStr, pyStrip, pyUnquote, PyValueError, truthy } from "./coordinator/py";

class HttpError extends Error {
  constructor(public status: number, public detail: unknown = null, public headers: Record<string, string> = {}) { super(String(detail)); }
}
const PHRASES: Record<number, string> = { 400: "Bad Request", 401: "Unauthorized", 404: "Not Found", 405: "Method Not Allowed", 409: "Conflict", 413: "Content Too Large", 416: "Range Not Satisfiable", 422: "Unprocessable Content" };

const json = (v: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(v), { status, headers: { "content-type": "application/json", ...headers } });
const html = (body: string) => new Response(body, { headers: { "content-type": "text/html; charset=utf-8" } });

// ---------------------------------------------------------------- request helpers

function bearer(req: Request): string {
  const h = req.headers.get("authorization") ?? "";
  return h.toLowerCase().startsWith("bearer ") ? pyStrip(h.slice(7)) : "";
}
/** Starlette's query_params.get: the last value of a repeated key. */
const qp = (url: URL, k: string, dflt = "") => url.searchParams.getAll(k).at(-1) ?? dflt;

function workerAuth(req: Request, url: URL) {
  const w = db.workerByToken(db.connect(), bearer(req) || qp(url, "token"));
  if (!w) throw new HttpError(401, "invalid or revoked token");
  return w;
}

function adminAuth(req: Request, url: URL): string {
  const tok = config.adminToken();
  if (!tok) throw new HttpError(404);
  const given = bearer(req) || qp(url, "key");
  const a = Buffer.from(given, "utf8"), b = Buffer.from(tok, "utf8");
  if (a.length !== b.length || !timingSafeEqual(a, b)) throw new HttpError(401, "admin token required");
  return given;
}

/** The JSON object in the body, whatever the Content-Type says (so plain `curl -d` works); {} if none. */
async function jsonBody(req: Request): Promise<Record<string, unknown>> {
  const raw = new Uint8Array(await req.arrayBuffer());
  let body: unknown;
  try { body = raw.length ? pyJsonLoads(raw) : {}; }
  catch (e) { if (e instanceof PyValueError) throw new HttpError(400, "body is not JSON"); throw e; }
  return isDict(body) ? body : {};
}

/** An int path parameter as FastAPI/pydantic reads it: null when it is not an integer (a 422). */
function pathInt(raw: string): number | bigint | null {
  const s = raw.trim();
  if (!/^[+-]?\d+(_\d+)*(\.0*)?$/.test(s)) return null;
  const n = BigInt(s.replace(/_/g, "").replace(/\.0*$/, ""));
  return n >= BigInt(Number.MIN_SAFE_INTEGER) && n <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(n) : n;
}
const intError = (where: string, name: string, input: string) =>
  ({ type: "int_parsing", loc: [where, name], msg: "Input should be a valid integer, unable to parse string as an integer", input });
/** SQLite's INTEGER range; Python's sqlite3 raises OverflowError (a 500) past it. */
function sqlId(n: number | bigint): number | bigint {
  if (typeof n === "bigint" && (n > 9223372036854775807n || n < -9223372036854775808n)) throw new Error("OverflowError: Python int too large to convert to SQLite INTEGER");
  return n;
}
function stretchParam(raw: string): number | bigint {
  const n = pathInt(raw);
  if (n === null) throw new HttpError(422, [intError("path", "stretch_id", raw)]);
  return sqlId(n);
}

// ---------------------------------------------------------------- public

async function installScript(name: string, type: string) {
  const p = join(config.dataDir(), "dl", name);
  if (!isFile(p)) throw new HttpError(404);
  // Path.read_text(): strict UTF-8, universal newlines.
  const text = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(p)).replace(/\r\n?/g, "\n");
  return new Response(text, { headers: { "content-type": type } });
}

const isFile = (p: string) => { try { return statSync(p).isFile(); } catch { return false; } };

// ---------------------------------------------------------------- worker API

function hello(req: Request, url: URL) {
  const w = workerAuth(req, url);
  const con = db.connect();
  db.touchWorker(con, w.id);
  let models: unknown[] = [];
  const mf = join(config.dataDir(), "dl", "models.json");
  if (isFile(mf)) {
    try {
      const v = pyJsonLoads(readFileSync(mf));
      // A list of dicts gives the four keys of each; anything else ends as [] (Python's AttributeError/TypeError path).
      if (Array.isArray(v) && v.every(isDict)) models = v.map((m) => Object.fromEntries(["name", "path", "sha256", "bytes"].map((k) => [k, k in m ? m[k] : null])));
      else models = [];
    } catch (e) { if (!(e instanceof PyValueError)) throw e; models = []; }
  }
  const settings: Record<string, unknown> = { pieces: config.PIECES, stretch_tasks: config.stretchTasks() };
  const sf = join(config.dataDir(), "dl", "settings.json");     // operator's extra settings for workers (e.g. llamacpp_windows_url)
  if (isFile(sf)) {
    try {
      const extra = pyJsonLoads(readFileSync(sf));
      if (isDict(extra)) Object.assign(settings, extra);
    } catch (e) { if (!(e instanceof PyValueError)) throw e; }
  }
  return json({ worker: w.name, worker_version_min: config.workerVersionMin(), models, settings });
}

async function claim(req: Request, url: URL) {
  const b = await jsonBody(req);
  const w = workerAuth(req, url);
  const con = db.connect();
  const vram = b.vram_gb;
  db.touchWorker(con, w.id, truthy(b.worker_version) ? pyStr(b.worker_version) : null, truthy(b.gpu) ? pyStr(b.gpu) : null,
                 typeof vram === "number" ? vram : typeof vram === "boolean" ? Number(vram) : null);
  if (!db.versionOk(b.worker_version ?? null))
    return json({ wait_seconds: config.WAIT_SECONDS, reason: `worker too old; need ${config.workerVersionMin()} or newer: run nd-worker update` });
  return json(db.claim(con, w.id));
}

function bigOrNumber(n: number): number | bigint {
  if (Number.isSafeInteger(n)) return n;
  if (Math.abs(n) >= 2 ** 63) throw new Error("OverflowError: Python int too large to convert to SQLite INTEGER");
  return BigInt(n);
}

async function heartbeat(req: Request, url: URL) {
  const b = await jsonBody(req);
  const w = workerAuth(req, url);
  const con = db.connect();
  db.touchWorker(con, w.id);
  let sid: number;
  try { sid = pyInt(b.stretch_id ?? null); }
  catch (e) { if (e instanceof PyValueError || e instanceof TypeError) throw new HttpError(400, "stretch_id required"); throw e; }
  const td = b.tasks_done;
  const tasksDone = typeof td === "boolean" ? Number(td) : typeof td === "number" && Number.isInteger(td) ? td : null;
  const note = b.note !== undefined && b.note !== null ? pySlice(pyStr(b.note), 500) : null;
  const ok = db.heartbeat(con, bigOrNumber(sid), w.id, tasksDone, note);
  return json({ ok: true, cancel: !ok });
}

async function fail(req: Request, url: URL, rawId: string) {
  const b = await jsonBody(req);
  const w = workerAuth(req, url);
  const id = stretchParam(rawId);
  const con = db.connect();
  db.touchWorker(con, w.id);
  db.fail(con, id, w.id, truthy(b.reason) ? pySlice(pyStr(b.reason), 2000) : "");
  return json({ ok: true });
}

// The submit body is read as a stream: the results file goes to a temporary file under <data>/tmp as it arrives and the
// 50 MB cap is checked on every piece (a 413 as soon as it is passed, without reading the rest); the summary field is
// kept up to 1 MB. The archive is then checked and unpacked from that file with streaming gunzip (results.ts). The
// temporary folder is removed on every path, including a client that goes away mid-upload.
// Order of checks: the token first (from the headers, so an unknown client cannot make the server store anything; the
// Python server read the whole form first), then the form, the path and field validation (422), the lease (409), the
// summary (400) and the archive (400).
async function submit(req: Request, url: URL, rawId: string) {
  const w = workerAuth(req, url);
  const root = config.dataDir();
  mkdirSync(join(root, "tmp"), { recursive: true });
  const work = mkdtempSync(join(root, "tmp", "tmp"));
  try {
    let form: Map<string, FormValue[]> | null;
    try {
      form = await readForm(req, work, { maxFileBytes: config.MAX_ARCHIVE_BYTES, keepFiles: new Set(["results"]),
                                         fileTooLarge: (name) => name === "results" ? "archive larger than 50 MB" : "file part larger than 50 MB" });
    } catch (e) {
      if (e instanceof FormError) throw new HttpError(e.status, e.detail);
      throw e;
    }
    const errors: unknown[] = [];
    const id = pathInt(rawId);
    if (id === null) errors.push(intError("path", "stretch_id", rawId));
    // Starlette keeps the last of repeated fields.
    const file = form?.get("results")?.at(-1) ?? null, summaryField = form?.get("summary")?.at(-1) ?? null;
    if (file === null) errors.push({ type: "missing", loc: ["body", "results"], msg: "Field required", input: null });
    else if (file.kind === "field")
      errors.push({ type: "value_error", loc: ["body", "results"], msg: "Value error, Expected UploadFile, received: <class 'str'>", input: file.value, ctx: { error: {} } });
    if (summaryField === null) errors.push({ type: "missing", loc: ["body", "summary"], msg: "Field required", input: null });
    else if (summaryField.kind === "file")
      errors.push({ type: "string_type", loc: ["body", "summary"], msg: "Input should be a valid string", input: { filename: summaryField.filename } });
    if (errors.length) throw new HttpError(422, errors);
    const stretchId = sqlId(id!);
    const archive = (file as Extract<FormValue, { kind: "file" }>).path!, summary = (summaryField as Extract<FormValue, { kind: "field" }>).value;

    const con = db.connect();
    db.touchWorker(con, w.id);
    let s = db.holds(con, stretchId, w.id);
    if (!s) throw new HttpError(409, "this stretch is not leased to you");
    let summ: unknown;
    try { summ = JSON.parse(summary); } catch { summ = undefined; }
    if (!isDict(summ)) throw new HttpError(400, "summary is not a JSON object");
    const taskIds = db.stretchTasksList(con, s).map((t) => t.task_id as string);
    const staging = join(work, "unpacked");
    let counts: Map<string, number>;
    try {
      await results.safeUnpack(archive, staging, work);
      counts = await results.checkTasks(staging, taskIds);
    } catch (e) {
      if (e instanceof results.Rejected) throw new HttpError(400, `rejected: ${e.message}`);
      throw e;
    }
    let agreement: number | null = null;
    if (s.kind === "verify") {
      const orig = db.acceptedSubmission(con, s.verify_of);
      if (orig) agreement = results.agreement(join(root, orig.path), staging, taskIds);
    }
    db.tx(con, () => {
      s = db.holds(con, stretchId, w.id);    // re-check under the write lock
      if (!s) throw new HttpError(409, "this stretch is not leased to you");
      const rel = `results/${stretchId}/${s.attempts}`;
      const moved = results.moveIntoPlace(staging, join(root, rel), () => db.get(con, "SELECT 1 FROM submissions WHERE path=?", rel) !== null);
      if (moved) db.log(con, "replaced", stretchId, w.id, `${rel} kept as ${moved.slice(root.length + 1)}`);
      db.acceptSubmission(con, s, w.id, s.attempts, rel, summ as Record<string, unknown>, counts, agreement);
    });
  } finally {
    await rm(work, { recursive: true, force: true });
  }
  return json({ ok: true });
}

// ---------------------------------------------------------------- downloads

const RANGE_RE = /^bytes=(\d*)-(\d*)$/;

function download(req: Request, url: URL, path: string) {
  workerAuth(req, url);
  const dl = join(config.dataDir(), "dl");
  let base: string, target: string;
  try { base = realpathSync(dl); } catch { base = resolve(dl); }
  const want = resolve(dl, path);                     // like Path / path: an absolute path replaces the base
  try { target = realpathSync(want); } catch { throw new HttpError(404); }
  if (!target.startsWith(base + sep) || !isFile(target)) throw new HttpError(404);
  const size = statSync(target).size;
  const headers: Record<string, string> = { "accept-ranges": "bytes" };
  let start = 0, end = size - 1, status = 200;
  const rng = req.headers.get("range");
  if (rng !== null) {
    const m = RANGE_RE.exec(pyStrip(rng));
    const unsatisfiable = () => new Response(null, { status: 416, headers: { "content-range": `bytes */${size}`, "content-length": "0" } });
    if (!m || (m[1] === "" && m[2] === "")) return unsatisfiable();
    if (m[1] === "") start = Math.max(size - Number(m[2]), 0);    // suffix: last N bytes
    else {
      start = Number(m[1]);
      if (m[2]) end = Math.min(Number(m[2]), size - 1);
    }
    if (start >= size || start > end) return unsatisfiable();
    status = 206;
    headers["content-range"] = `bytes ${start}-${end}/${size}`;
  }
  const length = size ? end - start + 1 : 0;
  headers["content-length"] = String(length);
  headers["content-type"] = "application/octet-stream";
  if (req.method === "HEAD") return new Response(null, { status, headers });
  // A stream rather than Bun.file itself: Bun would add its own Content-Disposition and range handling.
  const body = length ? Bun.file(target).slice(start, start + length).stream() : null;
  return new Response(body, { status, headers });
}

// ---------------------------------------------------------------- admin

const TASK_DOWNLOADS: Record<string, string> = {
  "rows.csv": "text/csv; charset=utf-8", "review.csv": "text/csv; charset=utf-8",
  "check_report.txt": "text/plain; charset=utf-8", "carry.json": "application/json", "trace.json.gz": "application/gzip",
};

function adminRequeue(req: Request, url: URL, rawId: string) {
  const key = adminAuth(req, url);
  const id = stretchParam(rawId);
  const ok = db.requeue(db.connect(), id);
  if ((req.headers.get("accept") ?? "").includes("text/html"))
    return new Response(null, { status: 303, headers: { location: `/admin?key=${pyQuote(key)}` } });
  if (!ok) return json({ ok: false, error: "no such stretch, or it is done" }, 404);
  return json({ ok: true });
}

/** Every accepted task, in book order: who read it, with which worker version, and what is stored for it.
 *  ?loc=jan1910v167p1 keeps one volume. */
function adminTasks(req: Request, url: URL) {
  adminAuth(req, url);
  const loc = qp(url, "loc");
  const con = db.connect();
  const root = config.dataDir();
  const vers = new Map<string, unknown>();
  const out: unknown[] = [];
  for (const r of accepted(con)) {
    if (loc && !String(r.task_id).startsWith("D" + loc + "_")) continue;
    if (!vers.has(r.path)) {
      const row = db.get(con, "SELECT summary FROM submissions WHERE path=? ORDER BY id DESC LIMIT 1", r.path);
      let v: unknown = {};
      if (row && row.summary) { try { v = JSON.parse(row.summary); } catch { v = {}; } }
      vers.set(r.path, v);
    }
    const v = vers.get(r.path);
    if (!isDict(v)) throw new Error("AttributeError: summary is not a dict");
    const g = (k: string) => (k in v ? v[k] : null);
    out.push({ task: r.task_id, stretch_id: r.stretch_id, worker: r.worker, submitted_at: r.submitted_at, rows: r.rows,
               hard_errors: r.hard_errors, review_lines: r.review_lines, worker_version: g("worker_version"), gpu: g("gpu"),
               models: g("models"), trace: isFile(join(root, r.path, r.task_id, "trace.json.gz")) });
  }
  return json({ tasks: out });
}

/** One stored file of a task: rows.csv, review.csv, check_report.txt, carry.json or trace.json.gz. By default from the
 *  accepted reading; ?attempt=N takes that attempt of the task's main stretch instead (?stretch=ID for another stretch
 *  holding the task, e.g. a verification), as listed by /admin/api/attempts. */
function adminTaskFile(req: Request, url: URL, taskId: string, name: string) {
  adminAuth(req, url);
  if (!(name in TASK_DOWNLOADS) || !/^[A-Za-z0-9_]+$/.test(taskId)) throw new HttpError(404);
  const con = db.connect();
  const rawAttempt = url.searchParams.has("attempt") ? qp(url, "attempt") : null;
  const rawStretch = url.searchParams.has("stretch") ? qp(url, "stretch") : null;
  let row: db.Row | null;
  if (rawAttempt === null && rawStretch === null) {
    row = db.get(con, `SELECT sub.path FROM task_results tr JOIN submissions sub ON sub.id = tr.submission_id
                         JOIN stretches s ON s.id = sub.stretch_id
                         WHERE tr.task_id=? AND s.kind='main' AND s.status='done'
                           AND sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)`, taskId);
  } else {
    const errors: unknown[] = [];
    const attempt = rawAttempt === null ? null : pathInt(rawAttempt), stretch = rawStretch === null ? null : pathInt(rawStretch);
    if (rawAttempt !== null && attempt === null) errors.push(intError("query", "attempt", rawAttempt));
    if (rawStretch !== null && stretch === null) errors.push(intError("query", "stretch", rawStretch));
    if (errors.length) throw new HttpError(422, errors);
    // The latest submission of that stretch (or of the task's main stretch) with that attempt (or any attempt).
    row = db.get(con, `SELECT sub.path FROM task_results tr JOIN submissions sub ON sub.id = tr.submission_id
                         JOIN stretches s ON s.id = sub.stretch_id
                         WHERE tr.task_id=? AND (? IS NULL AND s.kind='main' OR s.id=?) AND (? IS NULL OR sub.attempt=?)
                         ORDER BY sub.id DESC LIMIT 1`, taskId, stretch, stretch, attempt, attempt);
  }
  const f = row ? join(config.dataDir(), row.path, taskId, name) : null;
  if (!f || !isFile(f)) throw new HttpError(404);
  return new Response(readFileSync(f), { headers: { "content-type": TASK_DOWNLOADS[name],
    "content-disposition": `attachment; filename="${taskId}_${name}"` } });
}

/** Every stored submission holding a task, oldest first: main readings (the first one and any re-reads) and
 *  verifications, with the task's own counts and which one is accepted now. ?task=Djan1910v167p1_0331 */
function adminAttempts(req: Request, url: URL) {
  adminAuth(req, url);
  const task = qp(url, "task");
  if (!/^[A-Za-z0-9_]+$/.test(task)) throw new HttpError(404);
  const con = db.connect();
  if (!db.get(con, "SELECT 1 FROM tasks WHERE task_id=?", task)) throw new HttpError(404);
  const root = config.dataDir();
  const rows = db.all(con, `SELECT sub.id, sub.stretch_id, s.kind, s.status, sub.attempt, w.name AS worker, sub.submitted_at,
                              tr.rows, tr.hard_errors, tr.review_lines, sub.summary, sub.path, sub.agreement,
                              (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id) AS latest
                            FROM task_results tr JOIN submissions sub ON sub.id = tr.submission_id
                            JOIN stretches s ON s.id = sub.stretch_id LEFT JOIN workers w ON w.id = sub.worker_id
                            WHERE tr.task_id=? ORDER BY sub.id`, task);
  const attempts = rows.map((r) => {
    let v: unknown = {};
    try { v = JSON.parse(r.summary ?? "{}"); } catch { v = {}; }
    const g = (k: string) => (isDict(v) && k in v ? v[k] : null);
    return { submission: r.id, stretch_id: r.stretch_id, kind: r.kind, attempt: r.attempt, worker: r.worker,
             submitted_at: r.submitted_at, rows: r.rows, hard_errors: r.hard_errors, review_lines: r.review_lines,
             worker_version: g("worker_version"), gpu: g("gpu"), models: g("models"), agreement: r.agreement,
             accepted: r.kind === "main" && r.status === "done" && r.id === r.latest,
             trace: isFile(join(root, r.path, task, "trace.json.gz")) };
  });
  return json({ task, attempts });
}

function adminExport(req: Request, url: URL) {
  adminAuth(req, url);
  return new Response(streamZip(), { headers: { "content-type": "application/zip",
    "content-disposition": 'attachment; filename="nd-results.zip"' } });
}

// ---------------------------------------------------------------- routing

type Handler = (req: Request, url: URL, ...params: string[]) => Response | Promise<Response>;
const ROUTES: [RegExp, string[], Handler][] = [
  [/^\/healthz$/, ["GET"], () => json({ ok: true })],
  [/^\/install\.sh$/, ["GET"], () => installScript("install.sh", "text/x-shellscript; charset=utf-8")],
  [/^\/install\.ps1$/, ["GET"], () => installScript("install.ps1", "text/plain; charset=utf-8")],
  [/^\/api\/hello$/, ["GET"], hello],
  [/^\/api\/claim$/, ["POST"], claim],
  [/^\/api\/heartbeat$/, ["POST"], heartbeat],
  [/^\/api\/fail\/([^/]+)$/, ["POST"], fail],
  [/^\/api\/submit\/([^/]+)$/, ["POST"], submit],
  [/^\/dl\/(.*)$/s, ["GET", "HEAD"], download],
  [/^\/admin$/, ["GET"], (req, url) => html(renderAdmin(db.connect(), adminAuth(req, url)))],
  [/^\/admin\/requeue\/([^/]+)$/, ["POST"], adminRequeue],
  [/^\/admin\/api\/tasks$/, ["GET"], adminTasks],
  [/^\/admin\/api\/task\/([^/]+)\/([^/]+)$/, ["GET"], adminTaskFile],
  [/^\/admin\/api\/attempts$/, ["GET"], adminAttempts],
  [/^\/admin\/export\.zip$/, ["GET"], adminExport],
];
// Paths that are the coordinator's even when no route matches (FastAPI answers 404 there).
const OWN = /^\/admin(\/|$)/;

export async function handleCoordinator(req: Request, url: URL): Promise<Response | null> {
  const path = pyUnquote(url.pathname);        // uvicorn hands the app the percent-decoded path
  let allowed: string[] | null = null;
  try {
    for (const [re, methods, fn] of ROUTES) {
      const m = re.exec(path);
      if (!m) continue;
      if (!methods.includes(req.method)) { allowed ??= methods; continue; }
      return await fn(req, url, ...m.slice(1));
    }
    if (allowed) throw new HttpError(405, null, { allow: allowed.join(", ") });
    if (OWN.test(path)) throw new HttpError(404);
    return null;
  } catch (e) {
    if (e instanceof HttpError) return json({ detail: e.detail ?? PHRASES[e.status] ?? "" }, e.status, e.headers);
    console.error("coordinator", req.method, path, e);
    return new Response("Internal Server Error", { status: 500, headers: { "content-type": "text/plain; charset=utf-8" } });
  }
}

