import re, sys, csv
L=open(sys.argv[1],errors='replace').read().split('\n')[int(sys.argv[2])-1:int(sys.argv[3])]
out=[]; county=None; town=None
for ln in L:
    s=re.sub(r'\s+',' ',ln).strip()
    if not s or re.fullmatch(r'\d+',s) or 'ROWELL' in s or s.startswith('KANSAS'): continue
    m=re.fullmatch(r"([A-Z][A-Z' .]+?) *CO\.?",s)
    if m: county=m.group(1).strip().title(); continue
    if not re.search(r'week|dail|month|quarter|semi|tri-|weeklj|dailj|ly\.',s,re.I): continue
    parts=[p.strip() for p in s.split(',')]
    if len(parts)>=3: town=parts[0]; title=', '.join(parts[1:-1]); fr=parts[-1]
    elif len(parts)==2: title,fr=parts
    else:
        m=re.match(r'(.*?)\s+(Monthly|Quarterly|Semi-monthly)\.?$',s); title,fr=(m.group(1),m.group(2)) if m else (s,'')
    out.append(dict(county=county,town=town,title=title,freq=fr.rstrip('.').lower()))
w=csv.DictWriter(sys.stdout,fieldnames=['county','town','title','freq']); w.writeheader(); w.writerows(out)
