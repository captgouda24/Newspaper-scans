import json,glob,os,re,collections,random,html
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'07_portal_ocr_vs_loc.py')).read().split('tot=collections.Counter()')[0])
def lines_of(t): return [l for l in t.split('\n') if l.strip()]
def ctx(item, lines):
    iw=set(words(item)); best,bi=-1,0
    for i,l in enumerate(lines):
        sc=len(iw & set(words(' '.join(lines[i:i+2]))))
        if sc>best: best,bi=sc,i
    return ' / '.join(lines[bi:bi+2])[:160], best
misses=[]; total=0
for pj in sorted(glob.glob(Q+'/*/*/page.json')):
    d=json.loads(open(pj,'rb').read().decode('utf-8','replace'))
    m=man.get(d['page_id'])
    if not m or m['ocr_status']!='ok': continue
    f=os.path.join(C,d['page_id']+'.nick.txt')
    if not os.path.exists(f) or not os.path.getsize(f): continue
    nick=open(f,encoding='utf-8',errors='replace').read(); on=collections.Counter(nums(nick)); L=lines_of(nick)
    for a in sorted(glob.glob(os.path.dirname(pj)+'/a*.json')):
        ad=json.loads(open(a,'rb').read().decode('utf-8','replace'))
        for it in ad.get('items',[]) or []:
            if not (it.get('priced') and it.get('price_text')): continue
            for x in nums(it['price_text']):
                total+=1
                if on[x]>0: on[x]-=1
                else:
                    c,sc=ctx(it.get('text',''),L)
                    misses.append((d['page_id'],it['price_text'],it.get('text','')[:110],c,sc))
print(total,'numbers,',len(misses),'missed')
random.seed(1)
for p,pt,t,c,sc in random.sample(misses,30):
    print(f"\n[{p}] price '{pt}'\n  ours: {t}\n  OCR : {c}" + ("" if sc>=2 else "   (item text not found in OCR)"))

print('\n==== categories')
cat=collections.Counter(); ex=collections.defaultdict(list)
for p,pt,t,c,sc in misses:
    nick=open(os.path.join(C,p+'.nick.txt'),encoding='utf-8',errors='replace').read()
    allnums=set(nums(nick))
    fixed=re.sub(r'(?<=[\d$.])[oO]|[oO](?=[\d.])', '0', nick); fixed=fixed.replace('1/c','½c').replace('1/2','½')
    for x in nums(pt):
        if x in allnums: k='A printed once, shared by several items (our rows repeat it)'
        elif x in set(nums(fixed)): k='B letter o read for zero (fixable: $1o.oo -> $10.00)'
        elif '½' in pt or '1/2' in pt: k='C fraction ½ garbled'
        elif sc<2: k='D whole ad text not found (OCR garbled or region missed)'
        else: k='E digits wrong or missing next to readable item text'
        cat[k]+=1; ex[k].append((pt,t[:70],c[:110])); break
for k in sorted(cat): print(cat[k],k)
random.seed(2)
for k in sorted(ex):
    if k[0] in 'DE':
        print('\n--',k)
        for pt,t,c in random.sample(ex[k],min(6,len(ex[k]))): print(f"  '{pt}' | ours: {t}\n      OCR: {c}")
