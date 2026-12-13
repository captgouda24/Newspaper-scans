// bun test api/pages.test.ts — the check, report and samples API against a small fixture data folder.
import { Database } from "bun:sqlite";
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "nd-pages-test-"));
const KEY = "fixture-key-123";
let handlePages: (req: Request, url: URL) => Promise<Response | null>;

const items = [
  { id: "d001", r1: { name: "Harris & Lunsford", trade: "G. S. & Liq", cap: "M", cred: "" },
    r2: { name: "Harris & Lunsford", trade: "G. S. & Liq. M", cap: "", cred: "" }, edition: "1905-01", town: "IRVINE", w: 10, h: 5 },
  { id: "d002", r1: { name: 'Smith, "Jr"', trade: "Gro.", cap: "H", cred: "3½" },
    r2: { name: "Smith Jr", trade: "Gro.", cap: "H", cred: "3" }, edition: "1910-01", town: "AMES", w: 10, h: 5 },
];
const key = {
  d001: { kept: 1, opus_blind: { name: "Harris & Lunsford", trade: "G. S. & Liq", cap: "M", cred: "" }, opus_blind_match: "1",
          opus_choice: "1", opus_choice_why: "M is capital rating, not trade", kept_before_rules: 2, rule: true },
  d002: { kept: 2, opus_blind: { name: "Smith Jr.", trade: "Gro.", cap: "H", cred: "3½" }, opus_blind_match: "neither",
          opus_choice: "2", opus_choice_why: "line 2,\nsecond line" },
};

async function call(path: string, init?: RequestInit) {
  const url = new URL("http://x" + path);
  return handlePages(new Request(url, init), url);
}
const post = (body: unknown, k = KEY) =>
  call(`/api/v1/check/answer?k=${k}`, { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) });

beforeAll(async () => {
  mkdirSync(join(dir, "pages", "check"), { recursive: true });
  mkdirSync(join(dir, "pages", "report"), { recursive: true });
  mkdirSync(join(dir, "pages", "samples"), { recursive: true });
  writeFileSync(join(dir, "pages", "check", "access_key.txt"), KEY + "\n");
  writeFileSync(join(dir, "pages", "check", "items.json"), JSON.stringify(items));
  writeFileSync(join(dir, "pages", "check", "key.json"), JSON.stringify(key));
  writeFileSync(join(dir, "pages", "check", "d001.jpg"), "jpegbytes");
  writeFileSync(join(dir, "pages", "check", "notes.txt"), "not an image");
  writeFileSync(join(dir, "pages", "report", "y1.jpg"), "report image");
  writeFileSync(join(dir, "pages", "report", "symbols.html"), "<h3>SYMBOLS $& $1</h3>");
  writeFileSync(join(dir, "pages", "secret.jpg"), "outside every image folder");
  symlinkSync(join(dir, "pages", "secret.jpg"), join(dir, "pages", "samples", "link.jpg"));
  writeFileSync(join(dir, "pages", "samples.json"), JSON.stringify([{ img: "a.jpg", w: 1, h: 2, edition: "1905-01", loc: "x", image: 3,
    side: "L", column: 1, segment: 2, state: "IOWA", rows: [["AMES", "", "Firm", "Trade", "H", "3", "flag"]], worker: "someone" }]));
  const db = new Database(join(dir, "nd.sqlite3"));
  db.exec(`PRAGMA journal_mode=WAL;
    CREATE TABLE checks (item TEXT NOT NULL, reviewer TEXT NOT NULL, answer TEXT NOT NULL, at REAL NOT NULL, correction TEXT, PRIMARY KEY (item, reviewer));
    CREATE TABLE stretches (id INTEGER PRIMARY KEY, kind TEXT, status TEXT, start_idx INT, end_idx INT);
    CREATE TABLE submissions (id INTEGER PRIMARY KEY, stretch_id INT, rows INT);
    INSERT INTO stretches VALUES (1,'main','done',0,5),(2,'main','done',5,10),(3,'main','leased',10,15);
    INSERT INTO submissions VALUES (1,1,100),(2,1,1200),(3,2,800),(4,3,999);
    INSERT INTO checks VALUES ('d002','bob','typed',1700000000,'{"name": "Smith Jr.", "trade": "Gro.", "cap": "H", "cred": "3½"}'),
      ('d001','bob','1',1700000001.25,NULL),('d001','amy','cant',1700000002.5,NULL),('gone','amy','1',1700000003,NULL);`);
  db.close();
  process.env.ND_DATA = dir;
  ({ handlePages } = await import("./pages"));
});
afterAll(() => rmSync(dir, { recursive: true, force: true }));

describe("auth", () => {
  test("paths that are not ours are left alone", async () => {
    expect(await call("/api/v1/progress")).toBeNull();
    expect(await call("/")).toBeNull();
  });
  test("pages and data need the key; anything else is a 404", async () => {
    for (const p of ["/check", "/check/summary", "/api/v1/check/items", "/api/v1/check/summary", "/api/v1/check/export.csv", "/check/export.csv", "/check/items"]) {
      for (const k of ["", "?k=", "?k=wrong", `?k=${KEY}x`, `?k=${KEY.slice(0, -1)}`]) {
        const r = await call(p + k);
        expect(r?.status).toBe(404);
      }
    }
    expect((await post({ item: "d001", who: "x", answer: "1" }, "wrong"))?.status).toBe(404);
  });
  test("with the key the pages fall through to the app and the data answers", async () => {
    expect(await call(`/check?k=${KEY}`)).toBeNull();
    expect(await call(`/check/summary?k=${KEY}`)).toBeNull();
    expect((await call(`/api/v1/check/items?k=${KEY}`))?.status).toBe(200);
  });
  test("items never carry which reading was kept; answers to lines out of the set are dropped", async () => {
    const d = await (await call(`/api/v1/check/items?k=${KEY}&who=amy`))!.json();
    expect(d.items.map((i: any) => Object.keys(i).sort())).toEqual([["edition", "h", "id", "r1", "r2", "town", "w"], ["edition", "h", "id", "r1", "r2", "town", "w"]]);
    expect(JSON.stringify(d)).not.toContain("kept");
    expect(d.answers).toEqual({ d001: "cant" });
    const b = await (await call(`/check/items?k=${KEY}&who=%20bob%20`))!.json();
    expect(b.corrections).toEqual({ d002: { name: "Smith Jr.", trade: "Gro.", cap: "H", cred: "3½" } });
  });
  test("check images need no key", async () => {
    expect((await call("/check/img/d001.jpg"))?.status).toBe(200);
    expect((await call("/api/v1/img/check/d001.jpg"))?.status).toBe(200);
  });
});

describe("image path safety", () => {
  test("only .jpg files directly inside the folder", async () => {
    const r = await call("/api/v1/img/report/y1.jpg");
    expect(r?.status).toBe(200);
    expect(r?.headers.get("content-type")).toBe("image/jpeg");
    expect(await r!.text()).toBe("report image");
    for (const p of ["/api/v1/img/report/..%2Fsecret.jpg", "/api/v1/img/samples/link.jpg",
      "/api/v1/img/check/notes.txt", "/api/v1/img/check/missing.jpg", "/api/v1/img/check/..%2F..%2Fnd.sqlite3",
      "/api/v1/img/report/%2Fetc%2Fpasswd", "/results/img/..%2Fsecret.jpg", "/api/v1/img/check/%E0%A4%A.jpg"]) {
      const res = await call(p);
      expect(res?.status, p).toBe(404);
    }
    expect(await call("/api/v1/img/other/y1.jpg")).toBeNull();
    // a literal ../ is folded away by URL parsing and lands outside our paths
    expect(await call("/api/v1/img/report/../secret.jpg")).toBeNull();
  });
});

describe("answers", () => {
  test("bad answers are refused", async () => {
    expect((await post("not json"))?.status).toBe(400);
    expect((await post({ item: "d001", who: "  ", answer: "1" }))?.status).toBe(400);
    expect((await post({ item: "d001", who: "zz", answer: "maybe" }))?.status).toBe(400);
    expect((await post({ item: "gone", who: "zz", answer: "1" }))?.status).toBe(400);
    expect((await post({ item: "d001", who: "zz", answer: "typed" }))?.status).toBe(400);
    expect((await post({ item: "d001", who: "zz", answer: "typed", correction: ["a"] }))?.status).toBe(400);
    expect((await call(`/api/v1/check/answer?k=${KEY}`))?.status).toBe(405);
  });
  test("an answer is stored, replaced, and a typed one keeps its trimmed reading", async () => {
    const who = "z".repeat(45);
    expect((await post({ item: "d001", who: ` ${who} `, answer: "2" }))?.status).toBe(200);
    expect((await post({ item: "d001", who, answer: "typed", correction: { name: "  New  ", cap: 3, extra: "x" } }))?.status).toBe(200);
    const db = new Database(join(dir, "nd.sqlite3"), { readonly: true });
    const rows = db.query("SELECT reviewer, answer, correction FROM checks WHERE reviewer LIKE 'zzz%'").all() as any[];
    db.close();
    expect(rows).toEqual([{ reviewer: "z".repeat(40), answer: "typed", correction: '{"name": "New", "trade": "", "cap": "3", "cred": ""}' }]);
    expect((await post({ item: "d001", who, answer: "neither" }))?.status).toBe(200);
    const d = await (await call(`/api/v1/check/items?k=${KEY}&who=${who}`))!.json();
    expect(d.answers).toEqual({ d001: "neither" });
    expect(d.corrections).toEqual({});
    const db2 = new Database(join(dir, "nd.sqlite3"));
    db2.exec("DELETE FROM checks WHERE reviewer LIKE 'zzz%'");
    db2.close();
  });
});

describe("CSV", () => {
  test("columns, quoting, BOM and order as Python's export_csv", async () => {
    const r = await call(`/check/export.csv?k=${KEY}`);
    expect(r?.headers.get("content-type")).toBe("text/csv; charset=utf-8");
    expect(r?.headers.get("content-disposition")).toBe('attachment; filename="dun_check_answers.csv"');
    const body = await r!.text();
    // made by check_page.export_csv on this same fixture
    expect(body).toBe("\ufeff" + [
      "item,edition,town,reviewer,answer,answered_at,reviewer_says,pipeline_kept,reading1_name,reading1_trade,reading1_cap,reading1_cred,reading2_name,reading2_trade,reading2_cap,reading2_cred,typed_name,typed_trade,typed_cap,typed_cred,opus_unaided_verdict,opus_unaided_name,opus_unaided_trade,opus_unaided_cap,opus_unaided_cred,opus_choice_verdict,opus_choice_why",
      "d001,1905-01,IRVINE,amy,cant,1700000002.5,cant,1,Harris & Lunsford,G. S. & Liq,M,,Harris & Lunsford,G. S. & Liq. M,,,,,,,kept,Harris & Lunsford,G. S. & Liq,M,,kept,\"M is capital rating, not trade\"",
      "d001,1905-01,IRVINE,bob,1,1700000001.25,kept,1,Harris & Lunsford,G. S. & Liq,M,,Harris & Lunsford,G. S. & Liq. M,,,,,,,kept,Harris & Lunsford,G. S. & Liq,M,,kept,\"M is capital rating, not trade\"",
      "d002,1910-01,AMES,bob,typed,1700000000.0,neither,2,\"Smith, \"\"Jr\"\"\",Gro.,H,3½,Smith Jr,Gro.,H,3,Smith Jr.,Gro.,H,3½,neither,Smith Jr.,Gro.,H,3½,kept,\"line 2,\nsecond line\"",
      "",
    ].join("\r\n"));
  });
});

describe("summary, report, samples", () => {
  test("summary counts", async () => {
    const d = await (await call(`/api/v1/check/summary?k=${KEY}`))!.json();
    expect(d.graded.n).toBe(2);
    expect(d.graded.cant).toBe(1);
    expect(d.graded.bars.map((b: any) => [b.c, b.pct])).toEqual([[1, "50"], [2, "100"], [1, "50"]]);
    expect(d.reviewers.map((r: any) => r.who)).toEqual(["amy", "bob"]);
    expect(d.csv).toBe(`/api/v1/check/export.csv?k=${KEY}`);
  });
  test("report fills in the counts and the symbols fragment verbatim", async () => {
    const d = await (await call("/api/v1/report"))!.json();
    expect([d.done, d.rows]).toEqual([10, 2000]);
    expect(d.html).toContain("<b>10</b>tasks transcribed");
    expect(d.html).toContain("<b>2,000</b>rows written");
    expect(d.html).toContain("<h3>SYMBOLS $& $1</h3>");
    expect(d.html).toContain('src="/api/v1/img/report/y1910_049.jpg"');
  });
  test("samples carry only what the page shows", async () => {
    const d = await (await call("/api/v1/samples"))!.json();
    expect(d.samples[0].rows).toEqual([["AMES", "", "Firm", "Trade", "H", "3", "flag"]]);
    expect(JSON.stringify(d)).not.toContain("someone");
  });
});
