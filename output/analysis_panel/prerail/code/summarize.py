import sys, pandas as pd, numpy as np
W = sys.argv[1]
T = pd.read_csv(f'{W}/titles_prerail.csv', dtype={'lccn': str, 'gnis_id': str})
tw = pd.read_csv(f'{W}/towns_prerail.csv', dtype={'gnis_id': str})
out = []
P = lambda *a: out.append(' '.join(str(x) for x in a))
md = lambda df: df.to_markdown(index=False)

P('## Headline counts\n')
rail = T.earliest_year_upper.notna()
P(f'- CA titles: {len(T)}; matched to a GNIS town: {T.gnis_id.notna().sum()}; town has a rail bracket (line within 2 km by 1920): {rail.sum()}')
P(f'- Titles with >=1 strictly pre-rail issue (year < bracket lower): {(T.n_r1_pre > 0).sum()}; with >=20: {(T.n_r1_pre >= 20).sum()}; '
  f'with >=20 pre and >=20 in the 10 yrs after the bracket: {((T.n_r1_pre >= 20) & (T.n_r1_post10 >= 20)).sum()}')
P(f'- Titles set aside from town totals because the CA coordinate is >25 km from the matched town or the town is not the place named in the title (paper moved / ambiguous place): {T.place_far.sum()}')
P(f'- Towns (GNIS) with CA papers: {len(tw)}; with a rail bracket: {tw.earliest_year_upper.notna().sum()}; with >=1 pre-rail issue: {(tw.r1_pre > 0).sum()}')
for tag, lab in (('r1_', 'first railroad'), ('r2_', 'second railroad')):
    c, c2 = tw[f'{tag}cand'], tw[f'{tag}cand2y']
    P(f'- **{lab}**: towns with >=20 pre and >=20 post issues: **{c.sum()}**; also >=2 distinct years each side: **{c2.sum()}**; '
      f'of those, not an old town (paper starts <30 yrs before the bracket): {(c2 & ~tw.old_town).sum()}')
P('')

c = tw[tw.r1_cand2y].copy()
P('## First railroad: candidates (>=20 issues and >=2 years each side) by state and decade of arrival (bracket upper year)\n')
x = pd.crosstab(c.state, c.arrival_decade, margins=True, margins_name='total')
P(x.to_markdown()); P('')

P('## Where the issues sit: already in reading scope (>=1870) vs needing pre-1870 reading (candidates, first railroad)\n')
rows = []
for lab, d in (('all candidates', c), ('excluding old towns', c[~c.old_town])):
    rows.append({'set': lab, 'towns': len(d),
                 'pre issues >=1870': d.r1_pre_ge1870.sum(), 'pre issues <1870': d.r1_pre_lt1870.sum(),
                 'post10 issues >=1870': d.r1_post10_ge1870.sum(), 'post10 issues <1870': d.r1_post10_lt1870.sum(),
                 'towns with all pre issues >=1870': int((d.r1_pre_lt1870 == 0).sum()),
                 'towns needing pre-1870 reading': int((d.r1_pre_lt1870 > 0).sum()),
                 'towns with prices in our data': int(d.has_prices.sum()),
                 'towns with any market_local issue read': int((d.ml_issues_read > 0).sum())})
P(md(pd.DataFrame(rows))); P('')
P('By arrival decade:\n')
g = c.groupby('arrival_decade').agg(towns=('name', 'size'), pre_ge1870=('r1_pre_ge1870', 'sum'), pre_lt1870=('r1_pre_lt1870', 'sum'),
                                    post_ge1870=('r1_post10_ge1870', 'sum'), post_lt1870=('r1_post10_lt1870', 'sum'),
                                    with_prices=('has_prices', 'sum'), old_towns=('old_town', 'sum'),
                                    median_bracket_w=('bracket_w', 'median')).reset_index()
P(md(g)); P('')

P('## Reading cost under a monthly sample (one issue per town-month; first railroad, candidates)\n')
rows = []
for lab, d in (('all candidates', c), ('excluding old towns', c[~c.old_town]),
               ('arrival bracket ends <=1880', c[c.earliest_year_upper <= 1880]),
               ('needs pre-1870 reading', c[c.r1_pre_lt1870 > 0])):
    rows.append({'set': lab, 'towns': len(d),
                 'pre 5 yrs: town-months': int(d.r1_months_pre_w5.sum()), 'pre 5 yrs: pages': int(d.r1_pages_pre_w5.sum()),
                 'pre 10 yrs: town-months': int(d.r1_months_pre_w10.sum()), 'pre 10 yrs: pages': int(d.r1_pages_pre_w10.sum()),
                 'pre 10 yrs <1870 (new reading)': int(d.r1_months_pre_w10_lt1870.sum()),
                 'post 10 yrs: town-months': int(d.r1_months_post10.sum()),
                 'post 10 yrs <1870 (new reading)': int(d.r1_months_post10_lt1870.sum())})
P(md(pd.DataFrame(rows))); P('')

FOC = ['OH', 'IA', 'MO', 'KS', 'IL', 'IN', 'WI', 'MN', 'NE', 'MI']
f = tw[tw.state.isin(FOC) & tw.earliest_year_upper.notna()]
P('## Midwest focus states (OH IA MO KS IL IN WI MN NE MI)\n')
g = f.groupby('state').agg(towns_with_papers=('name', 'size'), with_any_pre=('r1_pre', lambda s: int((s > 0).sum())),
                           cand=('r1_cand', 'sum'), cand2y=('r1_cand2y', 'sum'), cand2y_with_prices=('has_prices', lambda s: int((s & f.loc[s.index, 'r1_cand2y']).sum())),
                           second_rr_cand2y=('r2_cand2y', 'sum')).reset_index()
P(md(g)); P('')
mw = c[c.state.isin(FOC)].sort_values(['state', 'earliest_year_upper'])
t3 = mw[['name', 'state', 'earliest_year_lower', 'earliest_year_upper', 'narrowed_year', 'first_issue', 'r1_pre', 'r1_pre_years', 'r1_post10',
         'r1_pre_lt1870', 'r1_months_pre_w10', 'r1_months_post10', 'price_issues', 'old_town']]
t3.columns = ['town', 'st', 'lower', 'upper', 'wiki yr', 'first issue', 'pre', 'pre yrs', 'post10', 'pre<1870', 'mo pre10', 'mo post10', 'prices', 'old town']
P('All Midwest first-railroad candidates (>=20 issues, >=2 yrs each side):\n'); P(md(t3)); P('')

cols = ['name', 'state', 'county', 'earliest_year_lower', 'earliest_year_upper', 'narrowed_year', 'first_issue', 'n_titles',
        'r1_pre', 'r1_pre_years', 'r1_in', 'r1_post10', 'r1_post_years', 'r1_pre_lt1870', 'r1_months_pre_w10', 'r1_months_post10',
        'price_issues', 'old_town']
c['score'] = np.minimum(c.r1_months_pre_w10, c.r1_months_post10)
top = c[~c.old_town].sort_values(['score', 'price_issues', 'r1_pre'], ascending=False)
top[cols + ['score']].to_csv(f'{W}/candidates_first_rr.csv', index=False)
c[c.old_town].sort_values('r1_pre', ascending=False)[cols].to_csv(f'{W}/candidates_first_rr_old_towns.csv', index=False)
P('## Top 30 first-railroad candidates (not old towns), ranked by min(town-months with an issue in the 10 pre-rail years, in the 10 post years)\n')
P('Bracket = (lower, upper]; `pre` = issues in years < lower; `post10` = issues in upper+1..upper+10; `pre<1870` = pre issues outside current reading scope; `prices` = issues with price rows in output/analysis_panel/rows.parquet.\n')
tt = top.head(30)[['name', 'state', 'earliest_year_lower', 'earliest_year_upper', 'narrowed_year', 'first_issue', 'n_titles', 'r1_pre',
                   'r1_pre_years', 'r1_in', 'r1_post10', 'r1_pre_lt1870', 'r1_months_pre_w10', 'r1_months_post10', 'price_issues']]
tt.columns = ['town', 'st', 'lower', 'upper', 'wiki yr', 'first issue', 'papers', 'pre', 'pre yrs', 'in', 'post10', 'pre<1870',
              'mo pre10', 'mo post10', 'prices']
P(md(tt)); P('')

c2 = tw[tw.r2_cand2y & ~tw.old_town].copy()
c2['score'] = np.minimum(c2.r2_months_pre_w10, c2.r2_months_post10)
c2 = c2.sort_values(['score', 'price_issues'], ascending=False)
c2[['name', 'state', 'earliest_year_lower', 'earliest_year_upper', 'second_rr_year_lower', 'second_rr_year_upper', 'first_issue', 'r2_pre',
    'r2_pre_years', 'r2_in', 'r2_post10', 'r2_pre_lt1870', 'r2_months_pre_w10', 'r2_months_post10', 'price_issues', 'score']].to_csv(f'{W}/candidates_second_rr.csv', index=False)
P('## Second railroad (third crossing track within 2 km): candidates (>=2 yrs each side, not old towns) by state and decade\n')
P(f'{len(c2)} towns; with prices in our data: {int(c2.has_prices.sum())}; pre issues >=1870: {c2.r2_pre_ge1870.sum()}, <1870: {c2.r2_pre_lt1870.sum()}\n')
P(pd.crosstab(c2.state, (c2.second_rr_year_upper // 10 * 10).astype(int), margins=True, margins_name='total').to_markdown()); P('')
tt = c2.head(20)[['name', 'state', 'earliest_year_upper', 'second_rr_year_lower', 'second_rr_year_upper', 'first_issue', 'r2_pre', 'r2_pre_years',
                  'r2_post10', 'r2_pre_lt1870', 'price_issues']]
tt.columns = ['town', 'st', 'first rr upper', '2nd lower', '2nd upper', 'first issue', 'pre', 'pre yrs', 'post10', 'pre<1870', 'prices']
P('Top 20:\n'); P(md(tt)); P('')

P('## Caveat numbers\n')
P(f'- Bracket width among first-rr candidates (yrs): ' + ', '.join(f'{int(k)}: {v}' for k, v in c.bracket_w.value_counts().sort_index().items()))
P(f'- Candidates whose paper starts >=30 yrs before the bracket (old towns): {int(c.old_town.sum())} of {len(c)}; >=50 yrs: {int((c.predates_rail_yrs >= 50).sum())}')
P(f'- Second-railroad brackets in the same Atack interval as the first (simultaneous lines, dropped from r2 candidates): {int((tw.second_rr_year_lower < tw.earliest_year_upper).sum())} towns')
P(f'- Candidates with a title flagged moved/multi-place: {int(c.moved_or_multi.sum())}')
P(f'- Candidates with a pilot Wikipedia year (narrowed_year): {int(c.narrowed_year.notna().sum())}; of those the wiki year is < lower (map lag would move issues from pre to in): {int((c.narrowed_year < c.earliest_year_lower).sum())}')
open(f'{W}/summary.md', 'w').write('\n'.join(out))
print('\n'.join(out))
