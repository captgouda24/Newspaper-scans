// Small helpers that reproduce the Python standard library behaviour the coordinator relies on
// (str.strip, int(), slicing by code point, repr(), csv, json.dumps, html.escape, urllib quote/unquote).

// str.isspace() characters (str.strip() with no argument).
const PY_WS = "\\t\\n\\v\\f\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const STRIP_RE = new RegExp(`^[${PY_WS}]+|[${PY_WS}]+$`, "g");
export const pyStrip = (s: string) => s.replace(STRIP_RE, "");

/** s[:n] on a Python str (code points, not UTF-16 units). */
export function pySlice(s: string, n: number): string {
  if (s.length <= n) return s;
  let out = "", k = 0;
  for (const ch of s) { if (k++ >= n) break; out += ch; }
  return out;
}

export class PyValueError extends Error {}

/** int(x) for the JSON values a request can carry: bool, number (truncated), or a decimal string. */
export function pyInt(v: unknown): number {
  if (typeof v === "boolean") return v ? 1 : 0;
  if (typeof v === "number") {
    if (!Number.isFinite(v)) throw new Error("cannot convert float infinity to integer");   // OverflowError: a 500
    return Math.trunc(v);
  }
  if (typeof v === "string") {
    const s = pyStrip(v);
    if (!/^[+-]?\d+(_\d+)*$/.test(s)) throw new PyValueError(`invalid literal for int() with base 10: ${pyRepr(v)}`);
    return Number(s.replace(/_/g, ""));
  }
  throw new TypeError("int() argument must be a string, a bytes-like object or a real number");
}

/** str(x) for JSON values (Python spelling for None/True/False; containers as JSON, which Python would not do). */
export function pyStr(v: unknown): string {
  if (v === null || v === undefined) return "None";
  if (typeof v === "boolean") return v ? "True" : "False";
  if (typeof v === "number") return pyFloatOrInt(v);
  if (typeof v === "string") return v;
  return JSON.stringify(v);
}

/** Python truthiness of a JSON value. */
export const truthy = (v: unknown) =>
  !(v === null || v === undefined || v === false || v === 0 || v === "" ||
    (Array.isArray(v) && v.length === 0) || (typeof v === "object" && v !== null && !Array.isArray(v) && Object.keys(v).length === 0));

export const isDict = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** repr() of a str. */
export function pyRepr(s: string): string {
  const q = s.includes("'") && !s.includes('"') ? '"' : "'";
  let out = q;
  for (const ch of s) {
    const c = ch.codePointAt(0)!;
    if (ch === "\\") out += "\\\\";
    else if (ch === q) out += "\\" + q;
    else if (ch === "\t") out += "\\t";
    else if (ch === "\n") out += "\\n";
    else if (ch === "\r") out += "\\r";
    else if (c < 0x20 || c === 0x7f) out += "\\x" + c.toString(16).padStart(2, "0");
    else if (c > 0x7f && ch !== " " && /[\p{C}\p{Z}]/u.test(ch))
      out += c <= 0xff ? "\\x" + c.toString(16).padStart(2, "0") : c <= 0xffff ? "\\u" + c.toString(16).padStart(4, "0") : "\\U" + c.toString(16).padStart(8, "0");
    else out += ch;
  }
  return out + q;
}

/** repr() of a float, or the integer spelling when the number is whole (JSON loses the int/float distinction). */
export function pyFloatOrInt(x: number): string {
  if (Number.isInteger(x) && Math.abs(x) < 1e16) return String(x);
  if (!Number.isFinite(x)) return Number.isNaN(x) ? "NaN" : x > 0 ? "Infinity" : "-Infinity";
  const [mant, expS] = x.toExponential().split("e");
  const exp = Number(expS);
  if (exp < -4 || exp >= 16) return `${mant}e${exp < 0 ? "-" : "+"}${String(Math.abs(exp)).padStart(2, "0")}`;
  const s = String(x);
  return s.includes(".") || s.includes("e") ? s : s + ".0";
}

/** json.dumps(v) with Python's defaults: ", " and ": " separators, ensure_ascii. */
export function pyJsonDumps(v: unknown): string {
  if (v === null || v === undefined) return "null";
  if (v === true) return "true";
  if (v === false) return "false";
  if (typeof v === "number") return pyFloatOrInt(v);
  if (typeof v === "string") {
    let out = '"';
    for (let i = 0; i < v.length; i++) {
      const c = v.charCodeAt(i), ch = v[i];
      if (ch === '"') out += '\\"';
      else if (ch === "\\") out += "\\\\";
      else if (ch === "\n") out += "\\n";
      else if (ch === "\r") out += "\\r";
      else if (ch === "\t") out += "\\t";
      else if (ch === "\b") out += "\\b";
      else if (ch === "\f") out += "\\f";
      else if (c < 0x20 || c > 0x7e) out += "\\u" + c.toString(16).padStart(4, "0");
      else out += ch;
    }
    return out + '"';
  }
  if (Array.isArray(v)) return "[" + v.map(pyJsonDumps).join(", ") + "]";
  return "{" + Object.entries(v as object).map(([k, x]) => pyJsonDumps(k) + ": " + pyJsonDumps(x)).join(", ") + "}";
}

/** json.loads on request bytes: strict UTF-8 (a BOM is an error), as Python does for bytes input. */
export function pyJsonLoads(bytes: Uint8Array): unknown {
  let text: string;
  try { text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
  catch { throw new PyValueError("body is not UTF-8"); }
  if (text.charCodeAt(0) === 0xfeff) throw new PyValueError("Unexpected UTF-8 BOM");
  try { return JSON.parse(text); } catch (e) { throw new PyValueError(String(e)); }
}

/** html.escape(s, quote=True) */
export const escapeHtml = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");

/** urllib.parse.quote(s, safe="") */
export const pyQuote = (s: string) =>
  encodeURIComponent(s).replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());

/** urllib.parse.unquote(s): %XX runs decoded as UTF-8 with replacement; malformed escapes left as they are. */
export function pyUnquote(s: string): string {
  if (!s.includes("%")) return s;
  return s.replace(/(?:%[0-9A-Fa-f]{2})+/g, (run) => {
    const bytes = new Uint8Array(run.length / 3);
    for (let i = 0; i < bytes.length; i++) bytes[i] = parseInt(run.slice(i * 3 + 1, i * 3 + 3), 16);
    return new TextDecoder("utf-8").decode(bytes);
  });
}

// ---------------------------------------------------------------- csv (the excel dialect, strict off)

const FIELD_LIMIT = 131072;
export class CsvError extends Error {}

/** csv.reader over text read with newline="": yields every record, blank lines as []. */
export function* csvRows(text: string): Generator<string[]> {
  const START_RECORD = 0, START_FIELD = 1, IN_FIELD = 2, IN_QUOTED = 3, QUOTE_IN_QUOTED = 4, EAT_CRNL = 5;
  let state = START_RECORD, fields: string[] = [], field = "", fieldLen = 0;
  const save = () => { fields.push(field); field = ""; fieldLen = 0; };
  const add = (c: string) => {
    if (++fieldLen > FIELD_LIMIT) throw new CsvError(`field larger than field limit (${FIELD_LIMIT})`);
    field += c;
  };
  const EOL = "";
  // Feed one character (EOL marks the end of a physical line).
  const feed = (c: string) => {
    switch (state) {
      case START_RECORD:
        if (c === EOL) return;
        if (c === "\n" || c === "\r") { state = EAT_CRNL; return; }
        state = START_FIELD;
      // fallthrough
      case START_FIELD:
        if (c === "\n" || c === "\r" || c === EOL) { save(); state = c === EOL ? START_RECORD : EAT_CRNL; }
        else if (c === '"') state = IN_QUOTED;
        else if (c === ",") save();
        else { add(c); state = IN_FIELD; }
        return;
      case IN_FIELD:
        if (c === "\n" || c === "\r" || c === EOL) { save(); state = c === EOL ? START_RECORD : EAT_CRNL; }
        else if (c === ",") { save(); state = START_FIELD; }
        else add(c);
        return;
      case IN_QUOTED:
        if (c === EOL) return;
        if (c === '"') state = QUOTE_IN_QUOTED;
        else add(c);
        return;
      case QUOTE_IN_QUOTED:
        if (c === '"') { add(c); state = IN_QUOTED; }
        else if (c === ",") { save(); state = START_FIELD; }
        else if (c === "\n" || c === "\r" || c === EOL) { save(); state = c === EOL ? START_RECORD : EAT_CRNL; }
        else { add(c); state = IN_FIELD; }
        return;
      case EAT_CRNL:
        if (c === "\n" || c === "\r") return;
        if (c === EOL) { state = START_RECORD; return; }
        throw new CsvError("new-line character seen in unquoted field - do you need to open the file with newline=''?");
    }
  };
  let i = 0;
  const n = text.length;
  while (i < n) {
    // One physical line, as Python's universal-newline reading splits them (\n, \r\n or \r end a line).
    let j = i;
    while (j < n && text[j] !== "\n" && text[j] !== "\r") j++;
    if (j < n) j += text[j] === "\r" && text[j + 1] === "\n" ? 2 : 1;
    for (let k = i; k < j; k++) feed(text[k]);
    feed(EOL);
    i = j;
    if (state === START_RECORD) { yield fields; fields = []; }
  }
  if (fieldLen !== 0 || state === IN_QUOTED) { save(); yield fields; }
}

/** csvRows fed piece by piece (for files too large to hold as one string): feed() text as it is decoded, then
 *  finish(). Every record goes to onRecord as csvRows would yield it, in the same order. */
export class CsvStream {
  private state = 0; private fields: string[] = []; private field = ""; private fieldLen = 0;
  private pendingCR = false; private midLine = false;
  constructor(private onRecord: (fields: string[]) => void) {}

  // The same state machine as csvRows ("" marks the end of a physical line).
  private char(c: string) {
    const START_RECORD = 0, START_FIELD = 1, IN_FIELD = 2, IN_QUOTED = 3, QUOTE_IN_QUOTED = 4, EAT_CRNL = 5, EOL = "";
    const save = () => { this.fields.push(this.field); this.field = ""; this.fieldLen = 0; };
    const add = (ch: string) => {
      if (++this.fieldLen > FIELD_LIMIT) throw new CsvError(`field larger than field limit (${FIELD_LIMIT})`);
      this.field += ch;
    };
    switch (this.state) {
      case START_RECORD:
        if (c === EOL) return;
        if (c === "\n" || c === "\r") { this.state = EAT_CRNL; return; }
        this.state = START_FIELD;
      // fallthrough
      case START_FIELD:
        if (c === "\n" || c === "\r" || c === EOL) { save(); this.state = c === EOL ? START_RECORD : EAT_CRNL; }
        else if (c === '"') this.state = IN_QUOTED;
        else if (c === ",") save();
        else { add(c); this.state = IN_FIELD; }
        return;
      case IN_FIELD:
        if (c === "\n" || c === "\r" || c === EOL) { save(); this.state = c === EOL ? START_RECORD : EAT_CRNL; }
        else if (c === ",") { save(); this.state = START_FIELD; }
        else add(c);
        return;
      case IN_QUOTED:
        if (c === EOL) return;
        if (c === '"') this.state = QUOTE_IN_QUOTED;
        else add(c);
        return;
      case QUOTE_IN_QUOTED:
        if (c === '"') { add(c); this.state = IN_QUOTED; }
        else if (c === ",") { save(); this.state = START_FIELD; }
        else if (c === "\n" || c === "\r" || c === EOL) { save(); this.state = c === EOL ? START_RECORD : EAT_CRNL; }
        else { add(c); this.state = IN_FIELD; }
        return;
      case EAT_CRNL:
        if (c === "\n" || c === "\r") return;
        if (c === EOL) { this.state = START_RECORD; return; }
        throw new CsvError("new-line character seen in unquoted field - do you need to open the file with newline=''?");
    }
  }

  private endLine() {
    this.char("");
    this.midLine = false;
    if (this.state === 0) { const f = this.fields; this.fields = []; this.onRecord(f); }
  }

  feed(text: string) {
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (this.pendingCR) {
        this.pendingCR = false;
        if (c === "\n") { this.char(c); this.endLine(); continue; }
        this.endLine();
      }
      if (c === "\r") { this.char(c); this.pendingCR = true; }
      else if (c === "\n") { this.char(c); this.endLine(); }
      else { this.char(c); this.midLine = true; }
    }
  }

  finish() {
    if (this.pendingCR) { this.pendingCR = false; this.endLine(); }
    else if (this.midLine) this.endLine();
    if (this.fieldLen !== 0 || this.state === 3) {
      this.fields.push(this.field); this.field = ""; this.fieldLen = 0;
      const f = this.fields; this.fields = []; this.onRecord(f);
    }
  }
}

/** csv.DictReader: the first record names the columns, blank records are skipped, short rows get null. */
export function* csvDicts(text: string): Generator<Record<string, string | null>> {
  const it = csvRows(text);
  const head = it.next();
  if (head.done) return;
  const names = head.value;
  for (const row of it) {
    if (row.length === 0) continue;
    const d: Record<string, string | null> = {};
    names.forEach((k, idx) => { d[k] = idx < row.length ? row[idx] : null; });
    yield d;
  }
}

/** One csv.writer row (QUOTE_MINIMAL, "\r\n"). None is written as an empty field. */
export function csvLine(values: unknown[]): string {
  const cells = values.map((v) => {
    const s = v === null || v === undefined ? "" : typeof v === "number" ? pyFloatOrInt(v) : String(v);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  });
  if (cells.length === 1 && cells[0] === "") return '""\r\n';
  return cells.join(",") + "\r\n";
}
