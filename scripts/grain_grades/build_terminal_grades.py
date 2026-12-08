"""Compile hand transcriptions in data/grain_grades/terminal_raw/*.txt into
data/grain_grades/terminal_grades.csv (long) and terminal_grades_checks.csv.

Raw file format: 'key: value' header lines; 'table:' starts a table block (its own
title/unit/printed_total/monthly_totals/note keys follow); 'grain:' sets the grain;
'<label as printed> | <value>' is a data row (value 0 = printed blank/dots); an optional third field
'class=..;grade=..;rank=..' overrides the parsed class/grade/rank (used for combined grades).
Optional per-table 'grain_total: <grain> <n>' lines give printed grain subtotals.
"""
import csv, glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, 'data/grain_grades/terminal_raw')

ABBR = [(r"\bw\.\s*", 'white '), (r"\bh'?d\b", 'hard'), (r"\bnor\.?\b", 'northern'), (r"\bnorth\.?\b", 'northern'),
        (r"\bs\.\s*", 'spring '), (r"clip'?d", 'clipped'), (r"\bbrew'?g\b", 'brewing'), (r"\bgr\.\s*", 'grade ')]

# Named grades without a number (corn before the 1880s numbering, etc.):
# label -> (class, grade); ranks for these are set in grade_rank().
SPECIAL = {'white': ('white', 'white'), 'yellow': ('yellow', 'yellow'),
           'high mixed': ('high mixed', 'high mixed'), 'new high mixed': ('new high mixed', 'new high mixed'),
           'new mixed': ('new mixed', 'new mixed'), 'mixed': ('mixed', 'mixed')}
CLASS_NORM = {'northern': 'northern spring', 'long red': 'long red winter'}
SPECIAL_RANK = {'white': 1, 'yellow': 1, 'high mixed': 2, 'new high mixed': 3, 'new mixed': 3, 'mixed': 3}

def parse_label(label):
    l = label.lower().strip().rstrip('.').strip()
    l = re.sub(r'\bs\.\s*g\b\.?', 'no grade', l)      # 'S. G.' = sample grade (1910s)
    for a, b in ABBR:
        l = re.sub(a, b, l)
    l = re.sub(r'\s+', ' ', l).strip()
    grade = None
    m = re.search(r'\bno\.?\s*(\d)\b', l)
    if m:
        grade = m.group(1); rest = l[:m.start()] + ' ' + l[m.end():]
    elif re.search(r'\bn\.\s*g\b', l):
        grade = 'no grade'; rest = re.sub(r'\bno\.?\s*|\bn\.\s*g\b\.?', ' ', l)
    elif re.search(r'\bnot graded\b', l):
        grade = 'no grade'; rest = l.replace('not graded', ' ')
    elif re.search(r'\bno grade\b', l):
        grade = 'no grade'; rest = l.replace('no grade', ' ')
    elif re.search(r'\brejected\b', l):
        grade = 'rejected'; rest = l.replace('rejected', ' ')
    elif re.search(r'\bextra\b', l):
        grade = 'extra'; rest = l.replace('extra', ' ')
    elif l in SPECIAL:
        return SPECIAL[l]
    elif re.search(r'\bunmerchantable\b|\bcondemned\b|\bfeed\b', l):
        grade = 'no grade'; rest = re.sub(r'unmerchantable|condemned', ' ', l)
        if 'feed' in l: grade, rest = 'feed', l.replace('feed', ' ')
    elif re.search(r'\bsample\b', l):
        grade = 'sample'; rest = l.replace('sample', ' ')
    elif re.search(r'\bstandard\b', l):
        grade = 'standard'; rest = l.replace('standard', ' ')
    else:
        grade = 'other'; rest = l
    if 'extra' in rest and grade not in ('extra',):
        rest = rest.replace('extra', ' '); grade = 'extra ' + grade
    cls = re.sub(r'\s+', ' ', rest).strip()
    if cls == 'new':   # 'New No. N' barley (1885 renumbered schedule); kept in label_printed
        cls = ''
    return cls, grade

def grade_rank(grade):
    """0 = extra/better than No.1, 1 = No.1, 2 = No.2, ...; 8 = rejected; 9 = no grade/unmerchantable/
    feed/sample/condemned/other. 'Extra No. N' is ranked N (it sits between No. N and No. N-1)."""
    g = grade.split()[-1] if grade.startswith('extra') else grade
    if grade in SPECIAL_RANK:
        return SPECIAL_RANK[grade]
    if grade == 'extra':
        return 0
    if grade == 'rejected':
        return 8
    if g.isdigit():
        return int(g)
    if g == 'standard':
        return 2   # federal 'Standard' oats = between No.2 and No.3; coded 2 (see README)
    return 9

def read(path):
    hdr, tables, cur, grain = {}, [], None, None
    for raw in open(path, encoding='utf8'):
        line = raw.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        if '|' in line:
            parts = [x.strip() for x in line.split('|')]
            lab, val = parts[0], parts[1]
            ov = dict(kv.split('=', 1) for kv in parts[2].split(';')) if len(parts) > 2 else {}
            cur['rows'].append((grain, lab, int(val.replace(',', '')), ov))
            continue
        k, v = [x.strip() for x in line.split(':', 1)]
        if k == 'table':
            cur = {'table': v, 'rows': [], 'grain_totals': {}}; tables.append(cur); grain = None
        elif k == 'grain':
            grain = v
        elif k == 'grain_total':
            g, n = v.split(); cur['grain_totals'][g] = int(n)
        elif cur is None:
            hdr[k] = v
        else:
            cur[k] = v
    return hdr, tables

def main():
    out, checks = [], []
    for path in sorted(glob.glob(os.path.join(RAW, '*.txt'))):
        hdr, tables = read(path)
        for t in tables:
            leaf = t.get('leaf', hdr.get('leaf'))
            aid = t.get('archive_id', hdr.get('archive_id'))
            url = f"https://archive.org/details/{aid}/page/n{leaf}" if aid and leaf else hdr.get('url', '')
            s = 0
            for grain, lab, val, ov in t['rows']:
                cls, grade = parse_label(lab)
                cls = re.sub(r'\s+', ' ', re.sub(rf'\b{grain}\b', ' ', cls).replace('.', ' ')).strip()
                cls = re.sub(r'^(.+?),? mixed$', r'mixed \1', cls)   # 'red winter mixed' -> 'mixed red winter'
                cls = CLASS_NORM.get(cls, cls)
                if 'class' in ov:
                    cls = re.sub(r'^(.+?),? mixed$', r'mixed \1', ov['class'])
                grade = ov.get('grade', grade)
                rank = int(ov['rank']) if 'rank' in ov else grade_rank(grade)
                out.append(dict(market=hdr['market'], year=hdr['year'], year_type=t.get('year_type', hdr.get('year_type')),
                                table=t['table'], period=t.get('period', 'year'), unit=t['unit'], grain=grain, wheat_class=cls if grain == 'wheat' else '',
                                grain_class=cls, grade=grade, grade_rank=rank, label_printed=lab, value=val,
                                report=t.get('report', hdr.get('report')), printed_page=t.get('printed_page', hdr.get('printed_page')),
                                archive_id=aid, leaf=leaf, url=url, note=t.get('note', '')))
                s += val
            pt = t.get('printed_total'); mt = t.get('monthly_totals')
            msum = sum(int(x) for x in mt.split()) if mt else None
            status = []
            if pt:
                status.append('rows=printed' if s == int(pt) else f'rows-printed={s-int(pt)}')
            if msum is not None and pt:
                status.append('months=printed' if msum == int(pt) else f'months-printed={msum-int(pt)}')
            for g, n in t['grain_totals'].items():
                gs = sum(r[2] for r in t['rows'] if r[0] == g)
                status.append(f'{g}=printed' if gs == n else f'{g}:rows-printed={gs-n}')
            checks.append(dict(market=hdr['market'], year=hdr['year'], table=t['table'], period=t.get('period', 'year'), unit=t['unit'], n_rows=len(t['rows']),
                               sum_rows=s, printed_total=pt or '', sum_monthly_totals=msum if msum is not None else '',
                               status=';'.join(status) or 'no printed total', file=os.path.basename(path)))
    fn = os.path.join(ROOT, 'data/grain_grades/terminal_grades.csv')
    with open(fn, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    with open(os.path.join(ROOT, 'data/grain_grades/terminal_grades_checks.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(checks[0])); w.writeheader(); w.writerows(checks)
    bad = [c for c in checks if '-printed=' in c['status'] and c['status'] != '']
    print(len(out), 'rows;', len(checks), 'tables;', len(bad), 'with mismatches')
    for c in checks:
        if 'printed=' in c['status'] and any(x in c['status'] for x in ['rows-printed', 'months-printed', ':rows-printed']):
            print('  MISMATCH', c['year'], c['table'], c['status'])

if __name__ == '__main__':
    main()
