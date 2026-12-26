"""Rebuild the prefix-defined Hamburg sample. Only the prefix can decide eligibility."""
from pathlib import Path
import pandas as pd,numpy as np,zipfile,os,hashlib,time,sys
from concurrent.futures import ProcessPoolExecutor
P=Path(__file__).resolve().parents[1]
OUT=P/'results'
DATA=P/'datasets'
RAW=Path(os.environ.get("HAMBURG_RAW",'raw'))
def one(b,shift=0):
    f=RAW/('Hamburg' if b.pilot else ('Hamburg_extended' if b.scope else 'Hamburg_all'))/f'busdata_{b.bus}.csv'
    assert f.stat().st_size==b.size and hashlib.sha512(f.read_bytes()).hexdigest()==b.source_sha512, b.bus
    r=pd.read_csv(f,header=0,names=['t','q','k','s','air'],parse_dates=['t'])
    n=len(r)
    r=r.drop_duplicates('t',keep='first').sort_values('t')
    offset=pd.Timedelta(minutes=shift)
    r['h']=(r.t-offset).dt.floor('h')+offset
    r['sec']=(r.t-r.h).dt.total_seconds()
    t=r[r.sec<900].copy()
    t['sk']=t.sec.where(t.k.notna())
    t['gap']=t.groupby('h').sec.diff()
    t['dk']=t.dropna(subset=['k']).groupby('h').k.diff()
    a=t.groupby('h').agg(t0=('sec','min'),t15=('sec','max'),n=('sec','size'),g=('gap','max'),
        air=('air','median'),nT=('air','count'),k0=('k','first'),k15=('k','last'),
        sk0=('sk','first'),sk15=('sk','last'),dk=('dk','min'),q0=('q','first'),q15=('q','last'),qmin=('q','min'),qmax=('q','max'))
    a['km']=(a.k15-a.k0).round(2)
    a['early']=((a.q0-a.q15)*100).round(4)
    status='new' if not b.pilot else ('electric' if pd.notna(b.cutoff) else 'source')
    m=dict(bus=b.bus,group=status,cap=b.usable_kWh,rows=n,duplicates=n-len(r),hours=r.h.nunique(),prefix=len(a))
    if status=='electric':a=a[a.index>pd.Timestamp(b.cutoff)]
    m['config']=len(a)
    a=a[(a.n>=60)&(a.g<=90)&(a.t0<=40)&(a.t15>=860)]
    m['timing']=len(a)
    a=a[(a.nT>=12)&a.air.between(-15,45)&(a.qmin>0)&(a.qmax<=1)]
    m['signal']=len(a)
    a=a[(a.sk0<=90)&(a.sk15>=810)&a.km.between(1,20)&(a.dk>=0)].copy()
    m['eligible']=len(a)
    a['bus']=b.bus
    a['cap']=b.usable_kWh
    a['group']=status
    # Outcomes and post-origin diagnostics are constructed only after selection.
    u=r[(r.sec>=900)&r.h.isin(a.index)].copy()
    u['dq']=u.groupby('h').q.diff().abs()
    u['rise']=u.q-u.groupby('h').q.cummin()
    u['sk']=u.sec.where(u.k.notna())
    l=u[(u.q>0)&(u.q<=1)].groupby('h').agg(end=('sec','last'),qend=('q','last'))
    a=a.join(l).join(u.groupby('h').agg(final_k=('k','last'),last_sk=('sk','last'),jump=('dq','max'),rise=('rise','max'),after_n=('t','size')))
    for w in [40,120]:
        a['y' if w==40 else 'wide']=((a.q15-a.qend)*100).round(4).where(a.end>=3600-w)
    a['dur']=(a.end-a.t15).where(a.y.notna())
    a['later_km']=(a.final_k-a.k15).round(2).where(a.last_sk>=3510)
    m['score']=a.y.notna().sum()
    print(b.bus,m['eligible'],m['score'],flush=True)
    return a.reset_index(),m
def main():
    start=time.perf_counter()
    for path in [OUT,DATA]:path.mkdir(parents=True,exist_ok=True)
    roster=pd.read_csv(P/'ingest/roster.csv')
    jobs=list(roster[roster.scope==1].itertuples(index=False,name=None))
    from types import SimpleNamespace
    with ProcessPoolExecutor(4) as pool:
        result=list(pool.map(one,[SimpleNamespace(**dict(zip(roster.columns,row))) for row in jobs]))
    d=pd.concat([x[0] for x in result],ignore_index=True)
    flow=pd.DataFrame([x[1] for x in result])
    flow.to_csv(OUT/'flow.csv',index=False)
    print(flow.groupby('group').sum().T.to_string())
    wf=next((RAW/'DWD').glob('stundenwerte_TU_01975_*zip'))
    assert hashlib.sha256(wf.read_bytes()).hexdigest()=='12146067eba2286a85611f53d78b1eb81b22d2ea86992054aa86e23b7aa46f05'
    with zipfile.ZipFile(wf) as z:
        with z.open(next(n for n in z.namelist() if n.startswith('produkt_'))) as fo:
            a=pd.read_csv(fo,sep=';',usecols=['MESS_DATUM','TT_TU'],na_values=[-999])
    a.index=pd.to_datetime(a.MESS_DATUM,format='%Y%m%d%H')
    for offset in [0,1,2]:
        d[f'dwd{offset}']=(d.h-pd.Timedelta(hours=offset)).map(a.TT_TU)
    d['day']=d.h.dt.normalize()
    d['hour']=d.h.dt.hour
    d['weekend']=(d.h.dt.dayofweek>=5).astype(int)
    d['band']=pd.cut(d.air,[-np.inf,5,15,22,np.inf],labels=['cold','shoulder','mild','hot'],right=False).astype(str)
    assert not d.duplicated(['h','bus']).any()
    assert d.t15.max()<900 and d.dur.dropna().between(2660,2740).all()
    cols='bus cap group h day hour weekend air band km early q15 y wide t15 end dur jump rise later_km after_n dwd0 dwd1 dwd2'.split()
    d[cols].to_parquet(DATA/'cohort.parquet',index=False)
    print('elapsed',time.perf_counter()-start)
if __name__=='__main__':main()