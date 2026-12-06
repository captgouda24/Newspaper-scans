import json,glob,os,re,sys,collections
Q=os.path.expanduser('~/.newspaper-queue/results/ads_page'); T='/tmp/claude-0/s/359286754046/scratchpad/textpass'
W=lambda s: set(re.findall(r'[a-z]{3,}',(s or '').lower()))
import os as _o
FIX=_o.environ.get('FIX')
def conf(t):
    # fixed OCR confusions inside a price: 'e'/'¢' for c after digits, t/i/l/I for 1 after $, '/c' or '1/c' for ½c
    t=re.sub(r'(?<![A-Za-z])[IlO](?=[\dIlO]*[\d][\dIlO]*\s?[cC]\b)|(?<=\d)[IlO]|(?<=\$)[IlO]', lambda m: '1' if m.group() in 'Il' else '0', t)
    t=re.sub(r'(?<=\d)C\b','c',t); t=re.sub(r'(?<=\d)\s?1?/2\s?c','½c',t); t=re.sub(r'(?<=\d)\s?1?/4\s?c','¼c',t)
    t=re.sub(r'(?<=\d)\s?e(?=nt|\b)','c',t); t=re.sub(r'\$[tilI]','$1',t); t=re.sub(r'(?<=\d)1?/c','½c',t)
    return t
def cents(t):
    m=re.search(r'\$\s?(\d+)(?:[.,](\d\d))?',t)
    if m: return round(int(m.group(1))*100+int(m.group(2) or 0),2)
    m=re.search(r'(\d+)([½¼])?\s?c',t)
    if m: return int(m.group(1))+({'½':0.5,'¼':0.25}.get(m.group(2),0))
    return None
def key(it):
    c=it.get('price_cents', it.get('rate_cents'))
    if c is None and FIX and it.get('price_text'):
        c=cents(conf(it['price_text']))
    if c is not None:
        try: return round(float(c),2)
        except: pass
    return re.sub(r'[^\d]','',it.get('price_text') or '') or None
def ref_items(task,page):
    out=[]
    for a in sorted(glob.glob(f'{Q}/{task}/{page}/a*.json')):
        ad=json.loads(open(a,'rb').read().decode('utf-8','replace'))
        if ad.get('format')=='classified': continue
        for it in ad.get('items',[]) or []:
            if it.get('priced'): out.append(dict(k=key(it),w=W(it.get('text'))|W(it.get('product')),t=it.get('text'),p=it.get('price_text'),adv=(ad.get('advertiser') or {}).get('name')))
        for r in ad.get('rates',[]) or []:
            out.append(dict(k=key(r),w=W(r.get('text')),t=r.get('text'),p=r.get('rate_text'),adv=(ad.get('advertiser') or {}).get('name')))
    return out
def work_items(page):
    out=[]
    for l in open(f'{T}/'+os.environ.get('OUT','out')+f'/{page}.jsonl'):
        if not l.strip(): continue
        ad=json.loads(l)
        for it in ad.get('items',[]): out.append(dict(k=key(it),w=W(it.get('text')),t=it.get('text'),p=it.get('price_text'),adv=ad.get('advertiser')))
    return out
def match(ref,wk):
    used=set(); m=0; miss=[]
    for r in ref:
        best=None;bs=-1
        for j,w in enumerate(wk):
            if j in used or w['k']!=r['k'] or r['k'] is None: continue
            s=len(r['w']&w['w'])
            if s>bs: best,bs=j,s
        if best is not None: used.add(best); m+=1
        else: miss.append(r)
    extra=[w for j,w in enumerate(wk) if j not in used]
    return m,miss,extra
pages={'sn85042354_19100701_e1_s03':'AP_sn85042354_19100701e1_p03','sn85042354_19100401_e1_s02':'AP_sn85042354_19100401e1_p01','sn85042354_19100701_e1_s08':'AP_sn85042354_19100701e1_p07','sn85042354_19050401_e1_s08':'AP_sn85042354_19050401e1_p07','sn85042354_19000402_e1_s04':'AP_sn85042354_19000402e1_p03','sn85042354_19150101_e1_s02':'AP_sn85042354_19150101e1_p01','sn85042354_19001001_e1_s03':'AP_sn85042354_19001001e1_p03','sn85042354_19050102_e1_s06':'AP_sn85042354_19050102e1_p05','sn85042354_19100701_e1_s16':'AP_sn85042354_19100701e1_p15','sn85042354_19100701_e1_s06':'AP_sn85042354_19100701e1_p05','sn85042354_19100701_e1_s12':'AP_sn85042354_19100701e1_p11','sn85042354_19100401_e1_s11':'AP_sn85042354_19100401e1_p11'}
OUT=os.environ.get('OUT','out')
tot=collections.Counter(); allmiss=[]; allextra=[]
for p,t in pages.items():
    if not os.path.exists(f'{T}/{OUT}/{p}.jsonl'): print(p,'no output'); continue
    ref=ref_items(t,p); wk=work_items(p); m,miss,extra=match(ref,wk)
    print(f'{p}: ref {len(ref)} worker {len(wk)} matched {m} ({100*m/max(1,len(ref)):.0f}%) extra {len(extra)}')
    tot['ref']+=len(ref);tot['wk']+=len(wk);tot['m']+=m; allmiss+=[(p,x) for x in miss]; allextra+=[(p,x) for x in extra]
print(f"TOTAL ref {tot['ref']} worker {tot['wk']} matched {tot['m']} recall {100*tot['m']/tot['ref']:.1f}% precision {100*tot['m']/max(1,tot['wk']):.1f}%")
# noise floor: two collaborators on the same page
r1=ref_items('AP_sn85042354_19100701e1_p15','sn85042354_19100701_e1_s16'); r2=ref_items('AP_sn85042354_19100701e1_p15_R','sn85042354_19100701_e1_s16')
m,_,ex=match(r1,r2); print(f'noise floor (collaborator vs collaborator, s16): {len(r1)} vs {len(r2)}, matched {m} ({100*m/len(r1):.0f}%)')
json.dump(dict(miss=[(p,x['adv'],x['t'],x['p']) for p,x in allmiss],extra=[(p,x['adv'],x['t'],x['p']) for p,x in allextra]),open(f'{T}/diffs.json','w'),indent=0,default=list)
# categorise remaining misses
cat=collections.Counter(); ex=collections.defaultdict(list)
for p,t in pages.items():
    ref=ref_items(t,p); wk=work_items(p); m,miss,extra=match(ref,wk)
    txt=open(f'{T}/in/{p}.txt').read(); tc=conf(txt)
    wkeys=collections.Counter(w['k'] for w in wk)
    for r in miss:
        pt=(r['p'] or '')
        num=re.findall(r'\d+(?:[.,]\d\d)?',pt)
        if r['k'] in wkeys: k='1 price extracted but fewer times (shared price not copied to each item)'
        elif num and not all(n in tc for n in num): k='3 price figures not in the OCR text (OCR dropped or garbled beyond rule)'
        elif not num: k='4 no figure in our price_text (FREE, worth, etc.)'
        else: k='2 price in OCR text but worker skipped it'
        cat[k]+=1; ex[k].append((p[-15:],r['adv'],(r['t'] or '')[:60],pt))
for k in sorted(cat): print(cat[k],k)
import random; random.seed(3)
for k in sorted(ex):
    print('--',k)
    for x in random.sample(ex[k],min(7,len(ex[k]))): print('   ',x)
