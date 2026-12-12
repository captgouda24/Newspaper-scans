"""Public results page (/results): random scan strips next to the rows the pipeline wrote for them, for spot checks.
The samples (data/pages/samples.json and data/pages/samples/*.jpg) are made on the host; nothing here names a worker."""
import html
import json

from . import config

CSS = """
:root{--bg:#fbfaf7;--fg:#1f1d1a;--mut:#6a655d;--line:#dcd7cc;--flag:#fff1c9}
@media (prefers-color-scheme:dark){:root{--bg:#17161a;--fg:#ece9e2;--mut:#a39d91;--line:#34323a;--flag:#4a3d12}}
*{box-sizing:border-box}
body{font:16px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0}
main{max-width:72rem;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.5rem;margin:0 0 .3em}
h2{font-size:1rem;margin:0 0 .6em;font-weight:600}
.mut{color:var(--mut)}
section{display:grid;grid-template-columns:minmax(0,26rem) minmax(0,1fr);gap:20px;align-items:start;
border-top:1px solid var(--line);padding:22px 0}
section h2{grid-column:1/-1}
img{width:100%;height:auto;display:block;border:1px solid var(--line);background:#fff}
.scroll{overflow-x:auto}
table{border-collapse:collapse;font-size:.875rem;line-height:1.3;width:100%}
th,td{text-align:left;padding:3px 8px 3px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600}
tr.town td{font-weight:700;padding-top:10px}
tr.flag{background:var(--flag)}
@media (max-width:760px){section{grid-template-columns:1fr}}
"""


def samples() -> list:
    p = config.data_dir() / "pages" / "samples.json"
    return json.loads(p.read_text()) if p.is_file() else []


def render(done: int, rows: int) -> str:
    e = html.escape
    out = []
    for s in samples():
        body, town = "", None
        for t, sym, firm, trade, cap, cred, flag in s["rows"]:
            if t != town:
                town = t
                body += f'<tr class="town"><td colspan="5">{e(t)}</td></tr>'
            body += (f'<tr{" class=flag" if flag else ""}><td>{e(sym)}</td><td>{e(firm)}</td><td>{e(trade)}</td>'
                     f'<td>{e(cap)}</td><td>{e(cred)}</td></tr>')
        out.append(
            f'<section><h2>{e(s["edition"][:4])}, {e(s["state"].title())} <span class="mut">· scan {s["image"]}, '
            f'{"left" if s["side"] == "L" else "right"} page, column {s["column"]}, part {s["segment"]}</span></h2>'
            f'<a href="/results/img/{e(s["img"])}"><img loading="lazy" width="{s["w"]}" height="{s["h"]}" '
            f'src="/results/img/{e(s["img"])}" alt="Scan strip"></a>'
            f'<div class="scroll"><table><tr><th></th><th>Firm</th><th>Trade</th><th>Capital</th><th>Credit</th></tr>'
            f'{body}</table></div></section>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Dun Reference Books: results so far</title><style>{CSS}</style></head><body><main>
<h1>Dun Reference Books, read by small local models</h1>
<p>Here are the results so far: {done:,} tasks, {rows:,} rows, from the 1905 and 1910 editions. Below are {len(out)}
strips picked at random, each with the rows the pipeline wrote for it. Feel free to spot check them.</p>
<p class="mut">Unreviewed first readings. Highlighted rows are ones the pipeline's own checks flagged.</p>
{"".join(out)}
</main></body></html>"""
