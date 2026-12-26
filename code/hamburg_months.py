"""Observed Hamburg driving periods, NOT billed or measured energy totals.
Run: python hamburg_months.py --raw <raw root> --s1 <S1> --out <writable folder>
The standard source route uses the original 57 csv files with repository hashes.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import argparse, hashlib, zipfile
from concurrent.futures import ProcessPoolExecutor

def station(raw):
    zpath=next((raw/'DWD').glob('stundenwerte_TU_01975_*zip'))
    assert hashlib.sha256(zpath.read_bytes()).hexdigest()=='12146067eba2286a85611f53d78b1eb81b22d2ea86992054aa86e23b7aa46f05'
    with zipfile.ZipFile(zpath) as z:
        with z.open(next(n for n in z.namelist() if n.startswith('produkt_'))) as fo:
            a=pd.read_csv(fo,sep=';',usecols=['MESS_DATUM','TT_TU'],na_values=[-999])
    a.index=pd.to_datetime(a.MESS_DATUM,format='%Y%m%d%H',utc=True)
    b=a.loc['2021':'2023','TT_TU']
    assert b.index.is_unique and b.index.is_monotonic_increasing
    assert b.count()==len(b)==24*365*3
    return pd.concat([b.groupby(b.index.strftime('%Y-%m')).mean().rename('temp'),
                     b.groupby(b.index.tz_convert('Europe/Berlin').strftime('%Y-%m')).mean().rename('temp_berlin')],axis=1).rename_axis('month')

def load(b,raw):
    f=raw/('Hamburg' if b['pilot'] else ('Hamburg_extended' if b['scope'] else 'Hamburg_all'))/('busdata_%d.csv'%b['bus'])
    with f.open('rb') as fp:
        assert hashlib.file_digest(fp,'sha512').hexdigest()==b['source_sha512']
    return pd.read_csv(f,header=0,names=['t','q','k','v','a'],parse_dates=['t'])

def vehicle(pair):
    b, raw=pair
    v=b['bus']
    d=load(b,raw)
    n=len(d)
    d=d.drop_duplicates('t',keep='first').sort_values('t',ignore_index=True)
    assert d.t.notna().all()
    if pd.notna(b['cutoff']):
        d=d[d.t.dt.floor('h')>pd.Timestamp(b['cutoff'])].reset_index(drop=True)
    g=d.t.dt.floor('15min')
    month=d.t.values.astype('datetime64[M]')
    s=d.groupby(month,sort=True).agg(reports=('q','size'),first_k=('k','first'),last_k=('k','last'))
    s['odo_span']=(s.last_k-s.first_k).round(2)
    s['reversals']=d.k.dropna().groupby(pd.Series(month,index=d.index)).diff().lt(0).groupby(pd.Series(month,index=d.index)).sum().reindex(s.index,fill_value=0)
    s.index=s.index.strftime('%Y-%m')
    s.index.name='month'
    s=s.drop(columns=['first_k','last_k'])
    # An SOC and an odometer reading must be observed on the very same report.
    # Gaps use all time points. Rises and jumps use all SOC reports within each quarter.
    d['sec']=(d.t-g).dt.total_seconds()
    d['ok']=d.k.notna()&d.q.notna()
    d['qk']=d.q.where(d.ok)
    d['sk']=d.sec.where(d.ok)
    h=d.groupby(g,sort=False)
    d['gap']=h.sec.diff()
    d['jump']=h.q.diff().abs()
    d['rise']=d.q-h.q.cummin()
    d['dk']=d.k.dropna().groupby(g,sort=False).diff()
    x=d.groupby(g,sort=False).agg(n=('q','size'),nq=('q','count'),minq=('q','min'),maxq=('q','max'),
        s0=('sk','first'),s1=('sk','last'),k0=('k','first'),k1=('k','last'),q0=('qk','first'),q1=('qk','last'),
        gap=('gap','max'),jump=('jump','max'),rise=('rise','max'),dk=('dk','min'))
    x['km']=(x.k1-x.k0).round(2)
    x['energy']=((x.q0-x.q1)*100).round(6)
    x['date']=x.index.normalize()
    x['net_gain']=x.energy<0
    x=x[(x.n>=60)&(x.nq==x.n)&(x.minq>0)&(x.maxq<=1)&(x.gap<=90)&(x.s0<=40)&(x.s1>=860)&(x.dk>=0)&(x.km.between(1,20))]
    x['stable']=(100*x[['rise','jump']].max(axis=1)).round(6)
    for name,cut in [('',2),('_strict',1),('_unfiltered',np.inf)]:
        u=x[x.stable<=cut]
        tmp=u.groupby(u.index.strftime('%Y-%m')).agg(km=('km','sum'),energy=('energy','sum'),days=('date','nunique'),records=('energy','size'),net_gains=('net_gain','sum'))
        s=s.join(tmp.add_suffix(name))
        s[tmp.add_suffix(name).columns]=s[tmp.add_suffix(name).columns].fillna(0)
    s['vehicle']=v
    s['usable_kWh']=b['usable_kWh']
    s['pseudo_kWh']=s.energy*s.usable_kWh/100
    s['span_fraction']=s.km/s.odo_span.where(s.odo_span>0)
    s['q_increment_min_pt']=d.q.diff().abs().mul(100).round(6).replace(0,np.nan).min()
    s['km_increment_min']=d.k.dropna().diff().round(4).where(lambda a:a>0).min()
    print(v,n,int(s.records.sum()),len(s),flush=True)
    return s.reset_index()

def run(raw,s1,out,jobs):
    out.mkdir(exist_ok=True,parents=True)
    t=station(raw)
    res=pd.read_csv(s1/'results/primary_bus.csv')
    ids=res.loc[(res.case=='main')&(res.city=='Hamburg'),'bus']
    m=pd.read_csv(s1/'ingest/roster.csv')
    m=m[m.bus.isin(ids)].sort_values('bus')
    assert len(m)==len(ids)==ids.nunique()==57
    with ProcessPoolExecutor(jobs) as pool:
        parts=list(pool.map(vehicle,[(v,raw) for v in m.to_dict('records')]))
    x=pd.concat(parts,ignore_index=True).join(t,on='month')
    for col in x.columns:
        if col.startswith(('net_gains','days','records')):x[col]=x[col].astype(int)
    cols='vehicle month km energy temp days records'.split()
    x=x[cols+[c for c in x if c not in cols]].sort_values(['vehicle','month'])
    assert not x.temp.isna().any() and not x.duplicated(['vehicle','month']).any()
    assert (x.records<=x.records_unfiltered).all() and (x.records_strict<=x.records).all()
    x.to_csv(out/'hamburg_months.csv',index=False,float_format='%.10f')
    print(x[['reports','km','energy','records','records_unfiltered','records_strict','net_gains']].sum())
    y=x.loc[(x.km>=100)&(x.days>=2)&(x.energy>0)]
    print(y.groupby('month').agg(cars=('vehicle','nunique'),km=('km','sum'),days=('days','median'),temp=('temp','mean'),local=('temp_berlin','mean'),frac=('span_fraction','median')))
    print('elapsed inputs',len(x),'qualified',len(y))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--raw',required=True,type=Path)
    p.add_argument('--s1',required=True,type=Path)
    p.add_argument('--out',type=Path,default=Path('.'))
    p.add_argument('--jobs',type=int,default=3)
    run(**vars(p.parse_args()))
