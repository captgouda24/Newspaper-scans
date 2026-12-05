"""Stage 2 of the newspaper freight-rate probe: turn scanned windows
(data/freight/news/snippets_<year>.csv.gz) into candidate rate statements and
tabulate coverage by paper (town), year and candidate region.

A "rate statement" is a number with a freight unit (cents per 100 lb / cwt,
per bushel, per car, per ton, per bale, per head, or a bare "N cents" next to
"rate"/"freight") within ~120 characters of a commodity word and of "rate",
"freight" or "tariff". Each statement gets heuristic tags: change (increase,
reduction, per cent), proposed (asks, petition, hearing, would, proposed),
places named after "from"/"to", and whether it looks like ocean/lake/express.

Outputs:
  data/freight/news/rate_statements.csv.gz
  output/freight/news/coverage_by_paper_year.csv
  output/freight/news/coverage_by_region.csv
Usage: python3 -I scripts/freight/news_rates_extract.py
"""
import csv, glob, gzip, math, os, re
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NEWS = os.path.join(ROOT, 'data/freight/news')
OUTD = os.path.join(ROOT, 'output/freight/news'); os.makedirs(OUTD, exist_ok=True)
CENTERS = {'Harrisburg PA': (40.27, -76.88), 'Charlotte NC': (35.23, -80.84), 'Augusta GA': (33.47, -81.97),
           'Richmond VA': (37.54, -77.44), 'Huntington WV': (38.42, -82.45)}
RADIUS = 150

titles = {}
for r in csv.DictReader(open(os.path.join(ROOT, 'data/raw/ca_titles.csv'))):
    titles[r['lccn']] = r

def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))

def regions(lccn):
    t = titles.get(lccn)
    if not t or not t['lat']:
        return []
    p = (float(t['lat']), float(t['lon']))
    return [c for c, q in CENTERS.items() if miles(p, q) <= RADIUS]

COMMOD = r"(wheat|corn|oats|rye|barley|grain|flour|meal|hay|cattle|hogs|sheep|live ?stock|cotton ?seed|cotton|tobacco|potatoes|apples|peaches|melons|fruit|vegetables|butter|eggs|poultry|fertili[sz]ers?|guano|coal|lumber|cement|lime|salt|sugar)"
FRAC = r"(?:\s?(?:½|¼|¾|1/2|1/4|3/4|1-2|1-4|3-4))?"
UNIT = (r"(?P<num>\$?\s?\d[\d,]*(?:\.\d+)?" + FRAC + r")\s*(?P<cur>c\b|c\.|cts?\b\.?|cents?\b|¢|dollars?)?\s*"
        r"(?P<per>(?:a|per|the)\s+(?:hundred(?:\s?weight)?|100\s?(?:lbs?\.?|pounds)?|cwt\.?|bushel|bu\.|ton|car(?:\s?load)?|bale|head|barrel|bbl\.?))")
BARE = r"(?P<num2>\d[\d,]*(?:\.\d+)?" + FRAC + r")\s*(?:c\b|c\.|cts?\b\.?|cents?\b|¢)"
RATEW = re.compile(r"\brates?\b|freight|tariff", re.I)
UNIT_RE, BARE_RE, COM_RE = re.compile(UNIT, re.I), re.compile(BARE, re.I), re.compile(r"\b" + COMMOD + r"\b", re.I)
CHANGE = re.compile(r"increas|advanc|rais|reduc|cut\b|lower|per cent|percent|%", re.I)
PROPOSED = re.compile(r"propos|asks?\b|asked|petition|hearing|would be|will be|application|suspend", re.I)
WATER = re.compile(r"ocean|steamship|steamer|lake|vessel|barge|canal|express|parcel post|ship(?:s|ping)? board|liverpool|london|glasgow|bremen|antwerp|hamburg|per qr|grain freights|charter", re.I)
CUSTOMS = re.compile(r"\bdut(?:y|ies)\b|dingley|mckinley|wilson bill|payne|underwood|protecti|free trade|import|export tax|revenue|porto ric|philippine|cuba|reciproc|schedule [a-z]\b", re.I)
RAILNEAR = re.compile(r"freight|rail|r\.\s?r\.|\bline\b|road|car ?load|shipp|haul|commission|\brates?\b", re.I)
PLACE = re.compile(r"\b(from|to)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)")
MARKET = re.compile(r"freight (?:only )?deducted|delivered|basis|f\.\s?o\.\s?b|track", re.I)

def per_unit(per):
    p = per.lower()
    for k, v in [('hundred', 'per_100lb'), ('100', 'per_100lb'), ('cwt', 'per_100lb'), ('bushel', 'per_bu'), ('bu.', 'per_bu'),
                 ('ton', 'per_ton'), ('car', 'per_car'), ('bale', 'per_bale'), ('head', 'per_head'), ('barrel', 'per_bbl'), ('bbl', 'per_bbl')]:
        if k in p:
            return v
    return ''

stmts, den = [], defaultdict(lambda: [0, 0])
for f in sorted(glob.glob(os.path.join(NEWS, 'denoms_*.csv.gz'))):
    for r in csv.DictReader(gzip.open(f, 'rt')):
        den[(r['lccn'], int(r['year']))] = [int(r['articles']), int(r['issue_days_max_shard'])]
for f in sorted(glob.glob(os.path.join(NEWS, 'snippets_*.csv.gz'))):
    for r in csv.DictReader(gzip.open(f, 'rt')):
        s = r['snippet']
        found = []
        for m in UNIT_RE.finditer(s):
            found.append((m.start(), m.group('num').strip(), per_unit(m.group('per'))))
        for m in BARE_RE.finditer(s):
            if not any(abs(m.start() - a) < 5 for a, _, _ in found):
                found.append((m.start(), m.group('num2').strip(), 'cents_bare'))
        for pos, num, unit in found:
            ctx = s[max(0, pos - 120): pos + 120]
            near = s[max(0, pos - 70): pos + 70]
            # need "rate"/"freight" close to the number; "tariff" alone is usually customs
            if not re.search(r"\brates?\b|freight", near, re.I):
                continue
            cm = COM_RE.findall(ctx)
            if not cm:
                continue
            places = PLACE.findall(s[max(0, pos - 200): pos + 200])
            stmts.append(dict(
                article_id=r['article_id'], lccn=r['lccn'], date=r['date'], year=r['date'][:4],
                paper=r['newspaper_name'], state=titles.get(r['lccn'], {}).get('state', ''),
                city=titles.get(r['lccn'], {}).get('city', ''), regions=';'.join(regions(r['lccn'])),
                commodity=';'.join(sorted({c.lower() for c in cm})), value=num, unit=unit,
                change=int(bool(CHANGE.search(ctx))), proposed=int(bool(PROPOSED.search(ctx))),
                water_or_express=int(bool(WATER.search(ctx))), customs=int(bool(CUSTOMS.search(ctx))), market_quote=int(bool(MARKET.search(ctx))),
                places=';'.join(f'{a} {b}' for a, b in places)[:200], context=ctx))
with gzip.open(os.path.join(NEWS, 'rate_statements.csv.gz'), 'wt', newline='') as fo:
    w = csv.DictWriter(fo, fieldnames=list(stmts[0])); w.writeheader(); w.writerows(stmts)

# "usable" = per-unit rate (not bare cents), not water/express, not a market quote
def usable(x):
    return x['unit'] not in ('', 'cents_bare') and not x['water_or_express'] and not x['market_quote'] and not x['customs']
by = defaultdict(lambda: dict(statements=0, usable=0, usable_level=0, change=0, articles=set()))
for x in stmts:
    k = (x['lccn'], int(x['year']))
    b = by[k]; b['statements'] += 1; b['articles'].add(x['article_id'])
    if usable(x):
        b['usable'] += 1
        if not x['change'] and not x['proposed']:
            b['usable_level'] += 1
    if x['change']:
        b['change'] += 1
rows = []
for (l, y), (na, nd) in sorted(den.items()):
    b = by.get((l, y), dict(statements=0, usable=0, usable_level=0, change=0, articles=set()))
    t = titles.get(l, {})
    rows.append(dict(lccn=l, year=y, title=t.get('title', ''), state=t.get('state', ''), city=t.get('city', ''),
                     regions=';'.join(regions(l)), articles_total=na, issue_days=nd,
                     articles_with_rate=len(b['articles']), statements=b['statements'],
                     usable=b['usable'], usable_level=b['usable_level'], change_mentions=b['change']))
with open(os.path.join(OUTD, 'coverage_by_paper_year.csv'), 'w', newline='') as fo:
    w = csv.DictWriter(fo, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
# region summary
reg = defaultdict(lambda: defaultdict(int))
for r in rows:
    for g in (r['regions'].split(';') if r['regions'] else []) + ['ALL']:
        d = reg[(g, r['year'])]
        d['papers'] += 1; d['papers_with_usable'] += r['usable'] > 0; d['papers_with_level'] += r['usable_level'] > 0
        d['usable'] += r['usable']; d['usable_level'] += r['usable_level']; d['statements'] += r['statements']
with open(os.path.join(OUTD, 'coverage_by_region.csv'), 'w', newline='') as fo:
    w = csv.writer(fo); w.writerow(['region', 'year', 'papers', 'papers_with_usable', 'papers_with_level', 'statements', 'usable', 'usable_level'])
    for (g, y), d in sorted(reg.items()):
        w.writerow([g, y, d['papers'], d['papers_with_usable'], d['papers_with_level'], d['statements'], d['usable'], d['usable_level']])
print('statements', len(stmts), 'usable', sum(usable(x) for x in stmts))
