"""Parse bulk7 NDNP/USNP MARCXML title records -> titles_universe.csv (LoC US Newspaper Directory universe)"""
import glob, re, csv, sys, os, xml.etree.ElementTree as ET
M='{http://www.loc.gov/MARC21/slim}'
AB={'Kansas':'KS','Nebraska':'NE','Iowa':'IA','Ohio':'OH','Michigan':'MI','Missouri':'MO','Illinois':'IL','Indiana':'IN','Wisconsin':'WI','Minnesota':'MN'}
FREQ={'d':'daily','c':'semiweekly','i':'three times a week','w':'weekly','e':'biweekly','s':'semimonthly','m':'monthly','j':'three times a month',
      'q':'quarterly','b':'bimonthly','a':'annual','u':'unknown','z':'other','k':'continuously updated','f':'semiannual',' ':'none','|':'none'}
hold={}
if os.path.exists('holdings_by_oclc.csv'):
    for r in csv.DictReader(open('holdings_by_oclc.csv')): hold[r['oclc']]=r
def sf(df,code): return [s.text or '' for s in df.findall(M+'subfield') if s.get('code')==code]
def yr(s,lo):
    s=s.strip()
    if not re.fullmatch(r'[\du]{4}',s) or s.startswith('u'): return None,1
    if s=='9999': return None,0
    return int(s.replace('u','0' if lo else '9')),int('u' in s)
rows={}
for f in sorted(glob.glob('marc/ndnp_*.xml')):
    st=re.match(r'marc/ndnp_(.+?)_all-yrs',f).group(1)
    for _,rec in ET.iterparse(f):
        if rec.tag!=M+'record': continue
        cf={c.get('tag'):c.text or '' for c in rec.findall(M+'controlfield')}
        df={}
        for d in rec.findall(M+'datafield'): df.setdefault(d.get('tag'),[]).append(d)
        lccn=re.sub(r'\s','',(sf(df['010'][0],'a') or [''])[0]) if '010' in df else ''
        f8=cf.get('008','').ljust(40)
        y0,u0=yr(f8[7:11],True); y1,u1=yr(f8[11:15],False)
        status=f8[6]; current=int(status=='c' or f8[11:15]=='9999')
        title=' '.join(t for t in sf(df['245'][0],'a')+sf(df['245'][0],'b')) if '245' in df else ''
        uni=(sf(df['130'][0],'a') or [''])[0] if '130' in df else ''
        cl=lambda x: x.strip().rstrip('.').strip()
        p752=[cl((sf(d,'b') or [''])[0])+'|'+cl((sf(d,'c') or [''])[0])+'|'+cl((sf(d,'d') or [''])[0]) for d in df.get('752',[])]
        mine=[p for p in p752 if p.split('|')[0]==st] or p752
        county=';'.join(sorted(set(p.split('|')[1] for p in mine if p.split('|')[1])))
        city=';'.join(sorted(set(p.split('|')[2] for p in mine if p.split('|')[2])))
        pstates=sorted(set(p.split('|')[0] for p in p752))
        f310=(sf(df['310'][0],'a') or [''])[0] if '310' in df else ''
        lang=f8[35:38]
        lang2=';'.join(sorted(set(x for d in df.get('041',[]) for x in sf(d,'a'))))
        pre=[w for d in df.get('780',[]) for w in sf(d,'w') if 'DLC' in w]
        suc=[w for d in df.get('785',[]) for w in sf(d,'w') if 'DLC' in w]
        form=f8[23]
        oclc=re.sub(r'\D','',cf.get('001',''))
        h=hold.get(oclc,{})
        key=lccn or 'oclc'+oclc
        rows[key]=dict(lccn=lccn,oclc=oclc,state=AB[st],title=(uni or title).strip(' ./'),
            city=city,county=county,places_states=';'.join(pstates),start_year=y0,end_year=y1,date1_raw="'"+f8[7:11],date2_raw="'"+f8[11:15],start_uncertain=u0,end_uncertain=u1,
            pub_status=status,current=current,freq_code=f8[18],frequency=FREQ.get(f8[18],f8[18]),frequency_text=f310,
            regularity=f8[19],form_of_item=form,language=lang,languages_041=lang2,
            preceding=';'.join(re.sub(r'\(DLC\)\s*','',x).replace(' ','') for x in pre),succeeding=';'.join(re.sub(r'\(DLC\)\s*','',x).replace(' ','') for x in suc),
            n_holdings=h.get('n',0),n_microfilm_holdings=h.get('n_film',0),n_original_holdings=h.get('n_orig',0),holding_institutions=h.get('insts',''))
        rec.clear()
w=csv.DictWriter(open('titles_universe_raw.csv','w',newline=''),fieldnames=list(next(iter(rows.values())))); w.writeheader(); w.writerows(rows.values())
print(len(rows),file=sys.stderr)
