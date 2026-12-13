import sys, json, gzip, time
sys.path.insert(0, '/tmp/claude-0/s/436876487249/scratchpad/flips')
from qv import *
st = json.load(open('lccn_state.json'))
ids = [x for x in open('../ksmap/data/done_ml.txt').read().split() if x.split('_')[1] in st]
print(len(ids), file=sys.stderr, flush=True)
facts = {t: {"id": t, "state": st[t.split('_')[1]]} for t in ids}
def summ_done(f, d):
    f.update(who=d.get("who"), notes=d.get("notes"), items=d.get("items"), tokens=d.get("tokens"),
             done_at=d.get("done_at"), claimed_at=d.get("claimed_at"))
def summ_issue(f, d):
    reps = d.get("reports") or []
    f.update(schema=d.get("schema"), pages_checked=d.get("pages_checked"), inotes=d.get("notes"),
             iscreen=d.get("screen"),
             nloc=sum(len(r.get("rows") or []) for r in reps if not r.get("distant")),
             loc_pages=sorted({r.get("page_seq") for r in reps if not r.get("distant") and r.get("rows")}, key=str),
             ndist=sum(1 for r in reps if r.get("distant")), nreports=len(reps),
             model=d.get("model") or d.get("reader"))
    for k in ("reader_model", "reader", "model_name", "status", "pages_failed", "failed_pages"):
        if k in d: f["i_"+k] = d[k]
def summ_reg(f, d):
    pgs = d.get("pages") or []
    f.update(r_npages=len(pgs), r_ocr=[p.get("page_seq") for p in pgs if p.get("ocr")],
             r_cand={p.get("page_seq"): p.get("candidates") for p in pgs if p.get("candidates")},
             r_regions=len(d.get("regions") or []), r_nwo=d.get("pages_without_ocr"), r_source=d.get("source"),
             hs=d.get("haiku_screen"), ks=d.get("keyword_screen"),
             pf=d.get("page_filter"), sf=d.get("spot_filter"),
             df_dropped=len((d.get("distant_filter") or {}).get("dropped") or []))
    extra = {k: v for k, v in d.items() if k not in ("issue","pages","regions","pages_without_ocr","source","haiku_screen",
             "keyword_screen","page_filter","spot_filter","distant_filter")}
    if extra: f["r_extra"] = extra
def summ_prm(f, d):
    pgs = d.get("pages") or []
    f.update(p_npages=len(pgs), p_issue_n=pgs[0].get("issue_n_pages") if pgs else None,
             p_seqs=[p.get("page_seq") for p in pgs], p_ed=pgs[0].get("edition") if pgs else None,
             p_batch=pgs[0].get("batch") if pgs else None, reread=d.get("reread"), replicate_of=d.get("replicate_of"))
jobs = [("done/{}.json", summ_done), ("results/market_local/{}/issue.json", summ_issue),
        ("results/market_local/{}/regions.json", summ_reg), ("tasks/params/{}.json", summ_prm)]
for pat, fn in jobs:
    t0 = time.time()
    paths = [vp(pat.format(t)) for t in ids]
    n = 0
    for i, txt in m.iter_texts(paths, encoding="utf-8"):
        if txt is None: continue
        try: d = json.loads(txt)
        except ValueError: continue
        fn(facts[ids[i]], d); n += 1
    print(pat, n, round(time.time()-t0), file=sys.stderr, flush=True)
with gzip.open('facts.jsonl.gz', 'wt') as fo:
    for f in facts.values(): fo.write(json.dumps(f) + "\n")
