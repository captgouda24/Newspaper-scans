// Admin CLI, the same commands and output as `python -m ndserver.admin`:
//   ND_DATA=/path/to/data bun run api/coordinator/admin_cli.ts {add-worker NAME | list-workers | revoke NAME |
//     load-tasks TASKS_CSV --editions 1905-01,1910-01 [--stretch-tasks N] | status |
//     reread --loc VOLUME [--every N] [--offset K] [--tasks ID,ID,...] [--dry-run]}
// reread is not in the Python CLI: it puts finished stretches back in the queue to be read again (db.reread).
import * as config from "./config";
import * as db from "./db";

const PROG = "admin_cli.ts";
const USAGE = `usage: ${PROG} [-h] {add-worker,list-workers,revoke,load-tasks,status,reread} ...`;
// Options taking a value, and flags, per command.
const VALUE_OPTS: Record<string, string[]> = { "load-tasks": ["--editions", "--stretch-tasks"], reread: ["--loc", "--every", "--offset", "--tasks"] };
const FLAGS: Record<string, string[]> = { reread: ["--dry-run"] };

function t(x: number | null): string {
  if (!x) return "-";
  const d = new Date(x * 1000), p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
const ljust = (s: string, n: number) => s.padEnd(n);
const repr = (s: string) => (s.includes("'") && !s.includes('"') ? `"${s}"` : `'${s.replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'`);

class Usage extends Error {}

/** Returns the exit code. out/err receive whole lines. */
export function main(argv: string[], out: (s: string) => void = console.log, err: (s: string) => void = console.error): number {
  const fail = (msg: string) => { throw new Usage(msg); };
  try {
    const [cmd, ...rest] = argv;
    if (cmd === "-h" || cmd === "--help") { out(USAGE); return 0; }
    if (!cmd) fail("the following arguments are required: cmd");
    const pos: string[] = [];
    const opts: Record<string, string> = {};
    for (let i = 0; i < rest.length; i++) {
      const a = rest[i];
      const m = /^(--[a-z-]+)(?:=(.*))?$/.exec(a);
      if (m && (VALUE_OPTS[cmd] ?? []).includes(m[1])) {
        const v = m[2] ?? rest[++i];
        if (v === undefined) fail(`argument ${m[1]}: expected one argument`);
        opts[m[1]] = v;
      } else if (m && m[2] === undefined && (FLAGS[cmd] ?? []).includes(m[1])) opts[m[1]] = "1";
      else if (a.startsWith("-") && a !== "-") fail(`unrecognized arguments: ${a}`);
      else pos.push(a);
    }
    const want = { "add-worker": ["name"], "list-workers": [], revoke: ["name"], "load-tasks": ["tasks_csv"], status: [], reread: [] }[cmd as string];
    if (!want) fail(`argument cmd: invalid choice: '${cmd}' (choose from 'add-worker', 'list-workers', 'revoke', 'load-tasks', 'status', 'reread')`);
    if (pos.length < want!.length) fail(`the following arguments are required: ${want!.slice(pos.length).join(", ")}`);
    if (pos.length > want!.length) fail(`unrecognized arguments: ${pos.slice(want!.length).join(" ")}`);
    if (cmd === "load-tasks" && !("--editions" in opts)) fail("the following arguments are required: --editions");
    let stretchTasks = 0;
    if (cmd === "load-tasks") {
      const st = opts["--stretch-tasks"];
      if (st === undefined) stretchTasks = config.stretchTasks();
      else if (!/^\s*[+-]?\d+\s*$/.test(st)) fail(`argument --stretch-tasks: invalid int value: '${st}'`);
      else stretchTasks = Number(st);
    }
    const intOpt = (name: string, min: number): number | undefined => {
      const v = opts[name];
      if (v === undefined) return undefined;
      if (!/^\s*[+-]?\d+\s*$/.test(v)) fail(`argument ${name}: invalid int value: '${v}'`);
      if (Number(v) < min) fail(`argument ${name}: must be ${min} or more`);
      return Number(v);
    };
    let every: number | undefined, offset: number | undefined, tasks: string[] = [];
    if (cmd === "reread") {
      if (!("--loc" in opts)) fail("the following arguments are required: --loc");
      every = intOpt("--every", 1);
      offset = intOpt("--offset", 0);
      tasks = (opts["--tasks"] ?? "").split(",").map((x) => x.trim()).filter(Boolean);
    }

    const con = db.connect();
    if (cmd === "add-worker") {
      let token: string;
      try { token = db.addWorker(con, pos[0]); }
      catch (e: any) {
        if (String(e?.code ?? "").startsWith("SQLITE_CONSTRAINT")) { err(`a worker named ${repr(pos[0])} already exists`); return 1; }
        throw e;
      }
      out(`worker ${pos[0]} added. Token (shown once):\n${token}`);
    } else if (cmd === "list-workers") {
      for (const w of db.all(con, "SELECT * FROM workers ORDER BY id"))
        out(`${ljust(w.name, 20)} ${ljust(w.revoked_at ? "revoked" : "active", 8)} last seen ${t(w.last_seen)}  ${w.gpu || ""} ${w.version || ""}`);
    } else if (cmd === "revoke") {
      if (!db.revokeWorker(con, pos[0])) { err(`no active worker named ${repr(pos[0])}`); return 1; }
      out(`revoked ${pos[0]}`);
    } else if (cmd === "load-tasks") {
      const eds = new Set(opts["--editions"].split(",").map((e) => e.trim()).filter(Boolean));
      const r = db.loadTasks(con, pos[0], eds, stretchTasks);
      out(`loaded ${r.chains} chains, ${r.tasks} tasks, ${r.stretches} stretches` +
          (r.skipped_editions.length ? `; skipped editions already loaded: ${r.skipped_editions.join(", ")}` : ""));
    } else if (cmd === "status") {
      for (const ed of db.all(con, "SELECT edition_date, COUNT(*) n, SUM(n_tasks) t, SUM(next_index) d, " +
                                   "SUM(next_index>=n_tasks) cd FROM chains GROUP BY 1 ORDER BY 1"))
        out(`${ed.edition_date}: tasks ${ed.d}/${ed.t}, chains ${ed.cd}/${ed.n}`);
      for (const r of db.all(con, "SELECT kind, CASE WHEN status='leased' AND lease_until<? THEN 'expired' ELSE status END st," +
                                  " COUNT(*) n FROM stretches GROUP BY 1, 2 ORDER BY 1, 2", Date.now() / 1000))
        out(`stretches ${ljust(r.kind, 6)} ${ljust(r.st, 8)} ${r.n}`);
      out(`workers: ${db.get(con, "SELECT COUNT(*) n FROM workers WHERE revoked_at IS NULL")!.n} active`);
    } else if (cmd === "reread") {
      const dry = "--dry-run" in opts;
      const r = db.reread(con, opts["--loc"], { every, offset, tasks, dryRun: dry });
      if (r.error) { err(r.error); return 1; }
      const how = [every !== undefined || offset !== undefined || !tasks.length ? `every ${every ?? 1} from position ${offset ?? 0} in book order` : null,
                   tasks.length ? `the stretches holding ${tasks.join(", ")}` : null].filter(Boolean).join(", plus ");
      out(`${dry ? "dry run, nothing changed. " : ""}volume ${r.loc}: ${r.total} main stretches; picked ${r.items.length} (${how})`);
      for (const it of r.items) {
        const span = `stretch ${it.id}: tasks ${it.tasks[0]}..${it.tasks[it.tasks.length - 1]} (${it.tasks.length}), images ${it.first_image}-${it.last_image}`;
        if (it.queued) out(`  ${span}: ${dry ? "would be queued" : "queued"}; accepted until now: attempt ${it.accepted_attempt}; ` +
                           `the re-read will be attempt ${it.attempts + 1}`);
        else out(`  ${span}: skipped, ${it.skip_reason}`);
      }
      const q = r.items.filter((x) => x.queued);
      const nums = [...new Set(q.map((x) => x.attempts + 1))].sort((a, b) => a - b);
      out(`${dry ? "would queue" : "queued"} ${q.length} stretch${q.length === 1 ? "" : "es"}, ${q.reduce((a, x) => a + x.tasks.length, 0)} tasks` +
          (q.length ? `, as attempt${nums.length === 1 ? "" : "s"} ${nums.join(", ")} ` +
                      "(one more for each time a lease runs out before the result comes back)" : "") +
          `; skipped ${r.items.length - q.length}`);
      if (q.length && !dry) out("until each re-read is submitted, its earlier result is not counted as accepted (export, dashboard, task lists)");
    }
    return 0;
  } catch (e) {
    if (e instanceof Usage) { err(USAGE); err(`${PROG}: error: ${e.message}`); return 2; }
    throw e;
  }
}

if (import.meta.main) {
  const code = main(process.argv.slice(2));
  db.closeAll();
  process.exit(code);
}
