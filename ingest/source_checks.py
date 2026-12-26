"""Inspect raw file time and channel integrity. Scores, models and energy outcomes are outside this module."""
from pathlib import Path
import numpy as np,pandas as pd, argparse,hashlib
from concurrent.futures import ThreadPoolExecutor
P=Path(__file__).resolve().parent
def check(row):
    f=raw/row.raw
    with f.open('rb') as stream:sha=hashlib.file_digest(stream,'sha512').hexdigest()
    assert sha==row.source_sha512 and row.size==f.stat().st_size
    x=pd.read_csv(f,header=0,names=['t','q','k','v','a'],parse_dates=['t'])
    dup=x.t.duplicated(keep=False)
    bad=x.loc[dup].groupby('t').nunique().gt(1)
    gap=x.t.diff().dt.total_seconds()
    t=x.t
    blk=gap[gap<0]
    flag=raw/'Hamburg'/f'busdata_{row.bus}_binary.csv'
    flags={}
    if flag.exists():
        y=pd.read_csv(flag,header=None,names=['t','flag'])
        ky=pd.to_datetime(y.t,unit='s')
        flags=dict(binary_rows=len(y),binary_overlap_naive_seconds=t.isin(ky).mean(),one_with_positive_speed=int(((x.v>3)&t.isin(ky[y.flag==1])).sum()))
    return dict(bus=row.bus,rows=len(x),first=str(t.min()),last=str(t.max()),time_invalid=t.isna().sum(),
            exact_dup_t=t.duplicated().sum(),exact_dup_row=x.duplicated().sum(),
            t_conflicting_soc=bad.q.sum(),t_conflicting_temp=bad.a.sum(),t_conflicting_km=bad.k.sum(),
            n_reverse=len(blk),worst_reverse_sec=blk.min(),soc_invalid=(~x.q.between(0,1)).sum(),
            temp_null=x.a.isna().sum(),temperature_min=x.a.min(),temperature_max=x.a.max(),
            speed_max=x.v.max(),km_null=x.k.isna().sum(),soc_min=x.q.min(),soc_max=x.q.max(),**flags)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--raw',required=True,type=Path)
    p=a.parse_args();raw=p.raw
    d=pd.read_csv(P/'verified.csv')
    with ThreadPoolExecutor(3) as pool:
        out=pd.DataFrame(pool.map(check,d.itertuples()))
    out.to_csv(P/'source_integrity.csv',index=False)
    print(out.sum(numeric_only=True))
    print(out[out.n_reverse>0][['bus','n_reverse','worst_reverse_sec']].to_string(index=False))
    print(out[['temperature_min','temperature_max','speed_max','soc_min','soc_max']].agg(['min','max']))
