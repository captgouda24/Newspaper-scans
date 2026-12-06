"""List price figures in the OCR text that no recorded item covers. Usage: python3 check.py <page.txt> <out.jsonl>"""
import json,re,sys
lines={int(l.split('\t',1)[0]):l.rstrip('\n').split('\t',1)[1] for l in open(sys.argv[1]) if '\t' in l}
ads=[json.loads(l) for l in open(sys.argv[2]) if l.strip()]
P=re.compile(r'\$\s?\d[\d.,]*|\b\d+(?:\s?\d?/\d)?\s?(?:c\b|C\b|cts|cents?\b|¢)|\b\d+\.\d\d\b')
def digits(s): return re.sub(r'\D','',s)
inad={}
for i,a in enumerate(ads):
    for n in range(a['first_line'],a['last_line']+1): inad[n]=i
cov={i:' '.join(digits(x.get('price_text') or '')+' '+digits(str(x.get('regular_price_cents') or '')) for x in a['items']) for i,a in enumerate(ads)}
out=[];outside=[]
for n,t in lines.items():
    toks=[m.group() for m in P.finditer(t)]
    if not toks: continue
    if n in inad:
        miss=[x for x in toks if digits(x) and digits(x) not in cov[inad[n]]]
        if miss: out.append(f"{n}\t{t}")
    else: outside.append(f"{n}\t{t}")
multi=[f"{a['first_line']}-{a['last_line']} {a.get('advertiser')}: {x.get('text')!r} has price_text {x.get('price_text')!r}"
       for a in ads for x in a['items'] if len(P.findall(x.get('price_text') or ''))>1 and not re.search(r'\bto\b|[-–]', x.get('price_text') or '')
       and not re.search(r'\bfor\b|regular|worth|value|was',x.get('price_text') or '',re.I)]
print(f"{len(multi)} items hold several prices: split each into one item per price (sizes, grades, colours):"); print('\n'.join(multi[:80]))
print(f"{len(out)} lines inside your ads have prices not in any item:"); print('\n'.join(out[:120]))
print(f"\n{len(outside)} lines with prices are outside every ad (add them only if they belong to a paid non-classified ad you missed; ignore news, classifieds, market reports):"); print('\n'.join(outside[:80]))
