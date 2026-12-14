import pandas as pd, numpy as np
t=pd.read_parquet('np_town_month.parquet')
t['n']=t.groupby(['paper_state','product','ym']).c.transform('size')
t=t[t.n>=3].copy()
t['med']=t.groupby(['paper_state','product','ym']).c.transform('median')
t=t[(t.c/t.med-1).abs()<0.4]
t['mm']=t.groupby(['paper_state','product','ym']).c.transform('mean')
t['dev']=t.c-t.mm
a=t.groupby(['paper_state','product','year','paper_town']).agg(dev=('dev','mean'),k=('dev','size'),lvl=('mm','mean'),lon=('lon','first')).reset_index()
a=a[a.k>=3]
rows=[]
for (s,p,y),g in a.groupby(['paper_state','product','year']):
    if len(g)<5: continue
    sl=np.polyfit(g.lon,g.dev,1)[0] if g.lon.std()>0.3 else np.nan
    rows.append(dict(state=s,product=p,year=y,towns=len(g),sd=g.dev.std(ddof=1),cv=g.dev.std(ddof=1)/g.lvl.mean(),slope_lon=sl))
R=pd.DataFrame(rows); R.to_csv('np_year_disp.csv',index=False)
R['era']=pd.cut(R.year,[1869,1889,1906,1922],labels=['1870-89','1890-1906','1907-22'])
print(R.groupby(['state','product','era'],observed=True).agg(years=('sd','size'),towns=('towns','median'),sd=('sd','median'),cv=('cv','median'),slope=('slope_lon','median')).round(3).to_string())
