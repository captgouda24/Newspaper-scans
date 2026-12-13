"""Machine checks of the GPU-pipeline Dun release (HF dataset captgouda24/r-g-dun), as reported in notes/dun_gpu_quality.md.

Usage: python3 scripts/dun_qa/checks.py <dir with dun_1913.parquet, dun_1920.parquet> <out dir>
Get the parquets with huggingface_hub.hf_hub_download("captgouda24/r-g-dun", "data/dun_19xx.parquet", repo_type="dataset").
Writes suspect_state_pages.csv, suspect_town_headings.csv, band_carryover.csv, field_shift_strips.csv, loop_strips.csv,
checks_summary.csv to <out dir>. Needs pandas + pyarrow. About 3 minutes; run at nice 19."""
import sys, re, bisect
from pathlib import Path
import numpy as np, pandas as pd

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
CODES = {'AA', 'A+', 'A', 'B+', 'B', 'C+', 'C', 'D+', 'D', 'E', 'F', 'G', 'H', 'J', 'K', 'L', 'M', ''}
# k1912 key (data/dun/keys_ratings.csv on claude/dun): credit codes allowed with each capital code
HI = {'AA': 'A1 1 1½ 2', 'A+': 'A1 1 1½ 2', 'A': 'A1 1 1½ 2', 'B+': '1 1½ 2 2½', 'B': '1 1½ 2 2½', 'C+': '1 1½ 2 2½',
      'C': '1½ 2 2½ 3', 'D+': '1½ 2 2½ 3', 'D': '1½ 2 2½ 3', 'E': '2 2½ 3 3½', 'F': '2½ 3 3½ 4', 'G': '3 3½ 4', 'H': '3 3½ 4',
      'J': '3 3½ 4', 'K': '3 3½ 4', 'L': '3½ 4', 'M': '3½ 4', '': '1 2 3 4'}
ALLOWED = {k: set(v.split()) for k, v in HI.items()}


def load(y):
    d = pd.read_parquet(SRC / f'dun_{y}.parquet')
    for c in d.columns:
        if 'str' in str(d[c].dtype): d[c] = d[c].astype(object).where(d[c].notna(), None)
    for c in ['image', 'column', 'segment', 'line']: d[c] = d[c].astype(int)
    d['pg'] = d.image * 2 + (d.side == 'R').astype(int)
    return d


def nt(s): return re.sub(r'[^A-Z]', '', str(s).upper().replace('ST.', 'SAINT').replace('MC', 'MAC'))


summary, states, heads, bands, shifts, loops = [], [], [], [], [], []
for y in (1913, 1920):
    d = load(y); N = len(d); S = lambda k, v: summary.append(dict(edition=y, check=k, value=v))
    S('rows', N)
    # 1. state from the running head: a page side whose state differs from the three page sides before and after
    top = d.groupby(['loc_id', 'pg']).agg(st=('state', lambda s: s.mode()[0]), n=('state', 'size'),
                                          rh=('running_head', lambda s: s.dropna().iloc[0] if s.notna().any() else None)).reset_index()
    for v, g in top.groupby('loc_id'):
        g = g.sort_values('pg').reset_index(drop=True)
        for i in range(len(g)):
            p, q = g.st[max(0, i - 3):i].tolist(), g.st[i + 1:i + 4].tolist()
            if p and q and g.st[i] not in p and g.st[i] not in q:
                states.append(dict(edition=y, loc_id=v, image=g.pg[i] // 2, side='LR'[g.pg[i] % 2], state=g.st[i], rows=g.n[i],
                                   running_head=g.rh[i], state_before=p[-1], state_after=q[0]))
    S('rows on page sides with an isolated (wrong) state', sum(r['rows'] for r in states if r['edition'] == y))
    # 2. rating codes against the k1912 key
    cap, cr = d.capital_rating_code.fillna(''), d.credit_rating_code.fillna('')
    ok = np.array([(c in ALLOWED) and (r == '' or r in ALLOWED[c]) for c, r in zip(cap, cr)])
    S('share of rows whose rating pair is valid under k1912', round(ok.mean(), 4))
    S('rows with a word in the capital field (fields shifted right)', int((~cap.isin(CODES) & cap.str.contains(r'[a-z]{2}')).sum()))
    d['sh'] = (~cap.isin(CODES) & cap.str.contains(r'[a-z]{2}'))
    g = d.groupby(['loc_id', 'image', 'side', 'column', 'segment']).agg(shifted=('sh', 'sum'), rows=('sh', 'size'),
                                                                       city=('town', lambda s: s.mode()[0])).reset_index()
    g = g[g.shifted >= 0.2 * g.rows].assign(edition=y); shifts.append(g)
    S('strips with >=20% shifted rows', len(g)); S('rows in those strips', int(g.rows.sum()))
    # 3. repetition loops: the same full row >=4 times in one strip
    k = d.assign(**{c + '_': d[c].fillna('') for c in ['firm_name', 'line_of_trade', 'capital_rating_code', 'credit_rating_code']})
    c = k.groupby(['loc_id', 'image', 'side', 'column', 'segment', 'firm_name_', 'line_of_trade_', 'capital_rating_code_',
                   'credit_rating_code_']).size().reset_index(name='times')
    c = c[c.times >= 4].assign(edition=y); loops.append(c)
    S('rows in repetition loops (same row >=4x in a strip)', int(c.times.sum()))
    # 4. big town runs outside the alphabetical span of the page's own small headings (hallucinated / sliced city headings)
    e = d[~d.town.str.startswith('(') & (d.town != '?')]
    h = e.groupby(['state', 'loc_id', 'pg', 'town'], sort=False).size().reset_index(name='n')
    for st, gg in h.groupby('state', sort=False):
        names = sorted(set(gg.town.map(nt))); M = len(names)
        gg = gg.assign(r=gg.town.map(lambda x: bisect.bisect_left(names, nt(x)) / M))
        sm = gg[gg.n < 30].groupby(['loc_id', 'pg']).r.agg(['size', 'min', 'max']); sm = sm[sm['size'] >= 3]
        gg = gg.join(sm, on=['loc_id', 'pg'], how='inner')
        gg = gg[(gg.n >= 30) & ((gg.r < gg['min'] - 0.01) | (gg.r > gg['max'] + 0.01))]
        for r in gg.itertuples():
            heads.append(dict(edition=y, state=st, loc_id=r.loc_id, image=r.pg // 2, side='LR'[r.pg % 2], town=r.town, rows=r.n))
    S('rows under big town runs outside the page\'s alphabetical span', sum(r['rows'] for r in heads if r['edition'] == y))
    # 5. a column top that carries over the previous column's town although its firm names restart the alphabet
    d['fl'] = d.firm_name.fillna('').str.upper().str.extract(r'([A-Z])', expand=False).fillna('')
    d['col'] = d.loc_id + '|' + d.pg.astype(str) + '|' + d.column.astype(str)
    d['run'] = ((d.town != d.town.shift()) | (d.col != d.col.shift())).cumsum()
    R = d.groupby('run', sort=False).agg(col=('col', 'first'), town=('town', 'first'), n=('town', 'size'),
                                         f0=('fl', lambda s: s.iloc[:3].min()), f1=('fl', lambda s: s.iloc[-3:].max()))
    fr, lr = R.groupby('col', sort=False).head(1).set_index('col'), R.groupby('col', sort=False).tail(1).set_index('col')
    cols = d.col.unique(); nb = 0
    for a, b in zip(cols[:-1], cols[1:]):
        if a.split('|')[0] != b.split('|')[0]: continue
        la, fb = lr.loc[a], fr.loc[b]
        if la.town == fb.town and fb.n >= 10 and la.f1 and fb.f0 and ord(la.f1) - ord(fb.f0) >= 2 and not fb.town.startswith('('):
            l, p, cc = b.split('|'); bands.append(dict(edition=y, loc_id=l, image=int(p) // 2, side='LR'[int(p) % 2], column=int(cc),
                                                        town=fb.town, rows=fb.n, prev_col_last_letter=la.f1, first_letter=fb.f0)); nb += fb.n
    S('rows in column tops that inherit a town across a band break', nb)

pd.DataFrame(summary).to_csv(OUT / 'checks_summary.csv', index=False)
pd.DataFrame(states).to_csv(OUT / 'suspect_state_pages.csv', index=False)
pd.DataFrame(heads).sort_values(['edition', 'rows'], ascending=[True, False]).to_csv(OUT / 'suspect_town_headings.csv', index=False)
pd.DataFrame(bands).to_csv(OUT / 'band_carryover.csv', index=False)
pd.concat(shifts).to_csv(OUT / 'field_shift_strips.csv', index=False)
pd.concat(loops).to_csv(OUT / 'loop_strips.csv', index=False)
print(pd.DataFrame(summary).to_string())
