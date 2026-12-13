import sys; sys.path.insert(0,__import__('os').path.dirname(__file__))
from load import load
import pandas as pd, difflib, glob, json, re, os, numpy as np
B=sys.argv[1].rstrip('/')+'/'   # output/smallmodel_test/dun/editions/ from branch small-model-pipeline
def n(s): return '' if s is None or (isinstance(s,float) and np.isnan(s)) else re.sub(r'\s+',' ',str(s)).strip()
def loose(s): return re.sub(r'[^a-z0-9½+]','',n(s).lower())
def cer(a,b):
    a,b=n(a),n(b)
    if not a and not b: return 0,0
    sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
    ed=sum(max(i2-i1,j2-j1) for t,i1,i2,j1,j2 in sm.get_opcodes() if t!='equal')
    return ed,max(len(b),1)
out=[]; per=[]
for y,ed in ((1913,'1913-01'),(1920,'1920-01')):
    D=load(y)
    roles={t['task']:t['role'] for t in json.load(open(B+ed+'/plan.json'))['tasks']}
    for f in sorted(glob.glob(B+ed+'/D*/rows.csv')):
        task=f.split('/')[-2]
        ref=pd.read_csv(f,dtype=str,keep_default_na=False)
        hf=D[D.task_id==task]
        ref['image']=ref.image.astype(int); ref['column']=ref.column.astype(int); ref['segment']=ref.segment.astype(int)
        stats=dict(task=task,role=roles.get(task),ref=len(ref),hf=len(hf),matched=0)
        for key,rg in ref.groupby(['image','side','column','segment']):
            hg=hf[(hf.image==key[0])&(hf.side==key[1])&(hf.column==key[2])&(hf.segment==key[3])]
            a=[loose(x) for x in rg.firm_name]; b=[loose(x) for x in hg.firm_name]
            sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
            pairs=[]
            for t,i1,i2,j1,j2 in sm.get_opcodes():
                if t=='equal' or (t=='replace' and i2-i1==j2-j1):
                    pairs+=list(zip(range(i1,i2),range(j1,j2)))
            for i,j in pairs:
                r=rg.iloc[i]; h=hg.iloc[j]
                row=dict(edition=y,task=task,role=roles.get(task),image=key[0],side=key[1],column=key[2],segment=key[3])
                for fld in ['firm_name','line_of_trade','capital_rating_code','credit_rating_code','town','state','margin_trade_symbol']:
                    rv,hv=n(r[fld]),n(h[fld])
                    row[fld+'_ref']=rv; row[fld+'_hf']=hv
                    row[fld+'_eq']=(rv==hv); row[fld+'_eqloose']=(loose(rv)==loose(hv))
                    e,l=cer(hv,rv); row[fld+'_ed']=e; row[fld+'_len']=l
                out.append(row)
            stats['matched']+=len(pairs)
        per.append(stats)
O=pd.DataFrame(out); P=pd.DataFrame(per)
O.to_pickle(sys.argv[2])
print(P.to_string())
for (y,role),g in O.groupby(['edition','role']):
    print(f'== {y} {role}: matched rows {len(g)}')
    for fld in ['firm_name','line_of_trade','capital_rating_code','credit_rating_code','town','state']:
        print(f'  {fld:22s} exact {g[fld+"_eq"].mean():.4f}  loose {g[fld+"_eqloose"].mean():.4f}  CER {g[fld+"_ed"].sum()/g[fld+"_len"].sum():.4f}')
    core=g.firm_name_eqloose&g.capital_rating_code_eq&g.credit_rating_code_eq
    print('  name(loose)+both codes',round(core.mean(),4))
