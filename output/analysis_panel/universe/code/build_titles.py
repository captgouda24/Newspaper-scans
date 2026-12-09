"""Flatten raw LoC US Newspaper Directory pages -> titles_universe.csv"""
import json, gzip, glob, re, csv, sys
AB={'kansas':'KS','nebraska':'NE','iowa':'IA','ohio':'OH','michigan':'MI','missouri':'MO','illinois':'IL','indiana':'IN','wisconsin':'WI','minnesota':'MN'}
def yr(s, lo):
    if s is None: return None, True
    s=s.strip()
    if s.lower()=='current': return 2026, False
    if not re.fullmatch(r'\d[\d?u]{3}', s): return None, True
    unc='?' in s or 'u' in s
    return int(re.sub(r'[?u]', '0' if lo else '9', s)), unc
rows=[]; seen=set()
for f in sorted(glob.glob('raw/*_p*.json.gz')):
    st=re.match(r'raw/([a-z_]+?)_\d{4}_p\d+', f).group(1).replace('_',' ')
    for r in json.load(gzip.open(f))['results']:
        lccn=(r.get('number_lccn') or [''])[0]
        t=r.get('title') or ''
        fmt=re.search(r'\[(Online Resource|Microfilm Reel|[^\]]+)\]\s*$', t)
        key=(lccn, t)
        if key in seen: continue
        seen.add(key)
        m=re.search(r'\)\s*([\d?u]{4}|\?{4})\s*-\s*([\d?u]{4}|\?{4}|[Cc]urrent)?', t)
        y0,u0=yr(m.group(1),True) if m else (None,True)
        y1,u1=yr(m.group(2),False) if (m and m.group(2)) else (None,True)
        it=r.get('item') or {}
        hold=r.get('number_holding_type') or []
        insts=set()
        for h in it.get('holding_data') or []:
            for i in h.get('institutions') or []: insts.add(i.get('institution_name'))
        rows.append(dict(lccn=lccn, state=AB.get(st,st), title=t,
            city=';'.join(r.get('location_city') or []), county=';'.join(r.get('location_county') or []),
            location_state=';'.join(r.get('location_state') or []),
            start_year=y0, end_year=y1, start_uncertain=int(u0), end_uncertain=int(u1),
            end_current=int(bool(m and m.group(2) and m.group(2).lower()=='current')),
            frequency=';'.join(r.get('publication_frequency') or []),
            language=';'.join(r.get('language') or []),
            format_variant=fmt.group(1) if fmt else '',
            digitized_ca=int(bool(r.get('digitized'))),
            has_original=int('original' in hold), has_microfilm=int(any('microfilm' in h or 'microform' in h for h in hold)),
            has_online_resource=int('online resource' in hold),
            n_institutions=len(insts), institutions=';'.join(sorted(x for x in insts if x))[:300],
            n_preceding=len(r.get('number_preceding_items') or []), n_succeeding=len(r.get('number_succeeding_items') or []),
            preceding=';'.join(r.get('number_preceding_items') or [])[:300], succeeding=';'.join(r.get('number_succeeding_items') or [])[:300],
            ethnicity=';'.join(r.get('subject_ethnicity') or []),
            url=r.get('url')))
w=csv.DictWriter(open(sys.argv[1],'w',newline=''), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), file=sys.stderr)
