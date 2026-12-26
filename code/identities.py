"""Recheck the file pairs flagged in overlapping Hamburg data. Save only summary counts."""
from pathlib import Path
import pandas as pd,numpy as np,os
from cohort import RAW,P,OUT,DATA
def read(bus):
    row=pd.read_csv(P/'ingest/roster.csv').set_index('bus').loc[bus]
    folder='Hamburg' if row.pilot else ('Hamburg_extended' if row.scope else 'Hamburg_all')
    return pd.read_csv(RAW/folder/('busdata_'+str(bus)+'.csv'),header=0,names=['t','q','k','s','air'],parse_dates=['t'])
def main():
    rows=[]
    for a,b in [(2110,3110),(2102,2103)]:
        u,v=read(a),read(b)
        x=u[u.k.notna()].merge(v[v.k.notna()],on=['t','q','k','s','air']).drop_duplicates('t')
        cutoff=pd.Timestamp('2022-10-01')
        print(a,b,len(x),x.t.min(),x.t.max(),flush=True)
        s=pd.concat([pd.read_parquet(DATA/(k+'.parquet'))[['bus','h','air','y']] for k in ['cohort','additional']])
        for k,r in [(a,u),(b,v)]:
            p=s[(s.bus==k)&s.h.isin(x.t.dt.floor('h'))].copy()
            q=p.dropna()
            rows.append(dict(bus=k,other=b if k==a else a,matching=len(x),days=x.t.dt.date.nunique(),odometer_falls=int((r.sort_values('t').k.diff()<0).sum()),
                            eligible=len(p),scored=len(q),train=(q.h<cutoff).sum(),cold_train=((q.h<cutoff)&(q.air<5)).sum(),
                            cold_later=((q.h>=cutoff)&(q.air<5)).sum()))
    pd.DataFrame(rows).to_csv(OUT/'identity_checks.csv',index=False)
    print(pd.DataFrame(rows))
if __name__=='__main__':main()