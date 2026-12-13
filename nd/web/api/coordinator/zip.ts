// A streaming zip writer laid out like Python's zipfile writing to an unseekable stream (export.py): every entry has
// a data descriptor (flag 0x08); entries opened with force_zip64 carry a zip64 extra in the local header and a 24-byte
// descriptor; the central directory and end record switch to zip64 only past 2 GiB - 1 or 65535 entries.
import { deflateRawSync } from "node:zlib";

const ZIP64_LIMIT = 2 ** 31 - 1;

interface Entry { version: number; name: Uint8Array; utf8: boolean; crc: number; csize: number; usize: number; offset: number; dosTime: number; dosDate: number }

const le = (n: number, bytes: number) => {
  const b = new Uint8Array(bytes);
  let v = BigInt(n);
  for (let i = 0; i < bytes; i++) { b[i] = Number(v & 0xffn); v >>= 8n; }
  return b;
};
const cat = (...parts: Uint8Array[]) => {
  const out = new Uint8Array(parts.reduce((a, p) => a + p.length, 0));
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
};

export function dosDateTime(d: [number, number, number, number, number, number]) {
  return { date: ((d[0] - 1980) << 9) | (d[1] << 5) | d[2], time: (d[3] << 11) | (d[4] << 5) | Math.floor(d[5] / 2) };
}

export class ZipWriter {
  private entries: Entry[] = [];
  private pos = 0;

  /** One whole entry (local header, deflated data, descriptor). date: zipfile's date_time tuple. */
  entry(name: string, data: Uint8Array, date: [number, number, number, number, number, number], zip64: boolean): Uint8Array {
    const utf8 = /[^\x00-\x7f]/.test(name);
    const nameBytes = new TextEncoder().encode(name);
    const { date: dosDate, time: dosTime } = dosDateTime(date);
    const comp = deflateRawSync(data, { level: 6 });
    const crc = Bun.hash.crc32(data) >>> 0;
    const flags = 0x08 | (utf8 ? 0x800 : 0);
    const extra = zip64 ? cat(le(1, 2), le(16, 2), le(0, 8), le(0, 8)) : new Uint8Array(0);
    const version = zip64 ? 45 : 20, size = zip64 ? 0xffffffff : 0;
    const header = cat(le(0x04034b50, 4), le(version, 2), le(flags, 2), le(8, 2), le(dosTime, 2), le(dosDate, 2),
                       le(0, 4), le(size, 4), le(size, 4), le(nameBytes.length, 2), le(extra.length, 2), nameBytes, extra);
    const desc = zip64 ? cat(le(0x08074b50, 4), le(crc, 4), le(comp.length, 8), le(data.length, 8))
                       : cat(le(0x08074b50, 4), le(crc, 4), le(comp.length, 4), le(data.length, 4));
    if (!zip64 && (comp.length > ZIP64_LIMIT || data.length > ZIP64_LIMIT)) throw new Error("File size too large, try using force_zip64");
    this.entries.push({ version, name: nameBytes, utf8, crc, csize: comp.length, usize: data.length, offset: this.pos, dosTime, dosDate });
    const out = cat(header, comp, desc);
    this.pos += out.length;
    return out;
  }

  /** Central directory and end records. */
  finish(): Uint8Array {
    const start = this.pos;
    const parts: Uint8Array[] = [];
    for (const e of this.entries) {
      const extra: number[] = [];
      let usize = e.usize, csize = e.csize, offset = e.offset;
      if (e.usize > ZIP64_LIMIT || e.csize > ZIP64_LIMIT) { extra.push(e.usize, e.csize); usize = csize = 0xffffffff; }
      if (e.offset > ZIP64_LIMIT) { extra.push(e.offset); offset = 0xffffffff; }
      const ex = extra.length ? cat(le(1, 2), le(8 * extra.length, 2), ...extra.map((x) => le(x, 8))) : new Uint8Array(0);
      const version = extra.length ? 45 : e.version;
      parts.push(cat(le(0x02014b50, 4), new Uint8Array([version, 3]), le(version, 2), le(0x08 | (e.utf8 ? 0x800 : 0), 2),
                     le(8, 2), le(e.dosTime, 2), le(e.dosDate, 2), le(e.crc, 4), le(csize, 4), le(usize, 4),
                     le(e.name.length, 2), le(ex.length, 2), le(0, 2), le(0, 2), le(0, 2), le((0o600 << 16) >>> 0, 4),
                     le(offset, 4), e.name, ex));
    }
    const central = cat(...parts);
    let count = this.entries.length, size = central.length, offset = start;
    const tail: Uint8Array[] = [];
    if (count > 0xffff || offset > ZIP64_LIMIT || size > ZIP64_LIMIT) {
      const pos2 = start + size;
      tail.push(cat(le(0x06064b50, 4), le(44, 8), le(45, 2), le(45, 2), le(0, 4), le(0, 4), le(count, 8), le(count, 8),
                    le(size, 8), le(offset, 8)));
      tail.push(cat(le(0x07064b50, 4), le(0, 4), le(pos2, 8), le(1, 4)));
      count = Math.min(count, 0xffff); size = Math.min(size, 0xffffffff); offset = Math.min(offset, 0xffffffff);
    }
    tail.push(cat(le(0x06054b50, 4), le(0, 2), le(0, 2), le(count, 2), le(count, 2), le(size, 4), le(offset, 4), le(0, 2)));
    const out = cat(central, ...tail);
    this.pos += out.length;
    return out;
  }
}
