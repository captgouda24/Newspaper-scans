"""Human check of reader disagreements (/check): one scan line at a time with the two readers' readings in random order;
the visitor says which is right. Files in data/pages/check/: items.json (shown), key.json (not shown: which reading the
pipeline kept and what the two Claude Opus passes said), access_key.txt (the key the links carry), <id>.jpg.
Made by nd/server/tools/make_check_set.py."""
import collections
import html
import json
import re

from . import config

ANSWERS = ("1", "2", "neither", "cant", "typed")
FIELDS = ("name", "trade", "cap", "cred")

CSS = """
:root{--bg:#fbfaf7;--fg:#1f1d1a;--mut:#6a655d;--line:#dcd7cc;--box:#f1eee6;--acc:#8a4b12;--hi:#ffe08a;--sel:#2f6f3e}
@media (prefers-color-scheme:dark){:root{--bg:#17161a;--fg:#ece9e2;--mut:#a39d91;--line:#34323a;--box:#211f25;--acc:#e0a56a;--hi:#6b5310;--sel:#6fc487}}
*{box-sizing:border-box}
body{font:17px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0}
main{max-width:64rem;margin:0 auto;padding:16px 16px 64px}
h1{font-size:1.3rem;margin:0 0 .2em}
.mut{color:var(--mut);font-size:.9rem}
.top{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin:8px 0}
.imgwrap{overflow-x:auto;border:1px solid var(--line);background:#fff;margin:10px 0}
.imgwrap img{display:block;width:100%;min-width:680px;height:auto}
.reads{display:grid;gap:10px}
button{font:inherit;min-height:48px;border-radius:6px;border:1px solid var(--line);background:var(--box);color:var(--fg);
padding:8px 14px;cursor:pointer;text-align:left}
button.r{width:100%;display:grid;grid-template-columns:2.2rem 1fr;gap:6px;align-items:start}
button.r b.k{font-size:1.2rem;color:var(--acc)}
button.sel{outline:3px solid var(--sel)}
.f{display:grid;grid-template-columns:5.2rem 1fr;gap:2px 10px;font-size:1rem}
.f span:nth-child(odd){color:var(--mut);font-size:.85rem;padding-top:2px}
.f mark{background:var(--hi);color:inherit;padding:0 2px;border-radius:2px}
.row{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}
.row button{flex:1 1 9rem;text-align:center}
input{font:inherit;font-size:16px;min-height:44px;padding:6px 10px;border:1px solid var(--line);border-radius:6px;
background:var(--bg);color:var(--fg)}
progress{width:100%;height:10px}
form label{display:grid;grid-template-columns:5.2rem 1fr;gap:10px;align-items:center;margin:6px 0;color:var(--mut);font-size:.9rem}
form input{width:100%}
a{color:var(--acc)}
table{border-collapse:collapse;font-size:.92rem;margin:.6em 0}
th,td{text-align:left;padding:5px 14px 5px 0;border-bottom:1px solid var(--line)}
td.n,th.n{text-align:right}
"""

JS = r"""
const K = new URLSearchParams(location.search).get('k') || '';
let who = '';
try { who = localStorage.getItem('nd-check-who') || ''; } catch (e) {}
let items = [], ans = {}, fixes = {}, i = 0;
const FX = ['name', 'trade', 'cap', 'cred'];
const $ = id => document.getElementById(id);
const esc = s => s.replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
const NAMES = {name: 'Firm', trade: 'Trade', cap: 'Capital', cred: 'Credit'};
function fields(r, o) {
  return '<div class="f">' + Object.keys(NAMES).map(f => {
    const v = esc(r[f]) || '<span class="mut">(blank)</span>';
    return `<span>${NAMES[f]}</span><span>${r[f] !== o[f] ? '<mark>' + v + '</mark>' : v}</span>`;
  }).join('') + '</div>';
}
function show() {
  const it = items[i], a = ans[it.id];
  $('pos').textContent = `${i + 1} of ${items.length}`;
  const done = Object.keys(ans).length;
  $('done').textContent = `${done} answered`; $('bar').max = items.length; $('bar').value = done;
  $('img').src = `/check/img/${it.id}.jpg`; $('img').width = it.w; $('img').height = it.h;
  $('where').textContent = `${it.edition.slice(0, 4)} edition · ${it.town}`;
  $('b1').innerHTML = '<b class="k">1</b>' + fields(it.r1, it.r2);
  $('b2').innerHTML = '<b class="k">2</b>' + fields(it.r2, it.r1);
  for (const [id, v] of [['b1', '1'], ['b2', '2'], ['bn', 'neither'], ['bc', 'cant'], ['bt', 'typed']]) $(id).classList.toggle('sel', a === v);
  const f = fixes[it.id];
  $('mine').textContent = f ? 'Your reading: ' + FX.map(k => f[k] || '(blank)').join(' | ') : '';
  closeFix();
}
function fillFix(n) { const r = items[i]['r' + n]; for (const k of FX) $('fx-' + k).value = r[k]; $('fx-name').focus(); }
function openFix() {
  const it = items[i], f = fixes[it.id];
  if (f) for (const k of FX) $('fx-' + k).value = f[k] || ''; else fillFix(1);
  $('fix').hidden = false; $('fx-name').focus();
}
function closeFix() { $('fix').hidden = true; }
function saveFix(e) {
  e.preventDefault();
  const c = {}; for (const k of FX) c[k] = $('fx-' + k).value.trim();
  answer('typed', c);
}
async function answer(v, correction) {
  const it = items[i];
  const r = await fetch(`/check/answer?k=${encodeURIComponent(K)}`, {method: 'POST', body: JSON.stringify({item: it.id, who, answer: v, correction})});
  if (!r.ok) { $('msg').textContent = 'Could not save that answer. Try again.'; return; }
  $('msg').textContent = ''; ans[it.id] = v;
  if (correction) fixes[it.id] = correction; else delete fixes[it.id];
  if (i < items.length - 1) i++;
  show();
}
function go(d) { i = Math.max(0, Math.min(items.length - 1, i + d)); show(); }
function firstOpen() { const j = items.findIndex(x => !(x.id in ans)); i = j < 0 ? items.length - 1 : j; show(); }
async function start() {
  who = $('who').value.trim();
  if (!who) { $('who').focus(); return; }
  try { localStorage.setItem('nd-check-who', who); } catch (e) {}
  const r = await fetch(`/check/items?k=${encodeURIComponent(K)}&who=${encodeURIComponent(who)}`);
  if (!r.ok) { $('gate-msg').textContent = 'This link does not work. Ask for a new one.'; return; }
  const d = await r.json(); items = d.items; ans = d.answers; fixes = d.corrections || {};
  $('gate').hidden = true; $('work').hidden = false; $('me').textContent = who; firstOpen();
}
document.addEventListener('keydown', e => {
  if ($('work').hidden) return;
  if (e.target.tagName === 'INPUT') { if (e.key === 'Escape') closeFix(); return; }
  if (e.key === '5' || e.key.toLowerCase() === 't') { e.preventDefault(); openFix(); return; }
  const m = {'1': '1', '2': '2', '3': 'neither', 'n': 'neither', '4': 'cant', 'c': 'cant'}[e.key.toLowerCase()];
  if (m) answer(m); else if (e.key === 'ArrowLeft') go(-1); else if (e.key === 'ArrowRight') go(1);
});
window.addEventListener('DOMContentLoaded', () => { $('who').value = who; });
"""


def _dir():
    return config.data_dir() / "pages" / "check"


def access_key() -> str:
    p = _dir() / "access_key.txt"
    return p.read_text().strip() if p.is_file() else ""


def items() -> list:
    p = _dir() / "items.json"
    return json.loads(p.read_text()) if p.is_file() else []


def key() -> dict:
    p = _dir() / "key.json"
    return json.loads(p.read_text()) if p.is_file() else {}


def render() -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Dun readings: which one is right?</title><style>{CSS}</style></head><body><main>
<h1>Which reading matches the print?</h1>
<div id="gate">
<p>Each screen shows one line of a Dun Reference Book scan, marked with a red arrow, and two readings of it. Pick the
one that matches what is printed: firm name, trade, capital letter and credit number. Differences are highlighted.
If neither matches, say so, or type what is printed. Small symbols left of the name do not count.</p>
<p><input id="who" placeholder="Your name or initials" autocomplete="off">
<button onclick="start()" style="text-align:center">Start</button></p>
<p id="gate-msg" class="mut">Your answers are saved as you go; you can stop and come back with the same name.</p>
</div>
<div id="work" hidden>
<div class="top"><span><b id="pos"></b> <span class="mut" id="where"></span></span>
<span class="mut"><span id="done"></span> · <span id="me"></span></span></div>
<progress id="bar" value="0" max="1"></progress>
<div class="imgwrap"><img id="img" alt="Scan line, marked with a red arrow"></div>
<div class="reads"><button class="r" id="b1" onclick="answer('1')"></button>
<button class="r" id="b2" onclick="answer('2')"></button></div>
<div class="row"><button id="bn" onclick="answer('neither')">Neither is right (3)</button>
<button id="bc" onclick="answer('cant')">Cannot tell from the scan (4)</button></div>
<div class="row"><button id="bt" onclick="openFix()">Type the correct reading (5)</button></div>
<form id="fix" hidden onsubmit="saveFix(event)">
<p class="mut">Type what is printed. Leave a field empty if nothing is printed there. Start from:
<a href="#" onclick="fillFix(1);return false">reading 1</a> · <a href="#" onclick="fillFix(2);return false">reading 2</a></p>
<label>Firm <input id="fx-name" autocomplete="off"></label>
<label>Trade <input id="fx-trade" autocomplete="off"></label>
<label>Capital <input id="fx-cap" autocomplete="off" size="6"></label>
<label>Credit <input id="fx-cred" autocomplete="off" size="6"></label>
<div class="row"><button type="submit">Save and continue</button><button type="button" onclick="closeFix()">Cancel</button></div>
</form>
<p class="mut" id="mine"></p>
<div class="row"><button onclick="go(-1)">← Back</button><button onclick="firstOpen()">First unanswered</button>
<button onclick="go(1)">Skip →</button></div>
<p class="mut" id="msg"></p>
<p class="mut">Keys: 1, 2, 3 (neither), 4 (cannot tell), 5 (type the correct reading), arrows to move.</p>
</div>
<script>{JS}</script></main></body></html>"""


SUMMARY_CSS = """
.lead{font-size:1.05rem;max-width:44rem}
.bars{margin:18px 0 8px;max-width:50rem}
.bar{display:grid;grid-template-columns:15rem 1fr 10rem;grid-template-areas:"lab track val";gap:4px 14px;align-items:center;margin:14px 0}
.bar .lab{grid-area:lab;font-weight:600}.bar .lab small{display:block;font-weight:400;color:var(--mut);font-size:.88rem}
.bar .track{grid-area:track;height:22px;background:var(--box);border-radius:4px;overflow:hidden}
.bar .fill{height:100%;background:var(--acc);border-radius:0 4px 4px 0}
.bar .val{grid-area:val;font-variant-numeric:tabular-nums;white-space:nowrap}.bar .val b{font-size:1.5rem}
.bar .val span{color:var(--mut);font-size:.9rem;margin-left:6px}
h2{font-size:1.05rem;margin:1.8em 0 .2em}
details{margin:.8em 0;border-top:1px solid var(--line);padding-top:.6em}summary{cursor:pointer;padding:10px 0;color:var(--acc)}
.btn{display:inline-block;padding:12px 18px;border:1px solid var(--line);border-radius:8px;text-decoration:none;background:var(--box)}
@media (max-width:640px){.bar{grid-template-columns:1fr auto;grid-template-areas:"lab val" "track track";align-items:end;margin:20px 0}}
"""


def summary(rows: list) -> str:
    """rows: (item, reviewer, answer, correction). The headline is how often the pipeline and each Opus pass picked what
    the reviewers say is right; the counts behind it are folded away below."""
    e = html.escape
    k = key()
    by = collections.defaultdict(dict)
    typed = collections.defaultdict(dict)
    for item, who, a, corr in rows:
        if item not in k:
            continue
        by[who][item] = a
        if a == "typed" and corr:
            typed[who][item] = json.loads(corr)

    def table(title, head, lines):
        return ((f"<h3>{e(title)}</h3>" if title else "") + "<table><tr>"
                + "".join(f"<th{' class=n' if j else ''}>{e(h)}</th>" for j, h in enumerate(head))
                + "</tr>" + "".join("<tr>" + "".join(f"<td{' class=n' if j else ''}>{e(str(c))}</td>" for j, c in enumerate(r))
                                    + "</tr>" for r in lines) + "</table>")

    # every graded line a reviewer could decide: (item, verdict) with verdict "1", "2" or "neither"
    graded = [(i, "neither" if a == "typed" else a) for d in by.values() for i, a in d.items()]
    cant = sum(1 for _, a in graded if a == "cant")
    dec = [(i, a) for i, a in graded if a != "cant"]
    who_right = {"Pipeline": lambda i, a: a == str(k[i]["kept"]),
                 "Opus, reading unaided": lambda i, a: k[i].get("opus_blind_match") == a,
                 "Opus, choosing between the two": lambda i, a: k[i].get("opus_choice") == a}
    notes = {"Pipeline": "the reading it keeps", "Opus, reading unaided": "sees only the scan",
             "Opus, choosing between the two": "sees the scan and both readings"}
    out = []
    if dec:
        n = len(dec)
        out.append(f"<p class=lead>How often each one agrees with the people who graded the lines. {n} graded lines so far, "
                   f"from {len(by)} reviewer{'s' if len(by) != 1 else ''}"
                   + (f"; {cant} more were left as \"cannot tell\"" if cant else "") + ".</p><div class=bars>")
        score = {}
        for name, f in who_right.items():
            c = sum(1 for i, a in dec if f(i, a)); score[name] = c
            out.append(f"<div class=bar><div class=lab>{e(name)}<small>{e(notes[name])}</small></div><div class=track title=\"{c} of {n}\">"
                       f"<div class=fill style=\"width:{100 * c / n:.1f}%\"></div></div>"
                       f"<div class=val><b>{100 * c / n:.0f}%</b><span>{c} of {n}</span></div></div>")
        gap = score["Opus, reading unaided"] - score["Pipeline"]
        out.append("</div><p class=mut>These are only lines where the pipeline's two readers disagree, about 4% of a book: the "
                   "hard ones. " + (f"Opus is ahead by {gap} line{'s' if gap != 1 else ''} of {n}." if gap > 0 else
                                    f"The pipeline is ahead by {-gap} of {n}." if gap < 0 else "The two are level.")
                   + (" Too few lines to read much into small gaps." if n < 150 else "") + "</p>")
        kinds = [("A picking rule settles it", [(i, a) for i, a in dec if k[i].get("rule")]),
                 ("The more confident reader is kept", [(i, a) for i, a in dec if not k[i].get("rule")])]
        if any("rule" in v for v in k.values()):
            out.append("<h2>By how the pipeline picked</h2>" + table("", ["", "Lines graded"] + list(who_right), [
                [t, len(d)] + [f"{sum(1 for i, a in d if f(i, a))} of {len(d)}" if d else "" for f in who_right.values()]
                for t, d in kinds]))
        wrong = [(i, a) for i, a in dec if not who_right["Pipeline"](i, a)]
        if wrong:
            oth = sum(1 for i, a in wrong if a in ("1", "2"))
            fix = sum(1 for i, a in wrong if who_right["Opus, reading unaided"](i, a))
            out.append(f"<h2>Where the pipeline was wrong ({len(wrong)} lines)</h2><p>On {oth} the right reading was the one it set "
                       f"aside; on {len(wrong) - oth} neither reading was right. Opus reading unaided got {fix} of these "
                       f"{len(wrong)} right.</p>")
    else:
        out.append("<p class=lead>No lines graded yet.</p>")

    n = len(k)
    kept = lambda v, a: "kept" if a == str(v["kept"]) else ("other" if a in ("1", "2") else a)
    kb = collections.Counter(kept(v, v.get("opus_blind_match", "?")) for v in k.values())
    kc = collections.Counter(kept(v, v.get("opus_choice", "?")) for v in k.values())
    lab = [("kept", "the reading the pipeline kept"), ("other", "the reading it set aside"), ("neither", "neither"),
           ("cant", "cannot tell")]
    nm = lambda r: tuple(re.sub(r"[^a-z0-9½+]", "", str(r.get(f, "")).lower()) for f in FIELDS)
    both = sum(1 for v in k.values() if v.get("opus_blind_match") == v.get("opus_choice"))
    det = [f"<p>{len(items())} lines where the two readers disagree, drawn at random from the 1905 and 1910 run.</p>"]
    if any("kept_before_rules" in v for v in k.values()):
        det.append(f"<p>\"Kept\" is the reading the pipeline keeps now. Picking rules added after the set was drawn settle "
                   f"{sum(1 for v in k.values() if v.get('rule'))} of these lines and changed the kept reading on "
                   f"{sum(1 for v in k.values() if v.get('kept_before_rules', v['kept']) != v['kept'])}.</p>")
    det.append(table("", ["Opus says the right reading is", "Reading the line unaided", "Choosing between the two"],
                     [(t, kb.get(c, 0), kc.get(c, 0)) for c, t in lab]))
    det.append(f"<p>The two Opus passes give the same verdict on {both} of {n} lines.</p>")
    out.append("<details><summary>Opus against the pipeline on all " + str(n) + " lines, without a person</summary>" + "".join(det) + "</details>")
    for who, a in sorted(by.items()):
        d = [(i, 'neither' if x == 'typed' else x) for i, x in a.items()]
        hk = collections.Counter(kept(k[i], x) for i, x in d)
        tw = typed.get(who, {})
        tb = sum(1 for i, c in tw.items() if k[i].get('opus_blind') and nm(c) == nm(k[i]['opus_blind']))
        out.append(f"<details><summary>Reviewer: {e(who)} ({len(d)} lines answered)</summary>" + table("", ["", "Lines"],
                   [(f"Right reading is {t}", hk.get(c, 0)) for c, t in lab]
                   + [("Lines where the reviewer typed the reading", len(tw)),
                      ("... of which Opus reading unaided wrote the same", tb)]) + "</details>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Dun readings check: results</title><style>{CSS}{SUMMARY_CSS}</style></head><body><main>
<h1>Pipeline against Opus on disputed lines</h1>
{"".join(out)}
<p><a class=btn href="/check/export.csv?k={e(access_key() or "")}" download>Download all answers as CSV</a></p></main></body></html>"""


def export_csv(rows: list) -> str:
    """rows: (item, reviewer, answer, correction, at). One line per answer, with both readings, what the pipeline kept and
    the two Opus passes, so the scoring can be redone elsewhere."""
    import csv
    import io
    k = key()
    it = {i["id"]: i for i in items()}
    head = (["item", "edition", "town", "reviewer", "answer", "answered_at", "reviewer_says", "pipeline_kept"]
            + [f"reading1_{f}" for f in FIELDS] + [f"reading2_{f}" for f in FIELDS] + [f"typed_{f}" for f in FIELDS]
            + ["opus_unaided_verdict"] + [f"opus_unaided_{f}" for f in FIELDS] + ["opus_choice_verdict", "opus_choice_why"])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    side = lambda v, a: "kept" if a == str(v.get("kept")) else ("other" if a in ("1", "2") else a)
    for item, who, a, corr, at in sorted(rows, key=lambda r: (r[1], r[0])):
        if item not in it:
            continue
        i, v = it[item], k.get(item, {})
        c = json.loads(corr) if corr else {}
        ob = v.get("opus_blind") or {}
        w.writerow([item, i.get("edition", ""), i.get("town", ""), who, a, at or "", side(v, "neither" if a == "typed" else a),
                    v.get("kept", "")] + [i["r1"].get(f, "") for f in FIELDS] + [i["r2"].get(f, "") for f in FIELDS]
                   + [c.get(f, "") for f in FIELDS] + [side(v, v.get("opus_blind_match", ""))] + [ob.get(f, "") for f in FIELDS]
                   + [side(v, v.get("opus_choice", "")), v.get("opus_choice_why", "")])
    return "\ufeff" + buf.getvalue()
