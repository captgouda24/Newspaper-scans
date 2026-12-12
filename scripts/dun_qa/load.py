import pandas as pd
def load(y):
    d=pd.read_parquet(__import__('os').environ.get('DUN_PARQUET_DIR','.')+f'/dun_{y}.parquet')
    for c in d.columns:
        if str(d[c].dtype) in ('string','str') or 'string' in str(d[c].dtype): d[c]=d[c].astype(object).where(d[c].notna(),None)
    for c in ['image','column','segment','line']: d[c]=d[c].astype(int)
    d['pg']=d.image*2+(d.side=='R').astype(int)
    return d
