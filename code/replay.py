"""Revisit the fixed choices each month and score subsequent cold observations."""
from primary import sources, OUT
from pathlib import Path
import numpy as np
import pandas as pd
import os

EPS=1e-10
def loss(r):
    return np.maximum(r,0)-.1*r

def eligible():
    for site,frame in sources():
        for bus,s in frame.dropna(subset=['y']).groupby('bus'):
            train=s[s.train]
            cold=train[train.air<5]
            later=s[~s.train].copy()
            e=later[later.air<5]
            if len(cold)<30 or not len(e):
                continue
            assert train.h.max()<later.h.min()
            qa,qc=[np.quantile(t.y,.9,method='higher') for t in (train,cold)]
            yield site,bus,qa,qc,train,later

def play(site,bus,qa,qc,later,tie,every=False,tau=.90):
    data=later[later.air<5]
    cumulative=np.zeros(2)
    last=None
    target=later if every else data
    for month,g in target.groupby(target.h.dt.to_period('M'),sort=True):
        if last is not None:
            assert last<month.start_time
        y=g.y.to_numpy()
        if last is not None:
            prior=data[data.h<month.start_time]
            n=len(prior)
            a,b=cumulative/n
            direct=qc if a< -EPS or (tie=='C' and abs(a)<=EPS) else qa
            monthly=qc if b< -EPS or (tie=='C' and abs(b)<=EPS) else qa
            v=dict(city=site,bus=bus,month=str(month),n=len(y),prior=n,prior_months=prior.h.dt.to_period('M').nunique(),
              earlier_interval=a,earlier_mean=b,qa=qa,qc=qc,interval=direct,monthly=monthly,
              disagree=int(abs(direct-monthly)>EPS))
            for key,level in [('A',qa),('C',qc),('larger',max(qa,qc)),('interval',direct),('monthly',monthly)]:
                r=y-level
                v[key+'_loss']=(loss(r)+(tau-.90)*r).mean()
                v[key+'_hits']=int((r>EPS).sum())
                v[key+'_shortfall']=np.maximum(r,0).mean()
            v['gap']=v['monthly_loss']-v['interval_loss']
            yield v
        y=g.loc[g.air<5,'y'].to_numpy()
        if len(y):
            weight=(.90-tau)*(qc-qa)*len(y)
            cumulative += [loss(y-qc).sum()-loss(y-qa).sum()+weight,len(y)*(loss(y.mean()-qc)-loss(y.mean()-qa))+weight]
            last=g.h.max()

def summarize(d):
    assert d.city.nunique()==1
    v=dict(buses=d.bus.nunique(),decisions=len(d),dates=d.month.nunique(),n=d.n.sum(),different=d.disagree.sum(),
        diff_buses=d[d.disagree==1].bus.nunique(),interval_wins=(d.gap>EPS).sum(),mean_wins=(d.gap< -EPS).sum(),
        different_tie=((d.disagree==1)&(d.gap.abs()<=EPS)).sum())
    for k in ['interval','monthly','A','C','larger']:
        v[k+'_hits']=d[k+'_hits'].sum()
        for suffix in ['_loss','_shortfall']:
            v[k+suffix]=np.average(d[k+suffix],weights=d.n)
    v['gap']=v['monthly_loss']-v['interval_loss']
    v['gap_pct']=100*v['gap']/v['interval_loss']
    v['equal_cell_gap']=d.gap.mean()
    per_bus=(d.gap*d.n).groupby(d.bus).sum()/d.groupby('bus').n.sum()
    v['equal_bus_gap']=per_bus.mean()
    v['equal_date_gap']=((d.gap*d.n).groupby(d.month).sum()/d.groupby('month').n.sum()).mean()
    return v

def main():
    src=Path(os.environ.get("CROSS_RAW","raw"))/'central/omniplus_lines_202312091505.csv'
    g=pd.read_csv(src,parse_dates=['start_time'])
    u=g[(g.start_time>='2023-10-01')&(g.mean_temperature<5)&g.duration_s.between(2400,3000)]
    assert ((u.start_time+pd.to_timedelta(u.duration_s,unit='s')).dt.to_period("M")==u.start_time.dt.to_period("M")).all()
    panel=list(eligible())
    out=[]
    for tie in ['A','C']:
        rows=pd.DataFrame(x for site,bus,qa,qc,_,test in panel for x in play(site,bus,qa,qc,test,tie))
        assert not rows.duplicated(['city','bus','month']).any()
        if tie=='A':
            rows.to_csv(OUT/'replay_cells.csv',index=False,float_format='%.12g')
        for site,d in rows.groupby('city'):
            variants=[('main',d),('prior30',d[d.prior>=30]),('prior50',d[d.prior>=50]),
                ('prior2months',d[d.prior_months>=2]),('distinct',d[d.qa!=d.qc])]
            if site=='Hamburg':
                heat=d.bus.isin([2111,2114,2123,2151])
                variants.extend([('electric',d[heat]),('omit_electric',d[~heat])])
            for month in sorted(d.month.unique()):
                variants+=[('test_'+month,d[d.month==month]),('omit_score_'+month,d[d.month!=month])]
            for case,z in variants:
                if len(z):out.append(dict(city=site,case=case,tie=tie,**summarize(z)))
    a=pd.DataFrame(out)
    a.to_csv(OUT/'replay_summary.csv',index=False,float_format='%.12g')
    print(a[(a.tie=='A')&a.case.isin(['main','prior30','prior50','electric','omit_electric'])].round(5).to_string(index=False))
if __name__=='__main__':main()
