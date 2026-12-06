"""Find likely market reports on a newspaper page from LoC ALTO OCR (line rows, commodity words, prices, headings).
Used by prelocate.py; tested in output/market_local_test. CLI: locate.py file.xml ... -> JSON lines of candidates."""
import re,sys,json,html
COMM=r"skins?|pelts|fats?|furs|tallow|wheat|corn|oats|rye|barley|flour|meal|bran|shorts|hay|straw|butter|eggs?|lard|hogs?|cattle|steers|cows|sheep|lambs|calves|veal|chickens?|hens|turkeys|ducks|geese|poultry|potatoes|beans|onions|apples|hides?|wool|beef|pork|hams?|shoulders|sides|bacon|cheese|honey|timothy|clover|flax|seed|millet|cotton|tobacco|coal|wood|salt|sugar|coffee|springs|roosters|cream|beeves|mutton|steak|cabbage|peaches|berries|feed"
RC=re.compile(r"\b("+COMM+r")\b",re.I)
HEAD=re.compile(r"m[a-z]?rk[a-z]?ts?\b|corrected|produce|prices\s+paid|quotations|grain|live\s*stock|farmer|commercial|prices",re.I)
PT=re.compile(r"\d\s*[@®©a]\s*\d|\$\s?\d|\d\s?c\b|\d\s?(cts|cents|ct|cta|cent)\b|\d\s?\d/\d|\d+\.\d\d|\b\d{1,3}\s*$|\bto\s+\d",re.I)
def norm(t): return t.replace('«','s').replace('»','$')
def lines(path):
    x=open(path,encoding='utf-8',errors='replace').read()
    pg=re.search(r'<Page [^>]*>',x).group(0)
    H=float(re.search(r'HEIGHT="([\d.]+)"',pg).group(1)); W=float(re.search(r'WIDTH="([\d.]+)"',pg).group(1))
    out=[]
    def att(tag,k):
        m=re.search(r'\b'+k+r'="([\d.]+)"',tag); return float(m.group(1)) if m else 0.0
    for blk in re.finditer(r'(<TextBlock\b[^>]*>)(.*?)</TextBlock>',x,re.S):
        bt=blk.group(1); bx0=att(bt,'HPOS')/W; bx1=(att(bt,'HPOS')+att(bt,'WIDTH'))/W
        for ln in re.finditer(r'(<TextLine\b[^>]*>)(.*?)</TextLine>',blk.group(2),re.S):
            lt=ln.group(1); h,v,w,hh=att(lt,'HPOS'),att(lt,'VPOS'),att(lt,'WIDTH'),att(lt,'HEIGHT')
            t=norm(' '.join(html.unescape(s) for s in re.findall(r'CONTENT="([^"]*)"',ln.group(2))))
            out.append(dict(x0=h/W,y0=v/H,x1=(h+w)/W,y1=(v+hh)/H,t=t,bx0=bx0,bx1=bx1))
    # merge fragments on the same printed row within one column: attach every line to the leftmost line it shares a row with
    out.sort(key=lambda l:l['x0'])
    rows=[]
    for l in out:
        yc=(l['y0']+l['y1'])/2; best=None
        for r in rows:
            if 0.02<l['x0']-r['x0']<0.17 and abs(yc-r['yc'])<max(r['h'],0.002)*0.6 and l['x0']>=r['x1']-0.01 and (l['x0']<r['bx1']-0.005 or r['x1']>r['bx1']-0.03 and l['x0']-r['x1']<0.06 and l['bx0']>=r['bx1']-0.01 and l['bx1']-l['bx0']<0.08):
                best=r;break
        if best: best['t']+=' '+l['t']; best['x1']=max(best['x1'],l['x1'])
        else: rows.append(dict(l,yc=yc,h=l['y1']-l['y0']))
    # order by column then y: cluster x0 coarsely
    rows.sort(key=lambda r:(round(r['x0']/0.04),r['y0']))
    return rows
def feat(t):
    return len(RC.findall(t)), len(PT.findall(t))
def candidates(L):
    F=[feat(l['t']) for l in L]
    act=[i for i,(c,p) in enumerate(F) if (c and p) or p>=2 or (c and re.search(r'\d',L[i]['t']))]
    groups=[]
    for i in act:
        if groups:
            j=groups[-1][-1]
            if i-j<=3 and abs(L[i]['x0']-L[j]['x0'])<0.06 and -0.003<=L[i]['y0']-L[j]['y1']<0.02: groups[-1].append(i);continue
        groups.append([i])
    out=[]
    for g in groups:
        a,b=g[0],g[-1]
        c=sum(F[i][0] for i in range(a,b+1)); p=sum(F[i][1] for i in range(a,b+1))
        if c<2 or p<2 or c+p<6: continue
        head=None
        for j in range(a-1,max(-1,a-6),-1):
            if abs(L[j]['x0']-L[a]['x0'])<0.08 and HEAD.search(L[j]['t']): head=j;break
        a2=head if head is not None else a
        seg=L[a2:b+1]
        out.append(dict(bbox=[min(l['x0'] for l in seg),min(l['y0'] for l in seg),max(l['x1'] for l in seg),max(l['y1'] for l in seg)],
                        n_lines=len(seg),comm=c,prices=p,heading=L[a2]['t'][:80] if head is not None else None,
                        text='\n'.join(l['t'] for l in seg)))
    # heading-only candidates: a short line naming a market report, plus the lines below it in its column
    SH=re.compile(r"m\W?[a-z]?\W?r\W?k\W?[a-z]?\W?t\W?s\b|\bcorrected\b|quotations|board\s+of\s+trade|prices\s+paid|prices\s+current|\bproduce\b|grain\s+and|live\s*stock",re.I)
    for i,l in enumerate(L):
        if len(l['t'].split())<=6 and SH.search(l['t']):
            seg=[l]
            for m in L[i+1:i+25]:
                if abs(m['x0']-l['x0'])<0.06 and 0<=m['y0']-seg[-1]['y0']<0.02: seg.append(m)
                if len(seg)>=14: break
            bb=[min(m['x0'] for m in seg),l['y0'],max(m['x1'] for m in seg),max(m['y1'] for m in seg)]
            if any(o['bbox'][0]<=bb[0]+0.01 and o['bbox'][1]<=bb[1]+0.005 and o['bbox'][3]>=bb[3]-0.01 for o in out): continue
            out.append(dict(bbox=bb,n_lines=len(seg),comm=0,prices=0,heading=l['t'][:80],kind='heading',text='\n'.join(m['t'] for m in seg)))
    return out
if __name__=='__main__':
    for p in sys.argv[1:]:
        for c in candidates(lines(p)):
            c['page']=p.split('/')[-1][:-4]; print(json.dumps(c))
