"""Nebraska 1854-1922 newspaper universe (LoC directory) x holdings format x digitized status.
Inputs (in work dir W): tu.csv (titles_universe), ne_holdings_raw.csv (USNP holdings per holding record),
nshs_reels.csv (History Nebraska reel inventory, parsed), nedig.csv (NebraskAccess digitized list)."""
import pandas as pd, numpy as np, re, sys, difflib, collections, json
W = sys.argv[1]
Y0, Y1 = 1854, 1922

def norm(t):
    t = str(t).lower()
    t = re.sub(r'\(.*?\)', '', t); t = t.replace('&', ' and ')
    t = re.sub(r"[^a-z0-9 ]", ' ', t)
    t = re.sub(r'\b(the|and|a)\b', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()
def ntown(t):
    t = str(t).split(';')[0].lower().replace('saint', 'st').replace('st.', 'st')
    return re.sub(r'[^a-z]', '', t)
def sim(a, b):
    if not a or not b: return 0
    sa, sb = set(a.split()), set(b.split())
    j = len(sa & sb) / max(1, min(len(sa), len(sb)))
    return max(j, difflib.SequenceMatcher(None, a.replace(' ', ''), b.replace(' ', '')).ratio())

# ---------- universe
d = pd.read_csv(f'{W}/tu.csv', low_memory=False, dtype={'oclc': str, 'lccn': str})
d = d[(d.state == 'NE') & (d.form_of_item != 'o')]
d = d[(d.start_year_used <= Y1) & (d.end_year_used >= Y0)].copy()
d['oclc'] = d.oclc.fillna('').str.lstrip('0')
d['town'] = d.city.fillna('').str.split(';').str[0]
d['tk'] = d.town.map(ntown); d['nt'] = d.title.map(norm)
d['key'] = d.tk + '|' + d.nt
d['y0'] = d.start_year_used.clip(lower=Y0).astype(int); d['y1'] = d.end_year_used.clip(upper=Y1).astype(int)

# ---------- holdings
h = pd.read_csv(f'{W}/ne_holdings_raw.csv', dtype=str).fillna('')
h['film'] = h.c007.str.startswith('h')
h['call'] = h.f852.str.extract(r'\$i(\S+)')[0].fillna('')
h['inst'] = h.inst.str.split(';').str[0]
hb = h.groupby('oclc')

# 866 parser -> covered days per year (ranges as days; single dates count as one weekly issue = 7 days)
def parse866(s):
    out = collections.defaultdict(float)
    s = re.sub(r'\$\w', ' ', s)
    y = m = None
    for tok in re.split(r'[,\s<>]+', s):
        if not tok or not re.match(r'^[\d:\-]+$', tok): continue
        def ep(x, y, m):
            p = [int(v) for v in x.split(':') if v != '']
            if not p: return None
            if len(p) == 3: return p[0], p[1], p[2]
            if len(p) == 2:
                if p[0] > 1000: return p[0], p[1], None
                return y, p[0], p[1]
            if p[0] > 1000: return p[0], None, None
            return y, m, p[0]
        parts = tok.split('-')
        a = ep(parts[0], y, m)
        if a is None or a[0] is None: continue
        y, m = a[0], a[1] if a[1] else m
        b = a
        if len(parts) > 1 and parts[1]:
            b = ep(parts[1], y, m)
            if b is None or b[0] is None: b = a
            y, m = b[0], b[1] if b[1] else m
        try:
            da = pd.Timestamp(a[0], a[1] or 1, a[2] or 1)
            db = pd.Timestamp(b[0], b[1] or 12, b[2] or (pd.Timestamp(b[0], b[1] or 12, 1).days_in_month))
        except Exception:
            continue
        if db < da: continue
        if da == db: out[da.year] += 7; continue
        for yy in range(da.year, db.year + 1):
            s0 = max(da, pd.Timestamp(yy, 1, 1)); s1 = min(db, pd.Timestamp(yy, 12, 31))
            out[yy] += (s1 - s0).days + 1
    return {k: min(v, 365) for k, v in out.items()}

# ---------- NSHS reels
r = pd.read_csv(f'{W}/nshs_reels.csv', dtype=str).fillna('')
for c in ['y0', 'y1', 'm0', 'm1']: r[c] = pd.to_numeric(r[c], errors='coerce').fillna(0).astype(int)
r['single'] = r.y1 == 0
r['y1e'] = np.where(r.single, r.y0, r.y1)
r = r[(r.y0 > 1800) & (r.y0 < 2030)]
r['tk'] = r.town.map(ntown); r['nt'] = r.title.map(norm)
r['unit'] = r.tk + '|' + r.call
units = {}
for u, g in r.groupby('unit'):
    yrs = set(); ry = 0.0; single_only = True; ryrs = set()
    for _, x in g.iterrows():
        a, b = x.y0, max(x.y0, x.y1e)
        if not x.single: single_only = False
        span = range(max(a, Y0), min(b, Y1) + 1)
        yrs |= set(span)
        if not x.single: ryrs |= set(span)
        if len(span):
            ry += len(span) / (b - a + 1)   # pro-rated reel count for 1854-1922
    units[u] = dict(run_years=ryrs, years=yrs, reels_pre1923=ry, single_only=single_only, n_reels=len(g),
                    titles=set(g.nt), tk=g.tk.iloc[0], town=g.town.iloc[0], title=g.title.iloc[0], call=g.call.iloc[0])
by_town = collections.defaultdict(list)
for u, v in units.items(): by_town[v['tk']].append(u)

# ---------- digitized list
dg = pd.read_csv(f'{W}/nedig.csv')
dg['tk'] = dg.town.map(ntown); dg['nt'] = dg.title.map(norm)
dg_by_town = collections.defaultdict(list)
for _, x in dg.iterrows(): dg_by_town[x.tk].append(x)

# ---------- per directory group
rows = []
for key, g in d.groupby('key'):
    rec = dict(key=key, town=g.town.iloc[0], title=re.sub(r'\s*\(.*?\)\s*', ' ', g.title.iloc[0]).strip(),
               county=g.county.iloc[0], lccns=';'.join(sorted(set(g.lccn.dropna()))),
               freq=g.freq_class.mode().iloc[0], y0=int(g.y0.min()), y1=int(g.y1.max()),
               n_records=len(g), in_ca=int(g.in_ca.max()))
    life = set()
    for _, x in g.iterrows(): life |= set(range(x.y0, x.y1 + 1))
    rec['title_years'] = len(life)
    hs = pd.concat([hb.get_group(o) for o in g.oclc if o in hb.groups]) if any(o in hb.groups for o in g.oclc) else h.iloc[:0]
    film = hs[hs.film]; orig = hs[~hs.film]
    rec['usnp_film_nht'] = int((film.inst == 'NHT').sum())
    rec['usnp_film_other'] = int((film.inst != 'NHT').sum())
    rec['usnp_film_other_insts'] = ';'.join(sorted(set(film.inst[film.inst != 'NHT'])))
    rec['usnp_orig'] = int(len(orig))
    rec['usnp_orig_insts'] = ';'.join(sorted(set(orig.inst)))
    # NHT holding with no 007 'h': NSHS keeps both; still counted as original here
    # link to NSHS units: by call number, then fuzzy title within town
    us = set()
    for c in set(hs.call[hs.inst == 'NHT']):
        if g.tk.iloc[0] + '|' + c in units: us.add(g.tk.iloc[0] + '|' + c)
    how = 'call' if us else ''
    if not us:
        best = []
        for u in by_town.get(g.tk.iloc[0], []):
            s = max(sim(g.nt.iloc[0], t) for t in units[u]['titles'])
            ov = len(units[u]['years'] & life) > 0 or (rec['y0'] - 2 <= max(units[u]['years'] or {0}) and min(units[u]['years'] or {9999}) <= rec['y1'] + 2)
            if s >= 0.8 and ov: best.append(u)
        if best: us = set(best); how = 'fuzzy'
    rec['nshs_units'] = ';'.join(sorted(units[u]['call'] for u in us)); rec['nshs_link'] = how
    fy = set(); reels = 0.0; single_only = True; fry = set()
    for u in us:
        fy |= units[u]['years']; single_only &= units[u]['single_only']; fry |= units[u]['run_years']
    # restrict film years to this title's life (a call covers the whole lineage)
    fy_life = fy & life
    # pro-rate unit reels to this title's share of the unit's pre-1923 years
    for u in us:
        uy = units[u]['years']
        if uy: reels += units[u]['reels_pre1923'] * len(uy & life) / len(uy)
    rec['nshs_film_years'] = len(fy_life); rec['nshs_reels_est'] = round(reels, 2)
    rec['nshs_single_issue_only'] = int(bool(us) and single_only)
    # 866 coverage (NHT film holdings) within life years
    cov = collections.defaultdict(float)
    for s in film.f866[film.inst == 'NHT']:
        for yy, v in parse866(s).items(): cov[yy] = max(cov[yy], v)
    held = {yy: v for yy, v in cov.items() if yy in life}
    rec['usnp866_years'] = len(held)
    rec['usnp866_years_ge_half'] = sum(v >= 182 for v in held.values())
    allfy = fy_life | set(held)
    rec['film_years_any'] = len(allfy)
    rec['film_years_substantial'] = len((fry & life) | {yy for yy, v in held.items() if v >= 182})
    rec['usnp866_issue_share_in_held_years'] = round(np.mean([v / 365 for v in held.values()]), 3) if held else np.nan
    # digitized: CA, or NebraskAccess entry (same town, similar title, overlapping years)
    dig = 0; digrun = 0; plats = set()
    for x in dg_by_town.get(g.tk.iloc[0], []):
        if sim(g.nt.iloc[0], x.nt) >= 0.8 and x.y0 <= rec['y1'] and x.y1 >= rec['y0']:
            dig = 1; plats.add(str(x.platform).split(' (')[0]); digrun |= int(bool(x.run))
    rec['in_nebraskaccess'] = dig; rec['nebraskaccess_run'] = digrun; rec['nebraskaccess_platforms'] = ';'.join(sorted(plats))
    rec['digitized'] = int(rec['in_ca'] or dig)
    rows.append(rec)
T = pd.DataFrame(rows)

def fmt(x):
    if x.nshs_film_years > 0 or x.usnp_film_nht > 0: return 'microfilm_history_nebraska'
    if x.usnp_film_other > 0: return 'microfilm_other_only'
    if x.usnp_orig > 0: return 'original_paper_only'
    return 'no_known_holdings'
T['format'] = T.apply(fmt, axis=1)
T['film_year_share'] = (T.film_years_any / T.title_years).round(3)
T['substantial_year_share'] = (T.film_years_substantial / T.title_years).round(3)
T['fragmentary'] = np.where(T.format.str.startswith('microfilm'), (T.substantial_year_share < 0.5).astype(int), -1)
T.to_csv(f'{W}/titles_holdings.csv', index=False)
print(len(T), T.digitized.sum(), T.title_years.sum())
print(T.nshs_link.value_counts())
