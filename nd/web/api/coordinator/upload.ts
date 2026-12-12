// Reading a submit request's form without holding it in memory: the multipart body is parsed as it arrives, file parts
// are written straight to files in a scratch folder with a size cap checked on every piece, and text fields are kept
// up to 1 MB each (Starlette's max_part_size). A urlencoded body (no files possible) is read up to 1 MB.
// Errors are FormError(status, detail): 400 for a broken body, 413 past a cap; reading stops at once on either.
import { open } from "node:fs/promises";
import { join } from "node:path";

export class FormError extends Error {
  constructor(public status: number, public detail: string) { super(detail); }
}

export type FormValue = { kind: "field"; value: string } | { kind: "file"; filename: string; path: string | null; size: number };

export interface FormLimits {
  /** Largest file part, in bytes (each part separately). */
  maxFileBytes: number;
  /** The detail sent with the 413 for a file part over maxFileBytes, by field name ("*" for any other). */
  fileTooLarge: (name: string) => string;
  /** Field names whose file parts are kept on disk; any other file part is read and dropped (listed with path null). */
  keepFiles: Set<string>;
}

export const MAX_FIELD_BYTES = 1024 * 1024;           // Starlette MultiPartParser.max_part_size
const MAX_PARTS = 1000;                                // Starlette max_files / max_fields
const MAX_HEADER_BYTES = 16 * 1024;
const WRITE_BEHIND = 8 * 1024 * 1024;                 // file data read but not yet on disk
const WRITE_BATCH = 1024 * 1024;
const INVALID = "Invalid multipart data.";

const CRLF = Buffer.from("\r\n");
const HEADER_END = Buffer.from("\r\n\r\n");

/** Pull from the request body, stopping (and cancelling the body) when the client goes away. */
class BodyReader {
  private reader: ReadableStreamDefaultReader<Uint8Array> | null;
  private aborted = false;
  private onAbort = () => { this.aborted = true; this.reader?.cancel().catch(() => {}); };
  constructor(private req: Request) {
    this.reader = req.body ? req.body.getReader() : null;
    if (req.signal.aborted) this.aborted = true;
    req.signal.addEventListener("abort", this.onAbort);
  }
  async next(): Promise<Uint8Array | null> {
    if (this.aborted) throw new FormError(400, "client disconnected");
    if (!this.reader) return null;
    let r;
    try { r = await this.reader.read(); }
    catch { throw new FormError(400, this.aborted ? "client disconnected" : INVALID); }
    if (this.aborted) throw new FormError(400, "client disconnected");
    return r.done ? null : r.value;
  }
  /** Stop reading: the rest of the body is not wanted (an error answer, or the end of the form). */
  close() {
    this.req.signal.removeEventListener("abort", this.onAbort);
    this.reader?.cancel().catch(() => {});
    try { this.reader?.releaseLock(); } catch {}
  }
}

function contentTypeParam(ct: string, name: string): string | null {
  const re = new RegExp(`;\\s*${name}\\s*=\\s*(?:"((?:[^"\\\\]|\\\\.)*)"|([^;\\s]*))`, "i");
  const m = re.exec(ct);
  if (!m) return null;
  return m[1] !== undefined ? m[1].replace(/\\(.)/g, "$1") : m[2];
}

/** name and filename (null when absent) from a part's headers. */
function disposition(headers: string): { name: string; filename: string | null } {
  let cd: string | null = null;
  for (const line of headers.split("\r\n")) {
    const i = line.indexOf(":");
    if (i > 0 && line.slice(0, i).trim().toLowerCase() === "content-disposition") cd = line.slice(i + 1).trim();
  }
  if (cd === null) throw new FormError(400, INVALID);
  const name = contentTypeParam(";" + cd.slice(cd.indexOf(";") + 1), "name");
  if (name === null) throw new FormError(400, INVALID);
  return { name, filename: contentTypeParam(";" + cd.slice(cd.indexOf(";") + 1), "filename") };
}

const dec = (b: Uint8Array) => new TextDecoder("utf-8").decode(b);

/** Read the request's form. Repeated names keep every value in order (callers take the last, as Starlette does).
 *  Files go to `scratch` as part-<n>; the caller removes the folder. Returns null when the body is not a form. */
export async function readForm(req: Request, scratch: string, limits: FormLimits): Promise<Map<string, FormValue[]> | null> {
  const ct = req.headers.get("content-type") ?? "";
  const lct = ct.toLowerCase();
  const body = new BodyReader(req);
  try {
    if (lct.startsWith("application/x-www-form-urlencoded")) {
      const parts: Uint8Array[] = [];
      let size = 0;
      for (let c = await body.next(); c; c = await body.next()) {
        size += c.length;
        if (size > MAX_FIELD_BYTES) throw new FormError(413, "form body larger than 1 MB");
        parts.push(c);
      }
      const out = new Map<string, FormValue[]>();
      for (const [k, v] of new URLSearchParams(dec(Buffer.concat(parts)))) {
        if (!out.has(k)) out.set(k, []);
        out.get(k)!.push({ kind: "field", value: v });
      }
      return out;
    }
    if (!lct.startsWith("multipart/form-data")) return null;
    const boundary = contentTypeParam(ct, "boundary");
    if (!boundary) throw new FormError(400, INVALID);
    return await multipart(body, Buffer.from("--" + boundary, "latin1"), scratch, limits);
  } finally {
    body.close();
  }
}

async function multipart(body: BodyReader, delim: Buffer, scratch: string, limits: FormLimits): Promise<Map<string, FormValue[]>> {
  const out = new Map<string, FormValue[]>();
  const add = (k: string, v: FormValue) => { if (!out.has(k)) out.set(k, []); out.get(k)!.push(v); };
  const sep = Buffer.concat([CRLF, delim]);            // what ends a part's data
  let buf: Buffer = Buffer.alloc(0);
  let ended = false;
  /** The next chunk of the body as a Buffer (a view, not a copy), or null at its end. */
  const pull = async (): Promise<Buffer | null> => {
    if (ended) return null;
    const c = await body.next();
    if (!c) { ended = true; return null; }
    return Buffer.from(c.buffer, c.byteOffset, c.byteLength);
  };
  /** More bytes into buf; false at the end of the body. */
  const more = async () => {
    const c = await pull();
    if (!c) return false;
    buf = buf.length ? Buffer.concat([buf, c]) : c;
    return true;
  };
  const need = async (n: number) => { while (buf.length < n) if (!(await more())) throw new FormError(400, INVALID); };

  // Preamble, then the first delimiter.
  for (;;) {
    const i = buf.indexOf(delim);
    if (i >= 0) { buf = buf.subarray(i + delim.length); break; }
    if (buf.length > delim.length) buf = buf.subarray(buf.length - delim.length);
    if (!(await more())) throw new FormError(400, INVALID);
  }
  let files = 0, fields = 0;
  for (;;) {
    // After a delimiter: "--" closes the body; otherwise optional padding and CRLF, then the part's headers.
    await need(2);
    if (buf[0] === 0x2d && buf[1] === 0x2d) return out;
    let eol;
    while ((eol = buf.indexOf(CRLF)) < 0) {
      if (buf.length > 256) throw new FormError(400, INVALID);
      if (!(await more())) throw new FormError(400, INVALID);
    }
    if (buf.subarray(0, eol).some((b) => b !== 0x20 && b !== 0x09)) throw new FormError(400, INVALID);
    buf = buf.subarray(eol + 2);
    let he;
    // Headers end at an empty line (CRLF CRLF); a part with no headers starts with CRLF at once.
    for (;;) {
      if (buf.length >= 2 && buf[0] === 0x0d && buf[1] === 0x0a) { he = -2; break; }
      he = buf.indexOf(HEADER_END);
      if (he >= 0) break;
      if (buf.length > MAX_HEADER_BYTES) throw new FormError(400, INVALID);
      if (!(await more())) throw new FormError(400, INVALID);
    }
    const headers = he < 0 ? "" : buf.subarray(0, he).toString("latin1");
    buf = buf.subarray(he < 0 ? 2 : he + 4);
    const { name, filename } = disposition(headers);

    // The part's data, up to the next CRLF + delimiter.
    let sink: (b: Buffer) => Promise<void>;
    let finish: () => Promise<FormValue>;
    if (filename !== null) {
      if (++files > MAX_PARTS) throw new FormError(400, `Too many files. Maximum number of files is ${MAX_PARTS}.`);
      let size = 0;
      const keep = limits.keepFiles.has(name);
      const path = join(scratch, `part-${files}`);
      const fh = keep ? await open(path, "w") : null;
      // Write-behind: Bun's request body has no backpressure (what is not read yet piles up in its own buffers), so
      // the socket is drained as fast as it delivers and the disk writes trail behind, at most WRITE_BEHIND bytes.
      // Body chunks are small (often ~25 KB) and each sits in its own 256 KB buffer, so they are copied into
      // WRITE_BATCH-sized buffers (holding the chunks themselves would pin ten times their size) and written whole.
      let writing: Promise<unknown> = Promise.resolve(), pending = 0, writeError: unknown = null;
      let batch: Buffer | null = null, used = 0;
      const flush = () => {
        if (!fh || !batch || !used) return;
        const b = batch.subarray(0, used), n = used;
        batch = null; used = 0;
        writing = writing.then(() => (writeError ? null : fh.write(b))).catch((e) => { writeError = e; })
                         .finally(() => { pending -= n; });
      };
      sink = async (b) => {
        size += b.length;
        if (size > limits.maxFileBytes) throw new FormError(413, limits.fileTooLarge(name));
        if (!fh) return;
        if (writeError) throw writeError;
        pending += b.length;
        for (let off = 0; off < b.length;) {
          batch ??= Buffer.allocUnsafe(WRITE_BATCH);
          const n = Math.min(b.length - off, WRITE_BATCH - used);
          b.copy(batch, used, off, off + n);
          used += n; off += n;
          if (used === WRITE_BATCH) flush();
        }
        if (pending > WRITE_BEHIND) await writing;
      };
      let closed = false;
      finish = async () => {
        flush();
        await writing;
        if (fh && !closed) { closed = true; await fh.close(); }
        if (writeError) throw writeError;
        return { kind: "file", filename, path: keep ? path : null, size };
      };
    } else {
      if (++fields > MAX_PARTS) throw new FormError(400, `Too many fields. Maximum number of fields is ${MAX_PARTS}.`);
      const chunks: Buffer[] = [];
      let size = 0;
      sink = async (b) => {
        size += b.length;
        if (size > MAX_FIELD_BYTES) throw new FormError(400, `Part exceeded maximum size of ${MAX_FIELD_BYTES / 1024}KB.`);
        chunks.push(Buffer.from(b));          // a copy: buf is reused
      };
      finish = async () => ({ kind: "field", value: dec(Buffer.concat(chunks)) });
    }
    try {
      // Chunks are handed to the sink as views; only a tail shorter than the separator is carried between chunks, and
      // a separator cut in two by a chunk boundary is found by looking at that tail plus the start of the next chunk.
      for (;;) {
        const i = buf.indexOf(sep);
        if (i >= 0) {
          if (i) await sink(buf.subarray(0, i));
          buf = buf.subarray(i + sep.length);
          break;
        }
        const keepTail = Math.min(buf.length, sep.length - 1);
        if (buf.length > keepTail) {
          await sink(buf.subarray(0, buf.length - keepTail));
          buf = buf.subarray(buf.length - keepTail);
        }
        const c = await pull();
        if (!c) throw new FormError(400, INVALID);
        if (!buf.length) { buf = c; continue; }
        if (c.length < sep.length - 1) { buf = Buffer.concat([buf, c]); continue; }
        const probe = Buffer.concat([buf, c.subarray(0, sep.length - 1)]);
        const j = probe.indexOf(sep);
        if (j >= 0) {                                  // the separator starts in the tail
          if (j) await sink(probe.subarray(0, j));
          buf = c.subarray(j + sep.length - buf.length);
          break;
        }
        await sink(buf);                               // the tail was data after all
        buf = c;
      }
    } catch (e) {
      await finish().catch(() => {});        // closes the part's file; the caller removes the folder
      throw e;
    }
    add(name, await finish());
  }
}
