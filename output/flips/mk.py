import sys,re,glob,os
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips')
from alto_scan import blocks
for fp in sorted(glob.glob(f'/tmp/claude-0/s/436876487249/scratchpad/flips/alto/{sys.argv[1]}_s*.xml')):
    b,_=blocks(fp)
    if not b: continue
    for x in b:
        t=re.sub(r'\s+',' ',x['txt'])
        for m in re.finditer(r'(?i)(market|quotations|prices paid|produce|corrected)',t):
            print(os.path.basename(fp)[-7:-4],x['box'],'|',t[max(0,m.start()-60):m.start()+140]); break
