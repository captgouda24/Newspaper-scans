"""Cost + accuracy table for ads arms against collaborators' records, by format.
python3 -I ads_arms_table.py ARMS_DIR REF_DIR TRANSCRIPTS_DIR
ARMS_DIR has agents.csv (page,arm,agent) and <page>/<arm>/out/<page>/aNNN.json. Matching as in live_compare.py."""
import csv, glob, json, os, sys, collections
sys.argv, (A, REF, TD) = sys.argv[:1], sys.argv[1:4]
def load(d, pid): return [json.load(open(f)) for f in sorted(glob.glob(os.path.join(d, pid, 'a*.json')))]
def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])); u = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - ix
    return ix / u if u > 0 else 0
def cin(a, b): cx, cy = (a[0]+a[2])/2, (a[1]+a[3])/2; return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]
def prices(r): return collections.Counter(round(float(i['price_cents']), 2) for i in r.get('items') or [] if i.get('priced') and i.get('price_cents') is not None)
def usage(a):
    seen, t = set(), [0, 0, 0, 0]
    for l in open(os.path.join(TD, a + '.output')):
        try: e = json.loads(l)
        except ValueError: continue
        m = e.get('message') or {}; u = m.get('usage')
        if e.get('type') != 'assistant' or not u or m.get('id') in seen: continue
        seen.add(m.get('id')); t[0] += u.get('input_tokens', 0); t[1] += u.get('cache_creation_input_tokens', 0); t[2] += u.get('cache_read_input_tokens', 0); t[3] += u.get('output_tokens', 0)
    return (t[0]*4 + t[1]*5 + t[2]*.2 + t[3]*20) / 1e6
rows = list(csv.DictReader(open(os.path.join(A, 'agents.csv'))))
fmt = collections.defaultdict(collections.Counter)
print('page | arm | cost | ads | matched | missing | extra | prices matched | prices differ')
for r in rows:
    p, arm = r['page'], r['arm']; R, X = load(REF, p), load(os.path.join(A, p, arm, 'out'), p)
    if not X: continue
    cand = sorted(((iou(a['bbox'], b['bbox']), i, j) for i, a in enumerate(R) for j, b in enumerate(X) if iou(a['bbox'], b['bbox']) >= .2 or cin(a['bbox'], b['bbox']) or cin(b['bbox'], a['bbox'])), reverse=True)
    mr, mx, pairs = set(), set(), []
    for s, i, j in cand:
        if i in mr or j in mx: continue
        mr.add(i); mx.add(j); pairs.append((i, j))
    pm = pd = 0
    for i, j in pairs:
        a, b = prices(R[i]), prices(X[j]); pm += sum((a & b).values()); pd += sum((a - b).values()) + sum((b - a).values())
    for i, a in enumerate(R): fmt[arm][(a.get('format'), 'matched' if i in mr else 'missing')] += 1
    for j, b in enumerate(X):
        if j not in mx: fmt[arm][(b.get('format'), 'extra')] += 1
    print(f"{p} | {arm} | ${usage(r['agent']):.2f} | {len(X)} | {len(pairs)} | {len(R)-len(pairs)} | {len(X)-len(pairs)} | {pm} | {pd}")
print('\nby format (records\' format for matched/missing, arm\'s format for extra):')
for arm, c in fmt.items():
    fs = sorted({f for f, _ in c})
    print(arm, '; '.join(f"{f}: {c[(f,'matched')]} matched, {c[(f,'missing')]} missing, {c[(f,'extra')]} extra" for f in fs))
