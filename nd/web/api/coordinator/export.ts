// Streaming zip of all accepted (non-verification) results: one folder per task plus manifest.csv (export.py).
import type { Database } from "bun:sqlite";
import { lstatSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import * as config from "./config";
import { all, connect, type Row } from "./db";
import { csvLine } from "./py";
import { ZipWriter } from "./zip";

/** (task_id, stretch_id, worker, submitted_at, rows, hard_errors, review_lines, source folder) per task of the latest
 *  submission of every finished main stretch, in chain order. */
export const accepted = (con: Database): Row[] => all(con, `SELECT tr.task_id, s.id AS stretch_id, w.name AS worker, sub.submitted_at, tr.rows, tr.hard_errors,
                  tr.review_lines, sub.path
           FROM stretches s
           JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
           JOIN task_results tr ON tr.submission_id = sub.id
           JOIN workers w ON w.id = sub.worker_id
           JOIN tasks t ON t.task_id = tr.task_id
           WHERE s.kind='main' AND s.status='done'
           ORDER BY s.chain_id, t.idx`);

const isFileFollow = (p: string) => { try { return statSync(p).isFile(); } catch { return false; } };
const isDirFollow = (p: string) => { try { return statSync(p).isDirectory(); } catch { return false; } };
const isLink = (p: string) => { try { return lstatSync(p).isSymbolicLink(); } catch { return false; } };

/** sorted(path.rglob("*")) keeping plain files that are not symlinks, as paths relative to root. Sorted the way
 *  pathlib sorts: component by component. */
function filesUnder(root: string): string[] {
  const out: string[][] = [];
  const walk = (rel: string[]) => {
    for (const d of readdirSync(join(root, ...rel), { withFileTypes: true })) {
      const parts = [...rel, d.name];
      if (d.isDirectory()) walk(parts);                          // rglob does not descend into symlinked folders
      else if (!d.isSymbolicLink() && d.isFile()) out.push(parts);
    }
  };
  walk([]);
  out.sort((a, b) => {
    for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
    return a.length - b.length;
  });
  return out.map((p) => p.join("/"));
}

const pad = (n: number) => String(n).padStart(2, "0");
const isoUtc = (t: number) => {
  const d = new Date(Math.floor(t) * 1000);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}Z`;
};

/** The export as a stream: one zip entry per pull, the manifest and central directory at the end. */
export function streamZip(): ReadableStream<Uint8Array> {
  const con = connect();
  const rows = accepted(con);
  const root = config.dataDir();
  const zip = new ZipWriter();
  const FILE_DATE: [number, number, number, number, number, number] = [1980, 1, 1, 0, 0, 0];   // ZipInfo(name) default
  let man = csvLine(["task", "stretch_id", "worker", "submitted_at", "rows", "hard_errors", "review_lines"]);
  const doneStretches = new Set<unknown>();
  // Every (file on disk, name in the zip), produced lazily row by row.
  function* items(): Generator<[string, string]> {
    for (const r of rows) {
      man += csvLine([r.task_id, r.stretch_id, r.worker, isoUtc(r.submitted_at), r.rows, r.hard_errors, r.review_lines]);
      const src = join(root, r.path);
      const files: [string, string][] = [[join(src, r.task_id), r.task_id]];
      if (!doneStretches.has(r.stretch_id)) {          // stretch-level logs, once per stretch
        doneStretches.add(r.stretch_id);
        for (const n of ["run_log.jsonl", "city_headings.json"]) files.push([join(src, n), `_stretches/${r.stretch_id}/${n}`]);
      }
      for (const [path, arc] of files) {
        if (isDirFollow(path)) for (const rel of filesUnder(path)) yield [join(path, rel), `${arc}/${rel}`];
        else if (isFileFollow(path) && !isLink(path)) yield [path, arc];
      }
    }
  }
  const it = items();
  let finished = false;
  return new ReadableStream<Uint8Array>({
    pull(ctl) {
      if (finished) return;
      const n = it.next();
      if (!n.done) {
        const [path, name] = n.value;
        ctl.enqueue(zip.entry(name, readFileSync(path), FILE_DATE, true));
        return;
      }
      const t = new Date();
      const date: [number, number, number, number, number, number] =
        [t.getFullYear(), t.getMonth() + 1, t.getDate(), t.getHours(), t.getMinutes(), t.getSeconds()];
      ctl.enqueue(zip.entry("manifest.csv", new TextEncoder().encode(man), date, false));
      ctl.enqueue(zip.finish());
      finished = true;
      ctl.close();
    },
  });
}
