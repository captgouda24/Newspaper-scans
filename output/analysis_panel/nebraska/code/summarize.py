import pandas as pd, numpy as np, collections
W = '/tmp/claude-0/s/621309755768/scratchpad/nebraska'
d = pd.read_csv(f'{W}/nebraska_digitized_newspapers.csv', dtype={'gnis_id': str, 'ca_lccn': str})
g = pd.read_csv(f'{W}/gap_town_years.csv')
ty = pd.read_csv(f'{W}/town_year_titles.csv.gz', dtype={'gnis_id': str})
out = {}
md = lambda df: df.to_markdown(index=False)

# --- parse overview
plat = d.groupby('platform').agg(entries=('title', 'size'), hosts=('host', 'nunique'), towns=('town_key', 'nunique'),
     entries_overlap_1870_1922=('yrs_1870_1922', lambda s: int((s > 0).sum())),
     pages_known=('pages', lambda s: int(pd.to_numeric(s.str.replace(',', ''), errors='coerce').sum()))).reset_index().sort_values('entries', ascending=False)
out['platforms'] = md(plat)
out['overview'] = dict(entries=len(d), counties=d.county.nunique(), towns=d.drop_duplicates(['county_key', 'town_key']).shape[0],
    hosts=d.host.nunique(), overlap=int((d.yrs_1870_1922 > 0).sum()), matched_ca=int(d.ca_lccn.notna().sum()),
    towns_with_ca=d[d.town_has_ca].town_key.nunique(), mismatch=int(d.label_url_mismatch.sum()),
    thin=int((~d.run).sum()))

# --- gap counts
gt = g.drop_duplicates(['county', 'town_key', 'year'])
def summ(df, by):
    return df.groupby(by).agg(town_years=('year', 'size'), towns=('town_key', 'nunique')).reset_index()
gt['town_type'] = np.where(gt.town_has_ca, 'town has a CA paper (years CA lacks)', 'town with no CA paper')
runs = gt[gt.any_run]
out['gap_head'] = dict(ty_any=len(gt), towns_any=gt.town_key.nunique(), ty_run=len(runs), towns_run=runs.town_key.nunique(),
    new_towns_any=gt[~gt.town_has_ca].town_key.nunique(), new_towns_run=runs[~runs.town_has_ca].town_key.nunique(),
    new_ty_run=int((~runs.town_has_ca).sum()))
gk = gt.assign(kind=np.where(gt.any_run, 'run', 'thin only'))
dec = gk.groupby(['decade', 'town_type', 'kind']).size().unstack(['town_type', 'kind'], fill_value=0)
dec.columns = [f'{a} / {b}' for a, b in dec.columns]; dec = dec[sorted(dec.columns)]
dec['new towns (no CA paper, run)'] = gk[gk.any_run & ~gk.town_has_ca].groupby('decade').town_key.nunique()
dec['towns (run)'] = gk[gk.any_run].groupby('decade').town_key.nunique()
dec = dec.fillna(0).astype(int); dec.index = dec.index.astype(str); dec.loc['total (town-years; towns = distinct)'] = list(dec.drop(columns=['new towns (no CA paper, run)', 'towns (run)']).sum()) + [gk[gk.any_run & ~gk.town_has_ca].town_key.nunique(), gk[gk.any_run].town_key.nunique()]
out['decade'] = dec.reset_index().to_markdown(index=False)
# by platform (town-years where that platform has a paper and CA none)
tyg = ty[ty.ca_issues == 0].copy()
p = tyg.groupby('platform').apply(lambda x: pd.Series({
    'town_years_any': x.drop_duplicates(['town_key', 'year']).shape[0],
    'town_years_run': x[x.run].drop_duplicates(['town_key', 'year']).shape[0],
    'towns_run': x[x.run].town_key.nunique(),
    'new_towns_run (no CA paper)': x[x.run & ~x.town_has_ca].town_key.nunique()})).reset_index().sort_values('town_years_run', ascending=False)
out['by_platform'] = md(p)
# only-one-platform: town-years reachable *only* via a platform
reg = gt[gt.any_run].groupby('region').agg(town_years=('year', 'size'), towns=('town_key', 'nunique')).reset_index()
out['region'] = md(reg)

# --- pre-rail highlights (all years, incl. <1870)
d['nyr'] = d.y1 - d.y0 + 1
ca_years = set(zip(ty[ty.ca_issues > 0].town_key, ty[ty.ca_issues > 0].year))
# need CA presence for years <1870 too: rebuild from index quickly
idx = pd.read_csv(f'{W}/repo/all_ca.tsv.gz', sep='\t', usecols=['date', 'lccn'], dtype=str)
ca = pd.read_csv('/home/user/Newspaper-scans/data/raw/ca_titles.csv', dtype={'lccn': str}); ca = ca[ca.state == 'Nebraska']
import re
def nt(s):
    s = s.lower().replace('.', '').replace("'", ''); s = re.sub(r'\bsaint\b', 'st', s); s = re.sub(r'\s+', ' ', s).strip()
    return {'oneill city': 'oneill', 'wood river centre': 'wood river'}.get(s, s)
l2t = collections.defaultdict(list)
for _, t in ca.iterrows():
    for c in str(t.city).split(';'): l2t[t.lccn].append(nt(c))
idx = idx[idx.lccn.isin(l2t)]; idx['year'] = idx.date.str[:4].astype(int)
ca_years = {(tk, y) for l, y in set(zip(idx.lccn, idx.year)) for tk in l2t[l]}

rows = []
for (ck, tk), x in d[d.rail_lower.notna()].groupby(['county_key', 'town_key']):
    r0 = x.iloc[0]; lo, up = r0.rail_lower, r0.rail_upper
    xr = x[x.run]
    yrs_pre, yrs_in, yrs_post, pages_pre, titles, plats = set(), set(), set(), 0.0, set(), set()
    thin_pre = {y for _, e in x[~x.run].iterrows() for y in range(e.y0, e.y1 + 1) if y < lo and (tk, y) not in ca_years}
    for _, e in xr.iterrows():
        for y in range(e.y0, e.y1 + 1):
            if (tk, y) in ca_years or y > 1922: continue
            if y < lo: yrs_pre.add(y)
            elif y <= up: yrs_in.add(y)
            elif y <= up + 10: yrs_post.add(y); titles.add(f'{e.title} {e.years}'); plats.add(e.host); continue
            else: continue
            titles.add(f'{e.title} {e.years}'); plats.add(e.host)
            if not np.isnan(e.pages_per_year): pages_pre += e.pages_per_year if y < lo else 0
    ca_pre = sum(1 for (t2, y) in ca_years if t2 == tk and y < lo)
    rows.append(dict(county=r0.county, town=r0.town, lon=round(r0.lon, 2), region=r0.region, rail_bracket=f'{int(lo)}-{int(up)}',
        rail_upper=up, noncA_pre_rail_years=len(yrs_pre), noncA_in_bracket_years=len(yrs_in), noncA_post10_years=len(yrs_post), thin_pre_years=len(thin_pre - yrs_pre),
        first_noncA_year=min(yrs_pre | yrs_in | yrs_post) if (yrs_pre or yrs_in or yrs_post) else None, est_pages_pre=int(pages_pre),
        ca_pre_rail_years=ca_pre, ca_prerail_issues_r1=int(r0.ca_prerail_issues), in_towns_prerail=bool(r0.in_towns_prerail),
        town_has_ca=bool(r0.town_has_ca), price_issues=int(r0.price_issues_town),
        newly_gives_prerail=(len(yrs_pre) > 0 and ca_pre == 0), hosts='; '.join(sorted(plats)), titles='; '.join(sorted(titles))))
hl = pd.DataFrame(rows)
hl.to_csv(f'{W}/prerail_town_highlights.csv', index=False)
sel = hl[(hl.noncA_pre_rail_years + hl.noncA_in_bracket_years > 0)]
hl['score'] = 3 * hl.noncA_pre_rail_years + 2 * hl.noncA_in_bracket_years + 0.5 * hl.noncA_post10_years + hl.thin_pre_years
cw = sel[sel.lon < -97.5]
plains = cw[(cw.rail_upper >= 1870) & (cw.rail_upper <= 1905)]
out['prerail_head'] = dict(towns_any=len(sel), towns_new_prerail=int(sel.newly_gives_prerail.sum()),
    cw=len(cw), cw_new_prerail=int(cw.newly_gives_prerail.sum()), plains=len(plains), plains_new_prerail=int(plains.newly_gives_prerail.sum()),
    plains_pre_years=int(plains.noncA_pre_rail_years.sum()), plains_in_years=int(plains.noncA_in_bracket_years.sum()))
cand = hl[(hl.lon < -97.5) & (hl.rail_upper >= 1870) & (hl.rail_upper <= 1915) & (hl.score > 0)].sort_values(['score', 'est_pages_pre'], ascending=False)
out['prerail_head']['cw_any_window'] = len(cand)
top = cand.head(25)
top.to_csv(f'{W}/top25_additions.csv', index=False)
out['top25'] = md(top[['county', 'town', 'lon', 'rail_bracket', 'first_noncA_year', 'noncA_pre_rail_years', 'thin_pre_years', 'noncA_in_bracket_years', 'noncA_post10_years', 'ca_pre_rail_years', 'town_has_ca', 'hosts', 'titles']].assign(titles=top.titles.str.slice(0, 160)))
east = sel[(sel.lon >= -97.5) & sel.newly_gives_prerail].sort_values('noncA_pre_rail_years', ascending=False)
out['east_new'] = md(east[['county', 'town', 'rail_bracket', 'first_noncA_year', 'noncA_pre_rail_years', 'noncA_in_bracket_years', 'hosts']].head(15))
# towns in towns_prerail (have CA papers) that gain pre-rail years
tp = sel[sel.in_towns_prerail]
out['ca_towns_gain'] = md(tp[['county', 'town', 'rail_bracket', 'ca_pre_rail_years', 'ca_prerail_issues_r1', 'noncA_pre_rail_years', 'noncA_in_bracket_years', 'price_issues', 'hosts']].sort_values('noncA_pre_rail_years', ascending=False))
import json; json.dump({k: v for k, v in out.items() if isinstance(v, dict)}, open(f'{W}/summary.json', 'w'), indent=1, default=int)
for k, v in out.items():
    print('=====', k); print(v)

# early (1870-1889) run additions in central/west, any rail timing
e = gt[gt.any_run & (gt.lon < -97.5) & (gt.year <= 1889)]
early = e.groupby(['county', 'town']).agg(years_1870_1889=('year', 'size'), first=('year', 'min'), rail_lower=('rail_lower', 'first'),
        rail_upper=('rail_upper', 'first'), town_has_ca=('town_has_ca', 'first'), hosts=('hosts', lambda s: '; '.join(sorted(set('; '.join(s).split('; ')))))).reset_index().sort_values('years_1870_1889', ascending=False)
early.to_csv(f'{W}/early_central_west_additions.csv', index=False)
out['early'] = md(early.head(20))
out['early_head'] = dict(towns=len(early), town_years=int(early.years_1870_1889.sum()))
json.dump({k: v for k, v in out.items() if isinstance(v, dict)}, open(f'{W}/summary.json', 'w'), indent=1, default=int)
import pickle; pickle.dump(out, open(f'{W}/code/out.pkl', 'wb'))
print(out['early']); print(out['early_head'])
