"""Alternate monthly selectors on the same future cold intervals. Avoid refitting on the scoring month."""
from replay import OUT, eligible, EPS, loss
import pandas as pd
import numpy as np

def gap(observed,q,adjust):
    low=np.mean(observed>q+EPS)
    high=np.mean(observed>=q-EPS) if adjust else low
    return max(0.,low-.1,.1-high)

def main():
    rows=[]
    choices=pd.read_csv(OUT/'replay_cells.csv').set_index(['city','bus','month'])
    for site,b,qa,qc,train,x in eligible():
        cold=train.y[train.air<5].to_numpy()
        u=x[x.air<5].copy()
        u['date']=u.h.dt.strftime('%Y-%m')
        for month in sorted(u.date.unique())[1:]:
            prev=u.y[u.date<month].to_numpy()
            y=u.y[u.date==month].to_numpy()
            r=choices.loc[(site,b,month)]
            assert len(prev)==r.prior and len(y)==r.n
            cand={}
            for name,adjust in [('frequency',False),('tie_adjusted',True)]:
                cand[name]=qc if gap(prev,qc,adjust)+EPS<gap(prev,qa,adjust) else qa
            cand['expanding_cold']=np.quantile(np.r_[cold,prev],.9,method='higher')
            chosen=qc if loss(prev-qc).mean()+EPS<loss(prev-qa).mean() else qa
            assert np.isclose(chosen,r.interval,rtol=0,atol=1e-9)
            for k,q in cand.items():
                rows.append(dict(city=site,bus=b,month=month,method=k,n=len(y),q=q,interval_q=chosen,different=int(abs(q-chosen)>EPS),
                    score=loss(y-q).mean(),hits=(y>q+EPS).sum(),interval_score=loss(y-chosen).mean(),interval_hits=(y>chosen+EPS).sum()))
    result=[]
    cells=pd.DataFrame(rows)
    assert len(cells)==3*len(choices)
    for (city,method),g in cells.groupby(['city','method']):
        result.append(dict(city=city,method=method,records=g.n.sum(),months=len(g),different=g.different.sum(),score=np.average(g.score,weights=g.n),
            hits=g.hits.sum(),interval_score=np.average(g.interval_score,weights=g.n),interval_hits=g.interval_hits.sum()))
    summary=pd.DataFrame(result)
    print(summary.round(6).to_string(index=False))
    cells.to_csv(OUT/'benchmark_cells.csv',index=False,float_format='%.12g')
    summary.to_csv(OUT/'benchmarks.csv',index=False,float_format='%.12g')
if __name__=='__main__':main()
