import pandas as pd, numpy as np
P='/tmp/claude-0/s/359286754046/scratchpad/hf/market_local/dataset/latest/prices.parquet'
t=pd.read_parquet('np_town_month.parquet')
pc=pd.read_parquet(P,columns=['paper_state','paper_town','paper_county']).drop_duplicates()
pc=pc[pc.paper_state=='Kansas']
t=t[t.paper_state=='Kansas'].merge(pc,on=['paper_state','paper_town'],how='left')
t['month']=t.ym.dt.month
print(t.paper_county.isna().mean(), t.paper_county.dropna().unique()[:10])
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')
out=[]
for prod,crop in [('wheat','ww'),('corn','corn')]:
    x=d[(d[crop+'_bu']>=5000)][['county','year',crop+'_price']].rename(columns={crop+'_price':'bp'})
    x['bp']=x.bp*100; x['bdev']=x.bp-x.groupby('year').bp.transform('mean')
    for win,months in [('annual',range(1,13)),('Oct-Jan',[10,11,12,1])]:
        s=t[(t['product']==prod)&t.month.isin(months)].copy()
        # crop year: Oct-Jan -> assign Jan to previous year
        s['cy']=np.where(s.month==1, s.ym.dt.year-1, s.ym.dt.year) if win!='annual' else s.ym.dt.year
        s['county']=s.paper_county.str.replace(' County','')
        a=s.groupby(['county','paper_town','cy']).c.mean().reset_index().rename(columns={'cy':'year'})
        m=a.merge(x,on=['county','year'])
        m['era']=pd.cut(m.year,[1869,1889,1906,1922],labels=['1874-89','1890-1906','1907-22'])
        # newspaper deviation from same-year 7594 state mean
        m['ndev']=m.c-m.year.map(x.groupby('year').bp.mean())
        for era,g in m.groupby('era',observed=True):
            out.append(dict(product=prod,window=win,era=era,n=len(g),towns=g.paper_town.nunique(),corr_levels=g.c.corr(g.bp),corr_dev=g.ndev.corr(g.bdev),mean_gap=(g.c-g.bp).mean(),sd_gap=(g.c-g.bp).std()))
O=pd.DataFrame(out); print(O.round(2).to_string()); O.to_csv('np_vs_7594.csv',index=False)
print('--- matched-sample sds, Oct-Jan, outliers |gap|>40% dropped')
for prod,crop in [('wheat','ww'),('corn','corn')]:
    x=d[(d[crop+'_bu']>=5000)][['county','year',crop+'_price']].rename(columns={crop+'_price':'bp'}); x['bp']*=100
    sm=x.groupby('year').bp.mean(); x['bdev']=x.bp-x.year.map(sm)
    s=t[(t['product']==prod)&t.month.isin([10,11,12,1])].copy()
    s['year']=np.where(s.month==1,s.ym.dt.year-1,s.ym.dt.year); s['county']=s.paper_county.str.replace(' County','')
    a=s.groupby(['county','paper_town','year']).c.mean().reset_index().merge(x,on=['county','year'])
    a=a[(a.c/a.bp-1).abs()<0.4]
    a['ndev']=a.c-a.year.map(sm)
    a['ndev2']=a.ndev-a.groupby('year').ndev.transform('mean')  # remove year-common newspaper-board gap
    a['bdev2']=a.bdev-a.groupby('year').bdev.transform('mean')
    a=a[a.groupby('year').c.transform('size')>=2]
    a['era']=pd.cut(a.year,[1869,1889,1906,1922],labels=['1874-89','1890-1906','1907-22'])
    for era,g in a.groupby('era',observed=True):
        b=np.polyfit(g.ndev2,g.bdev2,1)[0]
        b2=np.polyfit(g.bdev2,g.ndev2,1)[0]; print('rev',round(b2,2),end=' '); print(prod,era,'n',len(g),'sd news',round(g.ndev2.std(),2),'sd board',round(g.bdev2.std(),2),'corr',round(g.ndev2.corr(g.bdev2),2),'slope board-on-news',round(b,2), 'mean|news-board|',round((g.c-g.bp).abs().median(),2))
