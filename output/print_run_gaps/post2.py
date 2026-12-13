import pandas as pd, json, re, collections
rec = pd.read_pickle('u/rec.pkl'); LM = json.load(open('u/lin_members.json')); P = pd.read_pickle('u/P.pkl')
lin = dict(zip(P.lccn, P.lineage))
A = pd.read_csv('ask_list_by_archive.csv', dtype={'ca_lccn': str})
def yrs(s):
    out = []
    for part in s.split(','):
        a, _, b = part.strip().partition('-'); out += range(int(a), int(b or a) + 1)
    return out
def titles(r):
    mem = LM[lin[r.ca_lccn]]; d = collections.defaultdict(list)
    for y in yrs(r.years):
        alive = [m for m in mem if y in rec.at[m, 'yrs']] or [r.ca_lccn]
        key = lambda m: (m != r.ca_lccn, rec.at[m, 'freq_class'] != 'weekly', -len(rec.at[m, 'yrs']))
        d[sorted(alive, key=key)[0]].append(y)
    parts = []
    for m, ys in d.items():
        t = re.sub(r'\s*\(.*$', '', str(rec.at[m, 'title'])).strip().rstrip('.')
        parts.append(f"{t} [{m}] {min(ys)}-{max(ys)} ({len(ys)} yrs)")
    return '; '.join(parts)
A['titles_to_request'] = A.apply(titles, axis=1)
A = A.drop(columns=[c for c in ['lineage_titles'] if c in A.columns])
A.to_csv('ask_list_by_archive.csv', index=False)
print(A[['town','title','years','titles_to_request']].head(5).to_string())
