import re, csv, sys, html
h=open(sys.argv[1]).read()
out=[]
for m in re.finditer(r'<h2 id="a\d+">(.*?)</h2>(.*?)(?=<h2 id="a\d+">|$)', h, re.S):
    county=html.unescape(re.sub('<.*?>','',m.group(1))).strip()
    for li in re.findall(r'<li>(.*?)</li>', m.group(2), re.S):
        url=re.search(r'href="([^"]+)"', li); txt=html.unescape(re.sub(r'<.*?>','',li)).replace('\xa0',' ')
        txt=re.sub(r'\s+',' ',txt).strip()
        acc=re.search(r'(Free|Pay|Hybrid)\s*$', txt)
        yrs=re.search(r'\(([^()]*\d{4}[^()]*)\)', txt)
        title=txt[:yrs.start()].strip() if yrs else re.sub(r'(Free|Pay|Hybrid)\s*$','',txt).strip()
        ys=[int(y) for y in re.findall(r'\d{4}', yrs.group(1))] if yrs else []
        y0=min(ys) if ys else None; y1=max(ys) if ys else None
        if yrs and 'urrent' in yrs.group(1): y1=2026
        host=re.sub(r'^https?://(www\.)?','',url.group(1)).split('/')[0] if url else ''
        out.append(dict(county=county,title=title,y0=y0,y1=y1,access=acc.group(1) if acc else '',host=host,url=html.unescape(url.group(1)) if url else ''))
w=csv.DictWriter(sys.stdout,fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
