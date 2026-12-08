import json,sys
sys.path.insert(0,'/home/user/Newspaper-scans/scripts/markets/local_llm')
from score_transcribe import load_issue, rows, ISSUES
tag,tid=sys.argv[1],sys.argv[2]; n=int(sys.argv[3]) if len(sys.argv)>3 else 12
ref=json.load(open(ISSUES/tid/'ref.json'))
R=rows(ref); m=load_issue(tid,tag); M=rows(m) if m else []
print(tid, 'ref rows',len(R),'model rows',len(M))
for k in range(max(min(n,len(R)),min(n,len(M)))):
    a=R[k]['raw'] if k<len(R) else {}; b=M[k]['raw'] if k<len(M) else {}
    f=lambda w:f"{w.get('commodity_text','')}|{w.get('grade_text','') or ''}|{w.get('price_text','')}|{w.get('per_text','') or ''}" if w else ''
    print(f"  REF {f(a):45s}  MODEL {f(b)}")
