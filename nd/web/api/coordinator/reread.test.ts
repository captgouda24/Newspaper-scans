// Reading finished stretches again (admin_cli reread, db.reread): selection, skips, dry run, and what happens when the
// re-read comes back: old files and rows kept, the new reading accepted, the chain and verifications left alone. Also
// /admin/api/attempts and /admin/api/task/{task}/{file}?attempt=N.
import { afterEach, beforeEach, expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { main as adminMain } from "./admin_cli";
import * as db from "./db";
import { csvDicts } from "./py";
import {
  ADMIN, addWorker, auth, buildArchive, claim, E2E, get, HAVE_DATA, KANSAS, kansasCsv, readZip, setupEnv, sql, submit,
  summaryFor, tarGz, teardownEnv, type TarItem,
} from "./testlib";

let tmp = "", env = "";
beforeEach(() => ({ tmp, env } = setupEnv()));
afterEach(() => teardownEnv(tmp));
const needsData = test.skipIf(!HAVE_DATA);
const LOC = "jan1910v167p1";

/** The Kansas chain in five stretches of two tasks (book order = stretch id order here). */
function load() { return db.loadTasks(db.connect(), kansasCsv(tmp), new Set(["1910-01"]), 2); }
const tasksOf = (sid: number) => sql(env, "SELECT t.task_id FROM stretches s JOIN tasks t ON t.chain_id=s.chain_id AND t.idx>=s.start_idx AND t.idx<s.end_idx WHERE s.id=? ORDER BY t.idx", sid).map((r) => r[0] as string);

async function finish(tok: string, n: number) {
  const ids: number[] = [];
  for (let i = 0; i < n; i++) {
    const c = await claim(tok);
    const ts = tasksOf(c.stretch_id);
    const r = await submit(tok, c.stretch_id, buildArchive(ts), summaryFor(ts));
    expect(r.status).toBe(200);
    ids.push(c.stretch_id);
  }
  return ids;
}

function cli(...args: string[]) {
  const out: string[] = [], err: string[] = [];
  const code = adminMain(["reread", ...args], (s) => out.push(s), (s) => err.push(s));
  return { code, out: out.join("\n"), err: err.join("\n") };
}

/** Everything the coordinator stores, for before/after comparisons. */
const snapshot = () => ["chains", "stretches", "submissions", "task_results", "events"].map((t) => sql(env, `SELECT * FROM ${t} ORDER BY rowid`));

/** An archive for these tasks whose first task's rows.csv lacks its last data row (to tell the readings apart). */
function changedArchive(ts: string[]) {
  const items: TarItem[] = [{ name: "run_log.jsonl", data: readFileSync(join(E2E, "run_log.jsonl")) }];
  for (const t of ts) for (const f of ["rows.csv", "review.csv", "check_report.txt", "carry.json"]) {
    let data: string | Uint8Array = readFileSync(join(E2E, t, f));
    if (t === ts[0] && f === "rows.csv") { const lines = new TextDecoder().decode(data).split(/(?<=\n)/); data = lines.slice(0, -1).join(""); }
    items.push({ name: `${t}/${f}`, data });
  }
  return tarGz(items);
}

needsData("selection: every Nth from an offset, named tasks, skips and dry run", async () => {
  load();
  const a = addWorker("a");
  const ids = await finish(a, 4);                       // stretches 0-3 done; 4 is next
  const s4 = (await claim(a)).stretch_id;              // stretch 4 is out now
  expect(sql(env, "SELECT id FROM stretches ORDER BY id").map((r) => r[0])).toEqual([...ids, s4]);

  // dry run: every 2nd from position 1 -> stretches 1 and 3; nothing changes
  let before = snapshot();
  let r = cli("--loc", LOC, "--every", "2", "--offset", "1", "--dry-run");
  expect(r.code).toBe(0);
  console.log(r.out);
  expect(r.out).toContain("dry run, nothing changed");
  expect(r.out).toContain(`stretch ${ids[1]}: tasks ${KANSAS[2]}..${KANSAS[3]} (2), images 335-338: would be queued; accepted until now: attempt 1; the re-read will be attempt 2`);
  expect(r.out).toContain(`stretch ${ids[3]}:`);
  expect(r.out).not.toContain(`stretch ${ids[0]}:`);
  expect(r.out).toContain("would queue 2 stretches, 4 tasks");
  expect(snapshot()).toEqual(before);

  // every 2nd from 0 -> 0, 2, 4; 4 is out, so it is skipped with a message
  r = cli("--loc", LOC, "--every", "2", "--dry-run");
  expect(r.out).toContain(`stretch ${s4}: tasks ${KANSAS[8]}..${KANSAS[9]} (2), images 347-350: skipped, it is out now (held by a)`);
  expect(r.out).toContain("would queue 2 stretches, 4 tasks");
  expect(snapshot()).toEqual(before);

  // named tasks only: the stretch holding each (two tasks of one stretch count once)
  r = cli("--loc", LOC, "--tasks", `${KANSAS[0]},${KANSAS[1]},${KANSAS[5]}`, "--dry-run");
  expect(r.out).toContain(`picked 2 (the stretches holding ${KANSAS[0]}, ${KANSAS[1]}, ${KANSAS[5]})`);
  expect(r.out).toContain(`stretch ${ids[0]}:`);
  expect(r.out).toContain(`stretch ${ids[2]}:`);

  // errors change nothing
  expect(cli("--loc", "nosuch").err).toContain("no stretches for volume nosuch");
  expect(cli("--loc", LOC, "--tasks", "Dnosuch_0001").err).toContain("no task Dnosuch_0001");
  expect(cli("--loc", LOC, "--every", "0").code).toBe(2);
  expect(cli("--every", "2").code).toBe(2);
  expect(snapshot()).toEqual(before);

  // for real: every 3rd from 0 (0 and 3) plus the stretch of KANSAS[2] (1)
  r = cli("--loc", LOC, "--every", "3", "--tasks", KANSAS[2]);
  expect(r.code).toBe(0);
  console.log(r.out);
  expect(r.out).toContain("queued 3 stretches, 6 tasks, as attempt 2 ");
  expect(sql(env, "SELECT id, status, attempts FROM stretches ORDER BY id")).toEqual([
    [ids[0], "queued", 1], [ids[1], "queued", 1], [ids[2], "done", 1], [ids[3], "queued", 1], [s4, "leased", 1]]);
  expect(sql(env, "SELECT stretch_id, kind FROM events WHERE kind='reread' ORDER BY id")).toEqual([[ids[0], "reread"], [ids[1], "reread"], [ids[3], "reread"]]);

  // again: the queued ones are skipped, and the out one still is
  before = snapshot();
  r = cli("--loc", LOC);
  expect(r.out).toContain(`stretch ${ids[0]}: tasks ${KANSAS[0]}..${KANSAS[1]} (2), images 331-334: skipped, it is already queued for a re-read`);
  expect(r.out).toContain(`stretch ${s4}:`);
  expect(r.out).toContain("queued 1 stretch, 2 tasks, as attempt 2 ");          // only stretch 2 was still done
  expect(sql(env, "SELECT COUNT(*) FROM events WHERE kind='reread'")[0][0]).toBe(4);
}, 30000);

needsData("a re-read: old results kept, new one accepted, chain and verifications untouched", async () => {
  load();
  const a = addWorker("a"), b = addWorker("b");
  const ids = await finish(a, 2);                     // stretches 0 and 1 done: the chain is at task 4
  const chain0 = sql(env, "SELECT next_index, carry_town, carry_city FROM chains")[0];
  expect(chain0[0]).toBe(4);
  const s0 = ids[0], s0tasks = tasksOf(s0);
  const stretch0 = sql(env, "SELECT carry_town, carry_city FROM stretches WHERE id=?", s0)[0];
  const oldSub = sql(env, "SELECT * FROM submissions WHERE stretch_id=?", s0);
  const oldTr = sql(env, "SELECT tr.* FROM task_results tr JOIN submissions s ON s.id=tr.submission_id WHERE s.stretch_id=?", s0);
  const oldRows = readFileSync(join(env, "results", String(s0), "1", s0tasks[0], "rows.csv"));
  const verifiesBefore = sql(env, "SELECT COUNT(*) FROM stretches WHERE kind='verify'")[0][0];

  expect(cli("--loc", LOC, "--tasks", s0tasks[0]).code).toBe(0);
  // While it waits, the old reading is not accepted: the task lists leave the stretch out
  let lst = (await get(`/admin/api/tasks?loc=${LOC}`, auth(ADMIN))).json().tasks;
  expect(lst.map((t: any) => t.task)).toEqual(KANSAS.slice(2, 4));
  expect((await get(`/admin/api/task/${s0tasks[0]}/rows.csv`, auth(ADMIN))).status).toBe(404);

  // b claims: it gets the re-read first, with the town/city the stretch was first given (none: start of the chain)
  const c = await claim(b);
  expect(c.stretch_id).toBe(s0);
  expect([c.carry_town, c.carry_city]).toEqual(stretch0);
  expect([c.first_image, c.last_image]).toEqual([331, 334]);
  expect(sql(env, "SELECT next_index, carry_town, carry_city FROM chains")[0]).toEqual(chain0);
  // a claims: the chain's next stretch, with the chain's carry, as if nothing had happened
  const n = await claim(a);
  expect(tasksOf(n.stretch_id)).toEqual(KANSAS.slice(4, 6));
  expect([n.carry_town, n.carry_city]).toEqual([chain0[1], chain0[2]]);

  // b sends a different reading with a different carry; verification at 100% must not fire for it
  process.env.ND_VERIFY_RATE = "1";
  const summ = { ...summaryFor(s0tasks), carry_town: "ELSEWHERE", carry_city: "NOWHERE", worker_version: "0.9.0" };
  summ.tasks[0].rows -= 1;
  const r = await submit(b, s0, changedArchive(s0tasks), summ);
  expect([r.status, r.text]).toEqual([200, '{"ok":true}']);
  process.env.ND_VERIFY_RATE = "0";
  expect(sql(env, "SELECT next_index, carry_town, carry_city FROM chains")[0]).toEqual(chain0);
  expect(sql(env, "SELECT COUNT(*) FROM stretches WHERE kind='verify'")[0][0]).toBe(verifiesBefore);
  expect(sql(env, "SELECT status, attempts, carry_town, carry_city FROM stretches WHERE id=?", s0)[0]).toEqual(["done", 2, ...stretch0]);
  expect(sql(env, "SELECT detail FROM events WHERE kind='submit' ORDER BY id DESC LIMIT 1")[0][0]).toContain("reread");

  // the old files and rows are still there; the new reading is in attempt 2
  expect(readFileSync(join(env, "results", String(s0), "1", s0tasks[0], "rows.csv"))).toEqual(oldRows);
  expect(existsSync(join(env, "results", String(s0), "1", "run_log.jsonl"))).toBe(true);
  const newRows = readFileSync(join(env, "results", String(s0), "2", s0tasks[0], "rows.csv"));
  expect(newRows.length).toBeLessThan(oldRows.length);
  expect(sql(env, "SELECT * FROM submissions WHERE stretch_id=? ORDER BY id LIMIT 1", s0)).toEqual(oldSub);
  expect(sql(env, "SELECT tr.* FROM task_results tr JOIN submissions s ON s.id=tr.submission_id WHERE s.stretch_id=? AND s.attempt=1", s0)).toEqual(oldTr);
  expect(sql(env, "SELECT attempt, path FROM submissions WHERE stretch_id=? ORDER BY id", s0)).toEqual([[1, `results/${s0}/1`], [2, `results/${s0}/2`]]);

  // the new reading is the accepted one: task list, file download, export
  lst = (await get(`/admin/api/tasks?loc=${LOC}`, auth(ADMIN))).json().tasks;
  expect(lst.map((t: any) => [t.task, t.worker, t.worker_version])).toEqual([
    [KANSAS[0], "b", "0.9.0"], [KANSAS[1], "b", "0.9.0"], [KANSAS[2], "a", "0.1.0"], [KANSAS[3], "a", "0.1.0"]]);
  expect((await get(`/admin/api/task/${s0tasks[0]}/rows.csv`, auth(ADMIN))).body).toEqual(new Uint8Array(newRows));
  const z = readZip((await get("/admin/export.zip", auth(ADMIN))).body);
  expect(z.get(`${KANSAS[0]}/rows.csv`)).toEqual(new Uint8Array(newRows));
  const man = [...csvDicts(new TextDecoder().decode(z.get("manifest.csv")!))];
  expect(man.map((m) => [m.task, m.worker])).toEqual([[KANSAS[0], "b"], [KANSAS[1], "b"], [KANSAS[2], "a"], [KANSAS[3], "a"]]);
  expect(Number(man[0].rows)).toBe(summ.tasks[0].rows);

  // attempts: both readings, oldest first; files from either
  const at = await get(`/admin/api/attempts?task=${KANSAS[0]}`, auth(ADMIN));
  expect(at.status).toBe(200);
  const atts = at.json().attempts;
  expect(atts.map((x: any) => [x.stretch_id, x.kind, x.attempt, x.worker, x.worker_version, x.accepted, x.trace, x.rows])).toEqual([
    [s0, "main", 1, "a", "0.1.0", false, false, oldTr[0][2]], [s0, "main", 2, "b", "0.9.0", true, false, summ.tasks[0].rows]]);
  expect(typeof atts[0].submitted_at).toBe("number");
  expect(Object.keys(atts[0])).toEqual(expect.arrayContaining(["hard_errors", "review_lines", "submission"]));
  expect((await get(`/admin/api/task/${KANSAS[0]}/rows.csv?attempt=1`, auth(ADMIN))).body).toEqual(new Uint8Array(oldRows));
  expect((await get(`/admin/api/task/${KANSAS[0]}/rows.csv?attempt=2`, auth(ADMIN))).body).toEqual(new Uint8Array(newRows));
  expect((await get(`/admin/api/task/${KANSAS[0]}/rows.csv?attempt=3`, auth(ADMIN))).status).toBe(404);
  expect((await get(`/admin/api/task/${KANSAS[0]}/rows.csv?attempt=x`, auth(ADMIN))).status).toBe(422);
  expect((await get(`/admin/api/attempts?task=${KANSAS[0]}`)).status).toBe(401);
  expect((await get("/admin/api/attempts?task=Dnosuch_0001", auth(ADMIN))).status).toBe(404);

  // the chain carries on from where it was: a finishes stretch 2, the chain moves to 6 with a's carry
  const r2 = await submit(a, n.stretch_id, buildArchive(tasksOf(n.stretch_id)), summaryFor(tasksOf(n.stretch_id)));
  expect(r2.status).toBe(200);
  expect(sql(env, "SELECT next_index FROM chains")[0][0]).toBe(6);
}, 30000);

needsData("a verification's files can be fetched by stretch and attempt", async () => {
  process.env.ND_VERIFY_RATE = "1";
  load();
  const a = addWorker("a"), b = addWorker("b");
  const [s0] = await finish(a, 1);
  process.env.ND_VERIFY_RATE = "0";
  const v = await claim(b);
  expect(sql(env, "SELECT kind FROM stretches WHERE id=?", v.stretch_id)[0][0]).toBe("verify");
  const ts = tasksOf(s0);
  expect((await submit(b, v.stretch_id, changedArchive(ts), summaryFor(ts))).status).toBe(200);
  const atts = (await get(`/admin/api/attempts?task=${ts[0]}`, auth(ADMIN))).json().attempts;
  expect(atts.map((x: any) => [x.stretch_id, x.kind, x.attempt, x.accepted])).toEqual([[s0, "main", 1, true], [v.stretch_id, "verify", 1, false]]);
  expect(atts[1].agreement).toBeLessThan(1);
  const main = await get(`/admin/api/task/${ts[0]}/rows.csv?attempt=1`, auth(ADMIN));
  const ver = await get(`/admin/api/task/${ts[0]}/rows.csv?stretch=${v.stretch_id}&attempt=1`, auth(ADMIN));
  expect(main.body).toEqual(new Uint8Array(readFileSync(join(E2E, ts[0], "rows.csv"))));
  expect(ver.body.length).toBeLessThan(main.body.length);
}, 30000);
