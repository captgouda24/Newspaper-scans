// Streaming uploads: the submit body goes to disk as it arrives, the cap stops it early, temporary files never stay
// behind, and a large unpack leaves the server free to answer other requests. Uses a real Bun.serve on a free port
// (with a body limit far above the coordinator's own caps, so the caps tested are the coordinator's).
import { afterAll, afterEach, beforeAll, beforeEach, expect, test } from "bun:test";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createGzip } from "node:zlib";
import { handleCoordinator } from "../coordinator";
import * as config from "./config";
import * as db from "./db";
import { CsvStream, csvRows } from "./py";
import { readForm } from "./upload";
import { addWorker, auth, call, claim, E2E, HAVE_DATA, KANSAS, kansasCsv, setupEnv, sql, summaryFor, tarBytes, teardownEnv, type TarItem } from "./testlib";

let tmp = "", env = "";
beforeEach(() => ({ tmp, env } = setupEnv()));
afterEach(() => teardownEnv(tmp));
const needsData = test.skipIf(!HAVE_DATA);
const MB = 1024 * 1024;

let server: ReturnType<typeof Bun.serve>;
let base = "";
beforeAll(() => {
  server = Bun.serve({
    port: 0, idleTimeout: 0, maxRequestBodySize: 2 * 1024 * MB,
    fetch: async (req) => (await handleCoordinator(req, new URL(req.url))) ?? new Response("not found", { status: 404 }),
  });
  base = `http://127.0.0.1:${server.port}`;
});
afterAll(() => server.stop(true));

const tmpEntries = () => (existsSync(join(env, "tmp")) ? readdirSync(join(env, "tmp")) : []);
const rssMB = () => process.memoryUsage().rss / MB;

const BOUNDARY = "nd-test-boundary";
const FORM_HEAD = `--${BOUNDARY}\r\nContent-Disposition: form-data; name="summary"\r\n\r\n{}\r\n` +
  `--${BOUNDARY}\r\nContent-Disposition: form-data; name="results"; filename="r.tar.gz"\r\nContent-Type: application/gzip\r\n\r\n`;
const FORM_TAIL = `\r\n--${BOUNDARY}--\r\n`;

/** A client entirely outside this process (a shell pipeline into curl, uploading chunked from its stdin), so that the
 *  memory measured here is the server's alone and a disconnect is a real one. `mb` megabytes of zeros as the results
 *  part; prints "<status> <bytes sent>". */
function curlUpload(tok: string, path: string, mb: number, rate = "") {
  const head = join(tmp, "head.bin"), tail = join(tmp, "tail.bin");
  writeFileSync(head, FORM_HEAD); writeFileSync(tail, FORM_TAIL);
  const script = `cat "$1"; head -c ${mb}M /dev/zero; cat "$2"`;
  return Bun.spawn(["sh", "-c", `(${script}) | curl -sS -o /dev/null -w "%{http_code} %{size_upload}" -X POST -T - ${rate ? `--limit-rate ${rate}` : ""} ` +
                    `-H "Authorization: Bearer $3" -H "Content-Type: multipart/form-data; boundary=${BOUNDARY}" -H "Expect:" "$4"`,
                    "sh", head, tail, tok, `${base}${path}`], { stdout: "pipe", stderr: "pipe" });
}

test("an upload over 50 MB is refused early, without being buffered", async () => {
  const tok = addWorker("a");
  Bun.gc(true);
  const before = rssMB();
  let peak = before;
  const sampler = setInterval(() => { peak = Math.max(peak, rssMB()); }, 5);
  const t0 = performance.now();
  // 200 MB/s (1.6 Gbit/s), faster than any worker's uplink. Unthrottled over loopback (~1 GB/s from /dev/zero) the
  // client outruns the reader (~600 MB/s with disk writes) and Bun, whose request body has no backpressure, buffers
  // the difference: see the report.
  const proc = curlUpload(tok, "/api/submit/1", 400, "200M");
  await proc.exited;
  clearInterval(sampler);
  const ms = performance.now() - t0;
  const [code, uploaded] = (await new Response(proc.stdout).text()).trim().split(" ").map(Number);
  peak = Math.max(peak, rssMB());
  console.log(`over-cap upload: ${code} after the client sent ${(uploaded / MB).toFixed(1)} MB of 400 MB in ${ms.toFixed(0)} ms; ` +
              `server RSS ${before.toFixed(0)} -> peak ${peak.toFixed(0)} MB (+${(peak - before).toFixed(0)} MB)`);
  expect(code).toBe(413);
  expect(uploaded).toBeLessThan(100 * MB);              // stopped soon after 50 MB, not at the end of its 400 MB
  expect(peak - before).toBeLessThan(60);                // the 50 MB read was never held in memory (generous)
  for (let i = 0; i < 100 && tmpEntries().length; i++) await Bun.sleep(20);
  expect(tmpEntries()).toEqual([]);
}, 60000);

test("a client that goes away mid-upload leaves no temporary files", async () => {
  const tok = addWorker("a");
  const proc = curlUpload(tok, "/api/submit/1", 40, "4M");
  // The server writes the part to <data>/tmp/<folder>/part-1 as it arrives: wait until it has some, then kill the client.
  let sawPart = 0;
  for (let i = 0; i < 500 && sawPart < 2 * MB; i++) {
    for (const d of tmpEntries()) { const f = join(env, "tmp", d, "part-1"); if (existsSync(f)) sawPart = Bun.file(f).size; }
    await Bun.sleep(10);
  }
  Bun.spawnSync(["pkill", "-9", "-P", String(proc.pid)]);       // curl and head, children of the shell
  proc.kill(9);
  await proc.exited;
  expect(sawPart).toBeGreaterThan(0);
  let left = tmpEntries();
  for (let i = 0; i < 250 && left.length; i++) { await Bun.sleep(20); left = tmpEntries(); }
  console.log(`disconnect: part file had ${(sawPart / MB).toFixed(1)} MB when the client was killed; temp folders left: ${left.length}`);
  expect(left).toEqual([]);
  expect((await fetch(`${base}/healthz`)).status).toBe(200);    // the server is still fine
}, 60000);

test("field and form limits", async () => {
  const tok = addWorker("a");
  const big = new FormData();
  big.append("summary", "x".repeat(MB + 1));
  big.append("results", new Blob([new Uint8Array(10)]), "r.tar.gz");
  let r = await call("POST", "/api/submit/1", { headers: auth(tok), body: big });
  expect([r.status, r.json().detail]).toEqual([400, "Part exceeded maximum size of 1024KB."]);
  r = await call("POST", "/api/submit/1", { headers: { ...auth(tok), "content-type": "multipart/form-data; boundary=zz" }, body: "--zz\r\nContent-Disposition: form-data; name=\"summary\"\r\n\r\n{}" });
  expect([r.status, r.json().detail]).toEqual([400, "Invalid multipart data."]);
  r = await call("POST", "/api/submit/1", { headers: { ...auth(tok), "content-type": "multipart/form-data" }, body: "x" });
  expect([r.status, r.json().detail]).toEqual([400, "Invalid multipart data."]);
  // summary sent as a file, results as a text field: the same 422 details as FastAPI
  const odd = new FormData();
  odd.append("summary", new Blob(["{}"]), "s.json");
  odd.append("results", "text");
  r = await call("POST", "/api/submit/1", { headers: auth(tok), body: odd });
  expect(r.status).toBe(422);
  expect(r.json().detail.map((d: any) => [d.loc[1], d.type])).toEqual([["results", "value_error"], ["summary", "string_type"]]);
  expect(r.json().detail[1].input).toEqual({ filename: "s.json" });
  // urlencoded: results can only be text
  r = await call("POST", "/api/submit/1", { headers: { ...auth(tok), "content-type": "application/x-www-form-urlencoded" }, body: "summary=%7B%7D&results=abc" });
  expect([r.status, r.json().detail[0].type]).toEqual([422, "value_error"]);
  // an unknown token is refused before the body is read
  r = await call("POST", "/api/submit/1", { headers: { ...auth("nope"), "content-type": "multipart/form-data; boundary=zz" }, body: "garbage" });
  expect(r.status).toBe(401);
  expect(tmpEntries()).toEqual([]);
}, 30000);

test("the multipart reader finds every part however the body is cut into chunks", async () => {
  const rnd = (() => { let x = 12345; return () => (x = (x * 1103515245 + 12345) % 2147483648) / 2147483648; })();
  const file = new Uint8Array(20000).map(() => Math.floor(rnd() * 256));
  // Bytes that look like the start of the separator inside the data.
  file.set(new TextEncoder().encode("\r\n--bound\r\n--boun"), 10000);
  for (let round = 0; round < 24; round++) {
    const form = new FormData();
    form.append("summary", '{"a": "\r\n--x"}');
    form.append("results", new Blob([file]), "r.tar.gz");
    form.append("summary", "second");
    const req0 = new Request("http://x/", { method: "POST", body: form });
    const ctype = req0.headers.get("content-type")!;
    const raw = new Uint8Array(await req0.arrayBuffer());
    const maxChunk = [3, 17, 100, 5000, 100000, 1000000][round % 6];
    let pos = 0;
    const body = new ReadableStream<Uint8Array>({
      pull(ctl) {
        if (pos >= raw.length) { ctl.close(); return; }
        const n = 1 + Math.floor(rnd() * maxChunk);
        ctl.enqueue(raw.slice(pos, pos + n)); pos += n;
      },
    });
    const req = new Request("http://x/", { method: "POST", body, headers: { "content-type": ctype } });
    const dir = join(tmp, `f${round}`);
    mkdirSync(dir);
    const got = (await readForm(req, dir, { maxFileBytes: MB, keepFiles: new Set(["results"]), fileTooLarge: () => "big" }))!;
    expect(got.get("summary")).toEqual([{ kind: "field", value: '{"a": "\r\n--x"}' }, { kind: "field", value: "second" }]);
    const f = got.get("results")![0] as any;
    expect([f.kind, f.filename, f.size]).toEqual(["file", "r.tar.gz", file.length]);
    expect(new Uint8Array(readFileSync(f.path))).toEqual(file);
  }
}, 60000);

test("the streaming csv reader gives what csvRows gives, however the text is cut", () => {
  const samples = ["a,b\r\n\r\n\"x\ny\",\"q\"\"\"\nlast", "a,\"b\n", "h1,h2\r\n1,2\r\n", "h\r", "a\rb\r\nc\n\n", '"q"x,y\n', "", "\n", "x,\"\"\"\"\r\n"];
  for (const s of samples) {
    const want = [...csvRows(s)];
    for (const step of [1, 2, 3, 7, 1000]) {
      const got: string[][] = [];
      const c = new CsvStream((r) => got.push(r));
      for (let i = 0; i < s.length; i += step) c.feed(s.slice(i, i + step));
      c.finish();
      expect([s, step, got]).toEqual([s, step, want]);
    }
  }
});

// ---------------------------------------------------------------- a large valid archive

/** A ustar header for a regular file of `size` bytes. */
function header(name: string, size: number): Uint8Array {
  const h = tarBytes([{ name, data: "" }]).slice(0, 512);
  const enc = new TextEncoder();
  h.set(enc.encode(size.toString(8).padStart(11, "0") + "\0"), 124);
  h.fill(0x20, 148, 156);
  let sum = 0;
  for (const b of h) sum += b;
  h.set(enc.encode(sum.toString(8).padStart(6, "0") + "\0 "), 148);
  return h;
}

/** .tar.gz of the five tasks plus one file of `bigMB` MB of zeros (gzipped as a stream: small in memory). */
async function bigArchive(tasks: string[], bigMB: number): Promise<Uint8Array> {
  const items: TarItem[] = [{ name: "run_log.jsonl", data: readFileSync(join(E2E, "run_log.jsonl")) }];
  for (const t of tasks) for (const f of ["rows.csv", "review.csv", "check_report.txt", "carry.json"]) items.push({ name: `${t}/${f}`, data: readFileSync(join(E2E, t, f)) });
  const gz = createGzip({ level: 1 });
  const out: Buffer[] = [];
  gz.on("data", (b: Buffer) => out.push(b));
  const done = new Promise((r) => gz.on("end", r));
  gz.write(header("big/zeros.bin", bigMB * MB));
  const zeros = new Uint8Array(MB);
  for (let i = 0; i < bigMB; i++) if (!gz.write(zeros)) await new Promise((r) => gz.once("drain", r));
  gz.end(tarBytes(items));
  await done;
  return new Uint8Array(Buffer.concat(out));
}

needsData("a large unpack does not stop other requests", async () => {
  db.loadTasks(db.connect(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  const c = await claim(a);
  const five = KANSAS.slice(0, 5);
  const bigMB = 280;          // under the 300 MB unpacked cap
  const gz = await bigArchive(five, bigMB);
  Bun.gc(true);
  const before = rssMB();
  let peak = before;
  const form = new FormData();
  form.append("results", new Blob([gz as BlobPart], { type: "application/gzip" }), "r.tar.gz");
  form.append("summary", JSON.stringify(summaryFor(five)));
  const t0 = performance.now();
  let finished = false;
  const sub = fetch(`${base}/api/submit/${c.stretch_id}`, { method: "POST", body: form, headers: auth(a) })
    .then(async (r) => { finished = true; return [r.status, await r.text()]; });
  // While it runs: /healthz over HTTP and a heartbeat, back to back (what a dashboard or another worker would see),
  // and the event loop's own lag (a 5 ms timer: how late it fires).
  const lat: number[] = [], hbLat: number[] = [];
  let lag = 0, last = performance.now();
  const sampler = setInterval(() => { const n = performance.now(); lag = Math.max(lag, n - last - 5); last = n; }, 5);
  while (!finished) {
    let s = performance.now();
    const h = await fetch(`${base}/healthz`);
    expect(h.status).toBe(200);
    lat.push(performance.now() - s);
    s = performance.now();
    const hb = await fetch(`${base}/api/heartbeat`, { method: "POST", body: JSON.stringify({ stretch_id: c.stretch_id, tasks_done: 5 }), headers: auth(a) });
    expect(hb.status).toBe(200);
    hbLat.push(performance.now() - s);
    peak = Math.max(peak, rssMB());
    await Bun.sleep(5);
  }
  clearInterval(sampler);
  const total = performance.now() - t0;
  expect(await sub).toEqual([200, '{"ok":true}']);
  const stat = (xs: number[]) => { const v = [...xs].sort((x, y) => x - y); return `median ${v[v.length >> 1].toFixed(1)} ms, max ${v[v.length - 1].toFixed(1)} ms`; };
  console.log(`large unpack (${(gz.length / MB).toFixed(2)} MB gz -> ${bigMB} MB file): submit took ${total.toFixed(0)} ms; meanwhile ` +
              `${lat.length} /healthz answered (${stat(lat)}), heartbeats (${stat(hbLat)}); event loop lag max ${lag.toFixed(0)} ms; ` +
              `RSS ${before.toFixed(0)} -> peak ${peak.toFixed(0)} MB (+${(peak - before).toFixed(0)} MB)`);
  expect(lat.length).toBeGreaterThan(5);
  expect(Math.max(...lat)).toBeLessThan(1000);       // generous: the test machine is shared and busy
  expect(peak - before).toBeLessThan(150);
  const stored = join(env, "results", String(c.stretch_id), "1");
  expect(Bun.file(join(stored, "big", "zeros.bin")).size).toBe(bigMB * MB);
  expect(tmpEntries()).toEqual([]);
}, 120000);

needsData("over the unpacked cap is refused and leaves nothing behind", async () => {
  db.loadTasks(db.connect(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  const c = await claim(a);
  const five = KANSAS.slice(0, 5);
  const gz = await bigArchive(five, config.MAX_UNPACKED_BYTES / MB + 1);
  const form = new FormData();
  form.append("results", new Blob([gz as BlobPart]), "r.tar.gz");
  form.append("summary", JSON.stringify(summaryFor(five)));
  const r = await fetch(`${base}/api/submit/${c.stretch_id}`, { method: "POST", body: form, headers: auth(a) });
  expect([r.status, (await r.json()).detail]).toEqual([400, "rejected: unpacked size over 300 MB"]);
  // a truncated archive
  const form2 = new FormData();
  form2.append("results", new Blob([gz.subarray(0, 2000) as BlobPart]), "r.tar.gz");
  form2.append("summary", JSON.stringify(summaryFor(five)));
  const r2 = await fetch(`${base}/api/submit/${c.stretch_id}`, { method: "POST", body: form2, headers: auth(a) });
  expect([r2.status, (await r2.json()).detail]).toEqual([400, "rejected: malformed archive: Compressed file ended before the end-of-stream marker was reached"]);
  expect(sql(env, "SELECT status FROM stretches WHERE id=?", c.stretch_id)[0][0]).toBe("leased");
  expect(existsSync(join(env, "results"))).toBe(false);
  expect(tmpEntries()).toEqual([]);
}, 120000);

test("a results folder that a submission refers to is never deleted", async () => {
  const { moveIntoPlace } = await import("./results");
  const dest = join(tmp, "results", "1", "1"), staging = join(tmp, "staging");
  mkdirSync(dest, { recursive: true }); writeFileSync(join(dest, "old.txt"), "old");
  mkdirSync(staging); writeFileSync(join(staging, "new.txt"), "new");
  const moved = moveIntoPlace(staging, dest, () => true);
  expect(moved).not.toBeNull();
  expect(readFileSync(join(moved!, "old.txt"), "utf8")).toBe("old");
  expect(readFileSync(join(dest, "new.txt"), "utf8")).toBe("new");
});
