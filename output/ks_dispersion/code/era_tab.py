import pandas as pd, numpy as np
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')
xy=pd.read_csv('ks_county_xy.csv'); d=d.merge(xy,on='county'); d=d[(d.year>=1874)&(d.year<=1922)]
bal=set(d[(d.year==1876)&(d.ww_bu>=5000)&(d.corn_bu>=5000)].county)
def stats(g,crop):
    g=g[(g[crop+'_bu']>=5000)&(g[crop+'_value']>0)]
    p=(g[crop+'_value']/g[crop+'_bu']*100); m=p.median(); k=(p/m-1).abs()<0.5; p=p[k]; g=g[k]
    X=np.c_[np.ones(len(g)),g.lon.values]; b=np.linalg.lstsq(X,p.values,rcond=None)[0]; r=p.values-X@b
    return dict(n=len(p),mean=p.mean(),sd=p.std(),cv=p.std()/p.mean(),sdlog=np.log(p).std(),iqr=np.subtract(*np.percentile(p,[75,25])),mad=(p-m).abs().median(),slope=b[1],resid_sd=r.std(ddof=2),modal=pd.Series(np.round(p)).value_counts().iloc[0]/len(p),mult5=(np.round(p)%5==0).mean())
rows=[]
for samp in ['all','balanced68']:
  for crop in ['ww','corn','oats']:
    for y,g in d.groupby('year'):
        if samp!='all': g=g[g.county.isin(bal)]
        s=stats(g,crop)
        if s['n']>=20: rows.append(dict(sample=samp,crop=crop,year=y,**s))
R=pd.DataFrame(rows); R.to_csv('yearly_aggregates_v2.csv',index=False)
R['era']=pd.cut(R.year,[1873,1889,1906,1922],labels=['1874-89','1890-1906','1907-22'])
pd.set_option('display.width',250)
E=R.groupby(['sample','crop','era'],observed=True)[['n','mean','sd','cv','sdlog','iqr','mad','slope','resid_sd','modal','mult5']].median().round(3)
print(len(bal)); print(E.to_string()); E.to_csv('era_medians.csv')
