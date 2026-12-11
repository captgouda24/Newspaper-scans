import pandas as pd, numpy as np
I=pd.read_pickle('issues.pkl')
I['flip']=I.sandwich365|(I.flip_year&~I.local)
F=I[I.flip].copy()
p=F.path_last
F['cls']=np.where(p.str.startswith('AUTO-EMPTY | Haiku all'),'auto_haiku_all',np.where(p.str.startswith('AUTO-EMPTY | no Haiku'),'auto_ocr_only',
   np.where(p.str.startswith('AUTO-EMPTY'),'auto_other',np.where(p.str.startswith('READ'),'read_nolocal','notread'))))
F['regime']=pd.cut(F.nb_rate.fillna(0),[-.01,.2,.5,1.0],labels=['sparse','mid','dense']).astype(str)
F.to_pickle('flips.pkl')
print(pd.crosstab([F.state=='KS',F.regime],F.cls))
rng=np.random.default_rng(11)
want={('KS','sparse'):{'auto_haiku_all':4,'auto_ocr_only':3,'read_nolocal':3,'auto_other':1},
      ('KS','mid'):{'auto_haiku_all':3,'auto_ocr_only':2,'read_nolocal':2,'auto_other':1},
      ('KS','dense'):{'auto_haiku_all':3,'auto_ocr_only':2,'read_nolocal':3,'auto_other':1},
      ('X','sparse'):{'auto_haiku_all':1,'auto_ocr_only':1,'read_nolocal':1},
      ('X','mid'):{'auto_haiku_all':1,'auto_ocr_only':1,'read_nolocal':1},
      ('X','dense'):{'auto_haiku_all':2,'auto_ocr_only':1,'read_nolocal':1},}
S=[]
for (st,rg),d in want.items():
    for c,k in d.items():
        pool=F[((F.state=='KS')==(st=='KS'))&(F.regime==rg)&(F.cls==c)]
        pool=pool.sample(frac=1,random_state=int(rng.integers(1e6))).copy()
        pool['dec']=pool.year//10*10
        pick=pool.groupby('dec').head(1).head(k)
        if len(pick)<k: pick=pd.concat([pick,pool[~pool.issue.isin(pick.issue)].head(k-len(pick))])
        S.append(pick.assign(stratum=f"{st}-{rg}-{c}"))
S=pd.concat(S)
print(len(S)); print(S[['issue','stratum','year','nb_rate','f_who']].to_string())
S.to_pickle('sample.pkl')
