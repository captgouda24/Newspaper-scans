// The /admin page: one server-rendered HTML page, no scripts (admin_page.py). Worker names are shown: it sits behind
// the admin token.
import type { Database } from "bun:sqlite";
import { all, get, type Row } from "./db";
import { escapeHtml as e, pyQuote } from "./py";

const CSS = `
:root{--bg:#fff;--fg:#1d1d1f;--mut:#666;--line:#ddd;--bar:#2e7d32;--barbg:#e6e6e6;--warn:#b3261e}
@media (prefers-color-scheme: dark){:root{--bg:#121212;--fg:#eee;--mut:#aaa;--line:#333;--bar:#66bb6a;--barbg:#2a2a2a;--warn:#ef9a9a}}
body{font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:72em;padding:8px 16px 40px;background:var(--bg);color:var(--fg)}
h1{font-size:1.3em;margin:.6em 0} h2{font-size:1.1em;margin:1.4em 0 .4em}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(6.5em,1fr));gap:8px}
.tile{border:1px solid var(--line);border-radius:8px;padding:6px 10px}.tile b{display:block;font-size:1.3em}
.tile span{color:var(--mut);font-size:14px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:14px}
.dl{display:inline-flex;align-items:center;min-height:44px;margin-top:12px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--mut);font-weight:600} td.n{text-align:right;font-variant-numeric:tabular-nums}
.bar{background:var(--barbg);border-radius:4px;height:10px;min-width:80px}
.bar i{display:block;height:100%;background:var(--bar);border-radius:4px}
details{border:1px solid var(--line);border-radius:8px;margin:6px 0;padding:4px 10px}
summary{cursor:pointer;padding:10px 0;min-height:24px}
.mut{color:var(--mut)} .warn{color:var(--warn)}
button{font:inherit;min-height:44px;padding:0 14px;border-radius:8px;border:1px solid var(--line);background:var(--barbg);color:var(--fg)}
a{color:inherit}
`;

const fmtInt = (n: number) => String(Math.trunc(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");   // f"{n:,}"
const s = (v: unknown) => (v === null || v === undefined ? "None" : String(v));                // str() / f"{v}"

function dur(d: number) {
  d = Math.trunc(d);
  return d < 90 ? `${d}s` : d < 5400 ? `${Math.floor(d / 60)}m` : d < 172800 ? `${Math.floor(d / 3600)}h` : `${Math.floor(d / 86400)}d`;
}
function ago(t: number | null) {
  if (!t) return "never";
  const d = Math.trunc(Date.now() / 1000 - t);
  return d < 0 ? `in ${dur(-d)}` : `${dur(d)} ago`;
}
const bar = (done: number, total: number) => `<div class="bar"><i style="width:${(total ? (100 * done) / total : 0).toFixed(1)}%"></i></div>`;

function table(head: string[], rows: unknown[][], num: number[] = []) {
  const h = head.map((x) => `<th>${e(x)}</th>`).join("");
  let body = rows.map((r) => "<tr>" + r.map((c, i) => (num.includes(i) ? `<td class="n">${s(c)}</td>` : `<td>${s(c)}</td>`)).join("") + "</tr>").join("");
  if (!rows.length) body = `<tr><td colspan="${head.length}" class="mut">none</td></tr>`;
  return `<div class="scroll"><table><thead><tr>${h}</tr></thead><tbody>${body}</tbody></table></div>`;
}

export function renderAdmin(con: Database, key: string): string {
  const t = Date.now() / 1000;
  const tot = get(con, "SELECT COUNT(*) chains, SUM(n_tasks) tasks, SUM(next_index) done, SUM(next_index >= n_tasks) chains_done FROM chains")!;
  const st: Record<string, number> = {};
  for (const r of con.query("SELECT CASE WHEN status='leased' AND lease_until < ? THEN 'expired' ELSE status END, COUNT(*) FROM stretches GROUP BY 1")
    .values(t) as [string, number][]) st[r[0]] = r[1];
  const rowsTotal = (con.query("SELECT COALESCE(SUM(sub.rows),0) FROM submissions sub JOIN stretches s ON s.id=sub.stretch_id WHERE s.kind='main'")
    .values() as [number][])[0][0];
  const tiles: [string, unknown][] = [
    ["tasks done", `${fmtInt(tot.done || 0)} / ${fmtInt(tot.tasks || 0)}`],
    ["chains done", `${fmtInt(tot.chains_done || 0)} / ${fmtInt(tot.chains)}`],
    ["rows", fmtInt(rowsTotal)], ["out now", st.leased ?? 0],
    ["queued", (st.queued ?? 0) + (st.expired ?? 0)], ["parked", st.parked ?? 0],
  ];
  const out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>" +
    `<meta name='viewport' content='width=device-width, initial-scale=1'><title>nd admin</title>` +
    `<style>${CSS}</style></head><body><h1>nd coordinator</h1><div class='tiles'>`];
  for (const [k, v] of tiles) out.push(`<div class='tile'><b>${s(v)}</b><span>${e(k)}</span></div>`);
  out.push("</div>");

  // Parked first: it is what needs the admin.
  const parked = all(con, "SELECT s.*, c.loc_id, c.state_hint FROM stretches s JOIN chains c ON c.id=s.chain_id WHERE s.status='parked' ORDER BY s.id");
  const kq = pyQuote(key);
  out.push(`<h2>Parked stretches (${parked.length})</h2>`);
  out.push(table(["stretch", "chain", "tasks", "failures", "last error", ""], parked.map((p) => [
    p.id, e(`${p.loc_id} ${p.state_hint || ""}`), `${p.start_idx + 1}-${p.end_idx}`, p.failures, e([...(p.last_error || "")].slice(0, 120).join("")),
    `<form method='post' action='/admin/requeue/${p.id}?key=${kq}'><button>Requeue</button></form>`])));

  // Workers
  const ws = all(con, `SELECT w.*, (SELECT COUNT(*) FROM task_results tr JOIN submissions s ON s.id=tr.submission_id
                          WHERE s.worker_id=w.id) tasks,
                        (SELECT COALESCE(SUM(rows),0) FROM submissions WHERE worker_id=w.id) rows,
                        (SELECT COALESCE(SUM(hard_errors),0) FROM submissions WHERE worker_id=w.id) hard,
                        (SELECT COUNT(*) FROM events WHERE worker_id=w.id AND kind IN ('fail','parked')) fails,
                        (SELECT id FROM stretches WHERE worker_id=w.id AND status='leased') holding
                      FROM workers w ORDER BY w.revoked_at IS NOT NULL, w.last_seen DESC`);
  out.push(`<h2>Workers (${ws.length})</h2>`);
  out.push(table(["name", "last seen", "tasks", "rows", "hard errors", "fails", "holding", "gpu", "version"], ws.map((w) => [
    e(w.name) + (w.revoked_at ? " <span class='warn'>revoked</span>" : ""), ago(w.last_seen), w.tasks, fmtInt(w.rows), w.hard, w.fails,
    w.holding || "", e(`${w.gpu || ""} ${w.vram_gb ? String(Math.trunc(w.vram_gb)) + " GB" : ""}`), e(w.version || "")]), [2, 3, 4, 5]));

  // Leases
  const ls = all(con, "SELECT s.*, c.loc_id, c.state_hint, w.name FROM stretches s JOIN chains c ON c.id=s.chain_id " +
                      "LEFT JOIN workers w ON w.id=s.worker_id WHERE s.status='leased' ORDER BY s.claimed_at");
  out.push(`<h2>Out now (${ls.length})</h2>`);
  out.push(table(["stretch", "kind", "chain", "worker", "progress", "lease", "note"], ls.map((x) => [
    x.id, x.kind, e(`${x.loc_id} ${x.state_hint || ""}`), e(x.name || ""), `${x.tasks_done}/${x.end_idx - x.start_idx}`,
    x.lease_until < t ? "<span class='warn'>expired</span>" : `ends ${ago(x.lease_until)}`, e([...(x.note || "")].slice(0, 80).join(""))])));

  // Verification
  const vs = all(con, `SELECT v.id, v.verify_of, v.status, sub.agreement, w2.name verifier, w1.name original
                        FROM stretches v
                        LEFT JOIN submissions sub ON sub.id=(SELECT MAX(id) FROM submissions WHERE stretch_id=v.id)
                        LEFT JOIN workers w2 ON w2.id=sub.worker_id
                        LEFT JOIN workers w1 ON w1.id=v.exclude_worker
                        WHERE v.kind='verify' ORDER BY v.id DESC LIMIT 200`);
  const agr = vs.map((v) => v.agreement).filter((a) => a !== null) as number[];
  const mean = agr.length ? `, mean agreement ${((100 * agr.reduce((a, b) => a + b, 0)) / agr.length).toFixed(1)}%` : "";
  out.push(`<h2>Verification (${vs.length}${mean})</h2>`);
  out.push(table(["stretch", "of", "original", "verifier", "status", "rows agreeing"], vs.map((v) => [
    v.id, v.verify_of, e(v.original || ""), e(v.verifier || ""), v.status, v.agreement !== null ? `${(100 * v.agreement).toFixed(1)}%` : ""]), [5]));

  // Progress per edition and chain
  out.push("<h2>Progress</h2>");
  const leased = new Map<number, Row>();
  for (const r of all(con, "SELECT s.chain_id, w.name FROM stretches s LEFT JOIN workers w ON w.id=s.worker_id WHERE s.kind='main' AND s.status='leased'"))
    leased.set(r.chain_id, r);
  const parkedChains = new Set(all(con, "SELECT chain_id FROM stretches WHERE kind='main' AND status='parked'").map((r) => r.chain_id));
  for (const ed of all(con, "SELECT edition_date, COUNT(*) n, SUM(n_tasks) tasks, SUM(next_index) done, " +
                            "SUM(next_index>=n_tasks) cdone FROM chains GROUP BY edition_date ORDER BY edition_date")) {
    const chains = all(con, "SELECT * FROM chains WHERE edition_date=? ORDER BY loc_id, id", ed.edition_date);
    const rows = chains.map((c) => {
      const state = c.next_index >= c.n_tasks ? "done" : parkedChains.has(c.id) ? "<span class='warn'>parked</span>"
        : leased.has(c.id) ? "out: " + e(leased.get(c.id)!.name || "") : "waiting";
      return [e(c.loc_id), e(c.state_hint || ""), `${c.next_index}/${c.n_tasks}`, bar(c.next_index, c.n_tasks), state];
    });
    out.push(`<details><summary><b>${e(ed.edition_date)}</b> &nbsp; tasks ${s(ed.done)}/${s(ed.tasks)}, ` +
             `chains ${s(ed.cdone)}/${s(ed.n)} ${bar(ed.done, ed.tasks)}</summary>`);
    out.push(table(["volume", "state", "tasks", "", "status"], rows, [2]));
    out.push("</details>");
  }
  out.push(`<p><a class='dl' href='/admin/export.zip?key=${kq}'>Download accepted results (zip)</a></p>`);
  out.push("</body></html>");
  return out.join("");
}
