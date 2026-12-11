import json,gzip,collections,re,datetime as dt
import pandas as pd
F=[json.loads(l) for l in gzip.open('facts.jsonl.gz','rt')]
rx=re.compile(r"ML_(\w+?)_(\d{4})(\d{2})(\d{2})e(\d+)(_R)?$")
def reader_of(f):
    n=f.get('notes') or ''
    m=re.search(r'path=([^;]+?);',n)
    if m: return m.group(1).strip()
    if 'nothing to read' in n: return 'none (auto-finished)'
    w=f.get('who') or ''
    m=re.search(r'\(([^)]*)\)',w)
    return ('agent: '+m.group(1)) if m else 'agent: '+w
def screen_of(f):
    hs=f.get('hs')
    if not hs: return 'no Haiku screen (OCR pre-locator only)'
    sc,fl=hs.get('screened') or [],hs.get('failed') or []
    if fl and not sc:
        r=(hs.get('fail_reason') or '')
        return 'Haiku screen FAILED all pages: '+('no Pillow' if 'PIL' in r else 'usage limit' if 'limit' in r.lower() else r[:40])
    if fl: return 'Haiku screen partial-failed'
    if hs.get('all_pages'): return 'Haiku all pages'
    return 'Haiku some pages ('+str(hs.get('stage'))+')'
rows=[]
for f in F:
    m=rx.match(f['id'])
    if not m: continue
    n=f.get('notes') or ''
    auto='nothing to read' in n
    inotes=f.get('inotes') or ''
    status=('auto-finished empty' if auto else
            'NOT READ (loc.gov failed)' if ('NOT READ' in inotes or 'No pages could be read' in inotes) else
            'read')
    hs=f.get('hs') or {}
    rows.append(dict(task=f['id'],issue=f['id'].removesuffix('_R'),is_R=f['id'].endswith('_R'),state=f['state'],lccn=m.group(1),
        date=f"{m.group(2)}-{m.group(3)}-{m.group(4)}",ed=int(m.group(5)),who=f.get('who'),done_at=f.get('done_at'),
        status=status,reader=reader_of(f),screen=screen_of(f),hs_stage=hs.get('stage'),
        hs_local_pages=hs.get('local_pages'),hs_screened=len(hs.get('screened') or []),hs_failed=len(hs.get('failed') or []),
        fail_reason=hs.get('fail_reason'),
        nloc=f.get('nloc',0),ndist=f.get('ndist',0),nreports=f.get('nreports',0),loc_pages=f.get('loc_pages'),
        pages_checked=f.get('pages_checked'),n_checked=len(f.get('pages_checked') or []),
        p_npages=f.get('p_npages'),p_issue_n=f.get('p_issue_n'),r_npages=f.get('r_npages'),
        n_ocr=len(f.get('r_ocr') or []),r_cand=f.get('r_cand'),regions=f.get('r_regions'),
        df_dropped=f.get('df_dropped'),pf=bool(f.get('pf')),sf=bool(f.get('sf')),reread=f.get('reread'),
        notes=n,inotes=inotes[:200]))
R=pd.DataFrame(rows)
R.to_pickle('readings.pkl')
print(R.status.value_counts()); print(R.screen.value_counts()); print(R.reader.value_counts().head(20))
