// nd web: the dashboard and the row browser with their read-only JSON API (this file), the report, samples and check
// pages (api/pages.ts), and, only with ND_COORDINATOR=1, the worker protocol, downloads and admin (api/coordinator.ts),
// which the Python coordinator answers until the switch-over.
//   ND_DATA   the coordinator's data folder (nd.sqlite3, results/)      PORT  default 3000
//   bun run server.ts
import { Database } from "bun:sqlite";
import { existsSync, readFileSync, statSync } from "node:fs";
import { join, normalize } from "node:path";
import { handleCoordinator } from "./api/coordinator";
import { handlePages } from "./api/pages";

const DATA = process.env.ND_DATA ?? "/data";
const DIST = join(import.meta.dir, "dist");
const PORT = Number(process.env.PORT ?? 3000);
const db = new Database(join(DATA, "nd.sqlite3"), { readonly: true });
db.exec("PRAGMA busy_timeout = 3000");

const IIIF = (loc: string, image: number) =>
  `https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:${loc}:${String(image).padStart(4, "0")}`;

// A worker is shown by its card only: names can identify a volunteer.
const card = (gpu: string | null) => (gpu ?? "unknown card").replace(/\s*\(.*\)\s*$/, "");

// The latest submission of every finished main stretch is the accepted one (as in the coordinator's export).
const accepted = (joins = "") => `
  FROM stretches s
  JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
  JOIN chains c ON c.id = s.chain_id ${joins}
  WHERE s.kind = 'main' AND s.status = 'done'`;
const ACCEPTED = accepted();

function progress() {
  const now = Date.now() / 1000;
  const chains = db.query(`
    SELECT c.id, c.edition_date AS edition, c.loc_id AS loc, c.n_tasks AS tasks,
      COALESCE((SELECT SUM(end_idx - start_idx) FROM stretches WHERE chain_id = c.id AND kind = 'main' AND status = 'done'), 0) AS done
    FROM chains c`).all() as any[];
  const sums = db.query(`
    SELECT c.edition_date AS edition, c.loc_id AS loc, SUM(sub.rows) AS rows, SUM(sub.hard_errors) AS hard,
           SUM(sub.review_lines) AS review, SUM(sub.seconds) AS seconds ${ACCEPTED} GROUP BY 1, 2`).all() as any[];
  const vols = new Map<string, any>();
  for (const c of chains) {
    const k = `${c.edition}|${c.loc}`;
    const v = vols.get(k) ?? { edition: c.edition, loc: c.loc, tasks: 0, done: 0, rows: 0, hard: 0, review: 0, seconds: 0 };
    v.tasks += c.tasks; v.done += c.done; vols.set(k, v);
  }
  for (const s of sums) {
    const v = vols.get(`${s.edition}|${s.loc}`);
    if (v) Object.assign(v, { rows: s.rows ?? 0, hard: s.hard ?? 0, review: s.review ?? 0, seconds: s.seconds ?? 0 });
  }
  const volumes = [...vols.values()].sort((a, b) => (a.edition + a.loc).localeCompare(b.edition + b.loc));
  const queue = Object.fromEntries((db.query(
    "SELECT status, COUNT(*) AS n, SUM(end_idx - start_idx) AS tasks FROM stretches WHERE kind = 'main' GROUP BY 1").all() as any[])
    .map((r) => [r.status, { stretches: r.n, tasks: r.tasks }]));
  const workers = (db.query(`
    SELECT w.id, w.gpu, w.version, w.last_seen, s.id AS stretch, s.tasks_done, s.end_idx - s.start_idx AS stretch_tasks,
           c.loc_id AS loc, c.edition_date AS edition, s.claimed_at,
           (SELECT MIN(first_image) FROM tasks WHERE chain_id = s.chain_id AND idx >= s.start_idx AND idx < s.end_idx) AS first_image,
           (SELECT MAX(last_image) FROM tasks WHERE chain_id = s.chain_id AND idx >= s.start_idx AND idx < s.end_idx) AS last_image,
           (SELECT COALESCE(SUM(st.end_idx - st.start_idx), 0) FROM stretches st JOIN submissions sb ON sb.stretch_id = st.id
             WHERE sb.worker_id = w.id AND sb.submitted_at > ?1 - 3600 AND st.status = 'done') AS tasks_hour
    FROM workers w LEFT JOIN stretches s ON s.worker_id = w.id AND s.status = 'leased' LEFT JOIN chains c ON c.id = s.chain_id
    WHERE w.revoked_at IS NULL AND w.last_seen > ?1 - 86400 ORDER BY w.last_seen DESC`).all(now) as any[])
    .map((w) => ({ ...w, gpu: card(w.gpu), active: now - (w.last_seen ?? 0) < 180 }));
  const recent = (db.query(`
    SELECT sub.id, sub.submitted_at AS at, c.loc_id AS loc, c.edition_date AS edition, sub.rows, sub.hard_errors AS hard,
           sub.review_lines AS review, sub.seconds, s.end_idx - s.start_idx AS tasks, w.gpu, sub.summary,
           (SELECT MIN(first_image) FROM tasks WHERE chain_id = s.chain_id AND idx >= s.start_idx AND idx < s.end_idx) AS first_image,
           (SELECT MAX(last_image) FROM tasks WHERE chain_id = s.chain_id AND idx >= s.start_idx AND idx < s.end_idx) AS last_image
    FROM submissions sub JOIN stretches s ON s.id = sub.stretch_id JOIN chains c ON c.id = s.chain_id
    JOIN workers w ON w.id = sub.worker_id ORDER BY sub.id DESC LIMIT 25`).all() as any[])
    .map(({ summary, ...r }) => {
      let v: any = {};
      try { v = JSON.parse(summary ?? "{}"); } catch {}
      return { ...r, gpu: card(r.gpu), version: v.worker_version ?? null };
    });
  const hour = (db.query(`SELECT COALESCE(SUM(s.end_idx - s.start_idx), 0) AS n FROM submissions sub
    JOIN stretches s ON s.id = sub.stretch_id WHERE s.kind = 'main' AND s.status = 'done' AND sub.submitted_at > ? - 3600`).get(now) as any).n;
  const tasks = volumes.reduce((a, v) => a + v.tasks, 0), done = volumes.reduce((a, v) => a + v.done, 0);
  return {
    at: now, tasks, done, rows: volumes.reduce((a, v) => a + v.rows, 0), hard: volumes.reduce((a, v) => a + v.hard, 0),
    review: volumes.reduce((a, v) => a + v.review, 0), gpu_seconds: volumes.reduce((a, v) => a + v.seconds, 0),
    tasks_last_hour: hour, eta_hours: hour > 0 ? (tasks - done) / hour : null, queue, volumes, workers, recent,
  };
}

function taskList(loc: string) {
  return db.query(`
    SELECT tr.task_id AS task, t.first_image, t.last_image, tr.rows, tr.hard_errors AS hard, tr.review_lines AS review,
           c.state_hint AS state, sub.submitted_at AS at
    ${accepted("JOIN task_results tr ON tr.submission_id = sub.id JOIN tasks t ON t.task_id = tr.task_id")}
      AND c.loc_id = ? ORDER BY s.chain_id, t.idx`).all(loc);
}

function taskDir(task: string): { dir: string; loc: string; edition: string; version: string | null } | null {
  if (!/^[A-Za-z0-9_]+$/.test(task)) return null;
  const r = db.query(`SELECT sub.path, c.loc_id AS loc, c.edition_date AS edition, sub.summary
    ${accepted("JOIN task_results tr ON tr.submission_id = sub.id")} AND tr.task_id = ?`).get(task) as any;
  if (!r) return null;
  let v: any = {};
  try { v = JSON.parse(r.summary ?? "{}"); } catch {}
  return { dir: join(DATA, r.path, task), loc: r.loc, edition: r.edition, version: v.worker_version ?? null };
}

function parseCsv(text: string): string[][] {
  const out: string[][] = []; let row: string[] = [], cell = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n") { row.push(cell); out.push(row); row = []; cell = ""; }
    else if (ch !== "\r") cell += ch;
  }
  if (cell !== "" || row.length) { row.push(cell); out.push(row); }
  return out;
}

const traces = new Map<string, any>();
function trace(dir: string) {
  const p = join(dir, "trace.json.gz");
  if (!existsSync(p)) return null;
  const key = p + statSync(p).mtimeMs;
  if (!traces.has(key)) {
    if (traces.size > 8) traces.delete(traces.keys().next().value!);
    traces.set(key, JSON.parse(new TextDecoder().decode(Bun.gunzipSync(readFileSync(p)))));
  }
  return traces.get(key);
}

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
const fields = (line: string) => line.split("|").map((x) => x.trim());

function strip(task: string, image: number, side: string, column: number, segment: number, firm: string) {
  const t = taskDir(task);
  if (!t || !/^[LR]$/.test(side)) return null;
  const notes: { line: string; reason: string }[] = [];
  const file = `${t.loc}_${String(image).padStart(4, "0")}_${side}_c${column}_s${segment}`;
  const rv = join(t.dir, "review.csv");
  if (existsSync(rv)) for (const r of parseCsv(readFileSync(rv, "utf8")).slice(1)) if (r[0] === file + ".txt") notes.push({ line: r[1], reason: r[2] });
  const tr = trace(t.dir);
  const s = tr?.strips?.find((x: any) => x.file === file + ".jpg");
  if (s) {
    const want = norm(firm);
    const pick = (list: any[] | null) => {
      if (!list || !want) return null;
      let best: any = null, score = 0;
      for (const [l, p] of list) {
        if (!l.startsWith("F|")) continue;
        const n = norm(fields(l)[2] ?? ""); if (!n) continue;
        let k = 0; while (k < n.length && k < want.length && n[k] === want[k]) k++;
        const sc = k / Math.max(n.length, want.length);
        if (sc > score) { score = sc; best = { line: l, p }; }
      }
      return score >= 0.6 ? best : null;
    };
    return { exact: true, iiif: s.iiif, box: s.box, cut: s.cut, a: pick(s.a), b: pick(s.b), kept: pick(s.merged),
             lines: (s.final ?? s.merged ?? []).length, pipeline: tr.pipeline, carry_in: tr.carry_in, notes, version: t.version };
  }
  // Read before strip positions were stored: where the strip was is not known, so only the whole scan is offered.
  return { exact: false, iiif: `${IIIF(t.loc, image)}/full/pct:25/0/default.jpg`, box: null, cut: null,
           a: null, b: null, kept: null, lines: null, pipeline: null, carry_in: null, notes, version: t.version };
}

// ---- live updates: one poller for every open dashboard
const clients = new Set<ReadableStreamDefaultController<Uint8Array>>();
const enc = new TextEncoder();
let lastSig = "", lastSent = "";
const signature = () => JSON.stringify(db.query(`SELECT (SELECT MAX(id) FROM submissions) a, (SELECT MAX(id) FROM events) b,
  (SELECT COALESCE(SUM(tasks_done), 0) FROM stretches WHERE status = 'leased') c, (SELECT COUNT(*) FROM stretches WHERE status = 'leased') d,
  (SELECT CAST(MAX(last_seen) / 30 AS INT) FROM workers) e`).get());
function push(data: string) {
  const msg = enc.encode(`event: progress\ndata: ${data}\n\n`);
  for (const c of clients) { try { c.enqueue(msg); } catch { clients.delete(c); } }
}
setInterval(() => {
  if (!clients.size) return;
  try {
    const sig = signature();
    if (sig !== lastSig) { lastSig = sig; lastSent = JSON.stringify(progress()); push(lastSent); }
  } catch (e) { console.error("poll", e); }
}, 2000);
setInterval(() => { const ping = enc.encode(": keep-alive\n\n"); for (const c of clients) { try { c.enqueue(ping); } catch { clients.delete(c); } } }, 20000);

const json = (v: unknown, status = 200) => Response.json(v, { status, headers: { "Cache-Control": "no-store" } });
const TYPES: Record<string, string> = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8",
  ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".json": "application/json" };

Bun.serve({
  port: PORT,
  idleTimeout: 0,
  maxRequestBodySize: 52 * 1024 * 1024,   // a results archive (50 MB cap) plus its summary; see api/coordinator/upload.ts
  async fetch(req) {
    const u = new URL(req.url), p = u.pathname, q = u.searchParams;
    try {
      const other = (await handlePages(req, u)) ?? (process.env.ND_COORDINATOR === "1" ? await handleCoordinator(req, u) : null);
      if (other) return other;
      if (p === "/api/v1/progress") return json(progress());
      if (p === "/api/v1/events") {
        let ctl: ReadableStreamDefaultController<Uint8Array>;
        const stream = new ReadableStream<Uint8Array>({
          start(c) { ctl = c; clients.add(c); c.enqueue(enc.encode(`retry: 3000\nevent: progress\ndata: ${JSON.stringify(progress())}\n\n`)); },
          cancel() { clients.delete(ctl); },
        });
        return new Response(stream, { headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no" } });
      }
      if (p === "/api/v1/tasks") return json({ tasks: taskList(q.get("loc") ?? "") });
      if (p === "/api/v1/rows") {
        const t = taskDir(q.get("task") ?? "");
        if (!t || !existsSync(join(t.dir, "rows.csv"))) return json({ error: "no such task" }, 404);
        const rows = parseCsv(readFileSync(join(t.dir, "rows.csv"), "utf8"));
        return json({ task: q.get("task"), edition: t.edition, loc: t.loc, version: t.version, trace: existsSync(join(t.dir, "trace.json.gz")),
                      columns: rows[0] ?? [], rows: rows.slice(1) });
      }
      if (p === "/api/v1/strip") {
        const s = strip(q.get("task") ?? "", Number(q.get("image")), q.get("side") ?? "", Number(q.get("column")), Number(q.get("segment")), q.get("firm") ?? "");
        return s ? json(s) : json({ error: "no such strip" }, 404);
      }
      if (p.startsWith("/api/")) return json({ error: "not found" }, 404);
      const file = normalize(join(DIST, p));
      if (file.startsWith(DIST) && p !== "/" && existsSync(file) && statSync(file).isFile()) {
        const ext = file.slice(file.lastIndexOf("."));
        return new Response(Bun.file(file), { headers: { "Content-Type": TYPES[ext] ?? "application/octet-stream",
          "Cache-Control": p.startsWith("/assets/") ? "public, max-age=31536000, immutable" : "no-store" } });
      }
      return new Response(Bun.file(join(DIST, "index.html")), { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
    } catch (e) {
      console.error(p, e);
      return json({ error: "server error" }, 500);
    }
  },
});
console.log(`nd web on :${PORT}, data ${DATA}`);
