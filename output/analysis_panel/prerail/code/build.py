"""Pre-rail newspaper coverage in Chronicling America: per title and per town.
Run: nice -n 19 python3 -I build.py <repo> <workdir>
"""
import sys, re, unicodedata, json
import numpy as np, pandas as pd

REPO, W = sys.argv[1], sys.argv[2]
ST = {'Alabama':'AL','Alaska':'AK','Arizona':'AZ','Arkansas':'AR','California':'CA','Colorado':'CO','Connecticut':'CT',
'Delaware':'DE','District of Columbia':'DC','Florida':'FL','Georgia':'GA','Hawaii':'HI','Idaho':'ID','Illinois':'IL',
'Indiana':'IN','Iowa':'IA','Kansas':'KS','Kentucky':'KY','Louisiana':'LA','Maine':'ME','Maryland':'MD',
'Massachusetts':'MA','Michigan':'MI','Minnesota':'MN','Mississippi':'MS','Missouri':'MO','Montana':'MT',
'Nebraska':'NE','Nevada':'NV','New Hampshire':'NH','New Jersey':'NJ','New Mexico':'NM','New York':'NY',
'North Carolina':'NC','North Dakota':'ND','Ohio':'OH','Oklahoma':'OK','Oregon':'OR','Pennsylvania':'PA',
'Rhode Island':'RI','South Carolina':'SC','South Dakota':'SD','Tennessee':'TN','Texas':'TX','Utah':'UT',
'Vermont':'VT','Virginia':'VA','Washington':'WA','West Virginia':'WV','Wisconsin':'WI','Wyoming':'WY',
'Puerto Rico':'PR','Virgin Islands':'VI','Indian Territory':'OK','Piedmont':'XX'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r"\bsainte?\b", 'st', s); s = re.sub(r"\bste\b", 'st', s); s = re.sub(r"\bmount\b", 'mt', s)
    s = re.sub(r"\bfort\b", 'ft', s)
    s = re.sub(r"\b(city|village|town|borough|township|court house|courthouse)\b", '', s)
    return re.sub(r'[^a-z]', '', s)


def hav(lat1, lon1, lat2, lon2):
    r = np.pi / 180
    a = np.sin((lat2 - lat1) * r / 2) ** 2 + np.cos(lat1 * r) * np.cos(lat2 * r) * np.sin((lon2 - lon1) * r / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


# ---------------- titles, coord fixes ----------------
t = pd.read_csv(f'{REPO}/data/raw/ca_titles.csv', dtype={'lccn': str})
fx = pd.read_csv(f'{REPO}/data/ref/ca_title_coord_fixes.csv', dtype={'lccn': str}).set_index('lccn')
t['coord_fixed'] = t.lccn.isin(fx.index)
for l, r in fx.iterrows():
    m = t.lccn == l
    t.loc[m, ['lat', 'lon']] = [r.lat, r.lon]; t.loc[m, 'city'] = r.town; t.loc[m, 'county'] = r.county
t['multi_place'] = t.city.fillna('').str.contains(';') | t.lccn.duplicated(keep=False)
t['paren'] = t.title.str.extract(r'\(([^()]*)\)\s*[\d?]{4}', expand=False).fillna('')


def pick(r):
    cs = str(r.city).split(';') if pd.notna(r.city) else ['']
    cos = str(r.county).split(';') if pd.notna(r.county) else ['']
    pn = norm(r.paren)
    for i, c in enumerate(cs):
        if c and norm(c) and norm(c) in pn:
            return c, cos[i] if i < len(cos) else cos[0], True
    return cs[0], cos[0], False


pk = t.apply(pick, axis=1, result_type='expand')
t['city'], t['county'], t['city_in_title'] = pk[0], pk[1], pk[2]
# one row per lccn: prefer the state row whose city is named in the title
t = t.sort_values('city_in_title', ascending=False, kind='stable').drop_duplicates('lccn').sort_index()
t['st'] = t.state.map(ST)

# ---------------- GNIS + rail ----------------
ra = pd.read_csv(f'{REPO}/data/national/town_rail_arrival.csv.gz', dtype={'gnis_id': str})
ra['k'] = ra.name.map(norm); ra['ck'] = ra.county.fillna('').map(norm)

# ---------------- paper -> town (dun_near paper_towns, then own match) ----------------
pt = pd.read_csv(f'{W}/paper_towns.csv', dtype=str)
pt = pt[pt.gnis_id.notna() & pt.match.isin(['gnis_name_county', 'gnis_name_near'])]
l2g = {l: (g, m) for g, m, ls in zip(pt.gnis_id, pt.match, pt.lccns) for l in ls.split()}
by_state = {s: g for s, g in ra.groupby('state')}
gid, how, dkm = [], [], []
for r in t.itertuples():
    if r.lccn in l2g and not r.coord_fixed:
        g, m = l2g[r.lccn]; gid.append(g); how.append('dun_near:' + m)
        rr = ra[ra.gnis_id == g]
        dkm.append(float(hav(r.lat, r.lon, rr.lat.iloc[0], rr.lon.iloc[0])) if len(rr) and pd.notna(r.lat) else np.nan); continue
    g = by_state.get(r.st)
    if g is None or pd.isna(r.city):
        gid.append(None); how.append('none'); dkm.append(np.nan); continue
    c = g[g.k == norm(r.city)]
    cc = c[c.ck == norm(r.county)] if pd.notna(r.county) else c.iloc[0:0]
    for cand, lab in ((cc, 'name_county'), (c, 'name_state')):
        if len(cand):
            d = hav(r.lat, r.lon, cand.lat.values, cand.lon.values) if pd.notna(r.lat) else np.zeros(len(cand))
            i = int(np.argmin(d))
            if lab == 'name_state' and d[i] > 40:
                continue
            gid.append(cand.gnis_id.iloc[i]); how.append(lab); dkm.append(float(d[i])); break
    else:
        if pd.notna(r.lat):
            d = hav(r.lat, r.lon, g.lat.values, g.lon.values); i = int(np.argmin(d))
            if d[i] <= 5:
                gid.append(g.gnis_id.iloc[i]); how.append('nearest_point'); dkm.append(float(d[i])); continue
        gid.append(None); how.append('none'); dkm.append(np.nan)
t['gnis_id'] = gid; t['match'] = how; t['match_km'] = np.round(dkm, 1)

cols = ['gnis_id', 'name', 'state', 'county', 'earliest_year_lower', 'earliest_year_upper', 'exact', 'source',
        'second_rr_year_lower', 'second_rr_year_upper', 'line_name']
t = t.merge(ra[cols].rename(columns={'name': 'gnis_name', 'state': 'gnis_state', 'county': 'gnis_county'}),
            on='gnis_id', how='left')
pw = pd.read_csv(f'{REPO}/output/rail_arrival/pilot_wiki_years.csv', dtype={'gnis_id': str})[['gnis_id', 'narrowed_year']]
t = t.merge(pw.dropna().drop_duplicates('gnis_id'), on='gnis_id', how='left')

# ---------------- issues ----------------
ix = pd.read_csv(f'{REPO}/data/ads/issue_index/all_ca_1850_1922.tsv.gz', sep='\t',
                 usecols=['date', 'lccn', 'edition', 'n_pages'], dtype={'lccn': str, 'date': str})
ix['year'] = ix.date.str[:4].astype(int); ix['ym'] = ix.date.str[:7]
pre1850 = None
try:
    pre1850 = pd.read_csv(f'{W}/pre1850_issues.csv.gz', dtype={'lccn': str, 'date': str})
    pre1850['year'] = pre1850.date.str[:4].astype(int); pre1850['ym'] = pre1850.date.str[:7]
    ix = pd.concat([ix, pre1850[pre1850.year < 1850][['date', 'lccn', 'n_pages', 'year', 'ym']]], ignore_index=True)
except FileNotFoundError:
    pass
fetched = set(pre1850.lccn) if pre1850 is not None else set()
t['first_year'] = pd.to_numeric(t.first_issue.str[:4], errors='coerce')
t['pre1850_unknown'] = (t.first_year < 1850) & ~t.lccn.isin(fetched)

# ---------------- market evidence ----------------
rows = pd.read_parquet(f'{REPO}/output/analysis_panel/rows.parquet', columns=['lccn', 'issue', 'date'])
mk = rows.groupby('lccn').agg(price_issues=('issue', 'nunique'), price_first=('date', 'min')).reset_index()
mk['price_first'] = mk.price_first.astype(str).str[:4]
rd = pd.Series(open(f'{W}/ml_read.txt').read().split())
rd = rd.str.extract(r'^ML_(.+)_(\d{8})e\d+$').dropna()
rdn = rd.groupby(0).size().rename('ml_issues_read').reset_index().rename(columns={0: 'lccn'})
t = t.merge(mk, on='lccn', how='left').merge(rdn, on='lccn', how='left')
t[['price_issues', 'ml_issues_read']] = t[['price_issues', 'ml_issues_read']].fillna(0).astype(int)

# ---------------- per-title windows ----------------
L = ix.merge(t[['lccn', 'earliest_year_lower', 'earliest_year_upper', 'second_rr_year_lower',
               'second_rr_year_upper']], on='lccn', how='inner')


def windows(df, lo, up, tag):
    d = df[df[lo].notna()]
    y, a, b = d.year, d[lo], d[up]
    out = pd.DataFrame({'lccn': d.lccn,
                        f'{tag}pre': y < a, f'{tag}in': (y >= a) & (y <= b), f'{tag}post10': (y > b) & (y <= b + 10),
                        f'{tag}pre_lt1870': (y < a) & (y < 1870), f'{tag}post10_lt1870': (y > b) & (y <= b + 10) & (y < 1870),
                        f'{tag}pre_w5': (y < a) & (y >= a - 5), f'{tag}pre_w10': (y < a) & (y >= a - 10)})
    g = out.groupby('lccn').sum()
    g.columns = ['n_' + c for c in g.columns]
    # distinct years each side
    yy = pd.DataFrame({'lccn': d.lccn, 'year': y, 'pre': y < a, 'post': (y > b) & (y <= b + 10)})
    g[f'{tag}pre_years'] = yy[yy.pre].groupby('lccn').year.nunique()
    g[f'{tag}post_years'] = yy[yy.post].groupby('lccn').year.nunique()
    g[f'{tag}pre_first'] = yy[yy.pre].groupby('lccn').year.min()
    return g.fillna(0)


g1 = windows(L, 'earliest_year_lower', 'earliest_year_upper', 'r1_')
g2 = windows(L, 'second_rr_year_lower', 'second_rr_year_upper', 'r2_')
tot = ix.groupby('lccn').agg(issues_1850_1922=('date', 'size'), issues_lt1870=('year', lambda s: int((s < 1870).sum())))
T = t.merge(tot, on='lccn', how='left').merge(g1, on='lccn', how='left').merge(g2, on='lccn', how='left')
num = [c for c in T.columns if c.startswith(('n_r1', 'n_r2', 'r1_', 'r2_', 'issues_'))]
for c in num:
    if c not in ('r1_pre_first', 'r2_pre_first'):
        T[c] = T[c].fillna(0).astype(int)
import difflib
T['title_place_ok'] = [bool(n) and (norm(n) in norm(p) or norm(p.split(',')[0]) in norm(n) or difflib.SequenceMatcher(None, norm(n), norm(p.split(',')[0].split('[')[0])).ratio() >= 0.75) for n, p in zip(T.gnis_name.fillna(''), T.paren)]
T['place_far'] = (T.match_km > 25) | (T.gnis_id.notna() & ~T.title_place_ok)   # CA coordinate > 25 km from the matched town: paper moved or place ambiguous
T['moved_or_multi'] = T.coord_fixed | T.multi_place | T.place_far
T['predates_rail_yrs'] = (T.earliest_year_lower - T.first_year).where(T.earliest_year_lower.notna())
T.to_csv(f'{W}/titles_prerail.csv', index=False)

# ---------------- per-town aggregation ----------------
key = T[T.gnis_id.notna() & ~T.place_far][['lccn', 'gnis_id']]
LT = L.merge(key, on='lccn')
LT = LT.merge(ra[['gnis_id', 'name', 'state']], on='gnis_id')


def town_windows(lo, up, tag):
    d = LT[LT[lo].notna()].copy()
    y, a, b = d.year, d[lo], d[up]
    d['pre'] = y < a; d['in'] = (y >= a) & (y <= b); d['post'] = (y > b) & (y <= b + 10)
    d['pre_lt1870'] = d.pre & (y < 1870); d['post_lt1870'] = d.post & (y < 1870)
    d['w10'] = d.pre & (y >= a - 10); d['w5'] = d.pre & (y >= a - 5)
    g = d.groupby('gnis_id')
    o = pd.DataFrame({f'{tag}pre': g.pre.sum(), f'{tag}in': g['in'].sum(), f'{tag}post10': g.post.sum(),
                      f'{tag}pre_lt1870': g.pre_lt1870.sum(), f'{tag}post10_lt1870': g.post_lt1870.sum(),
                      f'{tag}pre_ge1870': g.pre.sum() - g.pre_lt1870.sum(),
                      f'{tag}post10_ge1870': g.post.sum() - g.post_lt1870.sum()})
    o[f'{tag}pre_years'] = d[d.pre].groupby('gnis_id').year.nunique()
    o[f'{tag}post_years'] = d[d.post].groupby('gnis_id').year.nunique()
    o[f'{tag}pre_first_year'] = d[d.pre].groupby('gnis_id').year.min()
    # monthly-sample reading cost: one issue per town-month
    for w in ('w5', 'w10'):
        o[f'{tag}months_pre_{w}'] = d[d[w]].groupby('gnis_id').ym.nunique()
        o[f'{tag}pages_pre_{w}'] = d[d[w]].drop_duplicates(['gnis_id', 'ym']).groupby('gnis_id').n_pages.sum()
    o[f'{tag}months_post10'] = d[d.post].groupby('gnis_id').ym.nunique()
    o[f'{tag}months_post10_lt1870'] = d[d.post_lt1870].groupby('gnis_id').ym.nunique()
    o[f'{tag}months_pre_w10_lt1870'] = d[d.w10 & (d.year < 1870)].groupby('gnis_id').ym.nunique()
    return o


o1 = town_windows('earliest_year_lower', 'earliest_year_upper', 'r1_')
o2 = town_windows('second_rr_year_lower', 'second_rr_year_upper', 'r2_')
agg = T[T.gnis_id.notna() & ~T.place_far].groupby('gnis_id').agg(
    n_titles=('lccn', 'size'), lccns=('lccn', ' '.join), first_issue=('first_issue', 'min'),
    price_issues=('price_issues', 'sum'), price_first=('price_first', 'min'), ml_issues_read=('ml_issues_read', 'sum'),
    pre1850_unknown=('pre1850_unknown', 'any'), moved_or_multi=('moved_or_multi', 'any'),
    match_km=('match_km', 'max'), titles=('title', lambda s: ' | '.join(s.str.slice(0, 60))))
tw = ra.set_index('gnis_id')[['name', 'state', 'county', 'earliest_year_lower', 'earliest_year_upper', 'exact', 'source',
                              'second_rr_year_lower', 'second_rr_year_upper']].join(agg, how='inner')
tw = tw.join(pw.dropna().drop_duplicates('gnis_id').set_index('gnis_id'))
tw = tw.join(o1).join(o2)
for c in tw.columns:
    if c.startswith(('r1_', 'r2_')) and 'first' not in c:
        tw[c] = tw[c].fillna(0).astype(int)
tw['has_prices'] = tw.price_issues > 0
tw['predates_rail_yrs'] = tw.earliest_year_lower - pd.to_numeric(tw.first_issue.str[:4], errors='coerce')
tw['old_town'] = tw.predates_rail_yrs >= 30
tw['arrival_decade'] = (tw.earliest_year_upper // 10 * 10).astype('Int64')
tw['bracket_w'] = tw.earliest_year_upper - tw.earliest_year_lower
for tag in ('r1_', 'r2_'):
    tw[f'{tag}cand'] = (tw[f'{tag}pre'] >= 20) & (tw[f'{tag}post10'] >= 20)
    tw[f'{tag}cand2y'] = tw[f'{tag}cand'] & (tw[f'{tag}pre_years'] >= 2) & (tw[f'{tag}post_years'] >= 2)
tw['r2_distinct'] = tw.second_rr_year_lower >= tw.earliest_year_upper  # second line arrives in a later interval than the first
for c in ('r2_cand', 'r2_cand2y'):
    tw[c] = tw[c] & tw.r2_distinct
tw.reset_index().to_csv(f'{W}/towns_prerail.csv', index=False)
print('titles', len(T), 'matched', T.gnis_id.notna().sum(), 'with rail', T.earliest_year_upper.notna().sum())
print(T.match.value_counts())
print('towns', len(tw), 'r1 cand', tw.r1_cand.sum(), tw.r1_cand2y.sum(), 'r2 cand', tw.r2_cand.sum(), tw.r2_cand2y.sum())
