"""Evaluate scripts/dun_qa/town_name.py (naming the towns that town_align.py could only detect).

Usage: python3 scripts/dun_qa/town_name_eval.py <town_name out dir> <dir with gold_jan1920v207p1_0317_L_c2-3.csv> <hf dir> <out dir>
Writes to <out dir>:
  town_name_eval.csv        hand-check rows and gold rows: true town, pipeline, town_align and named town
  town_name_cases.csv       the city-edge cases: rows by pipeline town -> town_align town -> named town, per page side
  town_name_coverage.csv    by edition: target rows, named / flagged, reset_unresolved rows named, rows changed
  town_name_sample.csv      50 rows whose town the naming step changes (seed 20261212), for the scan check
                            (verdicts entered by hand; an existing file with verdicts is kept, not redrawn)
  town_name_duplicate_spreads.csv page sides whose firm names repeat those of the next image (LoC rescans read twice)
"""
import sys, re, difflib
from pathlib import Path
import numpy as np, pandas as pd

A, G, HF, OUT = (Path(x) for x in sys.argv[1:5])
QA = Path(__file__).resolve().parents[2] / 'data' / 'dun_qa'
nt = lambda s: re.sub(r'[^A-Z]', '', str(s or '').upper())
nf = lambda s: re.sub(r'[^a-z0-9]', '', str(s or '').lower())
R = {}
for y in (1913, 1920):
    d = pd.read_parquet(A / f'town_name_{y}.parquet')
    for c in d.columns:
        if str(d[c].dtype) in ('category',) or 'str' in str(d[c].dtype): d[c] = d[c].astype(object)
    d['changed'] = d.town_new.map(nt) != d.town_named.map(nt)
    R[y] = d

# (a) hand check and gold page
ev = []
hc = pd.read_csv(QA / 'handcheck_rows.csv')
for r in hc.itertuples():
    d = R[r.edition]
    m = d[(d.loc_id == r.loc_id) & (d.image == r.image) & (d.side == r.side) & (d.column == r.column) & (d.line == r.line)]
    if len(m):
        ev.append(dict(source='handcheck_120', edition=r.edition, loc_id=r.loc_id, image=r.image, side=r.side, column=r.column,
                       line=r.line, firm_name=r.firm_name, true_town=r.true_town, pipeline_town=m.town.iat[0],
                       align_town=m.town_new.iat[0], named_town=m.town_named.iat[0], name_rule=m.name_rule.iat[0]))
g = pd.read_csv(G / 'gold_jan1920v207p1_0317_L_c2-3.csv')
d = R[1920]; p = d[(d.loc_id == 'jan1920v207p1') & (d.image == 317) & (d.side == 'L')]
for col in (2, 3):
    pc = p[p.column == col]; names = pc.firm_name.map(nf).tolist(); used = set()
    for r in g[g.column == col].itertuples():
        k = nf(r.firm_name); j = next((i for i, n in enumerate(names) if i not in used and n == k), None)
        if j is None:
            c = difflib.get_close_matches(k, [n if i not in used else '\0' for i, n in enumerate(names)], n=1, cutoff=0.8)
            j = names.index(c[0]) if c else None
        if j is None: continue
        used.add(j); m = pc.iloc[j]
        ev.append(dict(source='gold_1920_317L', edition=1920, loc_id='jan1920v207p1', image=317, side='L', column=col,
                       line=m.line, firm_name=r.firm_name, true_town=r.town, pipeline_town=m.town, align_town=m.town_new,
                       named_town=m.town_named, name_rule=m.name_rule))
ev = pd.DataFrame(ev)
for c in ('pipeline', 'align', 'named'): ev[f'{c}_ok'] = ev.true_town.map(nt) == ev[f'{c}_town'].map(nt)
ev.to_csv(OUT / 'town_name_eval.csv', index=False)
print(ev.groupby('source')[['pipeline_ok', 'align_ok', 'named_ok']].agg(['sum', 'size']).to_string())

# (b) city-edge cases
CASES = [(1920, 'jan1920v207p1', [528], 'R', 'Salem MA'), (1920, 'jan1920v207p2', [154, 155], None, 'Winston-Salem NC'),
         (1920, 'jan1920v207p2', [546, 547, 548], None, 'Roanoke VA'), (1913, 'jan1913v179p1', [373], 'L', 'Elizabeth/Englewood NJ'),
         (1920, 'jan1920v207p1', [820], 'R', 'Lowville NY'), (1920, 'jan1920v207p1', [88], 'R', 'Sacramento/Salinas CA'),
         (1913, 'jan1913v179p1', [322, 323], None, 'Butte/Busby MT'), (1913, 'jan1913v179p1', [450, 515, 518, 519], None, 'NYC 1913 (688 rows)')]
cs = []
for y, lid, ims, side, lab in CASES:
    d = R[y]; m = d[(d.loc_id == lid) & d.image.isin(ims)]
    if side: m = m[m.side == side]
    m = m[(m.name_rule != 'kept') | (m.town.map(nt) != m.town_new.map(nt))]
    for k, n in m.groupby(['image', 'side', 'town', 'town_new', 'town_named', 'name_rule']).size().items():
        cs.append(dict(case=lab, edition=y, loc_id=lid, image=k[0], side=k[1], pipeline_town=k[2], align_town=k[3],
                       named_town=k[4], name_rule=k[5], rows=n))
pd.DataFrame(cs).to_csv(OUT / 'town_name_cases.csv', index=False)

# (c) coverage
cv = []
for y, d in R.items():
    unres = d.rule == 'reset_unresolved'
    tgt = d.name_rule != 'kept'
    cv.append(dict(edition=y, rows=len(d), align_reset_unresolved=int(unres.sum()),
                   reset_unresolved_named=int((unres & d.name_rule.str.startswith('name')).sum()),
                   reset_unresolved_named_share=round((unres & d.name_rule.str.startswith('name')).sum() / max(1, unres.sum()), 3),
                   target_rows=int(tgt.sum()), named_rows=int(d.name_rule.str.startswith('name').sum()),
                   flagged_rows=int(d.name_rule.str.startswith('flag').sum()),
                   rows_changed_vs_align=int(d.changed.sum()),
                   rows_changed_vs_pipeline=int((d.town.map(nt) != d.town_named.map(nt)).sum()),
                   align_changed_vs_pipeline=int((d.town.map(nt) != d.town_new.map(nt)).sum())))
    for rule, n in d[d.changed].name_rule.value_counts().items():
        cv.append(dict(edition=y, rows=len(d), name_rule=rule, rows_changed_vs_align=int(n)))
cv = pd.DataFrame(cv); cv.to_csv(OUT / 'town_name_coverage.csv', index=False); print(cv.to_string())

# (d) sample of 50 changed rows
f = OUT / 'town_name_sample.csv'
if not (f.exists() and 'verdict' in pd.read_csv(f, nrows=1).columns):
    allc = pd.concat([d[d.changed].assign(edition=y) for y, d in R.items()])
    s = allc.sample(50, random_state=20261212)[['edition', 'loc_id', 'image', 'side', 'column', 'line', 'state', 'firm_name',
                                                 'town', 'town_new', 'rule', 'town_named', 'name_rule', 'candidates']]
    s['candidates'] = s.candidates.str.slice(0, 300)
    s = s.rename(columns={'town': 'pipeline_town', 'town_new': 'align_town', 'rule': 'align_rule'})
    s.sort_values(['edition', 'loc_id', 'image', 'side', 'column', 'line']).to_csv(f, index=False)
else:
    s = pd.read_csv(f)
    print(s.groupby(['edition', 'verdict']).size().to_string())

# (e) duplicated page sides
dup = []
for y in (1913, 1920):
    d = pd.read_parquet(HF / 'data' / f'dun_{y}.parquet', columns=['loc_id', 'image', 'side', 'firm_name']).astype(object)
    gs = {k: set(v.firm_name) for k, v in d.groupby(['loc_id', 'image', 'side'])}
    ks = sorted(gs)
    for i, k in enumerate(ks):
        for k2 in ks[i + 1:i + 4]:
            if k2[0] != k[0]: continue
            a, b = gs[k], gs[k2]
            if min(len(a), len(b)) > 50 and len(a & b) / min(len(a), len(b)) > 0.5:
                dup.append(dict(edition=y, loc_id=k[0], image=k[1], side=k[2], image_2=k2[1], side_2=k2[2],
                                names=len(a), names_2=len(b), shared=len(a & b)))
pd.DataFrame(dup).to_csv(OUT / 'town_name_duplicate_spreads.csv', index=False)
print('duplicated page sides', len(dup))
