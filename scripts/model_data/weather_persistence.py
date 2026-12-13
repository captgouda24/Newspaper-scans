"""Year-to-year persistence (lag-1 autocorrelation) of growing-season weather, KS NE IA OH MI MO.

Inputs (pass paths as arguments; none are stored in this branch):
  --panel     data/gaez/panel/county_year_weather_1870_1920.csv.gz   (branch claude/gaez)
  --smallgrain data/gaez/panel/county_year_weather_smallgrain.csv.gz (branch claude/gaez)
  --lbda      NOAA paleo CDiv-LBDP-PMDI-v1.0.txt  https://www.ncei.noaa.gov/pub/data/paleo/drought/  (11 MB)
  --ushcn-prcp / --ushcn-tavg  extracted USHCN v2.5 raw tars  https://www.ncei.noaa.gov/pub/data/ushcn/v2.5/
  --ushcn-stations ushcn-v2.5-stations.txt
Output: one CSV row per (source, variable, period, demeaning): pooled lag-1 autocorrelation of the
unit-demeaned series (and unit+year demeaned where noted), number of year pairs, number of units.
Pooled within-unit AR(1) with T~25 has a Nickell-type downward bias of roughly -1/T (about -0.04).
"""
import argparse, glob
import numpy as np, pandas as pd

STATES = {'13': 'IA', '14': 'KS', '20': 'MI', '23': 'MO', '25': 'NE', '33': 'OH'}

def pooled(df, key, v, a, b, yfe=False):
    x = df[(df.year >= a) & (df.year <= b)][[key, 'year', v]].dropna().copy()
    x['r'] = x[v] - x.groupby(key)[v].transform('mean')
    if yfe:
        x['r'] -= x.groupby('year')['r'].transform('mean')
    x = x.sort_values([key, 'year'])
    x['l'] = x.groupby(key)['r'].shift(); x['ly'] = x.groupby(key)['year'].shift()
    x = x[x.ly == x.year - 1]
    if len(x) < 30:
        return np.nan, len(x), x[key].nunique()
    return float(np.corrcoef(x.r, x.l)[0, 1]), len(x), x[key].nunique()

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--panel'); p.add_argument('--smallgrain'); p.add_argument('--lbda')
    p.add_argument('--ushcn-prcp'); p.add_argument('--ushcn-tavg'); p.add_argument('--ushcn-stations')
    p.add_argument('--out', required=True)
    a = p.parse_args(); rows = []
    if a.panel:
        d = pd.read_csv(a.panel)
        if a.smallgrain:
            s = pd.read_csv(a.smallgrain)
            d = d.merge(s[['id', 'version', 'year', 'sg_pcpn', 'fw_pcpn']], on=['id', 'version', 'year'], how='left')
        for per in [(1870, 1894), (1895, 1920), (1870, 1920)]:
            for v in ['gs_pcpn', 'gs_tmpc', 'edd29', 'gdd10_29', 'lbda_pdsi', 'nc_jja_pdsi', 'fw_pcpn', 'sg_pcpn']:
                if v not in d: continue
                for yfe in (False, True):
                    r, n, u = pooled(d, 'id', v, *per, yfe)
                    rows.append(('gaez county panel', v, f'{per[0]}-{per[1]}', 'all 6', 'county+year' if yfe else 'county', r, n, u))
        for st, g in d.groupby('state'):
            for v in ['gs_pcpn', 'gs_tmpc', 'edd29', 'lbda_pdsi']:
                r, n, u = pooled(g, 'id', v, 1870, 1920)
                rows.append(('gaez county panel', v, '1870-1920', st, 'county', r, n, u))
    if a.lbda:
        L = []
        for line in open(a.lbda):
            f = line.split()
            if len(f) < 2 or f[1] == 'NA' or f[0][:2] not in STATES: continue
            L.append((STATES[f[0][:2]], f[0][:4], int(f[0][6:]), float(f[1])))
        L = pd.DataFrame(L, columns=['state', 'div', 'year', 'pmdi'])
        for per in [(1700, 1799), (1800, 1869), (1870, 1894), (1895, 1922), (1923, 1978), (1700, 1978)]:
            r, n, u = pooled(L, 'div', 'pmdi', *per)
            rows.append(('LBDP climate-division JJA PMDI (tree-ring recon)', 'pmdi', f'{per[0]}-{per[1]}', 'all 6', 'division', r, n, u))
        for st, g in L.groupby('state'):
            r, n, u = pooled(g, 'div', 'pmdi', 1800, 1922)
            rows.append(('LBDP climate-division JJA PMDI (tree-ring recon)', 'pmdi', '1800-1922', st, 'division', r, n, u))
    if a.ushcn_stations:
        stn = {l[:11]: l[38:40] for l in open(a.ushcn_stations)}
        for kind, path in (('prcp', a.ushcn_prcp), ('tavg', a.ushcn_tavg)):
            if not path: continue
            R = []
            for f in glob.glob(f'{path}/**/*.raw.{kind}', recursive=True):
                sid = f.split('/')[-1][:11]
                if stn.get(sid) not in STATES.values(): continue
                for line in open(f):
                    y = int(line[12:16])
                    vals = [int(line[16 + m * 9:22 + m * 9]) for m in range(12)]
                    gs = vals[3:9]
                    if -9999 not in gs:
                        R.append((sid, y, sum(gs) / (100 if kind == 'prcp' else 600)))
            D = pd.DataFrame(R, columns=['sid', 'year', 'v'])
            for per in [(1850, 1894), (1895, 1922), (1850, 1922)]:
                r, n, u = pooled(D, 'sid', 'v', *per)
                rows.append((f'USHCN v2.5 raw stations, Apr-Sep {kind}', kind, f'{per[0]}-{per[1]}', 'all 6', 'station', r, n, u))
    out = pd.DataFrame(rows, columns=['source', 'variable', 'period', 'states', 'demeaned_by', 'ac1', 'n_pairs', 'n_units'])
    out['ac1'] = out.ac1.round(3)
    out.to_csv(a.out, index=False); print(out.to_string(index=False))

if __name__ == '__main__':
    main()
