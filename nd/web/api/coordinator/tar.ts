// A tar reader that walks an archive the way Python's tarfile (3.11/3.12) does: ustar, GNU long names and pax headers,
// the same end-of-archive rules (an all-zero block, or a bad or short header after the first one, ends the archive
// quietly; a bad first header is an error), and the same "unexpected end of data" check when skipping member data.
// Only what nd needs: names, types, sizes, mtimes and where each member's data starts.

const BLOCK = 512;
export const REGULAR = new Set(["0", "\0", "7", "S"]);     // REGTYPE, AREGTYPE, CONTTYPE, GNUTYPE_SPARSE
const SUPPORTED = new Set(["0", "\0", "1", "2", "5", "6", "7", "3", "4", "L", "K", "S"]);
const GNU_TYPES = new Set(["L", "K", "S"]);

export class ReadError extends Error {}
class HeaderError extends Error { constructor(public kind: "empty" | "truncated" | "eof" | "invalid" | "subsequent", msg: string) { super(msg); } }

/** Random access to the (uncompressed) tar bytes: in memory, or a file read piece by piece. */
export interface TarSource { readonly length: number; read(pos: number, n: number): Uint8Array }
export const memorySource = (data: Uint8Array): TarSource => ({ length: data.length, read: (pos, n) => data.subarray(pos, Math.min(pos + n, data.length)) });

/** Long-name and pax header data larger than this is refused (Python reads any size into memory; no real archive has
 *  more than a few hundred bytes there). */
export const MAX_META_BYTES = 1024 * 1024;

export interface Member {
  name: string; type: string; size: number; mtime: number; linkname: string; offsetData: number; sparse: boolean;
}
export const isFile = (m: Member) => REGULAR.has(m.type);
export const isDir = (m: Member) => m.type === "5";

const dec = new TextDecoder("utf-8");               // Python uses surrogateescape; invalid bytes become U+FFFD here
const blockUp = (n: number) => (n % BLOCK ? Math.floor(n / BLOCK) + 1 : Math.floor(n / BLOCK)) * BLOCK;

function nts(b: Uint8Array): string {
  const p = b.indexOf(0);
  return dec.decode(p === -1 ? b : b.subarray(0, p));
}

const PY_WS = /^[\t\n\v\f\r\x1c-\x20]+|[\t\n\v\f\r\x1c-\x20]+$/g;

function nti(b: Uint8Array): number {
  if (b[0] === 0o200 || b[0] === 0o377) {
    let n = 0n;
    for (let i = 1; i < b.length; i++) n = (n << 8n) + BigInt(b[i]);
    if (b[0] === 0o377) n = -(256n ** BigInt(b.length - 1) - n);
    return Number(n);
  }
  const p = b.indexOf(0);
  const raw = p === -1 ? b : b.subarray(0, p);
  if (raw.some((x) => x > 0x7f)) throw new HeaderError("invalid", "invalid header");
  const s = String.fromCharCode(...raw).replace(PY_WS, "") || "0";
  if (!/^[+-]?[0-7]+(_[0-7]+)*$/.test(s)) throw new HeaderError("invalid", "invalid header");
  return parseInt(s.replace(/_/g, ""), 8);
}

function chksums(buf: Uint8Array): [number, number] {
  let u = 256, s = 256;
  for (let i = 0; i < BLOCK; i++) {
    if (i >= 148 && i < 156) continue;
    u += buf[i];
    s += buf[i] > 127 ? buf[i] - 256 : buf[i];
  }
  return [u, s];
}

const rstripSlash = (s: string) => s.replace(/\/+$/, "");

/** Python int() / float() on a pax value; ValueError -> 0 as _apply_pax_info does. */
function paxNumber(v: string, float: boolean): number {
  const s = v.replace(PY_WS, "");
  if (float) { const n = Number(s.replace(/_/g, "")); return s === "" || Number.isNaN(n) ? 0 : n; }
  return /^[+-]?\d+(_\d+)*$/.test(s) ? Number(s.replace(/_/g, "")) : 0;
}

export class TarReader {
  private offset = 0;          // where the next header starts (tarfile.offset)
  private tell = 0;            // the file position after the last header read (fileobj.tell())
  private globals = new Map<string, string>();
  private first = true;

  private data: TarSource;
  constructor(data: Uint8Array | TarSource) { this.data = data instanceof Uint8Array ? memorySource(data) : data; }

  private readBlock(pos: number): Uint8Array {
    const b = this.data.read(pos, BLOCK);
    this.tell = pos + b.length;
    return b;
  }

  /** The data of a long-name or pax header member, capped (see MAX_META_BYTES). */
  private readMeta(start: number, size: number): Uint8Array {
    const n = Math.min(blockUp(size), Math.max(this.data.length - start, 0));
    if (n > MAX_META_BYTES) throw new ReadError("long name or pax header larger than 1 MB");
    return this.data.read(start, n);
  }

  private frombuf(buf: Uint8Array, dircheck: boolean): Member & { prefix: string } {
    if (buf.length === 0) throw new HeaderError("empty", "empty header");
    if (buf.length !== BLOCK) throw new HeaderError("truncated", "truncated header");
    if (buf.every((x) => x === 0)) throw new HeaderError("eof", "end of file header");
    const chk = nti(buf.subarray(148, 156));
    if (!chksums(buf).includes(chk)) throw new HeaderError("invalid", "bad checksum");
    const m = {
      name: nts(buf.subarray(0, 100)), size: 0, mtime: 0, linkname: "", offsetData: 0, sparse: false, prefix: "",
      type: String.fromCharCode(buf[156]),
    };
    nti(buf.subarray(100, 108)); nti(buf.subarray(108, 116)); nti(buf.subarray(116, 124));   // mode, uid, gid
    m.size = nti(buf.subarray(124, 136));
    m.mtime = nti(buf.subarray(136, 148));
    m.linkname = nts(buf.subarray(157, 257));
    nti(buf.subarray(329, 337)); nti(buf.subarray(337, 345));                                 // devmajor, devminor
    const prefix = nts(buf.subarray(345, 500));
    if (dircheck && m.type === "\0" && m.name.endsWith("/")) m.type = "5";
    if (m.type === "S") m.sparse = true;
    if (m.type === "5") m.name = rstripSlash(m.name);
    if (prefix && !GNU_TYPES.has(m.type)) m.name = prefix + "/" + m.name;
    return m;
  }

  private fromtarfile(pos: number, dircheck: boolean): Member {
    const m = this.frombuf(this.readBlock(pos), dircheck);
    if (m.type === "L" || m.type === "K") return this.procGnulong(m, pos);
    if (m.type === "x" || m.type === "g" || m.type === "X") return this.procPax(m, pos);
    return this.procBuiltin(m);
  }

  private subsequent(pos: number): Member {
    try { return this.fromtarfile(pos, false); }
    catch (e) { if (e instanceof HeaderError) throw new HeaderError("subsequent", e.message); throw e; }
  }

  private procBuiltin(m: Member & { prefix?: string }): Member {
    m.offsetData = this.tell;
    let off = m.offsetData;
    if (REGULAR.has(m.type) || !SUPPORTED.has(m.type)) off += blockUp(m.size);
    this.offset = off;
    this.applyPax(m, this.globals);
    if (m.type === "5") m.name = rstripSlash(m.name);
    return m;
  }

  private procGnulong(m: Member, pos: number): Member {
    const start = pos + BLOCK, buf = this.readMeta(start, m.size);
    const next = this.subsequent(start + buf.length);
    if (m.type === "L") next.name = nts(buf);
    else next.linkname = nts(buf);
    if (next.type === "5" && next.name.endsWith("/")) next.name = next.name.slice(0, -1);
    return next;
  }

  private procPax(m: Member, pos: number): Member {
    const start = pos + BLOCK, buf = this.readMeta(start, m.size);
    const pax = m.type === "g" ? this.globals : new Map(this.globals);
    let p = 0;
    const raw: [string, string][] = [];
    while (buf.length > p && buf[p] !== 0) {
      let q = p;
      while (q < buf.length && q - p < 20 && buf[q] >= 0x30 && buf[q] <= 0x39) q++;
      if (q === p || buf[q] !== 0x20) throw new HeaderError("invalid", "invalid header");
      const length = Number(String.fromCharCode(...buf.subarray(p, q)));
      if (length < 5 || p + length > buf.length) throw new HeaderError("invalid", "invalid header");
      const end = p + length - 1;
      const kv = buf.subarray(q + 1, end);
      const eq = kv.indexOf(0x3d);
      if (eq <= 0 || buf[end] !== 0x0a) throw new HeaderError("invalid", "invalid header");
      raw.push([dec.decode(kv.subarray(0, eq)), dec.decode(kv.subarray(eq + 1))]);
      p += length;
    }
    for (const [k, v] of raw) pax.set(k, v);
    const next = this.subsequent(start + buf.length);
    if (pax.has("GNU.sparse.map") || pax.has("GNU.sparse.size") || pax.get("GNU.sparse.major") === "1") next.sparse = true;
    if (m.type === "x" || m.type === "X") {
      this.applyPax(next, pax);
      if (pax.has("size")) {
        let off = next.offsetData;
        if (REGULAR.has(next.type) || !SUPPORTED.has(next.type)) off += blockUp(next.size);
        this.offset = off;
      }
    }
    return next;
  }

  private applyPax(m: Member, pax: Map<string, string>) {
    for (const [k, v] of pax) {
      if (k === "GNU.sparse.name") m.name = v;
      else if (k === "GNU.sparse.size" || k === "GNU.sparse.realsize") {
        if (!/^\s*[+-]?\d+\s*$/.test(v)) throw new ReadError(`invalid literal for int() with base 10: '${v}'`);
        m.size = Number(v);
      } else if (k === "path") m.name = rstripSlash(v);
      else if (k === "linkpath") m.linkname = v;
      else if (k === "size") m.size = paxNumber(v, false);
      else if (k === "mtime") m.mtime = paxNumber(v, true);
    }
  }

  /** TarFile.next(): the next member, or null at the end of the archive. Throws ReadError for a broken archive. */
  next(): Member | null {
    if (!this.first && this.offset !== this.tell) {
      if (this.offset === 0) return null;
      if (this.offset > this.data.length) throw new ReadError("unexpected end of data");
    }
    const at = this.first ? 0 : this.offset;
    this.first = false;
    try {
      return this.fromtarfile(at, true);
    } catch (e) {
      if (!(e instanceof HeaderError)) throw e;
      if (e.kind === "eof") return null;
      if (e.kind === "subsequent") throw new ReadError(e.message);
      if (e.kind === "empty") { if (at === 0) throw new ReadError("empty file"); return null; }
      if (at === 0) throw new ReadError(e.message);
      return null;
    }
  }
}
