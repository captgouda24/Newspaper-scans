"""Arm D: carry 1909 entries forward without a model.
Free OCR (tesseract on full-res crops) of each 1910 line is matched to the 1909 list;
a line is auto-carried only if the name matches closely AND the OCR'd rating tail equals
the 1909 ratings. Everything else would go to a model. Scored against the 1910 gold."""
import csv, glob, re, difflib, json, sys
D = 'work_dun/'
def norm(s): return re.sub(r'[^a-z0-9]', '', (s or '').lower())
prior = []
for l in open(D + 'prior_clean.txt'):
    p = l.rstrip('\n').split('|')
    if p[0] == 'F': prior.append(dict(name=p[2], trade=p[3], cap=p[4], cred=p[5], line=l.strip()))
canary = {c.get('altered') for c in json.load(open(D + 'canaries.json'))}
use_canary = '--canary' in sys.argv
if use_canary:
    prior = []
    for l in open(D + 'prior_canary_slice.txt'):
        p = l.rstrip('\n').split('|')
        if p[0] == 'F': prior.append(dict(name=p[2], trade=p[3], cap=p[4], cred=p[5], line=l.strip()))
pn = [norm(p['name']) for p in prior]
gold = list(csv.DictReader(open('work/gold/dun_refbook_pages/answers/gold_rows.csv')))
gn = [norm(g['firm_name']) for g in gold]
def ocr_rating(tail):
    t = tail.replace('%', '½').replace('}', '½').replace('O', '0')
    toks = re.findall(r'[A-M][a-z+]?\+?\d*|[A-M]\+?|\d½?', t)
    return t
def best(n, pool):
    m = difflib.get_close_matches(n, pool, n=1, cutoff=0.0)
    if not m: return None, 0
    return pool.index(m[0]), difflib.SequenceMatcher(None, n, m[0]).ratio()
lines = []
for f in sorted(glob.glob(D + 'y1910D/fr/*.txt')):
    for raw in open(f):
        s = raw.strip()
        m = re.match(r"^[^A-Za-z]{0,3}\s*(.+?)\s*[.\-…,—_]{3,}\s*(.*)$", s)
        if not m: continue
        lines.append((m.group(1), m.group(2), s))
auto = right = wrong = 0; wrong_ex = []; canary_carried = []
for name, rest, s in lines:
    i, r = best(norm(name), pn)
    if i is None or r < 0.92: continue
    p = prior[i]
    t = rest.replace('%', '½').replace('}', '½')
    toks = t.split()
    # rating tail must equal the 1909 ratings exactly; trade text must match closely
    want = [x for x in (p['cap'], p['cred']) if x]
    if not want or [x.strip('|:!') for x in toks[-len(want):]] != want:
        continue
    trade_ocr = norm(' '.join(toks[:-len(want)]))
    if difflib.SequenceMatcher(None, trade_ocr, norm(p['trade'])).ratio() < 0.85:
        continue
    auto += 1
    if p['line'] in canary: canary_carried.append(p['line'])
    j, rg = best(norm(p['name']), gn)
    g = gold[j] if j is not None and rg >= 0.9 else None
    ok = g and norm(g['firm_name']) == norm(p['name']) and g['capital_rating_code'] == p['cap'] \
        and g['credit_rating_code'] == p['cred'] and norm(g['line_of_trade']) == norm(p['trade'])
    if ok: right += 1
    else:
        wrong += 1; wrong_ex.append((p['line'], g and (g['firm_name'], g['line_of_trade'], g['capital_rating_code'], g['credit_rating_code'])))
print(json.dumps(dict(prior=('canary' if use_canary else 'clean'), ocr_lines=len(lines), gold_rows=len(gold), auto_carried=auto,
                      share_of_gold=round(auto / len(gold), 3), correct=right, wrong=wrong,
                      canaries_wrongly_carried=len(canary_carried)), indent=1))
for w in wrong_ex[:15]: print('WRONG', w)
for c in canary_carried: print('CANARY CARRIED', c)
