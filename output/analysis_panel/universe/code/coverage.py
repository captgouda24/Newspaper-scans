"""titles_universe.csv + CA + NE/MI lists -> county_year_coverage.csv, summary tables"""
import pandas as pd, numpy as np, re, sys, gzip, json
R='/home/user/Newspaper-scans/'; U='/tmp/claude-0/s/621309755768/scratchpad/universe/'
STATES=['KS','NE','IA','OH','MI','MO','IL','IN','WI','MN']
FULL={'KS':'Kansas','NE':'Nebraska','IA':'Iowa','OH':'Ohio','MI':'Michigan','MO':'Missouri','IL':'Illinois','IN':'Indiana','WI':'Wisconsin','MN':'Minnesota'}
Y0,Y1=1850,1922
def norm(s):
    s=str(s).lower().replace('saint ','st ').replace('st. ','st ').replace('ste. ','ste ')
    s=re.sub(r'\b(county|parish|city)\b','',s); return re.sub(r'[^a-z]','',s)
# modern counties
gz=pd.read_csv(R+'data/raw/census/2020_Gaz_counties_national.txt',sep='\t',dtype=str); gz.columns=[c.strip() for c in gz.columns]
gz=gz[gz.USPS.isin(STATES)].copy(); gz['key']=gz.NAME.map(norm)
# St. Louis city vs county: keep both, 'stlouis' -> county; city handled by name 'St. Louis city'
gz.loc[gz.NAME=='St. Louis city','key']='stlouiscity'
cmap={(r.USPS,r.key):r.GEOID for r in gz.itertuples()}
gnis=pd.read_csv(R+'data/national/gazetteer_gnis_us.csv.gz',dtype=str); gnis=gnis[gnis.state.isin(STATES)]
gnis['nk']=gnis.name.map(norm); gmap=gnis.drop_duplicates(['state','nk']).set_index(['state','nk']).county_fips5.to_dict()
def fips(st,county,city):
    for c in str(county).split(';'):
        k=norm(c)
        if st=='MO' and k=='stlouis' and norm(str(city).split(';')[0])=='stlouis': return cmap.get(('MO','stlouiscity'))
        if (st,k) in cmap: return cmap[(st,k)]
    for c in str(city).split(';'):
        if (st,norm(c)) in gmap: return gmap[(st,norm(c))]
    return None
# ---- universe
t=pd.read_csv(U+'titles_universe_raw.csv',dtype={'lccn':str,'oclc':str,'form_of_item':str})
t['form_of_item']=t.form_of_item.fillna(' ')
t['format_variant']=t.form_of_item.map({'o':'online','s':'electronic','a':'microfilm','b':'microfiche','r':'reprint'}).fillna('')
t['end_imputed']=(t.end_year.isna()&(t.current==0)).astype(int)
t.loc[t.current==1,'end_year']=2026
cal=pd.read_csv(R+'data/raw/ca_titles.csv',dtype={'lccn':str}).lccn
t['in_ca']=t.lccn.isin(set(cal)).astype(int)
t['location_state']=t.places_states.fillna('')
t['institutions']=t.holding_institutions.fillna('')
t['county_fips']=[fips(s,c,ci) for s,c,ci in zip(t.state,t.county,t.city)]
NEWS={'weekly','semiweekly','daily','triweekly','three times a week','biweekly','semi-weekly'}
def fcls(f):
    fs=set(str(f).split(';'))
    if 'daily' in fs: return 'daily'
    if fs & {'semiweekly','triweekly','three times a week'}: return 'semi/tri-weekly'
    if 'weekly' in fs: return 'weekly'
    if f!=f or f=='': return 'unknown'
    return 'other'
t['freq_class']=t.frequency.map(fcls)
def central(raw,lo_default):
    r=str(raw).strip("'")
    if not re.fullmatch(r'[0-9u]{4}',r) or r.startswith('u') or r=='9999': return np.nan
    k=r.count('u'); base=int(r.replace('u','0'))
    return base+(lo_default if k==0 else {1:lo_default*9//9,2:lo_default*99//9}.get(k,0)) if False else base
def mid(raw):
    r=str(raw).strip("'")
    if not re.fullmatch(r'[0-9u]{4}',r) or r.startswith('u'): return np.nan
    k=r.count('u'); return int(r.replace('u','0'))+{0:0,1:5,2:50,3:500}[k]
def low(raw):
    r=str(raw).strip("'")
    if not re.fullmatch(r'[0-9u]{4}',r) or r.startswith('u') or r=='9999': return np.nan
    return int(r.replace('u','0'))
# dates used: start = midpoint of an uncertain start ('186u' -> 1865); end = lower bound of an uncertain end ('188u' -> 1880),
# never before start; ongoing ('9999'/status c) -> 2026; unknown end -> start year only (counts one year)
t['start_year_used']=t.date1_raw.map(mid)
t['end_year_used']=t.date2_raw.map(low)
t.loc[t.current==1,'end_year_used']=2026
t['end_year_used']=np.fmax(t.end_year_used.fillna(t.start_year_used),t.start_year_used)
t['in_scope']=((t.format_variant=='')&(t.freq_class.isin(['daily','semi/tri-weekly','weekly']))&t.start_year_used.notna()
               &(t.start_year_used<=Y1)&(t.end_year_used>=Y0)&t.apply(lambda r: FULL[r.state] in r.location_state.split(';') or r.location_state=='',axis=1)).astype(int)
t.drop(columns=['location_state','institutions']).to_csv(U+'titles_universe.csv',index=False)
u=t[(t.in_scope==1)&t.county_fips.notna()]
print('unmatched county in scope',((t.in_scope==1)&t.county_fips.isna()).sum(),file=sys.stderr)
rows=[]
for r in u.itertuples():
    for y in range(int(max(r.start_year_used,Y0)),int(min(r.end_year_used,Y1))+1):
        rows.append((r.state,r.county_fips,y,r.lccn,r.freq_class,r.language,int(r.start_uncertain or r.end_uncertain or r.end_imputed),
                     int(r.state=='KS' and 'NPT' in str(r.institutions).split(';'))))
ty=pd.DataFrame(rows,columns=['state','county_fips','year','lccn','freq','language','uncertain','kshs'])
# ---- CA years with issues
ca=pd.read_csv(R+'data/raw/ca_titles.csv',dtype={'lccn':str}); ca=ca[ca.state.isin(FULL.values())]
inv={v:k for k,v in FULL.items()}; ca['st']=ca.state.map(inv)
ca['county_fips']=[fips(s,c,ci) for s,c,ci in zip(ca.st,ca.county,ca.city)]
cy=pd.read_csv(R+'data/raw/ca_title_year_issues_1850_1922.csv',dtype={'lccn':str}); cy=cy[(cy.n_issues>0)&cy.year.between(Y0,Y1)]
cay=cy.merge(ca[['lccn','st','county_fips']],on='lccn')
ca_cy=cay.groupby(['county_fips','year']).agg(n_ca_titles=('lccn','nunique'),ca_issues=('n_issues','sum')).reset_index()
# ---- Nebraska (NebraskAccess list) runs
ne=pd.read_csv(R+'output/analysis_panel/nebraska/town_year_titles.csv.gz')
ne['county_fips']=[fips('NE',c,ci) for c,ci in zip(ne.county,ne.town)]
ne_any=ne.groupby(['county_fips','year']).title.nunique().rename('n_nebraskaccess_any')
ne_run=ne[ne.run==True].groupby(['county_fips','year']).title.nunique().rename('n_nebraskaccess_run')
# ---- Michigan portal (CMU Clarke), excluding CA-hosted entries
mi=pd.read_csv(U+'mi/mi_portal.csv'); mi=mi[mi.y0.notna()&~mi.host.fillna('').str.contains('chroniclingamerica|loc.gov')]
mi['county_fips']=[fips('MI',c,'') for c in mi.county]
mr=[(r.county_fips,y,r.access) for r in mi.itertuples() if r.county_fips for y in range(int(max(r.y0,Y0)),int(min(r.y1 if r.y1==r.y1 else r.y0,Y1))+1)]
mr=pd.DataFrame(mr,columns=['county_fips','year','access'])
mi_any=mr.groupby(['county_fips','year']).size().rename('n_miportal_any')
mi_free=mr[mr.access.isin(['Free','Hybrid'])].groupby(['county_fips','year']).size().rename('n_miportal_free')
# ---- panel
pop=pd.read_csv(R+'data/raw/census/cencounts.csv',dtype={'fips':str})[['fips','pop1900','pop1920']]
grid=pd.DataFrame([(r.USPS,r.GEOID,r.NAME,y) for r in gz.itertuples() for y in range(Y0,Y1+1)],columns=['state','county_fips','county_name','year'])
agg=ty.groupby(['county_fips','year']).agg(n_papers=('lccn','nunique'),
     n_weekly=('freq',lambda s:(s=='weekly').sum()),n_daily=('freq',lambda s:(s=='daily').sum()),
     n_nonenglish=('language',lambda s:(~s.fillna('english').str.contains('eng')).sum()),
     n_uncertain_dates=('uncertain','sum'),n_kshs_held=('kshs','sum')).reset_index()
# directory says digitized (CA) per title regardless of year
p=grid.merge(agg,on=['county_fips','year'],how='left').merge(ca_cy,on=['county_fips','year'],how='left')
for s in (ne_any,ne_run,mi_any,mi_free): p=p.merge(s.reset_index(),on=['county_fips','year'],how='left')
p=p.merge(pop.rename(columns={'fips':'county_fips'}),on='county_fips',how='left')
num=[c for c in p.columns if c.startswith('n_') or c=='ca_issues']; p[num]=p[num].fillna(0).astype(int)
p['any_paper']=(p.n_papers>0).astype(int); p['any_ca']=(p.n_ca_titles>0).astype(int)
p['any_digitized_known']=((p.n_ca_titles>0)|(p.n_nebraskaccess_run>0)|(p.n_miportal_any>0)).astype(int)
p['any_digitized_free_known']=((p.n_ca_titles>0)|(p.n_nebraskaccess_run>0)|(p.n_miportal_free>0)).astype(int)
p['ks_kshs_newspapers_com']=((p.state=='KS')&(p.n_kshs_held>0)).astype(int)
p['any_paper_union']=((p.any_paper==1)|(p.any_ca==1)|(p.n_nebraskaccess_run>0)|(p.n_miportal_any>0)).astype(int)
p['any_digitized_incl_ks_newspapers_com']=((p.any_digitized_known==1)|(p.ks_kshs_newspapers_com==1)).astype(int)
p=p.drop(columns=['pop1900']).rename(columns={'n_kshs_held':'n_ks_titles_held_by_kshs'})
p.to_csv(U+'county_year_coverage.csv',index=False)
ty.to_csv(U+'work_title_years.csv.gz',index=False)
print(len(p),file=sys.stderr)
