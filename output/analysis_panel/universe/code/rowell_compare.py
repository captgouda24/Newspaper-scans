import pandas as pd, re, sys, difflib
U='/tmp/claude-0/s/621309755768/scratchpad/universe/'
st,yr,f=sys.argv[1],int(sys.argv[2]),sys.argv[3]
r=pd.read_csv(U+f); r['freq']=r.freq.fillna(r.title.where(r.title.str.contains('week|dail',case=False,na=False)))
r=r[~r.freq.fillna('').str.contains('month|quart|m.ly',case=False)]
t=pd.read_csv(U+'titles_universe.csv',dtype={'lccn':str},low_memory=False)
t=t[(t.state==st)&t.format_variant.isna()&t.freq_class.isin(['weekly','daily','semi/tri-weekly'])]
a=t[(t.start_year_used<=yr)&(t.end_year_used>=yr)]
c=t[(t.start_year_used<=yr)&(t.end_year_used>=yr)&(t.start_uncertain==0)&(t.end_uncertain==0)]
b=t[(t.start_year<=yr)&(t.end_year.fillna(9999)>=yr)]   # loosest: any record that could be alive   # open-ended records allowed to run on
def nk(s): return re.sub(r'[^a-z]','',str(s).lower())
def tk(s): return set(w for w in re.findall(r'[a-z]+',str(s).lower()) if w not in {'the','co','county','and','of','weekly','daily','kan','kansas','neb','nebraska','semi'} and len(w)>2)
hit=0; ngood=0; rows=[]
for x in r.itertuples():
    cs=b.city.fillna('').map(nk); sc=cs.apply(lambda c: difflib.SequenceMatcher(None,c,nk(x.town)).ratio())
    cand=b[sc>=max(0.6,sc.max()-0.01)] if len(sc) else b.iloc[:0]
    tt=tk(x.title)
    def fz(a,bb): return any(difflib.SequenceMatcher(None,u,v).ratio()>0.75 for u in a for v in bb)
    ok=bool(tt) and any(fz(tt,tk(re.sub(r'\(.*','',c))) for c in cand.title)
    good=bool(tt) and not re.search(r'^weekl|^dail',str(x.title),re.I); hit+=ok; ngood+=good; rows.append(dict(town=x.town,title=x.title,matched=ok,parsed_ok=good))
print(f'{st} {yr}: Rowell news papers={len(r)}; LoC records alive (dates as used)={len(a)}; with exact dates only={len(c)}; loosest={len(b)}; Rowell titles matched to a LoC record in same town={hit} ({hit/len(r):.0%}; of {ngood} cleanly parsed titles {hit/ngood:.0%})')
pd.DataFrame(rows).to_csv(U+f'ia/rowell{yr}_{st}_match.csv',index=False)
