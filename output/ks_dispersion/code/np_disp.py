import pandas as pd, numpy as np
P='/tmp/claude-0/s/359286754046/scratchpad/hf/market_local/dataset/latest/prices.parquet'
cols=['paper_state','product','grade','variety','form','place_tier','analysis_default','unit_std','price_gold','year','date','paper_town','paper_lon','paper_lat','lccn','flag_stale_reprint','flag_years_ago_reprint','flag_duplicate_report','flag_spike','flag_out_of_band','flag_check_disagrees']
p=pd.read_parquet(P,columns=cols)
p=p[p.paper_state.isin(['Kansas','Nebraska','Iowa'])&p['product'].isin(['corn','wheat'])&(p.analysis_default==1)&(p.unit_std=='bu')&(p.place_tier=='home')]
for f in ['flag_stale_reprint','flag_years_ago_reprint','flag_duplicate_report','flag_spike','flag_out_of_band']:
    p=p[p[f].fillna(False).astype(bool)==False]
p=p[p.price_gold.notna()&(p.year>=1870)&(p.year<=1922)]
p=p[~((p['product']=='corn')&(p.form.fillna('')=='ear'))]
p=p[~((p['product']=='wheat')&(p.variety.fillna('')=='spring')&(p.paper_state=='Kansas'))]
p['ym']=pd.to_datetime(p.date,errors='coerce').dt.to_period('M')
p=p[p.ym.notna()]
p['c']=p.price_gold*100
# town-month price: median over quotes
t=p.groupby(['paper_state','product','ym','paper_town']).agg(c=('c','median'),lon=('paper_lon','median'),lat=('paper_lat','median'),year=('year','first')).reset_index()
t.to_parquet('np_town_month.parquet')
rows=[]
for (s,pr,ym),g in t.groupby(['paper_state','product','ym']):
    if len(g)<5: continue
    x=g.c.values
    # drop gross outliers: >40% from median
    m=np.median(x); g=g[(abs(g.c/m-1)<0.4)]; x=g.c.values
    if len(g)<5: continue
    r=np.nan; sl=np.nan
    if g.lon.notna().sum()>=5 and g.lon.std()>0.3:
        X=np.c_[np.ones(len(g)),g.lon.values]; b=np.linalg.lstsq(X,x,rcond=None)[0]; r=(x-X@b).std(ddof=2); sl=b[1]
    rows.append(dict(state=s,product=pr,ym=str(ym),year=ym.year,n=len(g),mean=x.mean(),sd=x.std(ddof=1),cv=x.std(ddof=1)/x.mean(),iqr=np.subtract(*np.percentile(x,[75,25])),slope_lon=sl,resid_sd=r,modal=pd.Series(np.round(x)).value_counts().iloc[0]/len(x)))
R=pd.DataFrame(rows); R.to_csv('np_month_disp.csv',index=False)
R['era']=pd.cut(R.year,[1869,1889,1906,1922],labels=['1870-89','1890-1906','1907-22'])
pd.set_option('display.width',200)
print(R.groupby(['state','product','era']).agg(months=('n','size'),towns=('n','median'),mean=('mean','median'),sd=('sd','median'),cv=('cv','median'),iqr=('iqr','median'),slope=('slope_lon','median'),resid=('resid_sd','median'),modal=('modal','median')).round(3).to_string())
