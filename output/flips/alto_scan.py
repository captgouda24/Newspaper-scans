import re, sys, glob, json, os
import xml.etree.ElementTree as ET
COM=re.compile(r"\b(wheat|corn|oats|rye|barley|hogs|cattle|steers|cows|butter|eggs|potatoes|hay|flour|lard|chickens|hens|poultry|sheep|apples|onions|beans|bran|shorts|cream|turkeys|ducks|geese|hides|wool|tallow|millet|kafir|broom)\b",re.I)
PRICE=re.compile(r"(\d+\s*(c|cts|cents|¢)\b|\$\s?\d|\d+[@½¼¾]|\d+\s*@\s*\d|\d+\.\d\d|\d+\s*to\s*\d+|@)",re.I)
HEAD=re.compile(r"market|produce|prices|quotations|grain|corrected",re.I)
DIST=re.compile(r"chicago|kansas city|st\.? louis|new york|omaha|st\.? joseph|toledo|milwaukee|minneapolis|cincinnati|liverpool|buffalo|detroit",re.I)
def blocks(fp):
    try: root=ET.parse(fp).getroot()
    except Exception as e: return None,None
    ns={'a':root.tag.split('}')[0].strip('{')} if '}' in root.tag else {}
    pg=root.find('.//a:Page',ns) if ns else root.find('.//Page')
    W=float(pg.get('WIDTH')); H=float(pg.get('HEIGHT'))
    out=[]
    for tb in root.iter():
        if not tb.tag.endswith('TextBlock'): continue
        lines=[]
        for tl in tb:
            if not tl.tag.endswith('TextLine'): continue
            lines.append(' '.join(s.get('CONTENT','') for s in tl if s.tag.endswith('String')))
        txt='\n'.join(lines)
        c=len(COM.findall(txt)); p=len(PRICE.findall(txt)); d=len(DIST.findall(txt))
        x,y,w,h=[float(tb.get(k,0)) for k in ('HPOS','VPOS','WIDTH','HEIGHT')]
        out.append(dict(box=[round(x/W,3),round(y/H,3),round((x+w)/W,3),round((y+h)/H,3)],com=c,price=p,dist=d,head=bool(HEAD.search(txt[:80])),txt=txt))
    return out,(W,H)
if __name__=='__main__':
    iss=sys.argv[1]
    for fp in sorted(glob.glob(f'/tmp/claude-0/s/436876487249/scratchpad/flips/alto/{iss}_s*.xml')):
        b,_=blocks(fp)
        if b is None: print(os.path.basename(fp),'PARSE FAIL'); continue
        sc=[x for x in b if x['com']>=3 and x['price']>=3]
        tot=sum(len(x['txt'].split()) for x in b)
        print(f"== {os.path.basename(fp)} words={tot} cand={len(sc)}")
        for x in sorted(sc,key=lambda x:-(x['com']+x['price']))[:4]:
            print('  ',x['box'],'com',x['com'],'price',x['price'],'dist',x['dist'],'|',re.sub(r'\s+',' ',x['txt'])[:300])
