// Port of nd/server/tests/test_server.py (the worker protocol, downloads, load-tasks, admin and export tests; the
// results/report/check page tests belong to the pages API). Same scenarios and assertions.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { main as adminMain } from "./admin_cli";
import * as db from "./db";
import { csvDicts, csvRows } from "./py";
import {
  ADMIN, addWorker, auth, buildArchive, call, claim, E2E, get, HAVE_DATA, KANSAS, kansasCsv, post, readZip, setupEnv,
  sql, submit, summaryFor, TASKS_CSV, tarGz, teardownEnv, type TarItem,
} from "./testlib";

let tmp = "", env = "";
beforeEach(() => ({ tmp, env } = setupEnv()));
afterEach(() => teardownEnv(tmp));
const con = () => db.connect();
const needsData = test.skipIf(!HAVE_DATA);
const manifest = (z: Map<string, Uint8Array>) => [...csvDicts(new TextDecoder().decode(z.get("manifest.csv")!))];

// ---------------------------------------------------------------- auth and public pages

test("public pages", async () => {
  expect((await get("/healthz")).json()).toEqual({ ok: true });
  // "/" (the short index page) is served by the web app, not by the coordinator port.
  expect((await get("/install.sh")).status).toBe(404);
  mkdirSync(join(env, "dl"), { recursive: true });
  writeFileSync(join(env, "dl", "install.sh"), "#!/bin/sh\necho hi\n");
  const r = await get("/install.sh");
  expect(r.status).toBe(200);
  expect(r.text).toContain("echo hi");
});

test("token auth and revoke", async () => {
  expect((await get("/api/hello")).status).toBe(401);
  expect((await get("/api/hello", auth("nope"))).status).toBe(401);
  const tok = addWorker("alice");
  const r = await get("/api/hello", auth(tok));
  expect(r.status).toBe(200);
  const j = r.json();
  expect(j.worker).toBe("alice");
  expect(j.models).toEqual([]);
  expect(j.worker_version_min).toBe("0.1.0");
  expect(j.settings).toEqual({ pieces: 2, stretch_tasks: 5 });
  // token stored hashed only
  expect(JSON.stringify(sql(env, "SELECT * FROM workers"))).not.toContain(tok);
  expect(adminMain(["revoke", "alice"], () => {})).toBe(0);
  expect((await get("/api/hello", auth(tok))).status).toBe(401);
});

test("hello lists models", async () => {
  const tok = addWorker("alice");
  mkdirSync(join(env, "dl"), { recursive: true });
  const models = [{ name: "dun", path: "models/dun.tar", sha256: "ab".repeat(32), bytes: 123 }];
  writeFileSync(join(env, "dl", "models.json"), JSON.stringify(models));
  expect((await get("/api/hello", auth(tok))).json().models).toEqual(models);
});

test("admin disabled without token", async () => {
  delete process.env.ND_ADMIN_TOKEN;
  expect((await get("/admin")).status).toBe(404);
  expect((await get("/admin?key=x")).status).toBe(404);
  expect((await get("/admin/export.zip")).status).toBe(404);
});

test("admin requires key", async () => {
  expect((await get("/admin")).status).toBe(401);
  expect((await get("/admin?key=wrong")).status).toBe(401);
  expect((await get(`/admin?key=${ADMIN}`)).status).toBe(200);
  expect((await get("/admin", auth(ADMIN))).status).toBe(200);
});

// ---------------------------------------------------------------- downloads

test("dl range and traversal", async () => {
  const tok = addWorker("alice");
  mkdirSync(join(env, "dl", "models"), { recursive: true });
  const blob = new Uint8Array(256 * 40).map((_, i) => i % 256);
  writeFileSync(join(env, "dl", "models", "m.bin"), blob);
  expect((await get("/dl/models/m.bin")).status).toBe(401);
  let r = await get("/dl/models/m.bin", auth(tok));
  expect(r.status).toBe(200);
  expect(r.body).toEqual(blob);
  expect(r.headers.get("accept-ranges")).toBe("bytes");
  r = await get(`/dl/models/m.bin?token=${tok}`, { Range: "bytes=100-199" });
  expect(r.status).toBe(206);
  expect(r.body).toEqual(blob.slice(100, 200));
  expect(r.headers.get("content-range")).toBe(`bytes 100-199/${blob.length}`);
  r = await get("/dl/models/m.bin", { ...auth(tok), Range: "bytes=10000-" });
  expect(r.status).toBe(206);
  expect(r.body).toEqual(blob.slice(10000));
  r = await get("/dl/models/m.bin", { ...auth(tok), Range: "bytes=-5" });
  expect(r.body).toEqual(blob.slice(-5));
  expect((await get("/dl/models/m.bin", { ...auth(tok), Range: `bytes=${blob.length}-` })).status).toBe(416);
  // traversal: the database sits one level above dl/
  for (const p of ["/dl/..%2Fnd.sqlite3", "/dl/models/..%2F..%2Fnd.sqlite3", "/dl/%2e%2e/nd.sqlite3", "/dl//etc/passwd"])
    expect([p, (await get(p, auth(tok))).status]).toEqual([p, 404]);
  expect((await get("/dl/models/missing.bin", auth(tok))).status).toBe(404);
});

// ---------------------------------------------------------------- load-tasks

needsData("load-tasks chains", () => {
  const lines: string[] = [];
  expect(adminMain(["load-tasks", TASKS_CSV, "--editions", "1905-01,1910-01"], (s) => lines.push(s))).toBe(0);
  const out = lines.join("\n");
  const [nChains, nTasks, nStr] = sql(env, "SELECT (SELECT COUNT(*) FROM chains), (SELECT COUNT(*) FROM tasks), (SELECT COUNT(*) FROM stretches)")[0];
  expect(out).toContain(`loaded ${nChains} chains, ${nTasks} tasks, ${nStr} stretches`);
  // 1905-01 has 560 dun tasks (12 replicates), 1910-01 has 648 (19 replicates)
  expect(nTasks).toBe((560 - 12) + (648 - 19));
  expect(nChains).toBeGreaterThan(100);
  expect(nChains).toBeLessThan(300);
  expect(nStr).toBe(sql(env, "SELECT n_tasks FROM chains").reduce((a, r) => a + Math.floor((r[0] + 4) / 5), 0));
  // every chain: one loc_id and state, consecutive images
  for (const c of db.all(con(), "SELECT * FROM chains")) {
    const ts = db.all(con(), "SELECT * FROM tasks WHERE chain_id=? ORDER BY idx", c.id);
    expect(ts.length).toBe(c.n_tasks);
    for (let i = 1; i < ts.length; i++) expect(ts[i].first_image).toBe(ts[i - 1].last_image + 1);
  }
  // the 1910 Kansas chain starts at image 327 and is 14 tasks long
  const k = db.get(con(), "SELECT * FROM chains WHERE loc_id='jan1910v167p1' AND state_hint='KANSAS'")!;
  expect(k.n_tasks).toBe(14);
  expect(db.get(con(), "SELECT first_image FROM tasks WHERE chain_id=? AND idx=0", k.id)!.first_image).toBe(327);
  // loading the same edition again adds nothing
  const r = db.loadTasks(con(), TASKS_CSV, new Set(["1910-01"]), 5);
  expect(r.chains).toBe(0);
  expect(r.skipped_editions).toEqual(["1910-01"]);
});

// ---------------------------------------------------------------- claiming

needsData("claim order and reclaim", async () => {
  db.loadTasks(con(), TASKS_CSV, new Set(["1910-01"]), 5);
  const a = addWorker("a"), b = addWorker("b");
  const c1 = await claim(a);
  const first = db.get(con(), "SELECT c.*, t.first_image FROM chains c JOIN tasks t ON t.chain_id=c.id AND t.idx=0 ORDER BY c.id LIMIT 1")!;
  expect(c1.loc_id).toBe(first.loc_id);
  expect(c1.state_hint).toBe(first.state_hint);
  expect(c1.first_image).toBe(first.first_image);
  expect(c1.last_image).toBe(first.first_image + 2 * Math.min(5, first.n_tasks) - 1);
  expect(c1.per_task).toBe(2);
  expect(c1.carry_town).toBeNull();
  expect(c1.lease_seconds).toBe(3600);
  expect(db.get(con(), "SELECT * FROM stretches WHERE id=?", c1.stretch_id)!.start_idx).toBe(0);
  // second worker: another chain
  const c2 = await claim(b);
  expect(c2.stretch_id).not.toBe(c1.stretch_id);
  const ch = (sid: number) => db.get(con(), "SELECT chain_id FROM stretches WHERE id=?", sid)!.chain_id;
  expect(ch(c2.stretch_id)).not.toBe(ch(c1.stretch_id));
  // same worker again: same stretch
  expect((await claim(a)).stretch_id).toBe(c1.stretch_id);
});

test("old worker waits", async () => {
  const tok = addWorker("a");
  const j = await claim(tok, "0.0.9");
  expect(j.wait_seconds).toBeGreaterThan(0);
  expect(j.reason).toContain("update");
});

test("no work waits", async () => {
  const tok = addWorker("a");
  const j = await claim(tok);
  expect("stretch_id" in j).toBe(false);
  expect(j.wait_seconds).toBe(300);
});

needsData("heartbeat and expiry", async () => {
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a"), b = addWorker("b");
  const sid = (await claim(a)).stretch_id;
  sql(env, "UPDATE stretches SET lease_until=? WHERE id=?", Date.now() / 1000 + 10, sid);
  let r = await post("/api/heartbeat", { stretch_id: sid, tasks_done: 2, note: "page 335" }, auth(a));
  expect(r.json()).toEqual({ ok: true, cancel: false });
  const [lease, done, note] = sql(env, "SELECT lease_until, tasks_done, note FROM stretches WHERE id=?", sid)[0];
  expect(lease).toBeGreaterThan(Date.now() / 1000 + 3000);
  expect(done).toBe(2);
  expect(note).toBe("page 335");
  // only one stretch of the chain can be out: b waits
  expect("wait_seconds" in (await claim(b))).toBe(true);
  // lease runs out -> b gets the same stretch, a is told to cancel
  sql(env, "UPDATE stretches SET lease_until=? WHERE id=?", Date.now() / 1000 - 1, sid);
  expect((await claim(b)).stretch_id).toBe(sid);
  r = await post("/api/heartbeat", { stretch_id: sid, tasks_done: 3 }, auth(a));
  expect(r.json()).toEqual({ ok: true, cancel: true });
  expect((await submit(a, sid, new TextEncoder().encode("x"), {})).status).toBe(409);
});

// ---------------------------------------------------------------- submit

needsData("submit advances chain and carries", async () => {
  const r0 = db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  expect([r0.chains, r0.tasks, r0.stretches]).toEqual([1, 10, 2]);
  const a = addWorker("a"), b = addWorker("b");
  const c = await claim(a);
  expect([c.first_image, c.last_image]).toEqual([331, 340]);
  const first5 = KANSAS.slice(0, 5);
  const summ = summaryFor(first5);
  const r = await submit(a, c.stretch_id, buildArchive(first5), summ);
  expect(r.status).toBe(200);
  expect(r.json()).toEqual({ ok: true });
  const stored = join(env, "results", String(c.stretch_id), "1");
  expect(existsSync(join(stored, KANSAS[0], "rows.csv"))).toBe(true);
  expect(existsSync(join(stored, "run_log.jsonl"))).toBe(true);
  expect(sql(env, "SELECT next_index FROM chains")[0][0]).toBe(5);
  // resubmitting is refused: the stretch is done
  expect((await submit(a, c.stretch_id, buildArchive(first5), summ)).status).toBe(409);
  // next stretch of the chain goes to b, with the carry from a's summary
  const n = await claim(b);
  expect([n.first_image, n.last_image]).toEqual([341, 350]);
  expect(n.carry_town).toBe(summ.carry_town);
  expect(n.carry_city).toBe(summ.carry_city);
  const sub = sql(env, "SELECT rows, hard_errors, review_lines FROM submissions")[0];
  expect(sub[0]).toBe(summ.tasks.reduce((x, t) => x + t.rows, 0));
  expect(sub[1]).toBe(5);
  expect(sub[2]).toBe(50);
  // admin page shows the worker and progress
  const page = (await get(`/admin?key=${ADMIN}`)).text;
  expect(page).toContain("1910-01");
  expect(page).toContain(">a<");
  expect(page).toContain("5/10");
});

describe("submit rejects malformed", () => {
  const CASES = ["missing_task", "bad_header", "not_gzip", "traversal", "symlink", "absolute", "too_many_files", "bad_summary"];
  for (const kase of CASES) {
    needsData(kase, async () => {
      db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
      const a = addWorker("a");
      const sid = (await claim(a)).stretch_id;
      const summ = summaryFor(KANSAS.slice(0, 5));
      let data: Uint8Array;
      if (kase === "missing_task") data = buildArchive(KANSAS.slice(0, 5), KANSAS[2]);
      else if (kase === "bad_header") data = tarGz(KANSAS.slice(0, 5).map((t) => ({ name: `${t}/rows.csv`, data: "firm,town\nx,y\n" })));
      else if (kase === "not_gzip") data = new TextEncoder().encode("this is not an archive");
      else {
        const items: TarItem[] = KANSAS.slice(0, 5).map((t) => ({ name: `${t}/rows.csv`, data: readFileSync(join(E2E, t, "rows.csv")) }));
        if (kase === "traversal") items.push({ name: "../evil.txt", data: "x" });
        else if (kase === "absolute") items.push({ name: "/tmp/evil.txt", data: "x" });
        else if (kase === "symlink") items.push({ name: "link", type: "2", linkname: "/etc/passwd" });
        else if (kase === "too_many_files") for (let i = 0; i < 400; i++) items.push({ name: `junk/${i}.txt`, data: "" });
        data = tarGz(items);
      }
      let r;
      if (kase === "bad_summary") {
        const form = new FormData();
        form.append("results", new Blob([buildArchive(KANSAS.slice(0, 5)) as BlobPart], { type: "application/gzip" }), "r.tar.gz");
        form.append("summary", "not json");
        r = await call("POST", `/api/submit/${sid}`, { headers: auth(a), body: form });
      } else r = await submit(a, sid, data, summ);
      expect([kase, r.status]).toEqual([kase, 400]);
      expect(sql(env, "SELECT next_index FROM chains")[0][0]).toBe(0);
      expect(sql(env, "SELECT status FROM stretches WHERE id=?", sid)[0][0]).toBe("leased");
      expect(!existsSync(join(env, "results")) || readdirSync(join(env, "results")).length === 0).toBe(true);
      expect(existsSync(join(tmp, "evil.txt"))).toBe(false);
    });
  }
});

// ---------------------------------------------------------------- failures

needsData("fail three times parks", async () => {
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  let c: any;
  for (let i = 0; i < 3; i++) {
    c = await claim(a);
    expect("stretch_id" in c).toBe(true);
    expect((await post(`/api/fail/${c.stretch_id}`, { reason: `boom ${i}` }, auth(a))).json()).toEqual({ ok: true });
  }
  expect(sql(env, "SELECT status, failures, last_error FROM stretches WHERE id=?", c.stretch_id)[0]).toEqual(["parked", 3, "boom 2"]);
  // chain is blocked: nothing to claim
  expect("wait_seconds" in (await claim(a))).toBe(true);
  expect((await get(`/admin?key=${ADMIN}`)).text).toContain("Requeue");
  const r = await post(`/admin/requeue/${c.stretch_id}`, undefined, auth(ADMIN));
  expect(r.json()).toEqual({ ok: true });
  expect((await claim(a)).stretch_id).toBe(c.stretch_id);
});

// ---------------------------------------------------------------- verification

needsData("verification", async () => {
  process.env.ND_VERIFY_RATE = "1";
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a"), b = addWorker("b");
  const c = await claim(a);
  const first5 = KANSAS.slice(0, 5);
  expect((await submit(a, c.stretch_id, buildArchive(first5), summaryFor(first5))).status).toBe(200);
  const v = sql(env, "SELECT id, verify_of, status FROM stretches WHERE kind='verify'");
  expect(v.length).toBe(1);
  expect(v[0][1]).toBe(c.stretch_id);
  // a never gets its own verification; it gets the chain's next stretch
  const n = await claim(a);
  expect(n.stretch_id).not.toBe(v[0][0]);
  expect(n.first_image).toBe(341);
  // b gets the verification, with the carry the original was given (none: start of chain)
  const vb = await claim(b);
  expect(vb.stretch_id).toBe(v[0][0]);
  expect([vb.first_image, vb.last_image]).toEqual([331, 340]);
  expect(vb.carry_town).toBeNull();
  expect((await submit(b, vb.stretch_id, buildArchive(first5), summaryFor(first5))).status).toBe(200);
  expect(sql(env, "SELECT next_index FROM chains")[0][0]).toBe(5);    // unchanged by the verification
  expect(sql(env, "SELECT agreement FROM submissions WHERE stretch_id=?", vb.stretch_id)[0][0]).toBeCloseTo(1.0);
  expect(existsSync(join(env, "results", String(vb.stretch_id), "1", KANSAS[0], "rows.csv"))).toBe(true);
  expect((await get(`/admin?key=${ADMIN}`)).text).toContain("100.0%");
  // export holds only the original
  const man = manifest(readZip((await get(`/admin/export.zip?key=${ADMIN}`)).body));
  expect(man.map((m) => m.task)).toEqual(first5);
  expect(new Set(man.map((m) => m.worker))).toEqual(new Set(["a"]));
});

// ---------------------------------------------------------------- export

needsData("export zip", async () => {
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  for (const part of [KANSAS.slice(0, 5), KANSAS.slice(5)]) {
    const c = await claim(a);
    const r = await submit(a, c.stretch_id, buildArchive(part), summaryFor(part));
    expect([r.status, r.text]).toEqual([200, '{"ok":true}']);
  }
  const r = await get("/admin/export.zip", auth(ADMIN));
  expect(r.status).toBe(200);
  expect(r.headers.get("content-type")).toBe("application/zip");
  const z = readZip(r.body);     // checks every CRC, like testzip()
  // Python's zipfile must read it too.
  const zp = join(tmp, "export.zip");
  writeFileSync(zp, r.body);
  const py = spawnSync("python3", ["-I", "-c", "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); print(z.testzip(), len(z.namelist()))", zp], { encoding: "utf8" });
  if (py.status !== null && !py.error) expect(py.stdout.trim()).toBe(`None ${z.size}`);
  for (const t of KANSAS) for (const f of ["rows.csv", "review.csv", "check_report.txt", "carry.json"]) expect(z.has(`${t}/${f}`)).toBe(true);
  expect(z.get(`${KANSAS[3]}/rows.csv`)).toEqual(new Uint8Array(readFileSync(join(E2E, KANSAS[3], "rows.csv"))));
  const man = manifest(z);
  expect(Object.keys(man[0])).toEqual(["task", "stretch_id", "worker", "submitted_at", "rows", "hard_errors", "review_lines"]);
  expect(man.map((m) => m.task)).toEqual(KANSAS);
  expect(man[man.length - 1].rows).toBe("0");      // 0349: real empty rows.csv (no firms on the page)
  expect(Number(man[0].rows)).toBe(summaryFor(KANSAS.slice(0, 1)).tasks[0].rows);
  expect(sql(env, "SELECT next_index, n_tasks FROM chains")[0]).toEqual([10, 10]);
  expect("wait_seconds" in (await claim(a))).toBe(true);
  expect((await get("/admin/api/tasks")).status).toBe(401);
  const lst = (await get("/admin/api/tasks", auth(ADMIN))).json().tasks;
  expect(lst.map((t: any) => t.task)).toEqual(KANSAS);
  expect(lst[0].worker).toBe("a");
  expect(lst[0].trace).toBe(false);
  expect((await get("/admin/api/tasks?loc=nosuch", auth(ADMIN))).json().tasks).toEqual([]);
  const f = await get(`/admin/api/task/${KANSAS[3]}/rows.csv`, auth(ADMIN));
  expect(f.status).toBe(200);
  expect(f.body).toEqual(new Uint8Array(readFileSync(join(E2E, KANSAS[3], "rows.csv"))));
  expect((await get(`/admin/api/task/${KANSAS[3]}/trace.json.gz`, auth(ADMIN))).status).toBe(404);
  expect((await get(`/admin/api/task/${KANSAS[3]}/run_log.jsonl`, auth(ADMIN))).status).toBe(404);
  expect((await get("/admin/api/task/nosuch/rows.csv", auth(ADMIN))).status).toBe(404);
});

// ---------------------------------------------------------------- beyond the Python suite

needsData("trace.json.gz is kept, listed and downloadable", async () => {
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  const c = await claim(a);
  const first5 = KANSAS.slice(0, 5);
  const trace = Bun.gzipSync(new TextEncoder().encode(JSON.stringify({ strips: [] })));
  const items: TarItem[] = [{ name: "run_log.jsonl", data: readFileSync(join(E2E, "run_log.jsonl")) }];
  for (const t of first5) {
    for (const f of ["rows.csv", "review.csv", "check_report.txt", "carry.json"]) items.push({ name: `${t}/${f}`, data: readFileSync(join(E2E, t, f)) });
    items.push({ name: `${t}/trace.json.gz`, data: trace });
  }
  expect((await submit(a, c.stretch_id, tarGz(items), summaryFor(first5))).status).toBe(200);
  const lst = (await get("/admin/api/tasks?loc=jan1910v167p1", auth(ADMIN))).json().tasks;
  expect(lst.map((t: any) => t.trace)).toEqual([true, true, true, true, true]);
  const r = await get(`/admin/api/task/${KANSAS[0]}/trace.json.gz`, auth(ADMIN));
  expect(r.status).toBe(200);
  expect(r.headers.get("content-type")).toBe("application/gzip");
  expect(r.body).toEqual(trace);
  const z = readZip((await get("/admin/export.zip", auth(ADMIN))).body);
  expect(z.has(`${KANSAS[0]}/trace.json.gz`)).toBe(true);
  expect(z.has(`_stretches/${c.stretch_id}/run_log.jsonl`)).toBe(true);
});

needsData("400 entries pass, 401 are refused; archives from GNU tar and Python's tarfile are read", async () => {
  db.loadTasks(con(), kansasCsv(tmp), new Set(["1910-01"]), 5);
  const a = addWorker("a");
  const sid = (await claim(a)).stretch_id;
  const five = KANSAS.slice(0, 5);
  const base: TarItem[] = five.map((t) => ({ name: `${t}/rows.csv`, data: readFileSync(join(E2E, t, "rows.csv")) }));
  const junk = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `junk/${i}.txt`, data: "" }));
  let r = await submit(a, sid, tarGz([...base, ...junk(396)]), summaryFor(five));
  expect([r.status, r.json().detail]).toEqual([400, "rejected: more than 400 entries"]);
  r = await submit(a, sid, tarGz([...base, ...junk(395)]), summaryFor(five));
  expect([r.status, r.text]).toEqual([200, '{"ok":true}']);
  const relet = () => sql(env, "UPDATE stretches SET status='leased', worker_id=(SELECT id FROM workers WHERE name='a'), lease_until=? WHERE id=?", Date.now() / 1000 + 100, sid);
  relet();
  // GNU tar with a long (> 100 byte) member name, written in GNU format (././@LongLink)
  const src = join(tmp, "src");
  for (const t of five) { mkdirSync(join(src, t), { recursive: true }); writeFileSync(join(src, t, "rows.csv"), readFileSync(join(E2E, t, "rows.csv"))); }
  const long = "x".repeat(150);
  writeFileSync(join(src, five[0], long), "long");
  const gnu = spawnSync("tar", ["--format=gnu", "-czf", join(tmp, "gnu.tar.gz"), "-C", src, ...five], { encoding: "utf8" });
  if (gnu.status === 0) {
    r = await submit(a, sid, readFileSync(join(tmp, "gnu.tar.gz")), summaryFor(five));
    expect([r.status, r.text]).toEqual([200, '{"ok":true}']);
    expect(readFileSync(join(env, "results", String(sid), "1", five[0], long), "utf8")).toBe("long");
  }
  // Python's tarfile in pax format (long and non-ASCII names go into pax headers)
  relet();
  writeFileSync(join(src, five[1], "café-" + "y".repeat(120)), "pax");
  const pyTar = spawnSync("python3", ["-I", "-c",
    "import sys,tarfile; t=tarfile.open(sys.argv[1],'w:gz',format=tarfile.PAX_FORMAT); [t.add(sys.argv[2]+'/'+n, arcname=n) for n in sys.argv[3:]]; t.close()",
    join(tmp, "pax.tar.gz"), src, ...five], { encoding: "utf8" });
  if (pyTar.status === 0) {
    r = await submit(a, sid, readFileSync(join(tmp, "pax.tar.gz")), summaryFor(five));
    expect([r.status, r.text]).toEqual([200, '{"ok":true}']);
    expect(readFileSync(join(env, "results", String(sid), "1", five[1], "café-" + "y".repeat(120)), "utf8")).toBe("pax");
  }
});

test("protocol details: status codes and messages", async () => {
  const tok = addWorker("w");
  // an empty body has no version: told to update, as Python does
  expect((await post("/api/claim", undefined, auth(tok))).json()).toEqual({ wait_seconds: 300, reason: "worker too old; need 0.1.0 or newer: run nd-worker update" });
  let r = await call("POST", "/api/claim", { headers: auth(tok), body: "{bad" });
  expect([r.status, r.json()]).toEqual([400, { detail: "body is not JSON" }]);
  r = await call("POST", "/api/claim", { headers: auth("nope"), body: "{bad" });
  expect(r.status).toBe(400);                                            // the body is read before the token
  r = await post("/api/heartbeat", { stretch_id: "x" }, auth(tok));
  expect([r.status, r.json()]).toEqual([400, { detail: "stretch_id required" }]);
  r = await post("/api/heartbeat", { stretch_id: 5 }, auth(tok));
  expect(r.json()).toEqual({ ok: true, cancel: true });
  r = await post("/api/fail/abc", {}, auth(tok));
  expect(r.status).toBe(422);
  expect(r.json().detail[0].loc).toEqual(["path", "stretch_id"]);
  expect((await post("/api/fail/abc", {}, auth("nope"))).status).toBe(401);
  expect((await post("/api/fail/7", {}, auth(tok))).json()).toEqual({ ok: true });
  r = await call("POST", "/api/submit/1", { headers: auth(tok) });
  expect(r.status).toBe(422);
  expect(r.json().detail.map((d: any) => d.loc[1])).toEqual(["results", "summary"]);
  r = await submit(tok, 1, new Uint8Array(1), {});
  expect([r.status, r.json()]).toEqual([409, { detail: "this stretch is not leased to you" }]);
  expect((await get("/api/claim", auth(tok))).status).toBe(405);
  expect((await call("HEAD", "/healthz")).status).toBe(405);
  expect((await get("/admin/nosuch")).status).toBe(404);
  expect(await (await import("../coordinator")).handleCoordinator(new Request("http://x/api/v1/progress"), new URL("http://x/api/v1/progress"))).toBeNull();
  r = await call("POST", `/admin/requeue/99`, { headers: auth(ADMIN) });
  expect([r.status, r.json()]).toEqual([404, { ok: false, error: "no such stretch, or it is done" }]);
  r = await call("POST", `/admin/requeue/99?key=${ADMIN}`, { headers: { accept: "text/html" } });
  expect([r.status, r.headers.get("location")]).toEqual([303, `/admin?key=${ADMIN}`]);
  // HEAD on a download: headers only
  mkdirSync(join(env, "dl"), { recursive: true });
  writeFileSync(join(env, "dl", "f.bin"), "0123456789");
  r = await call("HEAD", "/dl/f.bin", { headers: { ...auth(tok), Range: "bytes=2-4" } });
  expect([r.status, r.headers.get("content-range"), r.headers.get("content-length"), r.body.length]).toEqual([206, "bytes 2-4/10", "3", 0]);
  expect((await get("/dl/f.bin", { ...auth(tok), Range: "bytes=1-2,4-5" })).status).toBe(416);
});

test("rows.csv parsing follows Python's csv module", () => {
  expect([...csvRows("a,b\r\n\r\n\"x\ny\",\"q\"\"\"\nlast")]).toEqual([["a", "b"], [], ["x\ny", 'q"'], ["last"]]);
  expect([...csvRows("a,\"b\n")]).toEqual([["a", "b\n"]]);
});
