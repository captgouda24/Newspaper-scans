import gzip, json, glob, subprocess, collections, sys
out = {}
def add(path, txt):
    if not path.endswith('issue.json'): return
    try: j = json.loads(txt)
    except Exception: return
    iss = j.get('issue') or path.split('/')[-2]
    reps = j.get('reports') or []
    nrows = 0
    for r in reps:
        for k in ('rows','prices','quotes','items'):
            if isinstance(r.get(k), list): nrows += len(r[k]); break
    out[iss] = (1 if reps else 0, nrows)
for f in sorted(glob.glob('arch/*.jsonl.gz')):
    for line in gzip.open(f,'rt'):
        p, t = line.rstrip('\n').split('\t',1)
        add(p, json.loads(t))
R='/home/user/ns-main'
names = subprocess.run(['git','-C',R,'ls-tree','-r','--name-only','origin/queue-state','results/market_local'],capture_output=True,text=True).stdout.split()
names=[n for n in names if n.endswith('issue.json')]
inp=('\n'.join('origin/queue-state:'+n for n in names)+'\n').encode()
p = subprocess.run(['git','-C',R,'cat-file','--batch'],input=inp,capture_output=True).stdout
# parse batch output
i=0; k=0
while i < len(p):
    nl = p.index(b'\n', i); hdr = p[i:nl].split(); size=int(hdr[2])
    body = p[nl+1:nl+1+size].decode('utf-8','replace'); add(names[k], body); k+=1; i = nl+1+size+1
with open('issue_stats.tsv','w') as f:
    f.write('issue\tlccn\tdate\thas_local\tnrows\n')
    for iss,(h,n) in out.items():
        l, d = iss.split('_')[-2:]; f.write(f'{iss}\t{l}\t{d[:8]}\t{h}\t{n}\n')
print(len(out), sum(v[0] for v in out.values()))
