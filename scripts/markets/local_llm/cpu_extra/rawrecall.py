"""Schema-free recall: a reference row counts if some unused line of the raw reply contains its commodity's first word
and its normalised price (norm() of score_transcribe) as a substring of the normalised line. Upper bound on what a
format-tolerant parser could recover; ignores grade/unit/page."""
import json,sys,re,glob,os
sys.path.insert(0,'/home/user/Newspaper-scans/scripts/markets/local_llm')
from score_transcribe import rows, ISSUES, norm, RUNS, clean
args=sys.argv[1:]; com='--common' in args; tags=[a for a in args if a!='--common']
have={t:{os.path.basename(f)[:-5] for f in glob.glob(str(RUNS/t/'*.json'))} for t in tags}
common=set.intersection(*have.values()) if com else None
def fw(c): m=re.findall(r'[a-z]+',(c or '').lower()); return m[0][:5] if m else ''
for t in tags:
    ids=sorted(common or have[t]); n=h=0
    for tid in ids:
        R=rows(json.load(open(ISSUES/tid/'ref.json')))
        if not R: continue
        d=json.load(open(RUNS/t/f'{tid}.json')); lines=[norm(l) for l in clean(d.get('text') or '').splitlines()]
        used=set()
        for r in R:
            n+=1; w=fw(r['raw'].get('commodity_text')); p=r['p']
            if not p: continue
            for k,l in enumerate(lines):
                if k not in used and w and w in l and p in l.replace(w,'',1):
                    used.add(k); h+=1; break
    print(f"{t}: ref rows {n}, schema-free recall {100*h/max(n,1):.1f}%")
