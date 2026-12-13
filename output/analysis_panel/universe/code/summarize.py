import pandas as pd, numpy as np, re, sys
U='/tmp/claude-0/s/621309755768/scratchpad/universe/'
t=pd.read_csv(U+'titles_universe.csv',dtype={'lccn':str},low_memory=False)
p=pd.read_csv(U+'county_year_coverage.csv',dtype={'county_fips':str},low_memory=False)
ty=pd.read_csv(U+'work_title_years.csv.gz',dtype={'lccn':str,'county_fips':str})
ca=pd.read_csv('/home/user/Newspaper-scans/data/raw/ca_title_year_issues_1850_1922.csv',dtype={'lccn':str}); ca=ca[ca.n_issues>0]
ORDER=['KS','NE','IA','OH','MI','MO','IL','IN','WI','MN']
out=[]
PCT=('share','non_english','end_missing','dates_uncertain','linked','microfilm','in_CA','given','with_','list_only')
def fmt(c,v):
    if v is None or (isinstance(v,float) and np.isnan(v)): return ''
    if isinstance(c,(int,np.integer)) or any(k in str(c) for k in PCT): return f'{v:.0%}' if isinstance(v,(float,np.floating)) else str(v)
    if str(c) in ('mean_papers',): return f'{v:.1f}'
    if isinstance(v,(float,np.floating)) and float(v).is_integer(): v=int(v)
    if str(c) in ('decade','year'): return str(v)
    return f'{v:,}' if isinstance(v,(int,np.integer)) else str(v)
def md(df):
    cols=list(df.columns); s='| '+' | '.join(map(str,cols))+' |\n|'+'---|'*len(cols)+'\n'
    for r in df.itertuples(index=False):
        s+='| '+' | '.join(fmt(c,v) for c,v in zip(cols,r))+' |\n'
    return s
# 1 universe
rec=[]
for st in ORDER:
    a=t[t.state==st]; b=a[a.format_variant.fillna('')=='']; s=b[b.in_scope==1]
    rec.append(dict(state=st, records=len(a), print_records=len(b), in_scope_1850_1922=len(s),
        weekly=int((s.freq_class=='weekly').sum()), semi_tri=int((s.freq_class=='semi/tri-weekly').sum()), daily=int((s.freq_class=='daily').sum()),
        non_english=float((~s.language.fillna('english').str.contains('eng')).mean()) if len(s) else 0.0,
        end_missing=float(s.end_imputed.mean()) if len(s) else 0.0, dates_uncertain=float(((s.start_uncertain==1)|(s.end_uncertain==1)).mean()) if len(s) else 0.0,
        linked_title_change=float((s.preceding.notna()|s.succeeding.notna()).mean()) if len(s) else 0.0,
        microfilm_held=float((s.n_microfilm_holdings>0).mean()) if len(s) else 0.0, in_CA=float(s.in_ca.mean()) if len(s) else 0.0,
        no_county=int(s.county_fips.isna().sum())))
U1=pd.DataFrame(rec); out.append(('universe',U1))
# title-years in CA
ty['in_ca']=ty.set_index(['lccn','year']).index.isin(ca.set_index(['lccn','year']).index)
tyr=ty.groupby('state').agg(title_years=('lccn','size'),ca_title_years=('in_ca','sum')).reindex(ORDER).reset_index(); tyr['share_in_CA']=tyr.ca_title_years/tyr.title_years
out.append(('title_years',tyr))
# 2 coverage by state x decade
p['decade']=p.year//10*10
def cov(g):
    w=g[g.any_paper_union==1]
    return pd.Series(dict(county_years=len(g), share_ge1_paper=g.any_paper_union.mean(), mean_papers=round(g.n_papers.mean(),1),
        share_ge1_CA=g.any_ca.mean(), share_ge1_digitized_known=g.any_digitized_known.mean(),
        CA_given_paper=w.any_ca.mean() if len(w) else np.nan, digitized_given_paper=w.any_digitized_known.mean() if len(w) else np.nan,
        free_digitized_given_paper=w.any_digitized_free_known.mean() if len(w) else np.nan,
        incl_KS_newspapers_com_given_paper=w.any_digitized_incl_ks_newspapers_com.mean() if len(w) else np.nan))
C1=p.groupby('state').apply(cov,include_groups=False).reindex(ORDER).reset_index(); out.append(('cov_state',C1))
C2=p.groupby(['state','decade']).apply(cov,include_groups=False).reset_index()
C2['state']=pd.Categorical(C2.state,ORDER); C2=C2.sort_values(['state','decade']); out.append(('cov_state_decade',C2))
# compact pivot: CA given paper by state x decade
pv=C2.pivot(index='state',columns='decade',values='CA_given_paper').reindex(ORDER).reset_index(); out.append(('pivot_ca_given_paper',pv))
pv2=C2.pivot(index='state',columns='decade',values='share_ge1_paper').reindex(ORDER).reset_index(); out.append(('pivot_paper',pv2))
pv3=C2.pivot(index='state',columns='decade',values='digitized_given_paper').reindex(ORDER).reset_index(); out.append(('pivot_dig_given_paper',pv3))
# 3 rural counties with papers but nothing digitized (1870-1922)
q=p[(p.year>=1870)]
pop=pd.to_numeric(p.pop1920,errors='coerce'); p['pop1920n']=pop
g=p[p.year>=1870].groupby(['state','county_fips','county_name']).agg(paper_years=('any_paper_union','sum'),title_years=('n_papers','sum'),
     ca_years=('any_ca','sum'),dig_years=('any_digitized_known','sum'),pop1920=('pop1920n','first')).reset_index()
g['rural']=g.pop1920<40000
g['undigitized_paper_years']=None
nd=p[(p.year>=1870)&(p.any_paper_union==1)&(p.any_digitized_known==0)].groupby('county_fips').size()
g['paper_years_no_digitized']=g.county_fips.map(nd).fillna(0).astype(int)
g=g.drop(columns='undigitized_paper_years')
g.to_csv(U+'county_gaps_1870_1922.csv',index=False)
R=g[g.rural&(g.paper_years>=20)]
rs=R.groupby('state').agg(rural_counties_with_papers=('county_fips','size'),never_any_digitized=('dig_years',lambda s:(s==0).sum()),
     never_any_CA=('ca_years',lambda s:(s==0).sum()),
     mean_share_paper_years_digitized=('dig_years','sum')).reindex(ORDER).reset_index()
rs['share_paper_years_with_digitized']=[ (R[R.state==s].dig_years.sum()/R[R.state==s].paper_years.sum()) if (R.state==s).any() else np.nan for s in rs.state]
rs=rs.drop(columns='mean_share_paper_years_digitized'); out.append(('rural',rs))
top=R[R.dig_years==0].sort_values('title_years',ascending=False).groupby('state').head(5)[['state','county_name','pop1920','paper_years','title_years']]
top['state']=pd.Categorical(top.state,ORDER); top=top.sort_values(['state','title_years'],ascending=[True,False]); out.append(('rural_top',top))
# NE/MI extra-source effect
ex=[]
for st,col in [('NE','n_nebraskaccess_run'),('MI','n_miportal_any')]:
    w=p[(p.state==st)&(p.any_paper_union==1)&(p.year>=1870)]
    ex.append(dict(state=st,paper_county_years_1870_1922=len(w),with_CA=w.any_ca.mean(),with_CA_or_list=w.any_digitized_known.mean(),
        list_only=((w[col]>0)&(w.any_ca==0)).mean()))
out.append(('extra',pd.DataFrame(ex)))
ks=p[(p.state=='KS')&(p.any_paper_union==1)]; out.append(('ks',pd.DataFrame([dict(ks_paper_county_years=len(ks),share_with_KSHS_held_title=ks.ks_kshs_newspapers_com.mean())])))
# decade x state table, all 10 states, 1850-1922 combined numbers
allc=p.groupby('decade').apply(cov,include_groups=False).reset_index(); out.append(('all_states_by_decade',allc))
with open(U+'tables.md','w') as f:
    for k,df in out: f.write(f'### {k}\n\n'+md(df)+'\n')
print(open(U+'tables.md').read())
