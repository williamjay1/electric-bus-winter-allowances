"""Hamburg scale comparison using fixed allowances and identical kilometres.
Run from the directory containing hamburg_months.csv and distance_inputs.csv:
    python compare_distance.py
Optional complete reconstruction after hamburg_months.py:
    python compare_distance.py --raw <raw root> --s1 <S1> --out <output folder>
A verified parquet copy of the csv sources can replace --raw with --cache.
"""
import argparse,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from hamburg_months import load

CONFIG={'main':('',2),'strict':('_strict',1),'unfiltered':('_unfiltered',np.inf)}
HEAT=[2111,2114,2123,2151]
CUT='2022-10'

def fit(x):
    parts=[]
    for spec,(suffix,_) in CONFIG.items():
        d=x[['vehicle','month','temp']].copy()
        for c in ('km','energy','records','days'):d[c]=x[c+suffix]
        d=d[(d.km>=100)&(d.days>=2)&(d.energy>0)].copy()
        d['rate']=d.energy/d.km
        a=d[d.month<CUT]
        m=a.groupby('vehicle').rate.agg(['median','size'])
        m=m[m['size']>=6]
        a=a[a.vehicle.isin(m.index)].copy()
        a['ratio']=a.rate/a.vehicle.map(m['median'])
        prior=a[a.temp<5]
        assert len(prior)>=30 and m.index.nunique()==55
        b=d[(d.month>=CUT)&(d.temp<5)&d.vehicle.isin(m.index)].copy()
        b['scale']=b.vehicle.map(m['median'])
        for name,pool in [('A',a),('C',prior)]:
            b[name+'_mult']=np.quantile(pool.ratio,.90,method='higher')
            b[name+'_q']=b.scale*b[name+'_mult']
        b['spec']=spec
        b['own_cold']=b.vehicle.isin(prior.vehicle)
        b['electric']=b.vehicle.isin(HEAT)
        parts.append(b)
    return pd.concat(parts,ignore_index=True).sort_values(['spec','vehicle','month']).reset_index(drop=True)

def quarters(d):
    # Match the extraction in hamburg_months.py but return segments before summation.
    d=d.drop_duplicates('t',keep='first').sort_values('t',ignore_index=True)
    g=d.t.dt.floor('15min')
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
    x=x[(x.n>=60)&(x.nq==x.n)&(x.minq>0)&(x.maxq<=1)&(x.gap<=90)&(x.s0<=40)&(x.s1>=860)&(x.dk>=0)&(x.km.between(1,20))].copy()
    x['stable']=(100*x[['rise','jump']].max(axis=1)).round(6)
    x['month']=x.index.strftime('%Y-%m')
    return x

def score_vehicle(arg):
    rec,raw,cache,rows=arg
    months=np.array(rows.month.unique().tolist(),dtype='datetime64[M]')
    if cache:
        d=pd.read_parquet(cache/'cache/bus'/(str(rec['bus'])+'.parquet'),columns=['t','soc','km'])
        d=d.rename(columns={'soc':'q','km':'k'})
    else:
        d=load(rec,raw)
    if pd.notna(rec['cutoff']):assert pd.Timestamp(rec['cutoff'])<pd.Timestamp(CUT)
    x=quarters(d[np.isin(d.t.values.astype('datetime64[M]'),months)].copy())
    out=[]
    for r in rows.itertuples(index=False):
        z=x[(x.month==r.month)&(x.stable<=CONFIG[r.spec][1])]
        assert abs(z.km.sum()-r.km)<1e-8 and abs(z.energy.sum()-r.energy)<1e-8
        assert len(z)==r.records and z.index.normalize().nunique()==r.days
        item=dict(spec=r.spec,vehicle=r.vehicle,month=r.month,km=r.km,energy=r.energy,records=r.records)
        for label in ('A','C'):
            q=getattr(r,label+'_q')
            gap=z.energy-q*z.km
            item[label+'_q']=q
            item[label+'_shortfall_sum']=gap.clip(lower=0).sum()
            item[label+'_hits']=(gap.round(10)>0).sum()
            item[label+'_km_above']=z.km[gap.round(10)>0].sum()
            item[label+'_loss_direct']=(.9*gap.clip(lower=0)+.1*(-gap).clip(lower=0)).sum()/r.km
        out.append(item)
    return out

def rebuild(target,s1,raw,cache,out,jobs):
    roster=pd.read_csv(s1/'ingest/roster.csv')
    roster=roster[roster.bus.isin(target.vehicle)]
    if cache:
        manifest={r['bus']:r['sha512'] for r in map(json.loads,(cache/'results/manifest.jsonl').read_text().splitlines())}
        assert (roster.bus.map(manifest)==roster.source_sha512).all()
    tasks=[(b,raw,cache,target[target.vehicle==b['bus']]) for b in roster.to_dict('records')]
    with ProcessPoolExecutor(jobs) as pool:
        outrows=[v for part in pool.map(score_vehicle,tasks) for v in part]
    z=pd.DataFrame(outrows).sort_values(['spec','vehicle','month'])
    z.to_csv(out/'distance_inputs.csv',index=False,float_format='%.15g')

def direction(x):
    return int(x>1e-10)-int(x< -1e-10)

def calculate(out,months=None,s1=None,raw=None,cache=None,jobs=3):
    x=pd.read_csv(months or out/'hamburg_months.csv')
    t=fit(x)
    if raw or cache:
        assert s1 is not None
        rebuild(t,s1,raw,cache,out,jobs)
    z=pd.read_csv((out if raw or cache or not months else months.parent)/'distance_inputs.csv').sort_values(['spec','vehicle','month']).reset_index(drop=True)
    for name in ['spec','vehicle','month','records']:assert (z[name]==t[name]).all()
    for name in ['km','energy','A_q','C_q']:assert np.allclose(z[name],t[name],atol=1e-10,rtol=0)
    for name in ['own_cold','electric','scale','A_mult','C_mult']:z[name]=t[name]
    for label in ['A','C']:
        residual=z.energy-z.km*z[label+'_q']
        z[label+'_month_hit']=(residual.round(10)>0).astype(int)
        z[label+'_month']=(residual.clip(lower=0)-.1*residual)/z.km
        z[label+'_segment']=(z[label+'_shortfall_sum']-.1*residual)/z.km
        assert np.allclose(z[label+'_segment'],z[label+'_loss_direct'],rtol=0,atol=1e-10)
        assert (z[label+'_segment']+1e-10>=z[label+'_month']).all()
    rows=[]
    for (spec,vehicle),f in z.groupby(['spec','vehicle']):
        for w in ['km','month']:
            wt=f.km.to_numpy() if w=='km' else np.ones(len(f))
            r=dict(spec=spec,weight=w,vehicle=vehicle,own_cold=f.own_cold.iloc[0],electric=f.electric.iloc[0],months=len(f),km=f.km.sum(),records=f.records.sum(),scale=f.scale.iloc[0],A_q=f.A_q.iloc[0],C_q=f.C_q.iloc[0])
            for step in ['month','segment']:
                for label in ['A','C']:
                    r[label+'_'+step]=np.average(f[label+'_'+step],weights=wt)
                v=r['C_'+step]-r['A_'+step]
                r[step+'_change']=v
                r[step+'_sign']=direction(float(v))
            r['reversal']=r['month_sign']*r['segment_sign']==-1
            r['month_lower_segment_higher']=r['reversal'] and r['month_sign']==-1
            r['month_higher_segment_lower']=r['reversal'] and r['month_sign']==1
            rows.append(r)
    b=pd.DataFrame(rows).sort_values(['spec','weight','vehicle'])
    a=[]
    for (spec,w),f in b.groupby(['spec','weight']):
        for name,s in [('all',f),('electric',f[f.electric]),('without_four',f[~f.electric]),('own_cold',f[f.own_cold]),('both_months',f[f.months==2])]:
            r=dict(spec=spec,weight=w,group=name,vehicles=len(s),months=s.months.sum(),km=s.km.sum(),records=s.records.sum())
            for key in ['month','segment']:
                r[key+'_lower']=(s[key+'_sign']==-1).sum()
                r[key+'_higher']=(s[key+'_sign']==1).sum()
                r[key+'_tied']=(s[key+'_sign']==0).sum()
            for key in ['reversal','month_lower_segment_higher','month_higher_segment_lower']:r[key]=s[key].sum()
            a.append(r)
    a=pd.DataFrame(a)
    for data,filename in [(z,'distance_months'),(b,'distance_vehicles'),(a,'distance_summary')]:
        data.to_csv(out/(filename+'.csv'),index=False,float_format='%.12g')
    print(a[(a.group=='all')|((a.spec=='main')&(a.weight=='km'))].to_string(index=False))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path(__file__).parent)
    p.add_argument('--months',type=Path)
    p.add_argument('--s1',type=Path)
    p.add_argument('--jobs',type=int,default=3)
    g=p.add_mutually_exclusive_group()
    g.add_argument('--raw',type=Path)
    g.add_argument('--cache',type=Path)
    calculate(**vars(p.parse_args()))