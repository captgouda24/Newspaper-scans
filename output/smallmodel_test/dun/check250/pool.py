import difflib, csv, glob, os, re, sqlite3, json, random, collections
D = os.path.expanduser('~/src/docker/nd/data'); con = sqlite3.connect(f'file:{D}/nd.sqlite3?mode=ro', uri=True)
subs = con.execute("select s.id, (select path from submissions where stretch_id=s.id order by id desc limit 1) from stretches s where s.kind='main' and s.status='done'").fetchall()
norm = lambda s: re.sub(r'\s+', ' ', s.replace('&amp;', '&')).strip()
import sys; OFF = int(sys.argv[1]); pool = []; nrev = 0
for sid, path in subs:
    base = path if os.path.isabs(path) and os.path.isdir(path) else f'{D}/results/{sid}/1'
    if path and os.path.isdir(f'{D}/{path}'): base = f'{D}/{path}'
    for td in sorted(glob.glob(base + '/D*')):
        try: rows = list(csv.DictReader(open(td + '/rows.csv'))); rev = list(csv.DictReader(open(td + '/review.csv')))
        except Exception: continue
        segs = collections.defaultdict(list)
        for r in rows: segs[(int(r['image']), r['side'], r['column'], r['segment'])].append(r)
        for v in rev:
            if not v['reason'].startswith('the two readers differ; other reading: F/'): continue
            nrev += 1
            m = re.match(r'(.+)_(\d{4})_([LR])_c(\d)_s(\d)\.txt', v['file']); ln = re.search(r'\d+', v['line'])
            if not m or not ln: continue
            o = v['reason'].split('other reading: ', 1)[1].split('/')
            if len(o) not in (6, 7): continue
            other = dict(name=norm(o[2]), trade=norm(o[3]), cap=norm(o[4]), cred=norm(o[5]))
            seg = segs.get((int(m.group(2)), m.group(3), m.group(4), m.group(5)), [])
            best = (0, None)
            for r in seg:
                q = difflib.SequenceMatcher(None, other['name'].lower(), r['firm_name'].lower()).ratio()
                if q > best[0]: best = (q, r)
            if best[0] < 0.75 or len(other['name']) < 4: continue
            r = best[1]
            kept = dict(name=norm(r['firm_name']), trade=norm(r['line_of_trade']), cap=norm(r['capital_rating_code']), cred=norm(r['credit_rating_code']))
            diff = [k for k in ('name', 'trade', 'cap', 'cred') if kept[k] != other[k]]
            if not diff: continue
            pool.append(dict(task=os.path.basename(td), edition=r['edition_date'], loc=r['loc_id'], image=int(m.group(2)), side=m.group(3), col=int(m.group(4)), seg=int(m.group(5)), line=int(ln.group(0)), kept=kept, other=other, diff=diff, town=r['town'], min_p=v['min_p']))
print('review lines (readers differ):', nrev, 'pool with name/trade/rating difference:', len(pool))
print(collections.Counter(p['edition'] for p in pool)); print(collections.Counter(','.join(p['diff']) for p in pool).most_common(8))
random.seed(250); random.shuffle(pool); json.dump(pool, open('/tmp/sm/chk/pool.json', 'w'), ensure_ascii=False)
for p in pool[:5]: print(p['kept'], '||', p['other'])
