#!/usr/bin/env python3
"""Kansas State Board of Agriculture: annual county acres and bushels of winter wheat,
spring wheat, corn and oats, rebuilt from Internet Archive word coordinates (_djvu.xml).

Sources (public domain; IA serves OCR with word boxes without a key). HathiTrust holds the
full run but its babel endpoints refuse scripted access (HTTP 403), so only IA copies are used.

Three table layouts occur:
  A  "crop" tables: one crop per table, rows = counties, columns = acres/bushels/value for one
     or two years (1879 quarterly, 1893-94, 1917-18 reports);
  B  "county" tables: one table per county chapter, rows = crops, columns = acres/product/value
     for two years (1883-84 report);
  C  as B for one year, columns acres/yield/product/price/value (1875 centennial report).

Rows are rebuilt from word boxes: words are grouped into lines by y; numeric words that the OCR
split ("355, 140") are re-joined; column right edges are estimated from the page's complete
rows and every number goes to the nearest column.

Output: data/gaez/crops/ks_board_county_year.csv and ks_board_validation.csv.
Usage: nice -n 19 python3 scripts/gaez/ks_board_crops.py --cache DIR
"""
import argparse, csv, difflib, os, pickle, re, statistics, subprocess, sys
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, 'data/gaez/crops/ks_board_county_year.csv')
VAL = os.path.join(REPO, 'data/gaez/crops/ks_board_validation.csv')

CROPS = {'WW': 'winter_wheat', 'SW': 'spring_wheat', 'CO': 'corn', 'OA': 'oats'}

# ---------------------------------------------------------------- volume configuration
# Layout A: pages -> list of segments. A segment is (start_heading_regex or None, crop codes).
# 'cols' lists the meaning of numeric columns left to right AFTER cents columns are dropped:
# tuples (slot, year, var); slot indexes the crop list of the segment ('*' = the segment crop).
VOLS = {
    'quarterlyreporto00unse': dict(  # Fourth quarterly report for 1879 (crop statistics 1879)
        layout='A', cents=True, years=[1879],
        pages={11: [(None, ['WW', 'XX'])], 12: [(None, ['SW', 'CO'])], 13: [(None, ['XX', 'OA'])]},
        cols=[(0, 1879, 'acres'), (0, 1879, 'bushels'), (0, 1879, 'value'),
              (1, 1879, 'acres'), (1, 1879, 'bushels'), (1, 1879, 'value')]),
    'kansasagricultur1491kans': dict(  # Ninth biennial report 1893-94
        layout='A', cents=True, years=[1893, 1894],
        pages={252: [(None, ['WW'])], 253: [(None, ['WW'])], 254: [(None, ['SW'])],
               255: [(None, ['SW']), (r'^CORN\b', ['CO'])], 256: [(None, ['CO'])],
               257: [(None, ['OA'])], 258: [(None, ['OA']), (r'^RYE\b', ['XX'])]},
        cols=[(0, 1893, 'acres'), (0, 1893, 'bushels'), (0, 1893, 'value'),
              (0, 1894, 'acres'), (0, 1894, 'bushels'), (0, 1894, 'value')]),
    'kansasagricultur2621kans': dict(  # Twenty-first biennial report 1917-18
        layout='A', cents=False, years=[1917, 1918],
        pages={620: [(None, ['WW17'])], 621: [(None, ['WW17'])], 622: [(None, ['WW18'])],
               623: [(None, ['WW18'])], 624: [(None, ['SW'])], 625: [(None, ['SW'])],
               626: [(None, ['CO'])], 627: [(None, ['CO'])], 628: [(None, ['OA'])],
               629: [(None, ['OA'])]},
        cols=[(0, 1917, 'acres'), (0, 1917, 'bushels'), (0, 1917, 'value'),
              (0, 1918, 'acres'), (0, 1918, 'bushels'), (0, 1918, 'value')],
        # winter wheat has one table per year: sown, harvested, bushels, value
        cols_ww={'WW17': [(0, 1917, 'sown'), (0, 1917, 'acres'), (0, 1917, 'bushels'), (0, 1917, 'value')],
                 'WW18': [(0, 1918, 'sown'), (0, 1918, 'acres'), (0, 1918, 'bushels'), (0, 1918, 'value')]}),
    'kansasagricultur9418kans': dict(  # Fourth biennial report 1883-84, county chapters
        layout='B', cents=True, years=[1883, 1884], pages=(19, 460), total_page=515,
        cols=[(1883, 'acres'), (1883, 'bushels'), (1883, 'value'),
              (1884, 'acres'), (1884, 'bushels'), (1884, 'value')]),
    # Centennial edition, fourth annual report (1875 crops). Disabled: the scan's page order is
    # disturbed (county chapters interleaved) and its old OCR loses most table headers, so county
    # attribution is unreliable (32 of ~70 counties recovered in tests). Needs re-OCR + manual map.
    '_disabled_cu31924089430007': dict(
        layout='C', cents=False, years=[1875], pages=(52, 300),
        cols=[(1875, 'acres'), (1875, 'yield'), (1875, 'bushels'), (1875, 'price'), (1875, 'value')]),
}

# ---------------------------------------------------------------- djvu.xml
WRE = re.compile(r'<WORD coords="(\d+),(\d+),(\d+),(\d+)[^"]*"[^>]*>([^<]*)</WORD>')


def fetch(ident, cache):
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, ident + '_djvu.xml')
    if not os.path.exists(path):
        subprocess.run(['curl', '-sfL', '-o', path,
                        f'https://archive.org/download/{ident}/{ident}_djvu.xml'], check=True)
    return path


def load(path):
    pk = path + '.pkl'
    if os.path.exists(pk):
        return pickle.load(open(pk, 'rb'))
    pages, cur = [], None
    for line in open(path, encoding='utf-8', errors='replace'):
        if '<OBJECT ' in line:
            cur = {'w': int(re.search(r'width="(\d+)"', line).group(1)), 'words': []}
            pages.append(cur)
        m = WRE.search(line)
        if m and cur is not None:
            l, b, r, t, txt = m.groups()
            txt = txt.strip().replace('&amp;', '&').replace('&apos;', "'").replace('&quot;', '"')
            if txt:
                cur['words'].append((int(l), int(t), int(r), int(b), txt))
    pickle.dump(pages, open(pk, 'wb'))
    return pages


def lines(words):
    ws = sorted(words, key=lambda w: (w[1] + w[3]) / 2)
    if not ws:
        return []
    h = statistics.median(w[3] - w[1] for w in ws)
    out = []
    for w in ws:
        yc = (w[1] + w[3]) / 2
        if out and abs(yc - out[-1][0]) < 0.55 * h:
            out[-1][1].append(w)
            out[-1][0] = sum((x[1] + x[3]) / 2 for x in out[-1][1]) / len(out[-1][1])
        else:
            out.append([yc, [w]])
    return [(y, sorted(r, key=lambda w: w[0])) for y, r in out], h


# ---------------------------------------------------------------- tokens
NUMCH = re.compile(r'^[\$§]?[\d,\.;:/\^OoIl\'’]*\d[\d,\.;:/\^OoIl\'’i]*$')


def is_num(t):
    t = t.strip('$§*†‡()')
    return bool(t) and bool(NUMCH.match(t)) and sum(c.isdigit() for c in t) >= max(1, len(t) // 2)


def clean_num(t):
    t = t.strip('$§*†‡()').replace('O', '0').replace('o', '0').replace('I', '1').replace('l', '1')
    t = re.sub(r"[i'’]", '', t)
    return re.sub(r'[;:/\^]', ',', t)


def to_int(t, money=False):
    """'1,398.581' -> 1398581; '21,5.52' -> 21552; money: '1,291.08' -> 1291 (cents dropped)."""
    t = clean_num(t)
    m = re.match(r'^(.*)\.(\d{1,2})$', t)  # money cents
    if money and m and m.group(1):
        t = m.group(1)
    d = re.sub(r'\D', '', t)
    return int(d) if d else None


def to_float(t):
    t = clean_num(t)
    m = re.match(r'^([\d,\.]*?)[\.,](\d{1,2})$', t)
    if m:
        return float(re.sub(r'\D', '', m.group(1)) or 0) + float('0.' + m.group(2))
    d = re.sub(r'\D', '', t)
    return float(d) if d else None


def merge_split(nums, h):
    """Join numbers the OCR split in two: '355,' + '140', '2' + '054', '9,' + '378'."""
    out = []
    for w in nums:
        if out:
            p = out[-1]
            gap = w[0] - p[2]
            a, b = clean_num(p[4]), clean_num(w[4])
            join = gap < 0.9 * h and (a.endswith((',', '.')) or b.startswith((',', '.')) or
                                      (re.fullmatch(r'\d{1,3}', a) and re.fullmatch(r'\d{3}([,\.]\d{3})*', b)))
            if join:
                out[-1] = (p[0], min(p[1], w[1]), w[2], max(p[3], w[3]), a + ('' if a.endswith((',', '.')) or b.startswith((',', '.')) else ',') + b)
                continue
        out.append(w)
    return out


# ---------------------------------------------------------------- county names
def county_names():
    names = set()
    for r in csv.DictReader(open(os.path.join(REPO, 'data/gaez/counties/county_year.csv'))):
        if r['state'] == 'KS' and not r['name'].startswith(('NCA', 'Disputed')):
            names.add(r['name'].replace(' (ext)', '').upper())
    return sorted(names)


NAMES = None


def match_county(label, cutoff=0.78):
    lab = re.sub(r'[^A-Za-z\. ]', '', label).replace('.', ' ').strip().upper()
    lab = re.sub(r'\s+', ' ', lab)
    if not lab or len(lab) < 3:
        return None
    if lab in ('TOTAL', 'TOTALS', 'THE STATE', 'STATE'):
        return 'TOTAL'
    if re.match(r'^(TOTAL|THE STATE)', lab):
        return 'TOTAL'
    for cand in (lab, lab.replace(' ', ''), lab.split(' ')[0]):
        m = difflib.get_close_matches(cand, NAMES + ['MCPHERSON', 'STJOHN'], n=1, cutoff=cutoff)
        if m:
            return {'MCPHERSON': 'McPHERSON', 'STJOHN': 'ST. JOHN'}.get(m[0], m[0])
    return None


def split_label(row):
    lab, nums = [], []
    for w in row:
        if is_num(w[4]):
            nums.append(w)
        elif not nums:
            lab.append(w)
    return ' '.join(w[4] for w in lab), nums


def page_no(lns):
    """Printed page number: a number of up to 3 digits at the left or right end of the top line."""
    for y, r in lns[:2]:
        for w in (r[0], r[-1]):
            d = re.sub(r'\D', '', w[4])
            if d and len(d) <= 3 and len(w[4]) <= 5:
                return int(d)
    return ''


def col_centers(rows_nums, n):
    full = [nums for nums in rows_nums if len(nums) == n]
    if len(full) < 2:
        return None
    return [statistics.median(nums[i][2] for nums in full) for i in range(n)]


def assign(nums, centers, tol):
    out = [None] * len(centers)
    for w in nums:
        d = [abs(w[2] - c) for c in centers]
        i = min(range(len(d)), key=d.__getitem__)
        if d[i] <= tol and out[i] is None:
            out[i] = w
    return out


# ---------------------------------------------------------------- layout A
def ncols_A(cfg, cols):
    return sum(2 if (cfg['cents'] and v == 'value') else 1 for _, _, v in cols)


# ---------------------------------------------------------------- layouts B and C
CROP_LAB = [('WW', re.compile(r'^w\w{3,5}\s*wh', re.I)), ('SW', re.compile(r'^s\w{3,5}\s*wh', re.I)),
            ('CO', re.compile(r'^c[o0](rn|m|ra|ru|rii)\b', re.I)), ('OA', re.compile(r'^[o0]a[tl][sa]\b', re.I))]
TITLE = re.compile(r'^([A-Z][A-Za-z\.\' ]{2,20}?)\s+C[O0]UNTY\.?$')
MAPCAP = re.compile(r'^MAP\W+\w\w\W+([A-Za-z][A-Za-z\.\' ]{2,20}?)\s+C[O0]UNTY', re.I)
HEADER = re.compile(r'(?:Report|REPORT)\W+([A-Z][A-Za-z\.\' ]{2,20}?)\s+C[Oo0]unty', re.I)


FIRST_WORDS = ['winter', 'spring', 'rye', 'corn', 'barley', 'oats', 'buckwheat', 'irish', 'sweet',
               'castor', 'cotton', 'flax', 'hemp', 'tobacco', 'broom', 'millet', 'timothy', 'clover',
               'prairie', 'rice', 'sorghum', 'other', 'potatoes', 'kaffir', 'milo', 'jerusalem']
CODE = {'winter': 'WW', 'spring': 'SW', 'corn': 'CO', 'oats': 'OA'}


def crop_of(lab):
    """Crop code of a row label in a county table, tolerant of OCR ('Cora', 'Cats', 'Wiuter')."""
    w = re.sub(r'[^a-z ]', '', lab.lower()).split()
    if not w:
        return None
    if re.fullmatch(r'c[o0](rn|m|ra|ru|rii|rn\w)', w[0]):
        w[0] = 'corn'
    m = difflib.get_close_matches(w[0], FIRST_WORDS, n=1, cutoff=0.7)
    if not m or m[0] not in CODE:
        return None
    if m[0] in ('winter', 'spring') and not (len(w) > 1 and difflib.get_close_matches(w[1], ['wheat'], cutoff=0.6)):
        return None
    if m[0] == 'corn' and len(w) > 1 and w[1] not in ('bu', 'ba', 'bn', 'b'):
        return None
    return CODE[m[0]]


def extract_BC(ident, cfg, P):
    recs, county, county_raw = [], None, None
    cols = cfg['cols']
    n = sum(2 if (cfg['cents'] and v == 'value') else 1 for _, v in cols)
    a0, a1 = cfg['pages']
    seen = set()
    for seq in list(range(a0, a1 + 1)) + ([cfg['total_page']] if 'total_page' in cfg else []):
        if seq == cfg.get('total_page'):
            county = county_raw = 'TOTAL'
        res = lines(P[seq - 1]['words'])
        if not res:
            continue
        lns, h = res
        pno = page_no(lns)
        parsed, hdr_y = [], None
        for y, r in lns:
            txt = ' '.join(w[4] for w in r).strip()
            m = TITLE.match(txt) or MAPCAP.search(txt)
            strict = False
            if not m:
                m, strict = HEADER.search(txt), True  # running heads are often garbled: match strictly
            if m:
                c = match_county(m.group(1), 0.9 if strict else 0.78)
                if c and c != 'TOTAL':
                    county, county_raw = c, m.group(1).title()
                continue
            if re.search(r'Acres', txt) and re.search(r'Product|Yield|Value', txt):
                hdr_y = y  # column header of a crop table
                continue
            lab, nums = split_label(r)
            if not nums:
                continue
            code = crop_of(lab) if (hdr_y is not None and y > hdr_y and len(nums) >= 2) else None
            parsed.append((code, merge_split(nums, h), y, county, county_raw))
        ys = [p[2] for p in parsed if p[0] in ('WW', 'CO', 'OA')]
        if len(ys) < 2:
            continue
        # column centers from the rows of the crop table (rows with every column filled)
        table = [p[1] for p in parsed if min(ys) <= p[2] <= max(ys)]
        centers = col_centers(table, n) or cfg.setdefault('_centers', {}).get(seq % 2)
        if centers is None:
            print(f'  {ident} seq {seq}: no column centers', file=sys.stderr)
            continue
        cfg.setdefault('_centers', {})[seq % 2] = centers
        tol = 0.5 * min(b - a for a, b in zip(centers, centers[1:]))
        for code, nums, y, county, county_raw in parsed:
            if code is None or county is None:
                continue
            a = assign(nums, centers, tol)
            a2, j = [], 0
            for yr, var in cols:
                a2.append(a[j])
                j += 2 if (cfg['cents'] and var == 'value') else 1
            rec = defaultdict(dict)
            for (yr, var), w in zip(cols, a2):
                if w is not None:
                    rec[yr][var] = to_float(w[4]) if var in ('acres', 'yield', 'price') and cfg['layout'] == 'C' else to_int(w[4], money=(var == 'value'))
            for yr, v in rec.items():
                key = (county, code, yr)
                if key in seen:
                    continue
                seen.add(key)
                recs.append(dict(year=yr, county=county_raw, county_std=county, crop=CROPS[code],
                                 acres=v.get('acres'), bushels=v.get('bushels'), value=v.get('value'),
                                 acres_sown=None, yield_printed=v.get('yield'), source=ident, seq=seq, page=pno))
    return recs


# ---------------------------------------------------------------- main
def main():
    global NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', default='/tmp/ksboard_cache')
    ap.add_argument('--only', nargs='*')
    args = ap.parse_args()
    NAMES = county_names()
    allrecs = []
    for ident, cfg in VOLS.items():
        if ident.startswith('_disabled'):
            continue
        if args.only and ident not in args.only:
            continue
        P = load(fetch(ident, args.cache))
        if cfg['layout'] == 'A':
            cfg['_master'] = master_order(cfg, P)
            # fix the number of columns per page: cents double the value columns
            recs = extract_A2(ident, cfg, P)
        else:
            recs = extract_BC(ident, cfg, P)
        print(f'{ident}: {len(recs)} records', file=sys.stderr)
        allrecs += recs
    write(allrecs)


def extract_A2(ident, cfg, P):
    """Layout A with cents handled column-wise (value columns followed by a cents column)."""
    recs = []
    for seq, segs in sorted(cfg['pages'].items()):
        res = lines(P[seq - 1]['words'])
        lns, h = res
        pno = page_no(lns)
        seg_rows, cur = [], 0
        for y, r in lns:
            txt = ' '.join(w[4] for w in r)
            for k, (rx, _) in enumerate(segs):
                if rx and k > cur and re.search(rx, txt.strip()):
                    cur = k
            seg_rows.append((cur, r))
        for k, (rx, crops) in enumerate(segs):
            cols = cfg['cols']
            if 'cols_ww' in cfg and crops[0] in cfg['cols_ww']:
                cols = cfg['cols_ww'][crops[0]]
                crops = ['WW']
            n = ncols_A(cfg, cols)
            parsed = infer_labels([(y, r) for (kk, r), (y, _) in zip(seg_rows, lns) if kk == k],
                                  cfg['_master'], h)
            centers = col_centers([p[2] for p in parsed], n)
            key = (n, seq % 2)
            if centers is None:
                centers = cfg.setdefault('_centers', {}).get(key)
            if centers is None:
                print(f'  {ident} seq {seq}: no column centers', file=sys.stderr)
                continue
            cfg.setdefault('_centers', {})[key] = centers
            tol = 0.5 * min(b - a for a, b in zip(centers, centers[1:]))
            for lab, c, nums, inferred in parsed:
                a = assign(nums, centers, tol)
                a2, j = [], 0
                for (slot, yr, var) in cols:
                    a2.append(a[j])
                    j += 2 if (cfg['cents'] and var == 'value') else 1
                rec = defaultdict(dict)
                for (slot, yr, var), w in zip(cols, a2):
                    if w is not None:
                        rec[(crops[slot], yr)][var] = to_int(w[4], money=(var == 'value'))
                for (crop, yr), v in rec.items():
                    if crop not in CROPS:
                        continue
                    recs.append(dict(year=yr, county=lab.strip(' .'), county_std=c, crop=CROPS[crop],
                                     acres=v.get('acres'), bushels=v.get('bushels'), value=v.get('value'),
                                     acres_sown=v.get('sown'), yield_printed=None, source=ident, seq=seq, page=pno,
                                     inferred=inferred))
    return recs


def master_order(cfg, P):
    """All county names printed in the volume's crop tables, in alphabetical (printed) order."""
    seen = set()
    for seq in cfg['pages']:
        for y, r in lines(P[seq - 1]['words'])[0]:
            lab, nums = split_label(r)
            c = match_county(lab)
            if c and c != 'TOTAL' and nums:
                seen.add(c)
    return sorted(seen, key=lambda c: c.upper().replace('.', '').replace(' ', ''))


def infer_labels(rows, master, h):
    """Rows (y, words) of one table segment -> [(label, county, nums, inferred)].
    The OCR drops many county names on sparse pages (spring wheat): a numeric row with no
    readable name gets the county whose position in the alphabetical list matches its y,
    interpolated between the nearest rows whose names were read."""
    items = []
    for y, r in rows:
        lab, nums = split_label(r)
        c = match_county(lab)
        items.append([y, lab, c, merge_split(nums, h)])
    # a name the OCR put on its own line next to a nameless line of numbers belongs to it
    for a, b in zip(items, items[1:]):
        if abs(a[0] - b[0]) < 0.9 * h:
            for x, z in ((a, b), (b, a)):
                if x[2] and not x[3] and z[3] and not z[2] and not re.search(r'[A-Za-z]{3,}', z[1]):
                    z[1], z[2], x[2] = x[1], x[2], None
    idx = {c: i for i, c in enumerate(master)}
    anchors = [(it[0], idx[it[2]]) for it in items if it[2] in idx]
    last_anchor = max([y for y, _ in anchors] or [0])
    tot_y = min([it[0] for it in items if it[2] == 'TOTAL' and it[0] > last_anchor] or [1e9])
    out = []
    if len(anchors) >= 2:
        steps = [(y2 - y1) / (i2 - i1) for (y1, i1), (y2, i2) in zip(anchors, anchors[1:]) if i2 > i1]
        pitch = statistics.median(steps) if steps else 1.05 * h
    else:
        pitch = 1.05 * h
    used = {i for _, i in anchors}
    for y, lab, c, nums in items:
        if c:
            out.append((lab, c, nums, False))
            continue
        if not nums or re.search(r'[A-Za-z]{3,}', lab) or not anchors or y > tot_y:
            continue
        before = [a for a in anchors if a[0] < y]
        after = [a for a in anchors if a[0] > y]
        if before and after:
            (y1, i1), (y2, i2) = before[-1], after[0]
            if i2 <= i1:
                continue
            i = i1 + (y - y1) / (y2 - y1) * (i2 - i1)
        elif before:
            y1, i1 = before[-1]
            i = i1 + (y - y1) / pitch
            if i - i1 > 4.5:
                continue
        else:
            y2, i2 = after[0]
            i = i2 - (y2 - y) / pitch
            if i2 - i > 4.5:
                continue
        i = round(i)
        if abs(i - round(i)) > 0.35 or i in used or not 0 <= i < len(master):
            continue
        used.add(i)
        out.append((lab, master[i], nums, True))
    return out


def nass_state():
    """NASS Quick Stats Kansas state acres harvested and production (all wheat, corn grain, oats)."""
    import gzip
    out = {}
    path = os.path.join(REPO, 'data/gaez/crops/nass_1866_1925.csv.gz')
    for r in csv.DictReader(gzip.open(path, 'rt')):
        if r['STATE_ALPHA'] != 'KS' or r['AGG_LEVEL_DESC'] != 'STATE':
            continue
        sd = r['SHORT_DESC']
        crop = {'WHEAT': 'wheat', 'CORN, GRAIN': 'corn', 'OATS': 'oats'}.get(sd.split(' - ')[0])
        var = 'a' if sd.endswith('ACRES HARVESTED') else 'b' if 'PRODUCTION, MEASURED IN BU' in sd else None
        if crop and var:
            out[(int(r['YEAR']), crop, var)] = float(r['VALUE'].replace(',', ''))
    return out


FIELDS = ['year', 'county', 'county_std', 'crop', 'acres', 'bushels', 'value', 'acres_sown',
          'yield_printed', 'source', 'seq', 'page', 'flag']


def write(recs):
    # state totals printed in the tables
    tot = {}
    body = []
    for r in recs:
        if r['county_std'] == 'TOTAL':
            tot.setdefault((r['year'], r['crop'], r['source']), r)
        else:
            body.append(r)
    # flags: yield outside 0-80 bu/acre, or bushels/acres missing
    price = defaultdict(list)
    for r in body:
        if r['value'] and r['bushels']:
            price[(r['year'], r['crop'], r['source'])].append(r['value'] / r['bushels'])
    price = {k: statistics.median(v) for k, v in price.items()}
    for r in body:
        f = []
        a, b, v = r['acres'], r['bushels'], r['value']
        if r.get('inferred'):
            f.append('county_inferred_from_row_position')
        if a is None:
            f.append('acres_missing')
        if b is None:
            f.append('bushels_missing')  # often a real blank: crop failure (e.g. western KS 1893-94)
        if a and b is not None and not (0 <= b / a <= 80):
            f.append('yield_out_of_range')
        p = price.get((r['year'], r['crop'], r['source']))
        if b and v and p and not 0.6 < (v / b) / p < 1.6:
            f.append('value_check_failed')  # value/bushels far from the table's median price
        r['flag'] = ';'.join(f)
    body.sort(key=lambda r: (r['year'], r['crop'], r['county_std']))
    with open(OUT, 'w', newline='') as fh:
        w = csv.DictWriter(fh, FIELDS, extrasaction='ignore')
        w.writeheader()
        w.writerows(body)
    # validation: county sums vs printed totals
    sums = defaultdict(lambda: [0, 0, 0])
    for r in body:
        s = sums[(r['year'], r['crop'], r['source'])]
        s[0] += r['acres'] or 0
        s[1] += r['bushels'] or 0
        s[2] += 1
    nass = nass_state()
    with open(VAL, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['year', 'crop', 'source', 'n_counties', 'sum_acres', 'printed_total_acres',
                     'sum_bushels', 'printed_total_bushels', 'acres_rel_diff', 'bushels_rel_diff',
                     'nass_acres', 'nass_bushels', 'board_vs_nass_acres', 'board_vs_nass_bushels'])
        for k in sorted(sums):
            s = sums[k]
            t = tot.get(k, {})
            ta, tb = t.get('acres'), t.get('bushels')
            # NASS has all wheat only (before 1909): compare winter+spring printed totals with it
            ba, bb = ta or s[0], tb or s[1]
            com = 'wheat' if 'wheat' in k[1] else k[1]
            if com == 'wheat':
                o = 'spring_wheat' if k[1] == 'winter_wheat' else 'winter_wheat'
                ot, os_ = tot.get((k[0], o, k[2]), {}), sums.get((k[0], o, k[2]), [0, 0, 0])
                ba += ot.get('acres') or os_[0]
                bb += ot.get('bushels') or os_[1]
            na, nb = nass.get((k[0], com, 'a')), nass.get((k[0], com, 'b'))
            w.writerow([k[0], k[1], k[2], s[2], s[0], ta or '', s[1], tb or '',
                        f'{(s[0] - ta) / ta:.4f}' if ta else '', f'{(s[1] - tb) / tb:.4f}' if tb else '',
                        na or '', nb or '', f'{ba / na:.3f}' if na else '', f'{bb / nb:.3f}' if nb else ''])
    print(f'wrote {len(body)} rows to {OUT}', file=sys.stderr)


if __name__ == '__main__':
    main()
