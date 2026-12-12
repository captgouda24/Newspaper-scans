"""Evaluate scripts/dun_qa/town_align.py (rule-based town assignment) against the hand checks and summarise changes.

Usage: python3 scripts/dun_qa/town_align_eval.py <town_align out dir> <dir with gold_jan1920v207p1_0317_L_c2-3.csv> <out dir>
The gold page is data/dun/model_test/gold_jan1920v207p1_0317_L_c2-3.csv on branch claude/dun.
Reads data/dun_qa/handcheck_rows.csv and town_adjudication.csv (this branch). Writes to <out dir>:
  town_align_eval.csv          hand-check rows and gold rows: true town, pipeline town, rule town
  town_align_changes.csv       rows changing town, by edition, state and rule
  town_align_order.csv         how well the alphabetical order holds (firms within towns, town headings)
  town_align_flagged_pages.csv the six adjudicated city-edge pages: rows by pipeline town -> rule town
  town_align_sample.csv        50 changed rows drawn at random (seed 20261212) for the scan check (verdicts added by hand)
"""
import sys, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from town_align import fkey, tkey, step

A, G, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
QA = Path(__file__).resolve().parents[2] / 'data' / 'dun_qa'
nt = lambda s: re.sub(r'[^A-Z]', '', str(s or '').upper())
nf = lambda s: re.sub(r'[^a-z0-9]', '', str(s or '').lower())
R = {y: pd.read_parquet(A / f'town_align_{y}.parquet') for y in (1913, 1920)}
for y, d in R.items():
    d['changed'] = d.town.map(nt) != d.town_new.map(nt)

# (a) hand check rows and the gold page
ev = []
hc = pd.read_csv(QA / 'handcheck_rows.csv')
for r in hc.itertuples():
    d = R[r.edition]
    m = d[(d.loc_id == r.loc_id) & (d.image == r.image) & (d.side == r.side) & (d.column == r.column) & (d.line == r.line)]
    if len(m):
        ev.append(dict(source='handcheck_120', edition=r.edition, loc_id=r.loc_id, image=r.image, side=r.side, column=r.column,
                       line=r.line, firm_name=r.firm_name, true_town=r.true_town, pipeline_town=m.town.iat[0],
                       rule_town=m.town_new.iat[0], rule=m.rule.iat[0]))
g = pd.read_csv(G / 'gold_jan1920v207p1_0317_L_c2-3.csv')
d = R[1920]; p = d[(d.loc_id == 'jan1920v207p1') & (d.image == 317) & (d.side == 'L')]
for col in (2, 3):
    pc = p[p.column == col]; names = pc.firm_name.map(nf).tolist(); used = set()
    for r in g[g.column == col].itertuples():
        k = nf(r.firm_name); j = next((i for i, n in enumerate(names) if i not in used and n == k), None)
        if j is None:
            import difflib
            c = difflib.get_close_matches(k, [n if i not in used else '\0' for i, n in enumerate(names)], n=1, cutoff=0.8)
            j = names.index(c[0]) if c else None
        if j is None: continue
        used.add(j); m = pc.iloc[j]
        ev.append(dict(source='gold_1920_317L', edition=1920, loc_id='jan1920v207p1', image=317, side='L', column=col, line=m.line,
                       firm_name=r.firm_name, true_town=r.town, pipeline_town=m.town, rule_town=m.town_new, rule=m.rule))
ev = pd.DataFrame(ev)
ev['pipeline_ok'] = ev.true_town.map(nt) == ev.pipeline_town.map(nt)
ev['rule_ok'] = ev.true_town.map(nt) == ev.rule_town.map(nt)
ev.to_csv(OUT / 'town_align_eval.csv', index=False)
print(ev.groupby('source')[['pipeline_ok', 'rule_ok']].agg(['sum', 'size']).to_string())

# (b) the adjudicated city-edge pages
adj = pd.read_csv(QA / 'town_adjudication.csv'); fl = []
for r in adj.itertuples():
    d = R[r.edition]; m = d[(d.loc_id == r.loc_id) & (d.image == r.image) & (d.side == r.side)]
    c = m.groupby(['town', 'town_new', 'rule']).size().reset_index(name='rows')
    for x in c.itertuples():
        fl.append(dict(edition=r.edition, loc_id=r.loc_id, image=r.image, side=r.side, state=r.state, pipeline_town=x.town,
                       rule_town=x.town_new, rule=x.rule, rows=x.rows))
pd.DataFrame(fl).to_csv(OUT / 'town_align_flagged_pages.csv', index=False)

# (c) changes by edition, state and rule
ch = []
for y, d in R.items():
    t = d.groupby('state').agg(rows=('changed', 'size'), changed=('changed', 'sum')).reset_index()
    for x in t.itertuples(): ch.append(dict(edition=y, state=x.state, rule='all', rows=x.rows, changed=x.changed))
    t = d[d.changed].groupby('rule').size()
    for k, v in t.items(): ch.append(dict(edition=y, state='ALL', rule=k, rows=len(d), changed=v))
    ch.append(dict(edition=y, state='ALL', rule='all', rows=len(d), changed=int(d.changed.sum())))
    ch.append(dict(edition=y, state='ALL', rule='flag: reset_unresolved (new town, name unknown)', rows=len(d),
                   changed=int((d.rule == 'reset_unresolved').sum())))
pd.DataFrame(ch).to_csv(OUT / 'town_align_changes.csv', index=False)
print(pd.DataFrame(ch).query("state=='ALL'").to_string())

# (d) how well the order holds
od = []
for y, d in R.items():
    d = d.sort_values(['loc_id', 'image', 'side', 'column', 'line'])
    k = d.firm_name.map(fkey).values; t = d.town_new.map(nt).values; t0 = d.town.map(nt).values
    st = [step(a, b) for a, b in zip(k[:-1], k[1:])]
    st = np.array(st)
    sz = pd.Series(t).map(pd.Series(t).value_counts()).values[1:]
    clean = (t[1:] == t[:-1]) & (t0[1:] == t[1:]) & (d.rule.values[1:] == 'heading') & (d.bands.values[1:] == 1)
    for lab, m in [('within town, towns < 300 rows', clean & (sz < 300)), ('within town, towns >= 300 rows', clean & (sz >= 300))]:
        od.append(dict(edition=y, what=lab, pairs=int(m.sum()), in_order_3_letters=round((st[m] == 'asc').mean(), 4),
                       small_reset=round((st[m] == 'small').mean(), 4), big_reset=round((st[m] == 'big').mean(), 4)))
    b = (t[1:] != t[:-1]) & (d.rule.values[1:] == 'heading')
    od.append(dict(edition=y, what='at accepted town boundaries', pairs=int(b.sum()), in_order_3_letters=round((st[b] == 'asc').mean(), 4),
                   small_reset=round((st[b] == 'small').mean(), 4), big_reset=round((st[b] == 'big').mean(), 4)))
gg = g.sort_values(['column', 'line']); k = gg.firm_name.map(fkey).values; t = gg.town.values
st = np.array([step(a, b) for a, b in zip(k[:-1], k[1:])]); same = t[1:] == t[:-1]
od.append(dict(edition=1920, what='gold page 317L (hand-adjudicated), within town', pairs=int(same.sum()),
               in_order_3_letters=round((st[same] == 'asc').mean(), 4), small_reset=round((st[same] == 'small').mean(), 4),
               big_reset=round((st[same] == 'big').mean(), 4)))
od = pd.DataFrame(od); od.to_csv(OUT / 'town_align_order.csv', index=False); print(od.to_string())

# sample of 50 changed rows for the scan check. Drawn once (seed 20261212) from the output before the running-head
# guard; the verdicts were then entered by hand, so an existing file with verdicts is kept, not redrawn.
f = OUT / 'town_align_sample.csv'
if not (f.exists() and 'verdict' in pd.read_csv(f, nrows=1).columns):
    allc = pd.concat([d[d.changed].assign(edition=y) for y, d in R.items()])
    s = allc.sample(50, random_state=20261212)[['edition', 'loc_id', 'image', 'side', 'column', 'line', 'state', 'firm_name',
                                                 'town', 'town_new', 'rule', 'bands']]
    s = s.rename(columns={'town': 'pipeline_town', 'town_new': 'rule_town'}).sort_values(['edition', 'loc_id', 'image', 'side', 'column', 'line'])
    s.to_csv(f, index=False)
else:
    s = pd.read_csv(f)
    print(s.verdict.value_counts().to_string()); print(pd.crosstab(s.verdict, s.still_changed_with_guard).to_string())
