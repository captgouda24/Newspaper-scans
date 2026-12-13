import pandas as pd, re
def cat(s):
    if s.startswith('MI portal'):
        return 'MI other sites, pay (NewsBank/GenealogyBank/NA/Newspapers.com)' if '(Pay)' in s else 'MI other free/local sites (CMU portal list)'
    if s.startswith('microfilm'): return 'microfilm only'
    return s
for f, idx in [('table3_focus_missing_by_source.csv', 'state'), ('table4_universe_missing_by_source.csv', None)]:
    t = pd.read_csv(f, index_col=0)
    t = t.drop(columns=[c for c in t.columns if c.startswith('total')])
    t = t.T.groupby(cat).sum().T
    t['total'] = t.sum(axis=1)
    t.to_csv(f.replace('.csv', '_grouped.csv')); print(f); print(t.T.to_string())
for f in ['table3b_focus_missing_pages_by_source.csv', 'table4b_universe_missing_pages_millions.csv']:
    t = pd.read_csv(f, index_col=0); t = t.T.groupby(cat).sum().T; t['total']=t.sum(axis=1)
    t.round(2).to_csv(f.replace('.csv', '_grouped.csv')); print(f); print(t.T.round(2).to_string())
A = pd.read_csv('ask_list_by_archive.csv'); A['archive_group'] = A.archive.map(cat)
A.to_csv('ask_list_by_archive.csv', index=False)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 45)
for (st, ar), g in A.sort_values('score', ascending=False).groupby(['state', 'archive_group']):
    print('\n==', st, ar, len(g), 'weeks', g.paper_weeks.sum())
    print(g[['town', 'title', 'years', 'paper_weeks', 'local_price_share', 'read_issues', 'rail_year', 'score']].head(12).to_string(index=False))
