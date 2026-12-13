import sys, random, csv, json, re, sqlite3, shutil
from pathlib import Path
sys.path.insert(0, '/home/tiago/src/Newspaper-scans/scripts/smallmodel')
import dun_crops_local
from PIL import Image
D = Path('/home/tiago/src/docker/nd/data'); OUT = D / 'pages' / 'samples'; OUT.mkdir(parents=True, exist_ok=True)
W = Path('/tmp/sm/samples')
c = sqlite3.connect(f'file:{D}/nd.sqlite3?mode=ro', uri=True)
# accepted submissions of finished main stretches
subs = c.execute("select sub.path, ch.edition_date from submissions sub join stretches s on s.id=sub.stretch_id join chains ch on ch.id=s.chain_id "
                 "where s.kind='main' and s.status='done' and sub.id=(select max(id) from submissions where stretch_id=s.id)").fetchall()
tasks = []
for p, ed in subs:
    for t in sorted((D / p if not Path(p).is_absolute() else Path(p)).glob('D*/rows.csv')):
        tasks.append((ed, t))
print(len(tasks), 'tasks')
random.seed(1910)
random.shuffle(tasks)
N = int(sys.argv[1]); samples = []
for ed, rc in tasks:
    if len(samples) >= N: break
    rows = list(csv.DictReader(open(rc)))
    if len(rows) < 500: continue
    key = random.choice(sorted({(r['image'], r['side'], r['column'], r['segment']) for r in rows}))
    img, side, col, seg = key; loc = rows[0]['loc_id']
    d = W / f'{loc}_{img}'
    try:
        if not d.exists(): dun_crops_local.make_crops(loc, int(img), d, quiet=True)
    except Exception as e:
        print('skip', loc, img, e); continue
    f = d / f'{loc}_{int(img):04d}_{side}_c{col}_s{seg}.jpg'
    if not f.exists(): print('no crop', f); continue
    name = f.name
    im = Image.open(f); im.save(OUT / name, quality=80); 
    rs = [r for r in rows if (r['image'], r['side'], r['column'], r['segment']) == key]
    rs.sort(key=lambda r: int(r['line']))
    samples.append(dict(img=name, w=im.width, h=im.height, edition=ed, loc=loc, image=int(img), side=side, column=int(col), segment=int(seg),
        state=rs[0]['state'], rows=[[r['town'], r['margin_trade_symbol'], r['firm_name'], r['line_of_trade'], r['capital_rating_code'], r['credit_rating_code'], r['check_flag']] for r in rs]))
    shutil.rmtree(d); print(len(samples), name, len(rs), flush=True)
json.dump(samples, open(D / 'pages' / 'samples.json', 'w'), ensure_ascii=False)
