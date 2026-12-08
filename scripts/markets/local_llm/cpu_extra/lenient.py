"""Lenient recall: price-only multiset match and (first commodity word + price) match, per issue, pooled."""
import json,sys,re,collections,glob,os
sys.path.insert(0,'/home/user/Newspaper-scans/scripts/markets/local_llm')
from score_transcribe import load_issue, rows, ISSUES, norm, RUNS
tags=sys.argv[1:]; common=None
have={t:{os.path.basename(f)[:-5] for f in glob.glob(str(RUNS/t/'*.json'))} for t in tags}
if '--common' in tags:
    tags.remove('--common'); have.pop('--common'); common=set.intersection(*have.values())
def fw(c): m=re.findall(r'[a-z]+',(c or '').lower()); return m[0][:5] if m else ''
for t in tags:
    ids=sorted(common or have[t]); nref=hp=hw=nm=0
    for tid in ids:
        R=rows(json.load(open(ISSUES/tid/'ref.json')))
        if not R: continue
        m=load_issue(tid,t); M=rows(m) if m else []
        nref+=len(R); nm+=len(M)
        cp=collections.Counter(r['p'] for r in M); hp+=sum(min(v,cp[k]) for k,v in collections.Counter(r['p'] for r in R).items())
        key=lambda r:(fw(r['raw'].get('commodity_text')),r['p'])
        cw=collections.Counter(key(r) for r in M); hw+=sum(min(v,cw[k]) for k,v in collections.Counter(key(r) for r in R).items())
    print(f"{t}: pos issues {sum(1 for i in ids if rows(json.load(open(ISSUES/i/'ref.json'))))}, ref rows {nref}, model rows {nm}, price-only recall {100*hp/max(nref,1):.1f}%, firstword+price recall {100*hw/max(nref,1):.1f}%")
