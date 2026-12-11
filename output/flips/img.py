import sys, json, re
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips')
from fetch import fetch
D='/tmp/claude-0/s/436876487249/scratchpad/flips/'
iss, seq = sys.argv[1], int(sys.argv[2])
region = sys.argv[3] if len(sys.argv)>3 else 'full'   # e.g. pct:0,0,50,50
size = sys.argv[4] if len(sys.argv)>4 else 'pct:20'
base=None
import os
if os.path.exists(D+'resolved.json'):
    base=json.load(open(D+'resolved.json')).get(iss,{}).get(str(seq))
if not base:
  try:
    S={s['issue']:s for s in json.load(open(D+'sample_pages.json'))}
    base=[p['iiif'] for p in S[iss]['pages'] if p['seq']==seq][0]
  except Exception: pass
if not base:
    sys.path.insert(0,D); from qv import vp
    reg=json.loads(vp(f'results/market_local/{iss}/regions.json').read_text())
    base=[p.get('iiif_base') for p in reg['pages'] if p['page_seq']==seq][0]
tag=re.sub(r'[^0-9a-z]','',region+size)
out=D+f'img/{iss}_s{seq:02d}_{tag}.jpg'
print(fetch(f"{base}/{region}/{size}/0/default.jpg", out), out)
