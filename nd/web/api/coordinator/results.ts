// Checking and unpacking a submitted results archive, and row agreement between two results (results.py).
// The archive is read from a file and never held whole in memory: it is gunzipped as a stream into a temporary tar file
// (capped), walked header by header from that file, and each member is copied out in pieces. Every step awaits I/O,
// so other requests are served while a large archive is unpacked.
import { closeSync, createReadStream, createWriteStream, existsSync, mkdirSync, openSync, readFileSync, readSync, renameSync,
         rmSync, statSync } from "node:fs";
import { chmod, open, rm, utimes } from "node:fs/promises";
import { dirname, join } from "node:path";
import { Transform } from "node:stream";
import { pipeline } from "node:stream/promises";
import { createGunzip } from "node:zlib";
import * as config from "./config";
import { CsvStream, csvDicts, pyRepr, pyStrip } from "./py";
import { isDir, isFile, type Member, ReadError, TarReader, type TarSource } from "./tar";

export class Rejected extends Error {}

const ERRNO: Record<string, [number, string]> = {
  EISDIR: [21, "Is a directory"], ENOTDIR: [20, "Not a directory"], EEXIST: [17, "File exists"],
  ENOENT: [2, "No such file or directory"], ENOSPC: [28, "No space left on device"], ENAMETOOLONG: [36, "File name too long"],
  EACCES: [13, "Permission denied"], EINVAL: [22, "Invalid argument"],
};
/** An OSError's str(): "[Errno 21] Is a directory: '/path'". */
function osErrorText(e: any): string {
  const [n, msg] = ERRNO[e?.code] ?? [Math.abs(e?.errno ?? 0), e?.message ?? String(e)];
  return e?.path ? `[Errno ${n}] ${msg}: ${pyRepr(String(e.path))}` : `[Errno ${n}] ${msg}`;
}

const CHUNK = 1024 * 1024;
const SYNC_FROM = 4 * 1024 * 1024;
/** The most gunzip may produce: the unpacked cap plus room for tar headers and padding (a bomb stops here). */
const MAX_TAR_BYTES = () => config.MAX_UNPACKED_BYTES + 64 * 1024 * 1024;

/** gzip.decompress as tarfile would see it, streamed from `archive` into the file `out`, with the cap that keeps a
 *  small bomb from filling the disk. */
async function gunzipToFile(archive: string, out: string): Promise<void> {
  const size = statSync(archive).size;
  const head = Buffer.alloc(2);
  const fd = openSync(archive, "r");
  try { readSync(fd, head, 0, 2, 0); } finally { closeSync(fd); }
  if (size === 0) { await (await open(out, "w")).close(); return; }      // Python: "empty file"
  if (head[0] !== 0x1f || head[1] !== 0x8b) throw new Rejected("malformed archive: not a gzip file");
  let total = 0;
  const cap = new Transform({
    transform(chunk: Buffer, _enc, cb) {
      total += chunk.length;
      if (total > MAX_TAR_BYTES()) cb(new Rejected("unpacked size over 300 MB"));
      else cb(null, chunk);
    },
  });
  try {
    await pipeline(createReadStream(archive, { highWaterMark: CHUNK }), createGunzip({ chunkSize: 256 * 1024 }), cap,
                   createWriteStream(out));
  } catch (e: any) {
    if (e instanceof Rejected) throw e;
    if (e?.code === "Z_BUF_ERROR" || /unexpected end of file/i.test(String(e?.message)))
      throw new Rejected("malformed archive: Compressed file ended before the end-of-stream marker was reached");
    if (typeof e?.code === "string" && e.code.startsWith("Z_")) throw new Rejected(`malformed archive: zlib error: ${e?.message ?? e}`);
    throw e;
  }
}

/** A tar file on disk as the reader's random-access source (small synchronous reads: headers only). */
function fileSource(fd: number, length: number): TarSource {
  return {
    length,
    read(pos, n) {
      n = Math.max(0, Math.min(n, length - pos));
      const b = Buffer.alloc(n);
      const got = n ? readSync(fd, b, 0, n, pos) : 0;
      return b.subarray(0, got);
    },
  };
}

const isUnsafe = (name: string) => {
  const parts = name.split("/").filter((p) => p !== "" && p !== ".");
  return name.startsWith("/") || name.startsWith("\\") || parts.includes("..") || name.includes("\\") || name.includes("\0");
};

const yieldNow = () => new Promise<void>((r) => setImmediate(r));

/** Unpack the .tar.gz file `archive` into dest (which must not exist). Only plain files and folders, relative paths
 *  without '..', within size caps. `scratch` is a folder for the temporary tar file (removed before returning). */
export async function safeUnpack(archive: string, dest: string, scratch: string): Promise<void> {
  if (statSync(archive).size > config.MAX_ARCHIVE_BYTES) throw new Rejected("archive larger than 50 MB");
  const tarPath = join(scratch, "archive.tar");
  try {
    await gunzipToFile(archive, tarPath);
    const fh = await open(tarPath, "r");
    try {
      const src = fileSource(fh.fd, (await fh.stat()).size);
      const tar = new TarReader(src);
      const members: Member[] = [];
      let total = 0;
      for (let m = tar.next(); m; m = tar.next()) {
        if (members.length >= config.MAX_FILES) throw new Rejected(`more than ${config.MAX_FILES} entries`);
        const name = m.name;
        if (isUnsafe(name)) throw new Rejected(`unsafe path: ${pyRepr(name)}`);
        if (!(isFile(m) || isDir(m))) throw new Rejected(`not a plain file or folder: ${pyRepr(name)}`);
        if (m.sparse) throw new Rejected(`malformed archive: sparse member ${pyRepr(name)} not supported`);
        total += m.size;
        if (total > config.MAX_UNPACKED_BYTES) throw new Rejected("unpacked size over 300 MB");
        members.push(m);
      }
      mkdirSync(dest, { recursive: false });
      await extract(fh, src.length, members, dest);
    } finally {
      await fh.close();
    }
  } catch (e) {
    if (e instanceof Rejected) throw e;
    if (e instanceof ReadError) throw new Rejected(`malformed archive: ${e.message}`);
    if ((e as any)?.code && typeof (e as any).code === "string" && (e as any).syscall) throw new Rejected(`malformed archive: ${osErrorText(e)}`);
    throw e;
  } finally {
    await rm(tarPath, { force: true });
  }
}

// tarfile.extractall(dest, members, filter="data") after results.py set every mode to 0o644 / 0o755: files are written
// 0o644 with the member's mtime; folders get the default mode (the data filter drops their mode) and their mtime last.
// Member data is copied from the tar file in pieces of at most CHUNK bytes.
async function extract(tar: Awaited<ReturnType<typeof open>>, tarLength: number, members: Member[], dest: string) {
  const dirs: Member[] = [];
  const buf = Buffer.alloc(CHUNK);
  for (const m of members) {
    const target = join(dest, m.name).replace(/\/+$/, "") || dest;
    const up = dirname(target);
    if (up && !existsSync(up)) mkdirSync(up, { recursive: true });
    if (isFile(m)) {
      if (m.offsetData + m.size > tarLength) throw new ReadError("unexpected end of data");
      const out = await open(target, "w");
      try {
        for (let done = 0; done < m.size;) {
          const n = Math.min(CHUNK, m.size - done);
          const { bytesRead } = await tar.read(buf, 0, n, m.offsetData + done);
          if (bytesRead <= 0) throw new ReadError("unexpected end of data");
          await out.write(buf, 0, bytesRead);
          done += bytesRead;
        }
        // A large file is flushed here, off the event loop, so that the commit's fsync that follows (synchronous, on
        // the main thread) does not have to wait behind its pages. Small files (the usual case) are left to the kernel.
        if (m.size >= SYNC_FROM) await out.datasync();
      } finally {
        await out.close();
      }
      await chmod(target, 0o644);
      await utimes(target, m.mtime, m.mtime);
    } else {
      try { mkdirSync(target); }
      catch (e: any) { if (e?.code !== "EEXIST" || !statSync(target).isDirectory()) throw e; }
      dirs.push(m);
    }
  }
  dirs.sort((a, b) => (a.name < b.name ? 1 : a.name > b.name ? -1 : 0));
  for (const m of dirs) await utimes(join(dest, m.name).replace(/\/+$/, "") || dest, m.mtime, m.mtime);
}

const utf8 = new TextDecoder("utf-8", { ignoreBOM: true });   // open(..., encoding="utf-8", errors="replace") keeps a BOM

/** Every task folder must be present with a rows.csv starting with the project's header.
 *  Returns task id -> number of data rows. Each file is read and parsed in pieces. */
export async function checkTasks(root: string, taskIds: string[]): Promise<Map<string, number>> {
  const counts = new Map<string, number>();
  const buf = Buffer.alloc(CHUNK);
  for (const t of taskIds) {
    const rows = join(root, t, "rows.csv");
    let st;
    try { st = statSync(rows); } catch { st = null; }
    if (!st || !st.isFile()) throw new Rejected(`task folder ${t} or its rows.csv is missing`);
    if (st.size === 0) { counts.set(t, 0); continue; }    // build_rows.py writes an empty file for pages without firms
    let header: string[] | null = null, n = 0;
    const checkHeader = (h: string[]) => {
      const got = h.slice(0, config.ROWS_HEADER.length).map((x) => pyStrip(x).replace(/^\uFEFF+/, ""));
      if (got.length !== config.ROWS_HEADER.length || got.some((x, i) => x !== config.ROWS_HEADER[i]))
        throw new Rejected(`${t}/rows.csv does not have the project's header`);
    };
    const csv = new CsvStream((rec) => { if (header === null) { header = rec; checkHeader(rec); } else n++; });
    const dec = new TextDecoder("utf-8", { ignoreBOM: true });
    const fh = await open(rows, "r");
    try {
      for (;;) {
        const { bytesRead } = await fh.read(buf, 0, CHUNK, null);
        if (!bytesRead) break;
        csv.feed(dec.decode(buf.subarray(0, bytesRead), { stream: true }));
      }
    } finally {
      await fh.close();
    }
    csv.feed(dec.decode());
    csv.finish();
    if (header === null) checkHeader([]);
    counts.set(t, n);
    await yieldNow();
  }
  return counts;
}

/** Put the unpacked result at dest. A folder already there is removed when no submission refers to it (what a
 *  submission whose database write failed leaves behind). One that a stored submission refers to is never deleted: it
 *  is renamed to <dest>.replaced-<time> (this cannot happen through the protocol, where every claim gets a new attempt
 *  number, only when a lease is edited by hand). Returns the folder it was moved to, if any. */
export function moveIntoPlace(staging: string, dest: string, inUse: () => boolean = () => false): string | null {
  let moved: string | null = null;
  if (existsSync(dest)) {
    if (inUse()) { moved = `${dest}.replaced-${Date.now()}`; renameSync(dest, moved); }
    else rmSync(dest, { recursive: true, force: true });
  }
  mkdirSync(dirname(dest), { recursive: true });
  renameSync(staging, dest);
  return moved;
}

const AGREE_KEY = ["image", "side", "column", "firm_name", "capital_rating_code", "credit_rating_code"];

function keys(root: string, taskIds: string[]): Map<string, number> {
  const c = new Map<string, number>();
  for (const t of taskIds) {
    const p = join(root, t, "rows.csv");
    let ok = false;
    try { ok = statSync(p).isFile(); } catch {}
    if (!ok) continue;
    for (const row of csvDicts(utf8.decode(readFileSync(p)))) {
      const k = JSON.stringify(AGREE_KEY.map((f) => pyStrip(row[f] || "")));
      c.set(k, (c.get(k) ?? 0) + 1);
    }
  }
  return c;
}

/** Share of rows that agree: rows matched on (image, side, column, firm name, capital, credit) divided by the larger
 *  of the two row counts. */
export function agreement(a: string, b: string, taskIds: string[]): number | null {
  const ka = keys(a, taskIds), kb = keys(b, taskIds);
  const sum = (m: Map<string, number>) => [...m.values()].reduce((x, y) => x + y, 0);
  const n = Math.max(sum(ka), sum(kb));
  if (!n) return null;
  let both = 0;
  for (const [k, v] of ka) both += Math.min(v, kb.get(k) ?? 0);
  return both / n;
}
