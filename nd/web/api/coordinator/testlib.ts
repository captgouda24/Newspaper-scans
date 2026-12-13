// Test fixtures, ported from nd/server/tests/conftest.py. The real-data tests read /tmp/qs/tasks/tasks.csv and the
// finished task folders in /tmp/sm/e2e (read only; archives are built in memory).
import { Database } from "bun:sqlite";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { inflateRawSync } from "node:zlib";
import { handleCoordinator } from "../coordinator";
import * as db from "./db";
import { csvLine, csvRows } from "./py";

export const TASKS_CSV = "/tmp/qs/tasks/tasks.csv";
export const E2E = "/tmp/sm/e2e";
export const ADMIN = "admin-secret";
// The ten tasks with real results in /tmp/sm/e2e: images 331-350 of the 1910 Kansas pages.
export const KANSAS = Array.from({ length: 10 }, (_, i) => `Djan1910v167p1_${String(331 + 2 * i).padStart(4, "0")}`);
export const HAVE_DATA = existsSync(TASKS_CSV) && existsSync(join(E2E, KANSAS[0]));

/** The env fixture: a fresh data folder and the settings conftest.py sets. Returns {tmp, env (the data dir)}. */
export function setupEnv() {
  const tmp = mkdtempSync(join(tmpdir(), "ndcoord-"));
  const env = join(tmp, "data");
  process.env.ND_DATA = env;
  process.env.ND_ADMIN_TOKEN = ADMIN;
  process.env.ND_VERIFY_RATE = "0";
  process.env.ND_LEASE_SECONDS = "3600";
  delete process.env.ND_STRETCH_TASKS;
  delete process.env.ND_WORKER_VERSION_MIN;
  return { tmp, env };
}
export function teardownEnv(tmp: string) {
  db.closeAll();
  rmSync(tmp, { recursive: true, force: true });
}

export interface Res { status: number; headers: Headers; body: Uint8Array; text: string; json: () => any }

/** The TestClient: a request straight into handleCoordinator (404 like FastAPI when the path is not its own). */
export async function call(method: string, path: string, opts: { headers?: Record<string, string>; json?: unknown; body?: BodyInit } = {}): Promise<Res> {
  const headers = new Headers(opts.headers ?? {});
  let body = opts.body;
  if (opts.json !== undefined) { body = JSON.stringify(opts.json); headers.set("content-type", "application/json"); }
  const req = new Request("http://testserver" + path, { method, headers, body });
  const r = (await handleCoordinator(req, new URL(req.url))) ??
    new Response(JSON.stringify({ detail: "Not Found" }), { status: 404, headers: { "content-type": "application/json" } });
  const buf = new Uint8Array(await r.arrayBuffer());
  const text = new TextDecoder().decode(buf);
  return { status: r.status, headers: r.headers, body: buf, text, json: () => JSON.parse(text) };
}
export const get = (path: string, headers?: Record<string, string>) => call("GET", path, { headers });
export const post = (path: string, json?: unknown, headers?: Record<string, string>) => call("POST", path, { json, headers });

export const auth = (token: string) => ({ Authorization: `Bearer ${token}` });
export const addWorker = (name: string) => db.addWorker(db.connect(), name);

export async function claim(token: string, version = "0.1.0") {
  const r = await post("/api/claim", { worker_version: version, gpu: "RTX 3060", vram_gb: 12 }, auth(token));
  if (r.status !== 200) throw new Error(`claim ${r.status} ${r.text}`);
  return r.json();
}

/** A tasks.csv holding only the ten real tasks with e2e results (one chain, two stretches of five). */
export function kansasCsv(tmp: string): string {
  const out = join(tmp, "kansas_tasks.csv");
  const rows = [...csvRows(readFileSync(TASKS_CSV, "utf8"))];
  const idx = rows[0].indexOf("task_id");
  writeFileSync(out, [rows[0], ...rows.slice(1).filter((r) => KANSAS.includes(r[idx]))].map(csvLine).join(""));
  return out;
}

// ---------------------------------------------------------------- a minimal ustar writer for test archives

export interface TarItem { name: string; data?: Uint8Array | string; type?: string; linkname?: string }

function octal(n: number, width: number) { return n.toString(8).padStart(width - 1, "0") + "\0"; }

export function tarBytes(items: TarItem[]): Uint8Array<ArrayBuffer> {
  const parts: Uint8Array[] = [];
  const enc = new TextEncoder();
  for (const it of items) {
    const data = typeof it.data === "string" ? enc.encode(it.data) : it.data ?? new Uint8Array(0);
    const type = it.type ?? "0";
    const h = new Uint8Array(512);
    const put = (s: string, off: number) => h.set(enc.encode(s), off);
    put(it.name, 0);
    put(octal(type === "5" ? 0o755 : 0o644, 8), 100);
    put(octal(0, 8), 108); put(octal(0, 8), 116);
    put(octal(type === "0" ? data.length : 0, 12), 124);
    put(octal(1765000000, 12), 136);
    put("        ", 148);
    put(type, 156);
    if (it.linkname) put(it.linkname, 157);
    put("ustar\0" + "00", 257);
    let sum = 0;
    for (const b of h) sum += b;
    put(sum.toString(8).padStart(6, "0") + "\0 ", 148);
    parts.push(h);
    if (type === "0") {
      parts.push(data);
      if (data.length % 512) parts.push(new Uint8Array(512 - (data.length % 512)));
    }
  }
  parts.push(new Uint8Array(1024));
  const total = parts.reduce((a, p) => a + p.length, 0);
  const out = new Uint8Array(total + (10240 - (total % 10240)) % 10240);
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
export const tarGz = (items: TarItem[]) => Bun.gzipSync(tarBytes(items));

const FILES = ["rows.csv", "review.csv", "check_report.txt", "carry.json"];

export function buildArchive(taskIds: string[], drop: string | null = null, files = FILES): Uint8Array {
  const items: TarItem[] = [];
  for (const top of ["run_log.jsonl", "city_headings.json"]) items.push({ name: top, data: readFileSync(join(E2E, top)) });
  for (const t of taskIds) {
    if (t === drop) continue;
    for (const f of files) items.push({ name: `${t}/${f}`, data: readFileSync(join(E2E, t, f)) });
  }
  return tarGz(items);
}

export function summaryFor(taskIds: string[]) {
  const carry = JSON.parse(readFileSync(join(E2E, taskIds[taskIds.length - 1], "carry.json"), "utf8"));
  const tasks = taskIds.map((t) => ({
    task: t, rows: [...csvRows(readFileSync(join(E2E, t, "rows.csv"), "utf8"))].length - 1, hard_errors: 1, review_lines: 10, sec: 100.0,
  }));
  return { tasks, carry_town: carry.carry_town, carry_city: carry.carry_city, worker_version: "0.1.0", gpu: "RTX 3060", seconds: 500.0 };
}

export function submit(token: string, stretchId: number, data: Uint8Array, summary: unknown) {
  const form = new FormData();
  form.append("results", new Blob([data as BlobPart], { type: "application/gzip" }), "results.tar.gz");
  form.append("summary", JSON.stringify(summary));
  return call("POST", `/api/submit/${stretchId}`, { headers: auth(token), body: form });
}

/** A separate connection, like conftest.sql(). */
export function sql(env: string, q: string, ...args: any[]): any[][] {
  const c = new Database(join(env, "nd.sqlite3"));
  try { return c.query(q).values(...args) as any[][]; } finally { c.close(); }
}

// ---------------------------------------------------------------- a minimal zip reader for the export tests

export function readZip(buf: Uint8Array): Map<string, Uint8Array> {
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = buf.length - 22;
  while (eocd >= 0 && dv.getUint32(eocd, true) !== 0x06054b50) eocd--;
  if (eocd < 0) throw new Error("no end record");
  const count = dv.getUint16(eocd + 10, true);
  let p = dv.getUint32(eocd + 16, true);
  const out = new Map<string, Uint8Array>();
  for (let i = 0; i < count; i++) {
    if (dv.getUint32(p, true) !== 0x02014b50) throw new Error("bad central header");
    const method = dv.getUint16(p + 10, true), crc = dv.getUint32(p + 16, true), csize = dv.getUint32(p + 20, true);
    const nlen = dv.getUint16(p + 28, true), xlen = dv.getUint16(p + 30, true), clen = dv.getUint16(p + 32, true);
    const off = dv.getUint32(p + 42, true);
    const name = new TextDecoder().decode(buf.subarray(p + 46, p + 46 + nlen));
    const lnlen = dv.getUint16(off + 26, true), lxlen = dv.getUint16(off + 28, true);
    const start = off + 30 + lnlen + lxlen;
    const raw = buf.subarray(start, start + csize);
    const data = method === 8 ? new Uint8Array(inflateRawSync(raw)) : raw;
    if ((Bun.hash.crc32(data as Uint8Array<ArrayBuffer>) >>> 0) !== crc) throw new Error(`bad crc ${name}`);
    out.set(name, data);
    p += 46 + nlen + xlen + clen;
  }
  return out;
}

export function ensureDir(p: string) { mkdirSync(p, { recursive: true }); return p; }
