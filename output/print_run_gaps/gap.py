"""Print-run gap analysis: five focus states, 1870-1922. Inputs in U (copied from branches); outputs in OUT."""
import pandas as pd, numpy as np, re, collections, difflib, gzip, json
U = '/tmp/claude-0/s/436876487249/scratchpad/runs/u/'
OUT = '/tmp/claude-0/s/436876487249/scratchpad/runs/'
R = '/home/user/ns-main/'
Y0, Y1 = 1870, 1922
YEARS = range(Y0, Y1 + 1)
FIVE = {'Kansas': 'KS', 'Nebraska': 'NE', 'Iowa': 'IA', 'Ohio': 'OH', 'Michigan': 'MI'}
AB = {v: k for k, v in FIVE.items()}

def ntown(s):
    if not isinstance(s, str): return ''
    s = s.lower().strip()
    s = re.sub(r'\bsaint\b', 'st', s); s = re.sub(r'\bmount\b', 'mt', s); s = re.sub(r'\bfort\b', 'ft', s)
    return re.sub(r'[^a-z]', '', s)

def ntitle(s):
    if not isinstance(s, str): return ''
    s = re.sub(r'\(.*?\)', ' ', s.lower()); s = re.sub(r'\b1[0-9]{3}-[0-9?]{4}\b', ' ', s)
    s = re.sub(r'[^a-z ]', ' ', s)
    w = [x for x in s.split() if x not in ('the', 'and', 'weekly', 'daily', 'semi', 'tri', 'county', 'of', 'a')]
    return ' '.join(w)

def sim(a, b):
    a, b = ntitle(a), ntitle(b)
    if not a or not b: return 0.0
    ta, tb = set(a.split()), set(b.split())
    j = len(ta & tb) / max(1, len(ta | tb))
    return max(j, difflib.SequenceMatcher(None, a, b).ratio())

# ---------------- CA ----------------
ca = pd.read_csv(R + 'data/raw/ca_titles.csv', dtype=str)
cy = pd.read_csv(R + 'data/raw/ca_title_year_issues_1850_1922.csv', dtype={'lccn': str})
cy = cy[cy.n_issues > 0]
ca_years = cy.groupby('lccn').apply(lambda d: dict(zip(d.year, zip(d.n_issues, d.n_pages)))).to_dict()
# issues per week per CA title (weekly=1, semi=2, daily=6)
p90 = cy.groupby('lccn').n_issues.quantile(.9)
ipw = (p90 / 52).round().clip(lower=1).to_dict()
ppi = (cy.groupby('lccn').n_pages.sum() / cy.groupby('lccn').n_issues.sum()).to_dict()

def held_weeks(l, y):
    v = ca_years.get(l, {}).get(y)
    if not v: return 0.0
    return min(52.0, v[0] / ipw.get(l, 1))

# focus 269
idx = pd.read_csv(U + 'iml.tsv.gz', sep='\t', dtype=str, usecols=['lccn'])
L = set(idx.lccn)
foc = ca[ca.lccn.isin(L) & ca.state.isin(FIVE)].copy()
foc = foc[~foc.title.str.contains(r'Colo\.\)')]  # Julesburg CO, filed under NE in ca_titles.csv
assert len(foc) == 269, len(foc)

# ---------------- directory ----------------
u = pd.read_csv(U + 'titles_universe.csv', dtype=str)
u = u[u.lccn.notna()].drop_duplicates('lccn')
u5 = u[u.state.isin(AB) & (u.format_variant.isna())].copy()
for c in ['start_year_used', 'end_year_used', 'n_microfilm_holdings']:
    u5[c] = pd.to_numeric(u5[c], errors='coerce')
u5['towns'] = u5.city.fillna('').apply(lambda s: {ntown(x) for x in s.split(';') if ntown(x)})

# CA records not in the directory: add from ca_titles (span from title string)
def title_span(t):
    m = re.search(r'\)\s*(\d{4})-(\d{4}|\?\?\?\?|\d{2}\?\?|\d{3}\?)\s*$', t or '')
    if not m: return (np.nan, np.nan)
    a = int(m.group(1)); b = m.group(2)
    b = int(b) if b.isdigit() else (2026 if b == '????' else int(b.replace('?', '0')))
    return (a, b)

rows = []
for _, r in ca[ca.state.isin(FIVE) & ~ca.lccn.isin(u5.lccn)].iterrows():
    a, b = title_span(r.title)
    rows.append(dict(lccn=r.lccn, state=FIVE[r.state], title=r.title, city=r.city, start_year_used=a, end_year_used=b,
                     preceding=None, succeeding=None, in_scope='ca_only', towns={ntown(x) for x in str(r.city).split(';') if ntown(x)}, freq_class='unknown',
                     n_microfilm_holdings=np.nan, holding_institutions=None, county_fips=None, date2_raw='', end_uncertain='0'))
u5 = pd.concat([u5, pd.DataFrame(rows)], ignore_index=True)
# add CA towns to directory records that are in CA (directory city is sometimes blank)
catown = {l: {ntown(x) for x in str(c).split(';') if ntown(x)} for l, c in zip(ca.lccn, ca.city)}
u5['towns'] = [t | catown.get(l, set()) for l, t in zip(u5.lccn, u5.towns)]
rec = u5.set_index('lccn')

def years_of(r):
    a, b = r.start_year_used, r.end_year_used
    if pd.isna(a): return set()
    if pd.isna(b): b = a
    return set(range(int(max(a, Y0)), int(min(b, Y1)) + 1))
rec['yrs'] = [years_of(r) for r in rec.itertuples()]

# ---------------- lineages (same-town title chains) ----------------
par = {l: l for l in rec.index}
def find(x):
    while par[x] != x:
        par[x] = par[par[x]]; x = par[x]
    return x
nedge = nrej = 0
for l, r in rec.iterrows():
    for col in ('preceding', 'succeeding'):
        if not isinstance(r[col], str): continue
        for m in r[col].split(';'):
            m = m.strip()
            if m not in par or m == l: continue
            t1, t2 = r.towns, rec.at[m, 'towns']
            if t1 and t2 and not (t1 & t2): nrej += 1; continue
            nedge += 1; par[find(l)] = find(m)
rec['lineage'] = [find(l) for l in rec.index]
print('links used', nedge, 'cross-town links rejected', nrej)
lin_members = rec.groupby('lineage').apply(lambda d: list(d.index)).to_dict()

def lin_info(lid):
    mem = lin_members[lid]
    pub = set().union(*[rec.at[m, 'yrs'] for m in mem])
    held = collections.defaultdict(float); held_by = collections.defaultdict(list)
    for m in mem:
        for y in ca_years.get(m, {}):
            if Y0 <= y <= Y1:
                held[y] = max(held[y], held_weeks(m, y)); held_by[y].append(m)
    return mem, pub, held

# ---------------- part 1: the 269 ----------------
foc['ab'] = foc.state.map(FIVE)
out = []
for r in foc.itertuples():
    l = r.lccn; d = rec.loc[l]
    own_pub = d.yrs
    own_held = {y for y in ca_years.get(l, {}) if Y0 <= y <= Y1}
    lid = d.lineage; mem, pub, held = lin_info(lid)
    pub_all = pub | set(held)  # held years outside the catalogued span count as published
    own_pub_all = own_pub | own_held
    hw = sum(held.values())
    out.append(dict(
        lccn=l, state=r.ab, title=r.title, town=r.city, county=r.county, freq=d.freq_class,
        dir_start=d.start_year_used, dir_end=d.end_year_used, date2_raw=d.date2_raw, end_uncertain=d.end_uncertain,
        in_directory=d.in_scope != 'ca_only',
        own_pub_years=len(own_pub_all), own_held_years=len(own_held), own_missing_years=len(own_pub_all - own_held),
        lineage=lid, lineage_n_titles=len(mem), lineage_titles='; '.join(rec.loc[mem, 'title'].str.slice(0, 60)),
        lineage_ca_lccns=';'.join(m for m in mem if m in ca_years),
        lin_pub_years=len(pub_all), lin_held_years=len(set(held)), lin_missing_years=len(pub_all - set(held)),
        lin_pub_weeks=52 * len(pub_all), lin_held_weeks=round(hw), lin_missing_weeks=round(52 * len(pub_all) - hw),
        held_first=min(held) if held else None, held_last=max(held) if held else None,
        missing_years=','.join(map(str, sorted(pub_all - set(held)))),
        pages_per_issue=round(ppi.get(l, 4), 1),
    ))
P = pd.DataFrame(out)
P.to_csv(OUT + 'focus269_paper_gaps.csv', index=False)

# lineage-level dedupe (several focus LCCNs can share one lineage)
PL = P.sort_values('lin_held_years', ascending=False).drop_duplicates('lineage')
print('focus LCCNs', len(P), 'distinct lineages', len(PL))

def dist(s):
    return f"{s.median():.0f} [{s.quantile(.25):.0f}-{s.quantile(.75):.0f}]"
tab1 = []
for st, g in list(P.groupby('state')) + [('ALL', P)]:
    gl = PL[PL.lccn.isin(g.lccn)] if st != 'ALL' else PL
    tab1.append(dict(state=st, ca_titles=len(g), lineages=len(gl),
        own_pub_years=g.own_pub_years.sum(), own_held=g.own_held_years.sum(), own_missing=g.own_missing_years.sum(),
        own_share_held=g.own_held_years.sum() / g.own_pub_years.sum(),
        lin_pub_years=gl.lin_pub_years.sum(), lin_held=gl.lin_held_years.sum(), lin_missing=gl.lin_missing_years.sum(),
        lin_share_held=gl.lin_held_years.sum() / gl.lin_pub_years.sum(),
        lin_missing_weeks=gl.lin_missing_weeks.sum(),
        held_yrs_med_iqr=dist(g.own_held_years), lin_pub_yrs_med_iqr=dist(gl.lin_pub_years),
        lin_share_med=f"{(gl.lin_held_years / gl.lin_pub_years).median():.0%}",
        n_full_run_ge90=(gl.lin_held_years / gl.lin_pub_years >= .9).sum(),
        n_lt25=(gl.lin_held_years / gl.lin_pub_years < .25).sum()))
T1 = pd.DataFrame(tab1); T1.to_csv(OUT + 'table1_focus_by_state.csv', index=False)
print(T1.to_string())
bins = pd.cut(PL.lin_held_years / PL.lin_pub_years, [0, .1, .25, .5, .75, .9, 1.0001], right=False)
D = pd.crosstab(PL.state, bins); D.to_csv(OUT + 'table1b_share_held_distribution.csv'); print(D)
D2 = pd.crosstab(P.state, pd.cut(P.own_held_years, [0, 1, 3, 5, 10, 20, 54], right=False)); D2.to_csv(OUT + 'table1c_held_years_distribution.csv'); print(D2)

# ---------------- part 2: universe ----------------
ins = rec[(rec.in_scope == '1')]
yrs_rows = []
for l, r in ins.iterrows():
    cayrs = set(ca_years.get(l, {}))
    for y in r.yrs | {y for y in cayrs if Y0 <= y <= Y1 and r.yrs}:
        yrs_rows.append((r.state, l, r.lineage, y, y in cayrs, r.county_fips, frozenset(r.towns)))
TY = pd.DataFrame(yrs_rows, columns=['state', 'lccn', 'lineage', 'year', 'in_ca', 'fips', 'towns'])
# lineage-years
LY = TY.groupby(['state', 'lineage', 'year']).in_ca.max().reset_index()
# towns
ca5 = ca[ca.state.isin(FIVE)].copy(); ca5['ab'] = ca5.state.map(FIVE); ca_town_any = {(r.ab, t) for r in ca5.itertuples() if any(Y0 <= y <= Y1 for y in ca_years.get(r.lccn, {})) for t in catown.get(r.lccn, set())}
mc = pd.read_csv(R + 'data/market_cities.csv'); mc = mc[mc.exclude == 1]
mcity = {(FIVE.get(s), ntown(c)) for s, c in zip(mc.state, mc.city)}
town_rec = collections.defaultdict(set)
for l, r in ins.iterrows():
    if r.yrs:
        for t in r.towns: town_rec[(r.state, t)].add(l)
cyc = pd.read_csv(U + 'county_year_coverage.csv', dtype={'county_fips': str})
cyc = cyc[cyc.state.isin(AB) & cyc.year.between(Y0, Y1)]
tab2 = []
for st in ['KS', 'NE', 'IA', 'OH', 'MI']:
    a = TY[TY.state == st]; b = LY[LY.state == st]
    towns = [k for k in town_rec if k[0] == st]
    nocat = [k for k in towns if k not in ca_town_any]
    cc = cyc[cyc.state == st].groupby('county_fips').agg(p=('any_paper_union', 'max'), c=('any_ca', 'max'), d=('any_digitized_known', 'max'))
    tab2.append(dict(state=st, records_alive=a.lccn.nunique(), lineages_alive=b.lineage.nunique(),
        title_years=len(a), title_years_in_ca=int(a.in_ca.sum()), share_title_years=a.in_ca.mean(),
        lineage_years=len(b), lineage_years_in_ca=int(b.in_ca.sum()), share_lineage_years=b.in_ca.mean(),
        towns_with_paper=len(towns), towns_no_ca=len(nocat), share_towns_no_ca=len(nocat) / len(towns),
        counties_with_paper=int((cc.p == 1).sum()), counties_no_ca=int(((cc.p == 1) & (cc.c == 0)).sum()),
        counties_no_digitized_known=int(((cc.p == 1) & (cc.d == 0)).sum())))
T2 = pd.DataFrame(tab2); T2.to_csv(OUT + 'table2_universe_by_state.csv', index=False); print(T2.to_string())
TY.drop(columns='towns').to_csv(OUT + 'universe_title_years.csv.gz', index=False)
# list of towns with no CA paper, by title-years
tl = []
for k, ls in town_rec.items():
    if k in ca_town_any: continue
    ty = sum(len(rec.at[l, 'yrs']) for l in ls)
    tl.append(dict(state=k[0], town_key=k[1], n_records=len(ls), title_years=ty,
                   example_titles='; '.join(sorted(rec.loc[list(ls), 'title'].astype(str))[:4]),
                   town_name=rec.at[next(iter(ls)), 'city']))
pd.DataFrame(tl).sort_values(['state', 'title_years'], ascending=[True, False]).to_csv(OUT + 'towns_without_ca_paper.csv', index=False)

# save for part 3/4
P.to_pickle(OUT + 'u/P.pkl'); rec.to_pickle(OUT + 'u/rec.pkl')
json.dump({k: list(v) for k, v in lin_members.items()}, open(OUT + 'u/lin_members.json', 'w'))
