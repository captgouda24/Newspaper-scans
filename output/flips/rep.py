import sys,json,re
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips');from qv import *
import pandas as pd
I=pd.read_pickle('/tmp/claude-0/s/436876487249/scratchpad/flips/issues.pkl')
iss=sys.argv[1]; lccn=iss.split('_')[1]; d0=pd.Timestamp(iss.split('_')[2][:8])
x=I[(I.lccn==lccn)&I.local&((I.date-d0).abs()<=pd.Timedelta(days=int(sys.argv[2]) if len(sys.argv)>2 else 120))]
for t in x.issue:
    for suf in ['_R','']:
        p=vp(f'results/market_local/{t}{suf}/issue.json')
        if p.exists(): break
    d=json.loads(p.read_text())
    for r in d['reports']:
        if r.get('distant') or not r.get('rows'): continue
        print(t[-11:-2],'p',r.get('page_seq'),r.get('bbox'),'|',r.get('heading'),'|',r.get('market_place'),'|',len(r['rows']),'|',(r.get('note') or '')[:120])
