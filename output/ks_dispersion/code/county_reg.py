import pandas as pd, numpy as np, statsmodels.formula.api as smf
P=pd.read_parquet('county_panel_private.parquet')
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')[['county','year','ww_bu','corn_bu']]
P=P.merge(d,on=['county','year'])
P['lbu']=np.log(np.where(P.crop=='ww',P.ww_bu,P.corn_bu))
P['absres']=P.res.abs(); P['lserv']=np.log1p(P.served)
P['era']=pd.cut(P.year,[1873,1889,1906,1922],labels=['e1','e2','e3'])
P['lon2']=P.lon**2
res=[]
for crop in ['ww','corn']:
  for era in ['e1','e2','e3']:
    g=P[(P.crop==crop)&(P.era==era)].dropna(subset=['lnma822','lbu'])
    m=smf.ols('absres~lnma822+lbu+lon+lon2+C(year)',g).fit(cov_type='cluster',cov_kwds={'groups':g.county.astype('category').cat.codes})
    m2=smf.ols('res~lnma822+lon2+C(year)',g).fit(cov_type='cluster',cov_kwds={'groups':g.county.astype('category').cat.codes})
    res.append(dict(crop=crop,era=era,n=len(g),b_absres_lnma=m.params['lnma822'],se=m.bse['lnma822'],b_absres_lbu=m.params['lbu'],se_lbu=m.bse['lbu'],b_res_lnma=m2.params['lnma822'],se2=m2.bse['lnma822']))
  g=P[(P.crop==crop)].dropna(subset=['lnma822','lbu'])
  m=smf.ols('absres~lnma822+lserv+lbu+C(year)+C(county)',g).fit(cov_type='cluster',cov_kwds={'groups':g.county.astype('category').cat.codes})
  print(crop,'within-county |res|:',m.params[['lnma822','lserv','lbu']].round(3).to_dict(),m.bse[['lnma822','lserv','lbu']].round(3).to_dict())
R=pd.DataFrame(res); print(R.round(3).to_string()); R.to_csv('county_reg.csv',index=False)
