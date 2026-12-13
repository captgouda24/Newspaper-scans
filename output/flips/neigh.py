import pandas as pd, numpy as np
I=pd.read_pickle('issues.pkl')
out=[]
for l,df in I.groupby('lccn',sort=False):
    d=df.date.values.astype('datetime64[D]').astype(int); loc=df.local.values.astype(float)
    nr=np.full(len(df),np.nan); nn=np.zeros(len(df),int)
    for i in range(len(df)):
        m=(np.abs(d-d[i])<=90); m[i]=False
        nn[i]=m.sum()
        if m.sum(): nr[i]=loc[m].mean()
    out.append(pd.DataFrame({'nb_rate':nr,'nb_n':nn},index=df.index))
I=I.join(pd.concat(out))
# path label on the LAST reading (what the map shows) and first
def path(s,st):
    if st=='auto-finished empty': return 'AUTO-EMPTY | '+s
    if st.startswith('NOT READ'): return 'NOT READ'
    return 'READ | '+s
I['path_first']=[path(a,b) for a,b in zip(I.f_screen,I.f_status)]
I['path_last']=[path(a,b) for a,b in zip(I.l_screen,I.l_status)]
I.to_pickle('issues.pkl')
S=I[(I.nb_rate>=0.8)&(I.nb_n>=4)]
print('issues whose +-90d neighbours are >=80% local:',len(S),'local share',S.local.mean().round(3))
t=S.groupby('path_first').agg(n=('local','size'),local=('local','mean'),hasR=('has_R','mean')).sort_values('n',ascending=False)
print(t.round(3).to_string())
print()
S2=S[~S.has_R]
t=S2.groupby('path_first').agg(n=('local','size'),local=('local','mean')).sort_values('n',ascending=False)
print('no second reading:');print(t.round(3).to_string())
