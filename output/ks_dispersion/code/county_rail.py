import pandas as pd, numpy as np
K='/tmp/claude-0/s/359286754046/scratchpad/ksd/'
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')
xy=pd.read_csv('ks_county_xy.csv'); d=d.merge(xy,on='county'); d=d[(d.year>=1874)&(d.year<=1922)]
# rail: places by county
r=pd.read_csv(K+'data/national/town_rail_arrival.csv.gz',usecols=['state','county','earliest_year_upper','earliest_year_lower'])
r=r[r.state=='KS']
first=r.groupby('county').earliest_year_upper.min().rename('first_rail')
def served(y): return r.assign(s=r.earliest_year_upper<=y).groupby('county').s.sum()
area=None
ma=pd.read_csv(K+'data/market_access/county_ma_1870_1920.csv.gz'); ma=ma[ma.STATENAM=='Kansas'][['year','NHGISNAM','lnma822','cost_chicago']].rename(columns={'NHGISNAM':'county','year':'decade'})
ma['county']=ma.county.str.replace('Mcpherson','McPherson')
print('ma unmatched',set(ma.county)-set(xy.county))
rows=[]
for crop in ['ww','corn']:
  for y,g in d.groupby('year'):
    g=g[(g[crop+'_bu']>=5000)&(g[crop+'_value']>0)].copy()
    if len(g)<20: continue
    p=g[crop+'_value']/g[crop+'_bu']*100
    m=p.median(); g=g[(p/m-1).abs()<0.5]; p=p[(p/m-1).abs()<0.5]
    X=np.c_[np.ones(len(g)),g.lon.values]; b=np.linalg.lstsq(X,p.values,rcond=None)[0]
    g['res']=p.values-X@b; g['p']=p.values; g['dev']=p.values-p.mean()
    g['crop']=crop; rows.append(g[['county','year','crop','p','dev','res','lon','lat']])
P=pd.concat(rows)
P['decade']=(P.year//10*10).clip(1870,1920)
P=P.merge(ma,on=['county','decade'],how='left').merge(first,left_on='county',right_index=True,how='left')
for y in [1880,1890,1900,1910]:
    P.loc[P.decade==y,'served']=P.loc[P.decade==y,'county'].map(served(y))
P['served']=P.served.fillna(P.county.map(served(1920)))
P['served_now']=[ (r[(r.county==c)&(r.earliest_year_upper<=yy)]).shape[0] for c,yy in zip(P.county,P.year)] if False else np.nan
P.to_parquet('county_panel_private.parquet')
P['era']=pd.cut(P.year,[1873,1889,1906,1922],labels=['1874-89','1890-1906','1907-22'])
P['absres']=P.res.abs()
out=[]
for (crop,era),g in P.groupby(['crop','era'],observed=True):
    c=g.groupby('county').agg(res=('res','mean'),absres=('absres','mean'),lon=('lon','first'),first_rail=('first_rail','first'),served=('served','mean'),lnma=('lnma822','mean'),cost=('cost_chicago','mean'))
    o=dict(crop=crop,era=era,counties=len(c))
    for v in ['first_rail','served','lnma','cost']:
        o['corr_res_'+v]=c.res.corr(c[v]); o['corr_absres_'+v]=c.absres.corr(c[v])
    # partial: residual on lnma controlling lon already done (res is lon-residual)
    out.append(o)
O=pd.DataFrame(out); pd.set_option('display.width',250); print(O.round(2).to_string())
O.to_csv('county_rail_corr.csv',index=False)
# panel regression: |res| on served (within county), year FE
import numpy.linalg as la
for crop in ['ww','corn']:
    g=P[(P.crop==crop)&P.served.notna()&P.lnma822.notna()].copy()
    g['lserv']=np.log1p(g.served)
    # two-way demean
    for v in ['absres','lserv','lnma822','res','dev']:
        g[v+'_w']=g[v]-g.groupby('county')[v].transform('mean')-g.groupby('year')[v].transform('mean')+g[v].mean()
    for yv in ['absres','res']:
        X=g[['lserv_w','lnma822_w']].values; b=la.lstsq(X,g[yv+'_w'].values,rcond=None)[0]
        print(crop,yv,'on log(1+served places), lnMA, county+year FE:',b.round(3))
