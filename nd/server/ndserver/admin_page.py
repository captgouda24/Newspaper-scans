"""The /admin page: one server-rendered HTML page, no scripts."""
import time
from html import escape
from urllib.parse import quote

from . import db

CSS = """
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
"""


def _ago(t):
    if not t:
        return "never"
    d = int(time.time() - t)
    if d < 0:
        return f"in {_dur(-d)}"
    return f"{_dur(d)} ago"


def _dur(d):
    d = int(d)
    return f"{d}s" if d < 90 else f"{d // 60}m" if d < 5400 else f"{d // 3600}h" if d < 172800 else f"{d // 86400}d"


def _bar(done, total):
    pct = 100 * done / total if total else 0
    return f'<div class="bar"><i style="width:{pct:.1f}%"></i></div>'


def _table(head, rows, num=()):
    h = "".join(f"<th>{escape(x)}</th>" for x in head)
    body = "".join("<tr>" + "".join(f'<td class="n">{c}</td>' if i in num else f"<td>{c}</td>"
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    if not rows:
        body = f'<tr><td colspan="{len(head)}" class="mut">none</td></tr>'
    return f'<div class="scroll"><table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


def render_admin(con, key: str) -> str:
    e = escape
    t = time.time()
    tot = con.execute("SELECT COUNT(*) chains, SUM(n_tasks) tasks, SUM(next_index) done, "
                      "SUM(next_index >= n_tasks) chains_done FROM chains").fetchone()
    st = dict(con.execute("SELECT CASE WHEN status='leased' AND lease_until < ? THEN 'expired' ELSE status END, "
                          "COUNT(*) FROM stretches GROUP BY 1", (t,)).fetchall())
    rows_total = con.execute("SELECT COALESCE(SUM(sub.rows),0) FROM submissions sub JOIN stretches s "
                             "ON s.id=sub.stretch_id WHERE s.kind='main'").fetchone()[0]
    tiles = [("tasks done", f"{tot['done'] or 0:,} / {tot['tasks'] or 0:,}"),
             ("chains done", f"{tot['chains_done'] or 0:,} / {tot['chains']:,}"),
             ("rows", f"{rows_total:,}"), ("out now", st.get("leased", 0)),
             ("queued", st.get("queued", 0) + st.get("expired", 0)), ("parked", st.get("parked", 0))]
    out = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
           f"<meta name='viewport' content='width=device-width, initial-scale=1'><title>nd admin</title>"
           f"<style>{CSS}</style></head><body><h1>nd coordinator</h1><div class='tiles'>"]
    out += [f"<div class='tile'><b>{v}</b><span>{e(k)}</span></div>" for k, v in tiles]
    out.append("</div>")

    # Parked first: it is what needs the admin.
    parked = con.execute("SELECT s.*, c.loc_id, c.state_hint FROM stretches s JOIN chains c ON c.id=s.chain_id "
                         "WHERE s.status='parked' ORDER BY s.id").fetchall()
    kq = quote(key, safe="")
    out.append(f"<h2>Parked stretches ({len(parked)})</h2>")
    out.append(_table(["stretch", "chain", "tasks", "failures", "last error", ""], [
        (p["id"], e(f"{p['loc_id']} {p['state_hint'] or ''}"), f"{p['start_idx'] + 1}-{p['end_idx']}",
         p["failures"], e((p["last_error"] or "")[:120]),
         f"<form method='post' action='/admin/requeue/{p['id']}?key={kq}'><button>Requeue</button></form>")
        for p in parked]))

    # Workers
    ws = con.execute("""SELECT w.*, (SELECT COUNT(*) FROM task_results tr JOIN submissions s ON s.id=tr.submission_id
                          WHERE s.worker_id=w.id) tasks,
                        (SELECT COALESCE(SUM(rows),0) FROM submissions WHERE worker_id=w.id) rows,
                        (SELECT COALESCE(SUM(hard_errors),0) FROM submissions WHERE worker_id=w.id) hard,
                        (SELECT COUNT(*) FROM events WHERE worker_id=w.id AND kind IN ('fail','parked')) fails,
                        (SELECT id FROM stretches WHERE worker_id=w.id AND status='leased') holding
                      FROM workers w ORDER BY w.revoked_at IS NOT NULL, w.last_seen DESC""").fetchall()
    out.append(f"<h2>Workers ({len(ws)})</h2>")
    out.append(_table(["name", "last seen", "tasks", "rows", "hard errors", "fails", "holding", "gpu", "version"], [
        (e(w["name"]) + (" <span class='warn'>revoked</span>" if w["revoked_at"] else ""), _ago(w["last_seen"]),
         w["tasks"], f"{w['rows']:,}", w["hard"], w["fails"], w["holding"] or "",
         e(f"{w['gpu'] or ''} {str(int(w['vram_gb'])) + ' GB' if w['vram_gb'] else ''}"), e(w["version"] or ""))
        for w in ws], num=(2, 3, 4, 5)))

    # Leases
    ls = con.execute("SELECT s.*, c.loc_id, c.state_hint, w.name FROM stretches s JOIN chains c ON c.id=s.chain_id "
                     "LEFT JOIN workers w ON w.id=s.worker_id WHERE s.status='leased' ORDER BY s.claimed_at").fetchall()
    out.append(f"<h2>Out now ({len(ls)})</h2>")
    out.append(_table(["stretch", "kind", "chain", "worker", "progress", "lease", "note"], [
        (s["id"], s["kind"], e(f"{s['loc_id']} {s['state_hint'] or ''}"), e(s["name"] or ""),
         f"{s['tasks_done']}/{s['end_idx'] - s['start_idx']}",
         ("<span class='warn'>expired</span>" if s["lease_until"] < t else f"ends {_ago(s['lease_until'])}"),
         e((s["note"] or "")[:80])) for s in ls]))

    # Verification
    vs = con.execute("""SELECT v.id, v.verify_of, v.status, sub.agreement, w2.name verifier, w1.name original
                        FROM stretches v
                        LEFT JOIN submissions sub ON sub.id=(SELECT MAX(id) FROM submissions WHERE stretch_id=v.id)
                        LEFT JOIN workers w2 ON w2.id=sub.worker_id
                        LEFT JOIN workers w1 ON w1.id=v.exclude_worker
                        WHERE v.kind='verify' ORDER BY v.id DESC LIMIT 200""").fetchall()
    agr = [v["agreement"] for v in vs if v["agreement"] is not None]
    mean = f", mean agreement {100 * sum(agr) / len(agr):.1f}%" if agr else ""
    out.append(f"<h2>Verification ({len(vs)}{mean})</h2>")
    out.append(_table(["stretch", "of", "original", "verifier", "status", "rows agreeing"], [
        (v["id"], v["verify_of"], e(v["original"] or ""), e(v["verifier"] or ""), v["status"],
         f"{100 * v['agreement']:.1f}%" if v["agreement"] is not None else "")
        for v in vs], num=(5,)))

    # Progress per edition and chain
    out.append("<h2>Progress</h2>")
    leased = {r["chain_id"]: r for r in con.execute(
        "SELECT s.chain_id, w.name FROM stretches s LEFT JOIN workers w ON w.id=s.worker_id "
        "WHERE s.kind='main' AND s.status='leased'")}
    parked_chains = {r[0] for r in con.execute("SELECT chain_id FROM stretches WHERE kind='main' AND status='parked'")}
    for ed in con.execute("SELECT edition_date, COUNT(*) n, SUM(n_tasks) tasks, SUM(next_index) done, "
                          "SUM(next_index>=n_tasks) cdone FROM chains GROUP BY edition_date ORDER BY edition_date"):
        chains = con.execute("SELECT * FROM chains WHERE edition_date=? ORDER BY loc_id, id",
                             (ed["edition_date"],)).fetchall()
        rows = []
        for c in chains:
            if c["next_index"] >= c["n_tasks"]:
                state = "done"
            elif c["id"] in parked_chains:
                state = "<span class='warn'>parked</span>"
            elif c["id"] in leased:
                state = "out: " + e(leased[c["id"]]["name"] or "")
            else:
                state = "waiting"
            rows.append((e(c["loc_id"]), e(c["state_hint"] or ""), f"{c['next_index']}/{c['n_tasks']}",
                         _bar(c["next_index"], c["n_tasks"]), state))
        out.append(f"<details><summary><b>{e(ed['edition_date'])}</b> &nbsp; tasks {ed['done']}/{ed['tasks']}, "
                   f"chains {ed['cdone']}/{ed['n']} {_bar(ed['done'], ed['tasks'])}</summary>")
        out.append(_table(["volume", "state", "tasks", "", "status"], rows, num=(2,)))
        out.append("</details>")
    out.append(f"<p><a class='dl' href='/admin/export.zip?key={kq}'>Download accepted results (zip)</a></p>")
    out.append("</body></html>")
    return "".join(out)
