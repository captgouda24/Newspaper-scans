import pandas as pd
g=pd.read_csv('/tmp/claude-0/s/359286754046/scratchpad/ksd/data/national/gazetteer_gnis_us.csv.gz',dtype=str)
g=g[g.state=='KS'].copy(); g['lat']=g.lat.astype(float); g['lon']=g.lon.astype(float)
c=g.groupby('county')[['lat','lon']].median().reset_index()
c.to_csv('ks_county_xy.csv',index=False); print(len(c))
d=pd.read_parquet('/tmp/claude-0/s/359286754046/scratchpad/icpsr7594c/ks7594_file2_wide.parquet')
cs=set(d.county.unique()); print(sorted(cs-set(c.county)), sorted(set(c.county)-cs))
