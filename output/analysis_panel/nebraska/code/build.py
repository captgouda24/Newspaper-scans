import re, csv, sys, difflib, collections
import pandas as pd, numpy as np
W = '/tmp/claude-0/s/621309755768/scratchpad/nebraska'; R = '/home/user/Newspaper-scans'
raw = pd.read_csv(f'{W}/raw_parse.csv', dtype=str).fillna('')

# ---------- 1. clean PDF table ----------
def fixrow(r):
    pg = r['pages'].split(' ', 1)
    if len(pg) == 2:  # link label began left of 400pt
        r['pages'] = pg[0]; r['archive_label'] = (pg[1] + ' ' + r['archive_label']).strip()
    if r['county'] in ('Omaha', 'Bancroft', 'Valparaiso'):  # last page has town/county swapped
        r['county'], r['town'] = r['town'], r['county']
    return r
raw = raw.apply(fixrow, axis=1)
yr = raw['years'].str.extract(r'^(\d{4})(?:-(\d{4}))?$')
raw['y0'] = yr[0].astype(int); raw['y1'] = yr[1].fillna(yr[0]).astype(int)
raw['pages_n'] = pd.to_numeric(raw['pages'].str.replace(',', ''), errors='coerce')

def platform(u):
    if 'nebnewspapers.unl.edu' in u: return 'UNL Nebraska Newspapers'
    if 'advantage-preservation.com' in u: return 'Advantage Archives (advantage-preservation.com)'
    if 'historyarchives.online' in u: return 'Community History Archive (historyarchives.online, Advantage)'
    if 'news.google.com' in u: return 'Google News Archive'
    if 'stparchive.com' in u: return 'SmallTownPapers (stparchive.com)'
    if 'creighton.edu' in u: return 'Creighton Digital Repository'
    return 'Local website (PDFs)'
raw['platform'] = raw['url'].map(platform)
raw['host'] = raw['url'].str.extract(r'https?://([^/]+)')[0].str.replace('.onlinehome', '.online').str.replace('.comindex.php', '.com')
raw['access'] = 'free (no login)'  # all hosts in this finding aid; verified per platform in README
raw['label_url_mismatch'] = (raw['archive_label'].str.startswith('Falls City') & ~raw['url'].str.contains('fallscity'))

def norm_town(s):
    s = s.lower().replace('.', '').replace("'", '').replace('’', '')
    s = re.sub(r'\bsaint\b', 'st', s); s = re.sub(r'\s+', ' ', s).strip()
    return {'oneill city': 'oneill', 'wood river centre': 'wood river', 'plum creek': 'lexington', 'omaha city': 'omaha',
            'borwnville': 'brownville', 'antelopeville (now kimball)': 'kimball', 'bromfield (giltner)': 'giltner',
            'germantown (garland)': 'garland'}.get(s, s)
raw['town_key'] = raw['town'].map(norm_town)
raw['county_key'] = raw['county'].str.lower().str.strip()

# ---------- 2. CA ----------
ca = pd.read_csv(f'{R}/data/raw/ca_titles.csv', dtype={'lccn': str})
ca = ca[ca.state == 'Nebraska'].copy()
ix = pd.read_csv(f'{W}/repo/all_ca.tsv.gz', sep='\t', usecols=['date', 'lccn'], dtype=str)
ix = ix[ix.lccn.isin(ca.lccn)].drop_duplicates()
ix['year'] = ix.date.str[:4].astype(int)
# town-year CA issue counts (a title listing several cities counts for each)
ca_town = []
for _, t in ca.iterrows():
    for c in str(t.city).split(';'):
        ca_town.append((t.lccn, norm_town(c), t.title))
ca_town = pd.DataFrame(ca_town, columns=['lccn', 'town_key', 'ca_title'])
cty = ix.merge(ca_town[['lccn', 'town_key']], on='lccn').groupby(['town_key', 'year']).date.nunique()
ca_ty = cty.to_dict()
ca_towns = set(ca_town.town_key)
ca_years_by_lccn = ix.groupby('lccn').year.agg(['min', 'max', 'nunique'])

# prices
pr = pd.read_parquet(f'{R}/output/analysis_panel/rows.parquet', columns=['lccn', 'issue', 'paper_state', 'paper_city'])
pr = pr[pr.paper_state == 'Nebraska']
price_towns = collections.Counter()
for (city, l), g in pr.groupby(['paper_city', 'lccn']):
    for c in city.split(';'): price_towns[norm_town(c)] += g.issue.nunique()

STOP = {'the', 'and', 'weekly', 'daily', 'semi', 'county', 'of', 'neb', 'nebraska'}
def ttoks(s, town):
    s = re.sub(r'\(.*', '', s.lower()); s = re.sub(r'[^a-zäöüåæø ]', ' ', s)
    tw = set(town.split())
    return {w for w in s.split() if w not in STOP and w not in tw}
def ca_match(r):
    cands = ca_town[ca_town.town_key == r.town_key]
    best = ('', '', 0.0)
    for _, c in cands.iterrows():
        a, b = ttoks(r.title, r.town_key), ttoks(c.ca_title, r.town_key)
        sc = len(a & b) / max(1, len(a | b)) if (a or b) else 1.0
        if difflib.SequenceMatcher(None, re.sub(r'\(.*', '', c.ca_title.lower()).replace('the ', '').strip(), r.title.lower()).ratio() >= 0.85: sc = max(sc, 0.9)
        if sc > best[2]: best = (c.lccn, c.ca_title, sc)
    return pd.Series({'ca_lccn': best[0] if best[2] >= 0.5 else '', 'ca_title': best[1] if best[2] >= 0.5 else '', 'ca_title_sim': round(best[2], 2)})
raw = pd.concat([raw, raw.apply(ca_match, axis=1)], axis=1)
raw['town_has_ca'] = raw.town_key.isin(ca_towns)
def ca_yrs_in_range(r):
    ys = range(max(r.y0, 1870), min(r.y1, 1922) + 1)
    return sum(1 for y in ys if ca_ty.get((r.town_key, y), 0) > 0)
raw['yrs_1870_1922'] = raw.apply(lambda r: max(0, min(r.y1, 1922) - max(r.y0, 1870) + 1), axis=1)
raw['ca_town_yrs_in_range'] = raw.apply(ca_yrs_in_range, axis=1)
nyr = raw.y1 - raw.y0 + 1
raw['pages_per_year'] = (raw.pages_n / nyr).round(0)
# substantive run: page count unknown (n/a: UNL, Wayne, Google, Ord...) or >=100 pages and >=50 pages/yr
raw['run'] = raw.pages_n.isna() | ((raw.pages_n >= 100) & (raw.pages_n / nyr >= 50))
raw['price_issues_town'] = raw.town_key.map(lambda k: price_towns.get(k, 0))

# ---------- rail ----------
rail = pd.read_csv(f'{R}/data/national/town_rail_arrival.csv.gz', dtype={'gnis_id': str})
rail = rail[rail.state == 'NE'].copy()
rail['town_key'] = rail.name.map(norm_town); rail['county_key'] = rail.county.str.lower()
rail = rail.sort_values('earliest_year_upper').drop_duplicates(['town_key', 'county_key'])
raw = raw.merge(rail[['town_key', 'county_key', 'gnis_id', 'lat', 'lon', 'earliest_year_lower', 'earliest_year_upper']],
                on=['town_key', 'county_key'], how='left')
miss = raw[raw.gnis_id.isna()][['county', 'town']].drop_duplicates()
# second try: name only, unique in state
uniq = rail.groupby('town_key').filter(lambda g: len(g) == 1).set_index('town_key')
for i in raw.index[raw.gnis_id.isna()]:
    k = raw.at[i, 'town_key']
    if k in uniq.index:
        for c in ['gnis_id', 'lat', 'lon', 'earliest_year_lower', 'earliest_year_upper']: raw.at[i, c] = uniq.at[k, c]
raw = raw.rename(columns={'earliest_year_lower': 'rail_lower', 'earliest_year_upper': 'rail_upper'})
def region(lon):
    if pd.isna(lon): return ''
    return 'west (<100W)' if lon < -100 else ('central (97.5-100W)' if lon < -97.5 else 'east (>97.5W)')
raw['region'] = raw.lon.map(region)

pp = pd.read_csv(f'{R}/output/analysis_panel/prerail/towns_prerail.csv', dtype={'gnis_id': str})
pp = pp[pp.state == 'NE'].set_index('gnis_id')
raw['ca_prerail_issues'] = raw.gnis_id.map(pp.r1_pre).fillna(0).astype(int)
raw['in_towns_prerail'] = raw.gnis_id.isin(pp.index)

cols = ['page', 'county', 'town', 'title', 'years', 'y0', 'y1', 'pages', 'pages_per_year', 'run', 'archive_label', 'url', 'host',
        'platform', 'access', 'label_url_mismatch', 'ca_lccn', 'ca_title', 'ca_title_sim', 'town_has_ca', 'yrs_1870_1922',
        'ca_town_yrs_in_range', 'price_issues_town', 'gnis_id', 'lat', 'lon', 'region', 'rail_lower', 'rail_upper',
        'ca_prerail_issues', 'in_towns_prerail', 'town_key', 'county_key']
raw[cols].to_csv(f'{W}/nebraska_digitized_newspapers.csv', index=False)

# ---------- 3. gap town-years ----------
ty = []
for _, r in raw.iterrows():
    for y in range(max(r.y0, 1870), min(r.y1, 1922) + 1):
        ty.append(dict(county=r.county, town=r.town, town_key=r.town_key, year=y, title=r.title, platform=r.platform,
                       host=r.host, run=r.run, pages_per_year=r.pages_per_year, ca_issues=ca_ty.get((r.town_key, y), 0),
                       region=r.region, lon=r.lon, rail_lower=r.rail_lower, rail_upper=r.rail_upper, gnis_id=r.gnis_id,
                       town_has_ca=r.town_has_ca))
ty = pd.DataFrame(ty)
ty.to_csv(f'{W}/town_year_titles.csv.gz', index=False)
gap = ty[ty.ca_issues == 0]
g = gap.groupby(['county', 'town', 'town_key', 'year']).agg(
    platforms=('platform', lambda s: '; '.join(sorted(set(s)))), hosts=('host', lambda s: '; '.join(sorted(set(s)))),
    titles=('title', lambda s: '; '.join(sorted(set(s)))), any_run=('run', 'any'), region=('region', 'first'),
    lon=('lon', 'first'), rail_lower=('rail_lower', 'first'), rail_upper=('rail_upper', 'first'),
    town_has_ca=('town_has_ca', 'first')).reset_index()
g['decade'] = g.year // 10 * 10
g['rail_rel'] = np.where(g.rail_lower.isna(), '', np.where(g.year < g.rail_lower, 'pre', np.where(g.year <= g.rail_upper, 'in', 'post')))
g.to_csv(f'{W}/gap_town_years.csv', index=False)
print('done', len(raw), len(ty), len(g))
