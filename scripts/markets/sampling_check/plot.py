import json,collections,random
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
P=json.load(open('papers.json'))
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
C='#257de0'; T='#191919'; S='#666666'
fig,ax=plt.subplots(1,3,figsize=(15,4.2))
def hist(a,vals,title,xl):
    bins=[-0.001,0.001]+[i/10 for i in range(1,10)]+[0.999,1.001]
    import numpy as np
    h,_=np.histogram(vals,bins=bins)
    labels=['0']+[f'{i/10:.1f}' for i in range(0,10)]+['1']
    labels=['0','0-.1','.1-.2','.2-.3','.3-.4','.4-.5','.5-.6','.6-.7','.7-.8','.8-.9','.9-1','1']
    a.bar(range(len(h)),h,color=C,width=0.86)
    a.set_xticks(range(len(h))); a.set_xticklabels(labels,fontsize=8,color=S)
    a.set_title(title,fontsize=10,color=T,loc='left'); a.set_xlabel(xl,fontsize=9,color=S)
    for s in ('top','right'): a.spines[s].set_visible(False)
    a.tick_params(colors=S); a.grid(axis='y',color='#e5e5e5'); a.set_axisbelow(True)
hist(ax[0],[p['hits']/p['n'] for p in P if p['n']>=3],f"Papers (>=3 issues read, n={sum(p['n']>=3 for p in P)})",'share of issues with a local report')
ev=[sum(r['local'] for r in v)/len(v) for v in E.values() if len(v)>=10]
hist(ax[1],ev,f"Paper-decades with >=10 issues read (n={len(ev)})",'share of issues with a local report')
op=[v for v in E.values() if any(r['local'] for r in v) and len(v)>=12]
random.seed(0); ks=list(range(1,13)); ys=[]
for k in ks:
    m=n=0
    for v in op:
        for _ in range(200): m+=not any(r['local'] for r in random.sample(v,k)); n+=1
    ys.append(m/n)
a=ax[2]; a.plot(ks,ys,color=C,lw=2,marker='o',ms=5)
a.axvline(4,color=S,lw=1,ls='--'); a.text(4.2,max(ys)*0.9,'current screen: 4 issues',fontsize=8,color=S)
a.set_title(f'Chance k random issues all show no local report\n(open paper-decades, >=12 read, n={len(op)})',fontsize=10,color=T,loc='left')
a.set_xlabel('issues read (k)',fontsize=9,color=S); a.set_ylim(0,0.62)
for s in ('top','right'): a.spines[s].set_visible(False)
a.tick_params(colors=S); a.grid(axis='y',color='#e5e5e5')
for k,y in zip(ks,ys):
    if k in (1,4,8,12): a.annotate(f'{y:.2f}',(k,y),textcoords='offset points',xytext=(4,6),fontsize=8,color=T)
ax[0].set_ylabel('count',fontsize=9,color=S)
plt.tight_layout(); plt.savefig('/home/user/ns-sampling/output/market_local/sampling_check_hit_shares.png',dpi=130)
