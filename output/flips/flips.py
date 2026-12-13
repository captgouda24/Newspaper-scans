import pandas as pd, numpy as np, json, re
R=pd.read_pickle('readings.pkl')
R['screen']=R.screen.replace({'Haiku screen FAILED all pages: ':'Haiku screen FAILED all pages: no reason recorded (older screen)'})
R['date']=pd.to_datetime(R.date)
# requeue lists
L={}
import glob,os
for f in glob.glob('/home/user/ns-main/data/markets/rescreen/requeue_*.txt'):
    for l in open(f):
        if l.strip() and not l.startswith('#'): L.setdefault(l.split()[0],[]).append(os.path.basename(f)[8:-4])
reopen=json.load(open('/home/user/ns-main/data/markets/rescreen/reopen.json'))
for v in reopen.values():
    for t in v.get('issues') or []: L.setdefault(t,[]).append('reopen')
g=R.groupby('issue')
I=pd.DataFrame({'state':g.state.first(),'lccn':g.lccn.first(),'date':g.date.first(),'ed':g.ed.first(),
   'nreadings':g.size(),'has_R':g.is_R.any(),'local':g.nloc.max()>0,'distant':g.ndist.max()>0})
first=R[~R.is_R].set_index('issue'); last=R.sort_values('done_at').groupby('issue').last()
for c in ['status','screen','reader','n_checked','p_npages','p_issue_n','r_npages','n_ocr','regions','df_dropped','hs_local_pages','fail_reason','who','done_at','notes','inotes','pf','sf']:
    I['f_'+c]=first[c].reindex(I.index)
    I['l_'+c]=last[c].reindex(I.index)
I['requeue_lists']=[','.join(L.get(i,[])) for i in I.index]
I['year']=I.date.dt.year
I=I.reset_index().sort_values(['lccn','date','ed'])
# issue-level sandwich: a local issue of the same paper within 365 d before and after
def sand(df,win):
    d=df.date.values; loc=df.local.values
    ld=d[loc]
    out=np.zeros(len(df),bool); prevgap=np.full(len(df),np.nan); nextgap=np.full(len(df),np.nan)
    for i in range(len(df)):
        if loc[i]: continue
        b=ld[ld<d[i]]; a=ld[ld>d[i]]
        if len(b): prevgap[i]=(d[i]-b.max())/np.timedelta64(1,'D')
        if len(a): nextgap[i]=(a.min()-d[i])/np.timedelta64(1,'D')
    return prevgap,nextgap
pg=[];ng=[]
for l,df in I.groupby('lccn',sort=False):
    p,n=sand(df,365); pg.append(pd.Series(p,df.index)); ng.append(pd.Series(n,df.index))
I['prev_local_gap_d']=pd.concat(pg); I['next_local_gap_d']=pd.concat(ng)
I['sandwich365']=(~I.local)&(I.prev_local_gap_d<=365)&(I.next_local_gap_d<=365)
I['sandwich_any']=(~I.local)&I.prev_local_gap_d.notna()&I.next_local_gap_d.notna()
# paper-year flips
Y=I.groupby(['state','lccn','year']).agg(n=('issue','size'),nloc=('local','sum')).reset_index()
Y['locyear']=Y.nloc>0
fl=[]
for l,df in Y.groupby('lccn'):
    ly=df.year[df.locyear].values
    for i,r in df.iterrows():
        fl.append((i, (not r.locyear) and (ly<r.year).any() and (ly>r.year).any()))
Y['flip_year']=pd.Series(dict(fl))
# strict: immediate previous and next read years are local
Y=Y.sort_values(['lccn','year'])
Y['prev_loc']=Y.groupby('lccn').locyear.shift(1); Y['next_loc']=Y.groupby('lccn').locyear.shift(-1)
Y['flip_year_strict']=(~Y.locyear)&(Y.prev_loc==True)&(Y.next_loc==True)
Y['mixed_year']=Y.locyear&(Y.nloc<Y.n)
I=I.merge(Y[['lccn','year','flip_year','flip_year_strict','locyear']],on=['lccn','year'])
I['within_year_off']=(~I.local)&I.locyear
I.to_pickle('issues.pkl'); Y.to_pickle('years.pkl')
for st,df in [('KS',None)]+[(s,None) for s in ['NE','IA','OH','MI','ALL']]:
    i=I if st=='ALL' else I[I.state==st]; y=Y if st=='ALL' else Y[Y.state==st]
    print(st,'issues',len(i),'local',int(i.local.sum()),'papers',i.lccn.nunique(),'papers w/ local',i[i.local].lccn.nunique(),
      '| paper-years',len(y),'loc',int(y.locyear.sum()),'flipyears',int(y.flip_year.sum()),'strict',int(y.flip_year_strict.sum()),
      'papers w flip',y[y.flip_year].lccn.nunique(),'| issues in flip years',int(i.flip_year.sum()),
      '| mixed years',int(y.mixed_year.sum()),'off issues in local years',int(i.within_year_off.sum()),
      '| sandwich365',int(i.sandwich365.sum()),'sandwich_any',int(i.sandwich_any.sum()),
      'noloc total',int((~i.local).sum()))
