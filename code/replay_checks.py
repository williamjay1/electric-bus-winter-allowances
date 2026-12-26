"""Bounds conditional on earlier observed selections, calendar omissions and fixed score checks."""
import numpy as np
import pandas as pd
from replay import OUT,eligible,play,summarize,EPS,loss,sources

def checks():
    allrows=pd.read_csv(OUT/'replay_cells.csv')
    bounds=[];omits=[];vehicles=[]
    for site,frame in sources():
        rows=allrows[allrows.city==site]
        d=frame[~frame.train&(frame.air<5)].copy()
        d['month']=d.h.dt.strftime('%Y-%m')
        d=d[d.bus.isin(rows.bus)]
        starts=d[d.y.notna()].groupby('bus').month.min()
        d=d[d.month>d.bus.map(starts)].merge(rows[['bus','month','interval','monthly']],on=['bus','month'],how='left',validate='m:1')
        assert d.interval.notna().all() and d.monthly.notna().all() and d.y.count()==rows.n.sum()
        v=d.monthly-d.interval
        actual=loss(d.y-d.monthly)-loss(d.y-d.interval)
        sub=d.y.isna()
        lower=actual.where(~sub,np.minimum(-.9*v,.1*v))
        upper=actual.where(~sub,np.maximum(-.9*v,.1*v))
        assert np.isclose(actual.mean(),np.average(rows.gap,weights=rows.n))
        bounds.append(dict(city=site,observed=d.y.count(),missing=sub.sum(),low=lower.mean(),high=upper.mean(),
            extra_allowance=-v[~sub].mean(),observed_gap=actual.mean(),disagree_smaller=(rows.interval+EPS<rows.monthly).sum()))
        for k,r in rows.groupby('bus'):
            vehicles.append(dict(city=site,bus=k,decisions=len(r),different=r.disagree.sum(),n=r.n.sum(),gap=np.average(r.gap,weights=r.n)))
    items=list(eligible())
    for site in allrows.city.unique():
        x=[i for i in items if i[0]==site]
        dates=sorted(set(str(m) for *_,d in x for m in d.h[d.air<5].dt.to_period('M')))
        for drop in dates:
            rows=pd.DataFrame(v for s,b,a,c,t,d in x for v in play(s,b,a,c,d[d.h.dt.strftime('%Y-%m')!=drop],'A'))
            omits.append(dict(city=site,omitted=drop,available=not rows.empty,**(summarize(rows) if len(rows) else {})))
    for k,data in [('bounds',bounds),('delete',omits),('vehicles',vehicles)]:
        pd.DataFrame(data).to_csv(OUT/('replay_'+k+'.csv'),index=False,float_format='%.12g')
    print(pd.DataFrame(bounds).to_string(index=False))
    print(pd.DataFrame(omits).groupby('city').gap_pct.agg(['count','min','max']))
    p=pd.DataFrame(vehicles)
    print(p[p.different>0].groupby('city').gap.agg(['count',lambda x:(x>EPS).sum()]))
if __name__=='__main__':checks()
