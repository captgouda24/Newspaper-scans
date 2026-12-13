import re,sys,glob,csv,os
rx=re.compile(r'^\s*(\d{1,7})\s+(\S{1,6})\s+(.+?)\s+([A-Z][A-Za-z]{0,3}\d+[A-Za-z0-9.\-]*)\s+(\d+)\s+(\d+)\s+(\d{1,4})(?:\s+(\d+)\s+(\d+)\s+(\d{1,4}))?\s+(\D.*?)\s*$')
w=csv.writer(open(sys.argv[2],'w',newline=''))
w.writerow(['control','reel','town','title','call','m0','d0','y0','m1','d1','y1','county','file'])
bad=0;n=0
for f in sorted(glob.glob(sys.argv[1]+'/*.txt')):
    for line in open(f,errors='replace'):
        if not line.strip() or 'CONTROL#' in line: continue
        m=rx.match(line)
        if not m: bad+=1; print('BAD',os.path.basename(f),line.rstrip()[:150],file=sys.stderr); continue
        g=list(m.groups()); tt=re.split(r'\s{2,}',g[2].strip(),maxsplit=1)
        if len(tt)<2: tt=[tt[0],'']
        w.writerow([g[0],g[1],tt[0],tt[1]]+g[3:]+[os.path.basename(f)]); n+=1
print(n,bad,file=sys.stderr)
