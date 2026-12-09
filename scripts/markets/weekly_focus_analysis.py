"""Weekly thickening of the five focus states (notes/weekly_thickening.md): per state, paper-decades open / pending /
empty, issues done, local-report yield, monthly issues left, weekly-fill issues left, and days of reading capacity.
Read-only. Inputs (all copies, in DIR): ca_titles.json; wt/tasks/sources/index_markets_local.tsv.gz after
`scope_order.py --weekly`; issue_stats.tsv (tid, has_local, local_rows, local_places: one line per finished issue,
from results/market_local/*/issue.json on queue-state); claims.txt (open claim ids).
An era counts as open if a finished issue of it has a local report or data/markets/rescreen/reopen.json lists it
(an approximation of queue.py era_status); pending if a screen sample issue is unread; else empty.

  python3 scripts/markets/weekly_focus_analysis.py DIR ISSUES_PER_DAY ISSUES_PER_DAY_LOW OUT.tsv
"""
import gzip, json, collections, sys
S = sys.argv[1]; RATE = float(sys.argv[2]); RATE_LOW = float(sys.argv[3])
FIVE = ["Kansas", "Nebraska", "Iowa", "Ohio", "Michigan"]
titles = json.load(open(f"{S}/ca_titles.json")); st = lambda l: (titles.get(l) or {}).get("state")
stats = {}
for l in open(f"{S}/issue_stats.tsv").readlines()[1:]:
    t, h, n, pl = l.rstrip("\n").split("\t"); stats[t] = (int(h), int(n), pl)
reopen = json.load(open(str(__import__("pathlib").Path(__file__).resolve().parents[2] / "data/markets/rescreen/reopen.json")))
claims = set(open(f"{S}/claims.txt").read().split())
era_of = lambda t: f"{t.split('_')[1]}:{int(t.split('_')[2][:4]) // 10 * 10}"
open_e = {era_of(t) for t, v in stats.items() if v[0]} | set(reopen)
rows = []
with gzip.open(f"{S}/wt/tasks/sources/index_markets_local.tsv.gz", "rt") as fh:
    hdr = fh.readline().rstrip("\n").split("\t")
    for line in fh:
        r = dict(zip(hdr, line.rstrip("\n").split("\t")))
        if st(r["lccn"]) in FIVE:
            rows.append(r)
sample_unread = collections.defaultdict(int)
tid = lambda r: f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
for r in rows:
    if r["screen"] == "1" and tid(r) not in stats:
        sample_unread[r["era"].removeprefix("m:")] += 1
C = collections.defaultdict(collections.Counter); E = collections.defaultdict(lambda: collections.defaultdict(set))
for r in rows:
    s, t, e = st(r["lccn"]), tid(r), r["era"].removeprefix("m:")
    status = "open" if e in open_e else ("pending" if sample_unread[e] else "empty")
    E[s][status].add(e); E[s]["places"].add((titles.get(r["lccn"]) or {}).get("city"))
    done = t in stats
    monthly = r["screen"] == "1" or r.get("month_rank") == "0"
    fill = r.get("layer") in ("4", "5")
    C[s]["issues"] += 1
    if done:
        C[s]["done"] += 1; C[s]["local"] += stats[t][0]; C[s]["rows"] += stats[t][1]
    if monthly:
        C[s]["m"] += 1
        if not done:
            C[s]["m_left"] += 1; C[s][f"m_left_{status}"] += 1
    if fill:
        C[s]["fill"] += 1; C[s][f"fill_{status}"] += 1
        if not done and t not in claims:
            C[s]["fill_left"] += 1; C[s][f"fill_left_{status}"] += 1
            C[s][f"fill_left_L{r['layer']}"] += 1 if status == "open" else 0
out = []
T = collections.Counter()
for s in FIVE:
    c, e = C[s], E[s]
    neras = len(e["open"] | e["pending"] | e["empty"])
    row = dict(state=s, papers=len({r["lccn"] for r in rows if st(r["lccn"]) == s}), places=len(e["places"]),
               decades=neras, open=len(e["open"]), pending=len(e["pending"]), empty=len(e["empty"]),
               issues_done=c["done"], local_share=round(c["local"] / c["done"], 2) if c["done"] else 0,
               rows_per_local=round(c["rows"] / c["local"], 1) if c["local"] else 0,
               monthly_scope=c["m"], monthly_left=c["m_left"], monthly_left_open=c["m_left_open"],
               monthly_left_pending=c["m_left_pending"], monthly_left_empty=c["m_left_empty"],
               fill_all=c["fill"], fill_left_open=c["fill_left_open"], fill_L4=c["fill_left_L4"], fill_L5=c["fill_left_L5"],
               fill_left_pending=c["fill_left_pending"], fill_left_empty=c["fill_left_empty"])
    row["days_open"] = round((row["monthly_left_open"] + row["fill_left_open"]) / RATE, 2)
    row["days_low"] = round((row["monthly_left_open"] + row["fill_left_open"]) / RATE_LOW, 1)
    row["days_all"] = round((row["monthly_left"] + c["fill_left"]) / RATE, 2)
    out.append(row)
    for k, v in row.items():
        if isinstance(v, (int, float)) and k not in ("local_share", "rows_per_local"):
            T[k] += v
cols = list(out[0])
with open(sys.argv[4], "w") as fh:
    fh.write("\t".join(cols) + "\n")
    for r in out + [dict(T, state="Total", local_share="", rows_per_local="")]:
        fh.write("\t".join(str(r.get(k, "")) for k in cols) + "\n")
print(open(sys.argv[4]).read())
print("open eras total", len(open_e))
