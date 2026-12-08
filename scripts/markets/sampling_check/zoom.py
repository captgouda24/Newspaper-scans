# usage: zoom.py TID SEQ QUARTER(r1c1..) OUT.jpg  -- fetch that quarter of the page at full IIIF resolution (paced by loc_rate)
import sys,os,json
sys.path.insert(0,'/home/user/ns-sampling/scripts/markets')
import haiku_screen
tid,seq,q,out=sys.argv[1],int(sys.argv[2]),sys.argv[3],sys.argv[4]
prm=json.load(open(os.path.expanduser(f'~/.newspaper-queue/tasks/params/{tid}.json')))
pg=[p for p in prm['pages'] if p['page_seq']==seq][0]
F=haiku_screen._fetcher()
pd=f'/tmp/claude-0/s/436876487249/scratchpad/sampling/full/work/{tid}/pages'
base,_=F.page_service(pg,pd)
x0,y0,x1,y1=haiku_screen.quarter_box(q,0.03) if q!='all' else (0,0,1,1)
if len(sys.argv)>5: x0,y0,x1,y1=map(float,sys.argv[5].split(','))
url=f"{base}/pct:{x0*100:.1f},{y0*100:.1f},{(x1-x0)*100:.1f},{(y1-y0)*100:.1f}/2000,/0/default.jpg"
b=F.get(url,tries=3)
open(out,'wb').write(b); print(url)
