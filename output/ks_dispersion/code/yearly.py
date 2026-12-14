import pandas as pd, numpy as np
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')
xy=pd.read_csv('ks_county_xy.csv')
d=d.merge(xy,on='county')
d=d[(d.year>=1874)&(d.year<=1922)]
# neighbor matrix
cs=xy.county.values; la=np.radians(xy.lat.values); lo=np.radians(xy.lon.values)
D=3959*np.arccos(np.clip(np.sin(la[:,None])*np.sin(la)+np.cos(la[:,None])*np.cos(la)*np.cos(lo[:,None]-lo),-1,1))
nb=(D<42)&(D>0)
print('mean neighbors',nb.sum(1).mean())
idx={c:i for i,c in enumerate(cs)}
rows=[]
for crop in ['ww','corn','oats']:
  for y,g in d.groupby('year'):
    g=g[(g[crop+'_bu']>=5000)&(g[crop+'_value']>0)].copy()
    if len(g)<20: continue
    p=(g[crop+'_value']/g[crop+'_bu']*100).round(2).values
    X=np.c_[np.ones(len(g)),g.lon.values]
    b=np.linalg.lstsq(X,p,rcond=None)[0]; r=p-X@b
    X2=np.c_[np.ones(len(g)),g.lon,g.lat,g.lon**2,g.lat**2,g.lon*g.lat]
    r2=p-X2@np.linalg.lstsq(X2,p,rcond=None)[0]
    ii=np.array([idx[c] for c in g.county])
    sub=nb[np.ix_(ii,ii)]; same=(p[:,None]==p[None,:])
    iu=np.triu_indices(len(g),1)
    nbp=sub[iu]; sp=same[iu]
    # neighbor residual correlation
    rr=np.r_[[r[sub[k]].mean() if sub[k].any() else np.nan for k in range(len(g))]]
    ok=~np.isnan(rr)
    vc=pd.Series(np.round(p)).value_counts()
    rows.append(dict(crop=crop,year=y,n=len(g),mean=p.mean(),median=np.median(p),sd=p.std(ddof=1),cv=p.std(ddof=1)/p.mean(),
      iqr=np.subtract(*np.percentile(p,[75,25])),slope_lon=b[1],resid_sd=r.std(ddof=2),resid_sd_quad=r2.std(ddof=6),
      modal_share=vc.iloc[0]/len(g),n_distinct=len(vc),mult5=(np.round(p)%5==0).mean(),
      same_nb=sp[nbp].mean(),same_nonnb=sp[~nbp].mean(),nb_resid_corr=np.corrcoef(r[ok],rr[ok])[0,1]))
R=pd.DataFrame(rows); R.to_csv('yearly_aggregates.csv',index=False)
pd.set_option('display.width',250); pd.set_option('display.max_rows',200)
print(R.round(3).to_string())
