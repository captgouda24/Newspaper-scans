"""Build the all-issues task source for ads_page: every issue of every Chronicling America paper, 1850-1922.
python3 scripts/ads/tasks/build_issue_index.py   (reads data/raw/_ckpt/batch_manifests, data/raw/ca_titles.csv)
Writes data/ads/issue_index/all_ca_1850_1922.tsv.gz and data/ads/issue_index/ca_titles.json.

Order (the queue hands out tasks in this order):
  tier 1 Wilmington city papers 1870-1922; 2 other papers within 30 miles; 3 within 60 miles;
  4 every other paper 1870-1922, in 100-mile distance bands from Wilmington; 5 every paper 1850-1869.
  Within a tier: bisection level within each paper-year (issues 8 apart first from a per-paper-year random start,
  then the midpoints 4 later, then 2, then the rest), then date.
"""
import csv, gzip, glob, os, hashlib, math, json
from collections import defaultdict
T = {r['lccn']: r for r in csv.DictReader(open('data/raw/ca_titles.csv'))}
W = (39.7391, -75.5398)


def dist(r):
    try:
        la, lo = float(r['lat']), float(r['lon'])
    except ValueError:
        return 99999
    p1, p2 = math.radians(W[0]), math.radians(la)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo - W[1]) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(a))


iss = {}
for f in glob.glob('data/raw/_ckpt/batch_manifests/*.tsv.gz'):
    b = os.path.basename(f)[:-7]
    for line in gzip.open(f, 'rt'):
        p = line.rstrip('\n').split('\t')
        if p[2][:4].isdigit() and 1850 <= int(p[2][:4]) <= 1922:
            k = (p[0], p[2])
            if k not in iss or b > iss[k][0]:
                iss[k] = (b, p[1], int(p[3]))
byp = defaultdict(list)
for (l, de) in iss:
    byp[(l, de[:4])].append(de)
lvl = {}
for (l, y), ds in byp.items():
    ds.sort(); o = int(hashlib.md5((l + y).encode()).hexdigest(), 16) % 8
    for r, de in enumerate(ds):
        lvl[(l, de)] = {0: 0, 4: 1, 2: 2, 6: 2}.get((r - o) % 8, 3)
rows = []
for (l, de), (b, reel, n) in iss.items():
    r = T.get(l); d = dist(r) if r else 99999; city = (r or {}).get('city', '').lower()
    core = 1870 <= int(de[:4]) <= 1922
    tier = (1 if core and 'wilmington' in city and d < 15 else 2 if core and d <= 30 else 3 if core and d <= 60
            else 4 if core else 5)
    band = 0 if tier < 4 else min(int(d // 100), 99)
    rows.append((tier, band, lvl[(l, de)], f"{de[:4]}-{de[4:6]}-{de[6:8]}", l, int(de[8:10]), n, b, reel, de, round(d)))
rows.sort()
os.makedirs('data/ads/issue_index', exist_ok=True)
with gzip.open('data/ads/issue_index/all_ca_1850_1922.tsv.gz', 'wt') as fh:
    fh.write("tier\tband\tlevel\tdate\tlccn\tedition\tn_pages\tbatch\treel\tdateed\tdist_mi\n")
    for x in rows:
        fh.write('\t'.join(map(str, x)) + '\n')
json.dump({k: {"title": r['title'], "city": r['city'], "state": r['state']} for k, r in T.items()},
          open('data/ads/issue_index/ca_titles.json', 'w'))
print('issues', len(rows), 'pages', sum(x[6] for x in rows), 'tasks', sum((x[6] + 1) // 2 for x in rows))
