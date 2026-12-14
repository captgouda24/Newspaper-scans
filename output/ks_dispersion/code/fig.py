import pandas as pd, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
O='/tmp/claude-0/s/359286754046/scratchpad/ksd/output/ks_dispersion/'
R=pd.read_csv('yearly_aggregates_v2.csv'); R=R[R['sample']=='all']
N=pd.read_csv('np_year_disp.csv')
B,OR,AQ='#257de0','#f47230','#00b894'; G='#666666'
plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#999999','axes.labelcolor':'#191919','xtick.color':G,'ytick.color':G})
fig,ax=plt.subplots(2,2,figsize=(10,6.4),sharex=True)
for j,(crop,prod,name) in enumerate([('ww','wheat','Winter wheat'),('corn','corn','Corn')]):
    r=R[R.crop==crop].sort_values('year')
    a=ax[0,j]
    a.plot(r.year,r.sd,color=B,lw=2,marker='o',ms=3,label='Board county prices (ICPSR 7594), sd across counties')
    for st,c,mk in [('Iowa',OR,'s'),('Nebraska',AQ,'^')]:
        n=N[(N.state==st)&(N['product']==prod)]
        a.plot(n.year,n.sd,ls='none',marker=mk,ms=5,color=c,mec='white',mew=0.8,label=f'Newspapers, {st}: sd of town-year effects')
    a.set_title(f'{name}: cross-sectional sd (cents/bu)',loc='left',fontsize=10,color='#191919')
    a.set_ylim(0,None); a.grid(axis='y',color='#eeeeee')
    b=ax[1,j]
    b.plot(r.year,r.slope,color=B,lw=2,marker='o',ms=3,label='east-west slope (cents per degree longitude)')
    b.plot(r.year,r['mean']/20,color=G,lw=1,ls='--',label='state mean price / 20 (cents)')
    b.axhline(0,color='#bbbbbb',lw=0.8)
    b.set_title(f'{name}: Board slope on longitude (+ = dearer in east)',loc='left',fontsize=10,color='#191919')
    b.grid(axis='y',color='#eeeeee')
    for x in [1906.5]: 
        for aa in (a,b): aa.axvline(x,color='#cccccc',lw=1,ls=':')
ax[0,0].legend(frameon=False,fontsize=7.5,loc='upper right'); ax[1,0].legend(frameon=False,fontsize=7.5,loc='upper right'); ax[1,1].set_ylim(-4,8); ax[0,1].set_ylim(0,12)
fig.text(0.01,0.005,'Board: counties with >=5,000 bu, prices within 50% of the year median. Newspapers: HF market_local/dataset/latest (2026-12-13), buy-side home-town quotes; town-year mean deviation from state-month mean,\n>=5 towns. Dotted line: 1906/07. Corn 1874 (n=46, grasshopper year) is off the corn panels scale.',fontsize=7,color=G)
fig.tight_layout(rect=(0,0.05,1,1)); fig.savefig(O+'ks_dispersion.png',dpi=150)
