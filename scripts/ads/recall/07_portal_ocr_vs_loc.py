import json,glob,os,re,subprocess,collections,sys,html
SCRATCH=os.environ.get('SCRATCH_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'scratch'))  # inputs of this one-off test (not committed)
Q=os.path.expanduser('~/.newspaper-queue/results/ads_page')
C=os.path.join(SCRATCH, 'nick/cache'); os.makedirs(C,exist_ok=True)
man={}
for l in open(os.path.join(SCRATCH, 'nick/manifest.jsonl')):
    d=json.loads(l); man[d['page_id']]=d
def curl(u,f):
    p=os.path.join(C,f)
    if not os.path.exists(p):
        r=subprocess.run(['curl','-sfL','--max-time','90',u],capture_output=True)
        open(p,'wb').write(r.stdout if r.returncode==0 else b'')
    return open(p,'rb').read().decode('utf-8','replace')
dirs={}
def find(url,key):
    k=(url,key)
    if k not in dirs:
        h=curl(url,re.sub(r'\W','_',url)+'.html')
        m=[x for x in re.findall(r'href="([^"]*)"',h) if key in x]
        dirs[k]=m[0] if m else None
    return dirs[k]
def nums(s):
    out=[]
    for m in re.finditer(r'\d+(?:[.,]\d{1,2})?',s):
        x=m.group().replace(',','.')
        x=re.sub(r'^0+(?=\d)','',x)
        out.append(x)
    return out
def words(s): return re.findall(r'[a-z]{3,}',s.lower())
def alto_text(x):
    return ' '.join(html.unescape(w) for w in re.findall(r'CONTENT="([^"]*)"',x))
tot=collections.Counter(); n=0
for pj in sorted(glob.glob(Q+'/*/*/page.json')):
    try: d=json.loads(open(pj,'rb').read().decode('utf-8'))
    except Exception: d=json.loads(open(pj,'rb').read().decode('cp1252'))
    m=man.get(d['page_id'])
    if not m or m['ocr_status']!='ok' or d.get('fetch_failed'): continue
    pn=[];pw=[]
    for a in glob.glob(os.path.dirname(pj)+'/a*.json'):
        try: ad=json.loads(open(a,'rb').read().decode('utf-8'))
        except Exception: ad=json.loads(open(a,'rb').read().decode('cp1252'))
        for it in ad.get('items',[]) or []:
            if it.get('priced') and it.get('price_text'):
                pn+=nums(it['price_text']); pw+=words(it.get('text',''))
    if len(pn)<5: continue
    st=find('https://transbian.top/nickocr/pages/','/'+m['state'].lower().replace(' ','-')+'/')
    pa=find('https://transbian.top'+st,m['lccn'])
    iss=find('https://transbian.top'+pa,f"{m['pub_date']}-ed-{m['edition']}")
    nick=curl('https://transbian.top'+iss+f"page-{m['page_seq']:02d}/ocr.txt",d['page_id']+'.nick.txt') if iss else ''
    b=m['iiif_base'].split('service:')[1].replace(':','/')
    loc=alto_text(curl('https://tile.loc.gov/storage-services/service/'+b+'.xml',d['page_id']+'.alto.xml'))
    if not nick or not loc: continue
    n+=1
    for name,t in (('nick',nick),('loc',loc)):
        on=collections.Counter(nums(t)); ow=collections.Counter(words(t))
        tot[name+'_num']+=sum((collections.Counter(pn)&on).values())
        tot[name+'_word']+=sum((collections.Counter(pw)&ow).values())
    tot['num']+=len(pn); tot['word']+=len(pw)
print(n,'pages;',tot['num'],'price numbers;',tot['word'],'item words')
for s in ('nick','loc'):
    print(s, 'price-number recall %.1f%%'%(100*tot[s+'_num']/tot['num']), 'item-word recall %.1f%%'%(100*tot[s+'_word']/tot['word']))
