import pandas as pd, numpy as np, json
F=pd.read_pickle('flips.pkl'); R=pd.read_pickle('readings.pkl')
last=R.sort_values('done_at').groupby('issue').last()
F=F.join(last[['pf','df_dropped','hs_stage','fail_reason','who','notes']].add_prefix('L_'),on='issue')
t=pd.read_csv('/home/user/ns-main/data/raw/ca_titles.csv',dtype=str).drop_duplicates('lccn').set_index('lccn')
F['foreign']=F.lccn.map(t.language).fillna('English').str.split(', ').apply(lambda l:any(x!='English' for x in l))
F['title']=F.lccn.map(t.title)
def cause(r):
    p=r.path_last
    if p.startswith('NOT READ'): return 'not read (loc.gov failure)'
    auto=p.startswith('AUTO')
    if 'no Haiku' in p:
        base='OCR pre-locator only, no Haiku'+(' [foreign-language paper]' if r.foreign else '')
    elif 'FAILED' in p or 'partial' in p: base='Haiku screen failed'
    elif 'Haiku all' in p: base='Haiku screened all pages'
    else: base='Haiku screened some pages (old screen)'
    s=('auto-empty: ' if auto else 'read: ')+base
    if r.L_pf: s+=' + page_filter dropped regions'
    return s
F['cause']=F.apply(cause,axis=1)
F.to_pickle('flips2.pkl')
tt=pd.crosstab(F.cause,F.regime,margins=True).sort_values('All',ascending=False)
print(tt.to_string())
print('foreign flips',F.foreign.sum(), 'pf flips',F.L_pf.sum())
v=pd.read_csv('image_verdicts.csv')
print(v[v.v=='MISS'][['issue']].merge(F[['issue','requeue_lists','has_R','cause']],on='issue').to_string())
