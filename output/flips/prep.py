import pandas as pd, json, collections, sys
sys.path.insert(0,'.'); from qv import *
S=pd.read_pickle('sample.pkl'); R=pd.read_pickle('readings.pkl'); R['date']=pd.to_datetime(R.date)
out=[]
for _,s in S.iterrows():
    reg=json.loads(vp(f'results/market_local/{s.issue}/regions.json').read_text())
    prm=json.loads(vp(f'tasks/params/{s.issue}.json').read_text())
    pages=[{'seq':p['page_seq'],'iiif':p.get('iiif_base'),'ocr':p.get('ocr'),'cand':p.get('candidates')} for p in reg['pages']]
    nb=R[(R.lccn==s.lccn)&(R.nloc>0)&((R.date-s.date).abs()<=pd.Timedelta(days=400))]
    lp=collections.Counter(p for l in nb.loc_pages for p in (l or []))
    near=nb.iloc[((nb.date-s.date).abs()).argsort()[:2]][['issue','loc_pages']].values.tolist() if len(nb) else []
    out.append(dict(issue=s.issue,stratum=s.stratum,pages=pages,usual=lp.most_common(3),near_found=near,
       p_issue_n=s.f_p_issue_n,p_npages=s.f_p_npages,hs_local=str(s.l_hs_local_pages),df_dropped=s.l_df_dropped,
       params_iiif=[p.get('iiif_base') for p in prm['pages']]))
json.dump(out,open('sample_pages.json','w'),indent=0,default=str)
for o in out: print(o['issue'],len(o['pages']),o['p_issue_n'],o['usual'],o['near_found'][:1], sum(1 for p in o['pages'] if not p['iiif']))
