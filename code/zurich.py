"""Reconstruct hourly decisions from original ETH Zurich ZTBus missions."""
import numpy as np,pandas as pd,os,zipfile,io,time
import pyarrow as pa,pyarrow.csv as pc
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
P=Path(__file__).resolve().parents[1]
RAW=Path(os.environ.get("CROSS_RAW","raw"))/'zurich'
cols="time_unix electric_powerDemand odometry_vehicleSpeed temperature_ambient itcs_busRoute itcs_numberOfPassengers status_gridIsAvailable status_doorIsOpen".split()
def read(a):
    with zipfile.ZipFile(RAW/'ZTBus_compressed.zip') as z:
        tab=pc.read_csv(pa.BufferReader(z.read(a.name+'.csv')),read_options=pc.ReadOptions(use_threads=False),convert_options=pc.ConvertOptions(include_columns=cols,column_types={k:pa.string() if k==cols[4] else (pa.int64() if k==cols[0] else pa.float64()) for k in cols}))
    s,w,v,t,r,p,g,d=[tab[k].to_numpy() for k in cols]
    assert s[0]==a.startTime_unix and s[-1]==a.endTime_unix and (np.diff(s)==1).all(),a.name
    def trap(x):return (x[1:].sum()+x[:-1].sum())*.5
    ck=dict(mission=a.name,bus=a.busNumber,n=len(s),start=s[0],end=s[-1],kmref=a.drivenDistance/1000,km=trap(v)/1000,kWhref=a.energyConsumption/3.6e6,kWh=trap(w)/3.6e6)
    out=[]
    for i in range(int(-s[0]%3600),len(s)-899,3600):
        j=i+900;b=i+3600
        rr,nn=np.unique(r[i:j][r[i:j]!='-'],return_counts=True)
        pa0=p[i:j]
        # One second left rectangles. Origin at first second following prefix.
        out.append(dict(bus=a.busNumber,unix=s[i],mission=a.name,air=np.median(t[i:j])-273.15,km=v[i:j].sum()*.001,
            early=w[i:j].sum()/3.6e6,route=rr[nn.argmax()] if len(rr) else '-',purity=nn.max()/nn.sum() if len(rr) else np.nan,passengers=np.nanmean(pa0) if np.isfinite(pa0).any() else np.nan,
            grid=g[i:j].mean(),door=d[i:j].mean(),nfuture=len(s[j:b]),y=w[j:b].sum()/3.6e6 if b<=len(s) else np.nan,
            trap=trap(w[j:b+1])/3.6e6 if b<len(s) else np.nan,later_km=v[j:b].sum()/1000 if b<=len(s) else np.nan))
    return ck,out
if __name__=='__main__':
    start=time.monotonic()
    for c in ('results','datasets'):(P/c).mkdir(exist_ok=True)
    missions=pd.read_csv(RAW/'metaData.csv')
    with ThreadPoolExecutor(4) as pool:
        res=[]
        for i,k in enumerate(pool.map(read,missions.itertuples(index=False))):
            res.append(k)
            if i%100==0:print(i,time.monotonic()-start,flush=True)
    m=pd.DataFrame([k for k,o in res])
    m.to_csv(P/'results/zt_missions.csv',index=False)
    print(m.n.sum(),(m.kWh-m.kWhref).abs().max(),(m.km-m.kmref).abs().max(),m.isna().sum())
    x=pd.DataFrame([v for k,o in res for v in o])
    x['h']=pd.to_datetime(x.unix,unit='s')
    x['air']=x.air.round(6)
    x['eligible']=x.km.between(1,20)&x.air.between(-15,45)
    print('duplicates',x.duplicated(['bus','unix']).sum())
    assert not x.duplicated(['bus','unix']).any()
    x.to_parquet(P/'datasets/zt.parquet',index=False)
    print('done',len(x),time.monotonic()-start)
