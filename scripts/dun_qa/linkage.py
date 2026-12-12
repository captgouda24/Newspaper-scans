"""Rough 1913 -> 1920 linkage rates for notes/dun_gpu_quality.md section 5.
Usage: DUN_PARQUET_DIR=<dir with dun_1913.parquet, dun_1920.parquet> python3 scripts/dun_qa/linkage.py"""
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from load import load


def nt(s): return re.sub(r'[^A-Z]', '', str(s).upper())


def nn(s):
    s = re.sub(r'\(.*?\)', '', str(s).lower())
    for a, b in [(r'\b(wm|william)\b', 'wm'), (r'\b(chas|charles)\b', 'chas'), (r'\b(jas|james)\b', 'jas'), (r'\b(geo|george)\b', 'geo'),
                 (r'\b(the|inc|not|co|company|bros|brothers|and|son|sons)\b', ' ')]:
        s = re.sub(a, b, s)
    return re.sub(r'[^a-z]', '', s.replace('&', ' '))


a, b = load(1913), load(1920)
common = (set(a.state) & set(b.state)) - {'IOWA'}            # Iowa is only partly in LoC's Jan 1913
a, b = a[a.state.isin(common)].copy(), b[b.state.isin(common)].copy()
for x in (a, b):
    x['tk'] = x.state + '|' + x.town.map(nt); x['nk'] = x.firm_name.fillna('').map(nn)
real = a[~a.town.str.startswith('(') & (a.town != '?')]
m = (a.tk + '#' + a.nk).isin(set(b.tk + '#' + b.nk))
ca, cb = (a.tk + '#' + a.nk).value_counts(), (b.tk + '#' + b.nk).value_counts()
print('rows 1913 / 1920:', len(a), len(b))
print('1913 rows whose town exists in 1920:', round(real.tk.isin(set(b.tk)).mean(), 4))
print('exact state+town+name match:', round(m.mean(), 4))
print('unique 1-to-1 exact match:', round(len(set(ca[ca == 1].index) & set(cb[cb == 1].index)) / len(a), 4))
print('name within state, any town:', round((a.state + '#' + a.nk).isin(set(b.state + '#' + b.nk)).mean(), 4))
print('D+ or better:', round(m[a.capital_rating_code.isin(['AA', 'A+', 'A', 'B+', 'B', 'C+', 'C', 'D+'])].mean(), 4))
