"""Part 3/4: where missing lineage-years can be had, and ask lists. Run after gap.py."""
import pandas as pd, numpy as np, re, json, collections, gzip
exec(open('/tmp/claude-0/s/436876487249/scratchpad/runs/gap.py').read().split('# ---------------- CA ----------------')[0])
P = pd.read_pickle(OUT + 'u/P.pkl'); rec = pd.read_pickle(OUT + 'u/rec.pkl')
lin_members = json.load(open(OUT + 'u/lin_members.json'))
ca = pd.read_csv(R + 'data/raw/ca_titles.csv', dtype=str)
cy = pd.read_csv(R + 'data/raw/ca_title_year_issues_1850_1922.csv', dtype={'lccn': str}); cy = cy[cy.n_issues > 0]
ca5 = ca[ca.state.isin(FIVE)]
# pages per issue by state x decade (CA), weekly-equivalent
cyy = cy.merge(ca5[['lccn', 'state']], on='lccn'); cyy['dec'] = cyy.year // 10 * 10
PPI = (cyy.groupby(['state', 'dec']).n_pages.sum() / cyy.groupby(['state', 'dec']).n_issues.sum()).to_dict()
ppi = lambda st, y: PPI.get((AB[st], y // 10 * 10), 6.0)

# ---- price yield per CA paper (queue-state results, market_local) ----
iss = pd.read_csv(U + 'issue_stats.tsv', sep='\t', dtype={'lccn': str})
yl = iss.groupby('lccn').agg(read=('has_local', 'size'), local=('has_local', 'sum'), rows=('nrows', 'sum'))
# ---- rail arrival ----
ra = pd.read_csv(R + 'data/national/town_rail_arrival.csv.gz', usecols=['name', 'state', 'earliest_year_lower', 'earliest_year_upper'])
ra = ra[ra.state.isin(AB)]; ra['t'] = ra.name.map(ntown)
ra['rail'] = ra[['earliest_year_lower', 'earliest_year_upper']].mean(axis=1)
RAIL = ra.groupby(['state', 't']).rail.min().to_dict()

# ---- sources ----
# NE: NebraskAccess list (History Nebraska), per entry: platform, y0-y1, pages, run
ne = pd.read_csv(U + 'ne_digitized.csv'); ne['t'] = ne.town.map(ntown)
ne['pages'] = pd.to_numeric(ne.pages.astype(str).str.replace(',', ''), errors='coerce')
ne = ne[ne.y0.notna()]
def ne_plat(p):
    if 'UNL' in p: return 'UNL Nebraska Newspapers'
    if 'Advantage' in p or 'historyarchives' in p: return 'Advantage Archives (NE library sites)'
    return 'Other free NE site'
ne['src'] = ne.platform.map(ne_plat)
# IA: Advantage (Iowa Old Press list), town-level year ranges
ia = pd.read_csv(U + 'advantage_archives_iowa.csv')
iarows = []
for r in ia.itertuples():
    for seg in str(r.listing).replace('"', '').split(';'):
        m = re.match(r'\s*([A-Za-z .\']+?)\s*:?\s*(\d{4}.*)$', seg.strip())
        town = m.group(1) if m else r.town; rng = m.group(2) if m else seg
        for a, b in re.findall(r'(\d{4})(?:\s*-\s*(\d{4}))?', rng):
            iarows.append(dict(t=ntown(town), town=town, y0=int(a), y1=int(b or a), site=r.site))
IAA = pd.DataFrame(iarows)
# MI: CMU Clarke portal list (2023), county + title
mi = pd.read_csv(U + 'mi_portal.csv'); mi = mi[mi.y0.notna() & (mi.host != 'chroniclingamerica.loc.gov')]
mi['cty'] = mi.county.str.lower().str.replace(' county', '', regex=False).str.strip()
OHIO_MEMORY_TOWNS = {ntown(x) for x in 'Kenton,Van Wert,Circleville,Wooster,Sidney,Caldwell,Mount Gilead,Wilmington,Chillicothe,Norwalk,Athens,Lebanon'.split(',')}
IA_MIRROR = {('OH', ntown(x)) for x in 'Lima,Marion,Circleville,Coshocton,Xenia,Newark,Massillon,Mansfield'.split(',')} | \
            {('MI', ntown(x)) for x in 'Benton Harbor,Escanaba'.split(',')} | {('NE', 'lincoln')}

NE_BY = {k: g for k, g in ne.groupby('t')}; IA_BY = {k: g for k, g in IAA.groupby('t')}; MI_BY = {k: g for k, g in mi.groupby('cty')}
_IV = {}
def intervals(st, mem, towns, county):
    key = (st, tuple(mem))
    if key in _IV: return _IV[key]
    iv = []
    titles = [rec.at[m, 'title'] for m in mem]
    if st == 'KS':
        npt = any('NPT' in str(rec.at[m, 'holding_institutions']) for m in mem)
        iv.append(('Newspapers.com KSHS (Kansas Digital Newspapers)', 'same paper (KSHS film)' if npt else 'probable', 1854, 1923))
    if st == 'NE':
        for t in towns:
            for r in NE_BY.get(t, pd.DataFrame()).itertuples():
                if isinstance(r.ca_lccn, str) and r.ca_lccn in mem and r.src.startswith('UNL'): continue
                same = max(sim(r.title, x) for x in titles) >= 0.5 or (isinstance(r.ca_lccn, str) and r.ca_lccn in mem)
                iv.append((r.src, ('same paper' if same else 'other paper, same town') + ('' if r.run else ' (stray issues)'), r.y0, r.y1))
    if st == 'IA':
        for t in towns:
            for r in IA_BY.get(t, pd.DataFrame()).itertuples():
                iv.append(('Advantage Archives (IA library sites)', 'town archive (title not listed)', r.y0, r.y1))
    if st == 'MI':
        for r in MI_BY.get(county, pd.DataFrame()).itertuples():
            sc = max(sim(r.title, x) for x in titles)
            src = 'CMU Digital Michigan Newspapers' if 'cmich' in str(r.host) else f'MI portal: {r.host} ({r.access})'
            if sc >= 0.5: iv.append((src, 'same paper', r.y0, r.y1))
            elif any(t and t in ntown(r.title) for t in towns): iv.append((src, 'other paper, same town', r.y0, r.y1))
    if st == 'OH' and towns & OHIO_MEMORY_TOWNS:
        iv.append(('Ohio Memory', 'town listed (titles/years unverified)', 1870, 1922))
    if any((st, t) in IA_MIRROR for t in towns):
        iv.append(('Internet Archive newspaperarchive mirror', 'town listed (years unverified)', 1870, 1922))
    film = sum(np.nan_to_num(rec.at[m, 'n_microfilm_holdings']) for m in mem)
    filmtxt = f'{int(film)} USNP film holdings' if film else 'no film in USNP holdings record'
    _IV[key] = (iv, filmtxt); return _IV[key]

def sources_for(st, mem, towns, county, y):
    iv, filmtxt = intervals(st, mem, towns, county)
    return [(a, b) for a, b, y0, y1 in iv if y0 <= y <= y1] + [('microfilm', filmtxt)]

FREE = ('UNL', 'Advantage', 'CMU', 'Other free', 'Ohio Memory')
def best(srcs):
    for s, lev in srcs:
        if s.startswith(FREE) and ('same paper' in lev or 'town' in lev): return s
    for s, lev in srcs:
        if s.startswith('Newspapers.com') or s.startswith('MI portal') or s.startswith('Internet Archive'): return s
    return 'microfilm only' if 'USNP' in srcs[-1][1] and not srcs[-1][1].startswith('no') else 'microfilm (holder not recorded)'

# ---------------- the 269: lineage-year detail ----------------
PL = P.sort_values('lin_held_years', ascending=False).drop_duplicates('lineage')
rows = []
for r in PL.itertuples():
    mem = lin_members[r.lineage]; towns = set().union(*[rec.at[m, 'towns'] for m in mem])
    county = str(r.county).lower().replace(' county', '').strip()
    cal = [m for m in mem if m in yl.index]
    rd = yl.loc[cal].read.sum() if cal else 0; lo = yl.loc[cal].local.sum() if cal else 0
    rail = min([RAIL.get((r.state, t), np.nan) for t in towns] + [np.nan])
    for y in map(int, filter(None, str(r.missing_years).split(','))):
        s = sources_for(r.state, mem, towns, county, y)
        rows.append(dict(state=r.state, lineage=r.lineage, focus_lccn=r.lccn, title=r.title, town=r.town, year=y,
            best_source=best(s), all_sources=' | '.join(f'{a} [{b}]' for a, b in s),
            weeks=52, pages_est=round(52 * ppi(r.state, y)), read_issues=rd, local_issues=lo,
            local_share=lo / rd if rd else np.nan, rail_year=rail,
            near_rail=bool(not np.isnan(rail) and abs(y - rail) <= 5)))
MY = pd.DataFrame(rows)
# also add the CA-thin years (held < 26 weeks) as partial gaps
MY.to_csv(OUT + 'focus_missing_lineage_years.csv', index=False)
T3 = MY.pivot_table(index='state', columns='best_source', values='year', aggfunc='size', fill_value=0)
T3['total_missing_years'] = T3.sum(axis=1); T3.to_csv(OUT + 'table3_focus_missing_by_source.csv'); print(T3.T.to_string())
T3p = MY.pivot_table(index='state', columns='best_source', values='pages_est', aggfunc='sum', fill_value=0)
T3p.to_csv(OUT + 'table3b_focus_missing_pages_by_source.csv'); print(T3p.T.to_string())

# ---------------- universe: lineage-years not in CA, by source ----------------
TY = pd.read_csv(OUT + 'universe_title_years.csv.gz', dtype={'lccn': str, 'lineage': str})
LY = TY.groupby(['state', 'lineage', 'year']).in_ca.max().reset_index()
LY = LY[~LY.in_ca]
urows = collections.Counter(); upages = collections.Counter()
cache = {}
for r in LY.itertuples():
    mem = lin_members[r.lineage]
    if r.lineage not in cache:
        towns = set().union(*[rec.at[m, 'towns'] for m in mem])
        c = rec.at[mem[0], 'county'] if 'county' in rec.columns else ''
        cache[r.lineage] = (towns, str(c).lower().replace(' county', '').strip())
    towns, county = cache[r.lineage]
    b = best(sources_for(r.state, mem, towns, county, r.year))
    urows[(r.state, b)] += 1; upages[(r.state, b)] += 52 * ppi(r.state, r.year)
T4 = pd.Series(urows).unstack(fill_value=0); T4['total'] = T4.sum(axis=1)
T4.to_csv(OUT + 'table4_universe_missing_by_source.csv'); print(T4.T.to_string())
T4p = (pd.Series(upages).unstack(fill_value=0) / 1e6).round(2); T4p.to_csv(OUT + 'table4b_universe_missing_pages_millions.csv'); print(T4p.T.to_string())

# ---------------- part 4: ask lists ----------------
MY['score_w'] = MY.weeks * MY.local_share.fillna(0).clip(lower=0.05) * np.where(MY.near_rail, 2, 1)
asks = []
for (st, src, lin), g in MY.groupby(['state', 'best_source', 'lineage']):
    yrs = sorted(g.year)
    spans = []; a = b = yrs[0]
    for y in yrs[1:]:
        if y == b + 1: b = y
        else: spans.append((a, b)); a = b = y
    spans.append((a, b))
    r0 = g.iloc[0]
    asks.append(dict(state=st, archive=src, town=r0.town, title=re.sub(r'\s*\(.*$', '', r0.title), ca_lccn=r0.focus_lccn,
        lineage_titles=P.loc[P.lineage == lin, 'lineage_titles'].iloc[0][:200],
        years=', '.join(f'{a}' if a == b else f'{a}-{b}' for a, b in spans), n_years=len(yrs),
        paper_weeks=int(g.weeks.sum()), pages_est=int(g.pages_est.sum()),
        local_price_share=round(r0.local_share, 2) if not np.isnan(r0.local_share) else None,
        read_issues=int(r0.read_issues), rail_year=r0.rail_year, years_near_rail=int(g.near_rail.sum()),
        score=round(g.score_w.sum(), 1), source_detail=g.all_sources.iloc[0][:300]))
A = pd.DataFrame(asks).sort_values(['state', 'archive', 'score'], ascending=[True, True, False])
A.to_csv(OUT + 'ask_list_by_archive.csv', index=False)
print(A.groupby(['state', 'archive']).agg(n=('title', 'size'), weeks=('paper_weeks', 'sum'), pages=('pages_est', 'sum')).to_string())
