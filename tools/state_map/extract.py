"""Fresh market_local rows + per-issue facts for one state's CA papers, from a sparse queue-state clone in <work>/q.
Writes <work>/data/<st>_rows.csv.gz and <st>_facts.json. Usage: extract.py --state NE"""
import sys, os, json, gzip, csv, re, collections
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse, ROOT
cfg = parse(__doc__); S = cfg["S"]; st = cfg["st"].lower()
sys.path.insert(0, ROOT + "/scripts/markets")
import pandas as pd
t = pd.read_csv(ROOT + "/data/raw/ca_titles.csv", dtype=str)
LCCNS = set(t[t.state == cfg["name"]].lccn)
# titles read from newspaper sites outside CA (Advantage county archives, UNL): ids adv<pub_id>, unl<lccn>
_pt = ROOT + "/data/portal/reading_titles.csv"
if os.path.exists(_pt):
    _p = pd.read_csv(_pt, dtype=str)
    LCCNS |= set(_p[_p.state == cfg["name"]].lccn)
import commodities as C
from pathlib import Path
res = Path(S + "/q/results/market_local")
orig_iter = C.iter_results
facts = {}
def iter_state(results):
    ps = sorted(p for p in C.queue_view_path(results).glob("*/issue.json")
                if p.parent.name.split("_")[1] in LCCNS)
    print(st + " result files", len(ps), file=sys.stderr, flush=True)
    for p, txt in zip(ps, C.read_many(ps)):
        try:
            d = json.loads(txt)
        except (ValueError, TypeError):
            continue
        reps = d.get("reports") or []
        loc = [r for r in reps if not r.get("distant")]
        facts[p.parent.name] = dict(local=any(r.get("rows") for r in loc), distant=any(r.get("distant") for r in reps),
                                    nrows=sum(len(r.get("rows") or []) for r in loc), schema=d.get("schema"))
        yield p.parent.name, d
C.iter_results = iter_state
_orig_glob_sup = C.superseding_rereads
def sup_state(results, *a, **kw):
    rd = C.queue_view_path(results)
    class RD:
        def __init__(s, rd): s.rd = rd
        def glob(s, pat):
            out = [p for p in s.rd.glob(pat) if p.parent.name.split("_")[1] in LCCNS]
            print(st + " _R", len(out), file=sys.stderr, flush=True)
            return out
        def __truediv__(s, o): return s.rd / o
        def __str__(s): return str(s.rd)
        @property
        def parent(s): return s.rd.parent
    orig = C.queue_view_path
    C.queue_view_path = lambda x: RD(orig(x)) if str(x) == str(results) else orig(x)
    try:
        return _orig_glob_sup(results, *a, **kw)
    finally:
        C.queue_view_path = orig
C.superseding_rereads = sup_state
cols = ["task_id","issue","reading","lccn","date","report","row","place_key","place_tier","market_place","commodity_text",
        "grade_text","price_text","per_text","product","unit","unit_qty","usd","price_flag","price_check","price_side","legible"]
n = 0
with gzip.open(S + f"/data/{st}_rows.csv.gz", "wt", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
    for r in C.iter_rows(str(res)):
        C.standardize(r); w.writerow(r); n += 1
json.dump(facts, open(S + f"/data/{st}_facts.json", "w"))
print("rows", n, "issues", len(facts))
