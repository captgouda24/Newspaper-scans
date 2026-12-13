"""Stream USNP holdings MARCXML; keep per-holding rows for the given OCLC set."""
import subprocess, os, csv, re, sys, xml.etree.ElementTree as ET
M='{http://www.loc.gov/MARC21/slim}'
B='https://chronam-bib.s3.amazonaws.com/'
want=set(l.strip() for l in open(sys.argv[1]) if l.strip())
dl=sys.argv[2]; out=sys.argv[3]
UA='newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)'
w=csv.writer(open(out,'w',newline='')); w.writerow(['oclc','inst','c007','c008','f866','f863','f852'])
import time
for i in range(10):
    k=f'holdings/2025-09-02/metacoll.DLC.lhr.USNP.marcxml.1733426270.{i:05d}.xml'
    f=os.path.join(dl,os.path.basename(k))
    subprocess.run(['curl','-sf','--retry','5','-A',UA,'-o',f,B+k],check=True)
    for _,rec in ET.iterparse(f):
        if rec.tag!=M+'record': continue
        cf={c.get('tag'):c.text or '' for c in rec.findall(M+'controlfield')}
        o=re.sub(r'\D','',cf.get('004','')).lstrip('0')
        if o in want:
            inst=[];f866=[];f863=[];f852=[]
            for d in rec.findall(M+'datafield'):
                t=d.get('tag'); sub=' '.join(f"${s.get('code')}{(s.text or '').strip()}" for s in d.findall(M+'subfield'))
                if t=='852':
                    f852.append(sub)
                    inst+= [ (s.text or '').strip() for s in d.findall(M+'subfield') if s.get('code')=='a']
                elif t in('866','867','868'): f866.append(sub)
                elif t in('863','864','853'): f863.append(t+':'+sub)
            w.writerow([o,';'.join(inst),cf.get('007',''),cf.get('008',''),' | '.join(f866),' | '.join(f863)[:2000],' | '.join(f852)])
        rec.clear()
    os.remove(f); print(k,file=sys.stderr,flush=True); time.sleep(2)
print('DONE',file=sys.stderr)
