import pandas as pd, numpy as np, sys, re, json, collections
W, OUT = sys.argv[1], sys.argv[2]
T = pd.read_csv(f'{W}/titles_holdings.csv')
Y0, Y1 = 1854, 1922
ISS = {'weekly': 52, 'semi/tri-weekly': 104, 'daily': 310, 'other': 52}
PPI = {'weekly': 8, 'semi/tri-weekly': 8, 'daily': 8, 'other': 8}
T['completeness'] = T.usnp866_issue_share_in_held_years.fillna(0.85)
T['issues_on_film_full'] = T.film_years_any.fillna(0) * T.freq.map(ISS)
T['issues_on_film_est'] = T.issues_on_film_full * T.completeness
# within-year completeness: 866 share where known, else 0.85 (median of 866 shares in substantial years is higher; conservative)
T['pages_on_film_est'] = T.issues_on_film_est * T.freq.map(PPI)

# reels at NSHS-unit level (avoid double counting title-change records sharing one call number)
r = pd.read_csv(f'{W}/nshs_reels.csv', dtype=str).fillna('')
for c in ['y0', 'y1']: r[c] = pd.to_numeric(r[c], errors='coerce').fillna(0).astype(int)
r['y1e'] = np.where(r.y1 == 0, r.y0, np.maximum(r.y0, r.y1))
r['tk'] = r.town.str.lower().str.replace('saint', 'st').str.replace(r'[^a-z]', '', regex=True)
def reels_for(sub):
    claim = collections.defaultdict(set)
    for _, x in sub.iterrows():
        if not isinstance(x.nshs_units, str): continue
        tk = x.key.split('|')[0]
        for c in x.nshs_units.split(';'):
            claim[(tk, c)] |= set(range(int(x.y0), int(x.y1) + 1))
    tot = 0.0
    for (tk, c), yrs in claim.items():
        g = r[(r.tk == tk) & (r.call == c)]
        for _, x in g.iterrows():
            span = set(range(x.y0, x.y1e + 1))
            tot += len(span & yrs) / len(span)
    return tot

rows = []
def add(group, label, S, reels=np.nan):
    rows.append(dict(digitized=group, format=label, titles=len(S), title_years=int(S.title_years.sum()),
                     film_title_years_any=int(S.film_years_any.sum()), film_title_years_halfyear_plus=int(S.film_years_substantial.sum()),
                     film_dates_unknown_titles=int(((S.film_years_any == 0) & S.format.str.startswith('microfilm')).sum()),
                     title_years_in_film_titles_no_film=int((S.title_years - S.film_years_any)[S.format == 'microfilm_history_nebraska'].sum()),
                     fragmentary_titles_dated=int(((S.film_years_any > 0) & (S.substantial_year_share < 0.5)).sum()),
                     reels_est=round(reels, 0) if reels == reels else np.nan,
                     issues_on_film_full_runs=int(S.issues_on_film_full.sum()), issues_on_film_est=int(S.issues_on_film_est.sum()), pages_on_film_est=int(S.pages_on_film_est.sum())))
order = ['microfilm_history_nebraska', 'microfilm_other_only', 'original_paper_only', 'no_known_holdings']
for dflag, gname in [(0, 'not_digitized'), (1, 'digitized')]:
    S0 = T[T.digitized == dflag]
    for f in order:
        S = S0[S0.format == f]
        add(gname, f, S, reels_for(S) if f == 'microfilm_history_nebraska' else np.nan)
    add(gname, 'total', S0, np.nan)
out = pd.DataFrame(rows)
out.to_csv(OUT, index=False)
print(out.to_string())

U = T[(T.digitized == 0) & (T.format == 'microfilm_history_nebraska')]
nodates = U[U.film_years_any == 0]
dated = U[U.film_years_any > 0]
fr = dated[dated.substantial_year_share < 0.5]
info = dict(
    micro_titles=len(U), nodate_titles=len(nodates), dated=len(dated),
    frag_dated=len(fr), frag_dated_share=round(len(fr) / len(dated), 3),
    frag_film_years=int(fr.film_years_any.sum()), dated_film_years=int(dated.film_years_any.sum()),
    frag_film_year_share=round(fr.film_years_any.sum() / dated.film_years_any.sum(), 3),
    frag_titles_one_year=int((fr.title_years == 1).sum()),
    single_issue_only=int(U.nshs_single_issue_only.sum()),
    full_cov=int((dated.substantial_year_share >= 0.999).sum()),
    cov_50_99=int(((dated.substantial_year_share >= 0.5) & (dated.substantial_year_share < 0.999)).sum()),
    issue_share_866_median_substantial=None,
    title_years_not_on_film=int(U.title_years.sum() - U.film_years_any.sum()),
    title_years_not_on_film_nodate=int(nodates.title_years.sum()),
    freq=U.freq.value_counts().to_dict(),
    link=U.nshs_link.value_counts().to_dict(),
)
# NSHS units not matched to any directory title, with reels before 1923
linked = set()
for _, x in T.iterrows():
    if isinstance(x.nshs_units, str):
        for c in x.nshs_units.split(';'): linked.add((x.key.split('|')[0], c))
r['unit'] = list(zip(r.tk, r.call))
pre = r[(r.y0 >= 1854) & (r.y0 <= 1922)]
un = pre[~pre.unit.isin(linked)]
info['nshs_units_pre1923'] = int(pre.unit.nunique()); info['nshs_units_unlinked'] = int(un.unit.nunique())
info['nshs_units_unlinked_multi_reel_runs'] = int(un[un.y1 > 0].unit.nunique())
info['unlinked_reels'] = int(len(un))
print(json.dumps(info, indent=1))
json.dump(info, open(f'{W}/summary_info.json', 'w'), indent=1)
