"""Stream USNP holdings MARCXML (one file at a time, deleted after) -> holdings_by_oclc.csv"""
import subprocess, os, csv, re, sys, collections, xml.etree.ElementTree as ET
M='{http://www.loc.gov/MARC21/slim}'
B='https://chronam-bib.s3.amazonaws.com/'
keys=[f'holdings/2025-09-02/metacoll.DLC.lhr.USNP.marcxml.1733426270.{i:05d}.xml' for i in range(10)]
n=collections.Counter(); film=collections.Counter(); orig=collections.Counter(); insts=collections.defaultdict(set)
for k in keys:
    f='hold/'+os.path.basename(k)
    subprocess.run(['curl','-sf','-o',f,B+k],check=True)
    for _,rec in ET.iterparse(f):
        if rec.tag!=M+'record': continue
        cf={c.get('tag'):c.text or '' for c in rec.findall(M+'controlfield')}
        o=re.sub(r'\D','',cf.get('004',''))
        if o:
            n[o]+=1; c7=cf.get('007','')
            if c7.startswith('h'): film[o]+=1
            else: orig[o]+=1
            for d in rec.findall(M+'datafield'):
                if d.get('tag')=='852':
                    for s in d.findall(M+'subfield'):
                        if s.get('code')=='a' and s.text: insts[o].add(s.text.strip())
        rec.clear()
    os.remove(f); print(k,len(n),file=sys.stderr,flush=True)
w=csv.writer(open('holdings_by_oclc.csv','w',newline='')); w.writerow(['oclc','n','n_film','n_orig','insts'])
for o in n: w.writerow([o,n[o],film[o],orig[o],';'.join(sorted(insts[o]))])
