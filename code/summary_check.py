"""Verify sufficient monthly counters, the ranking and vehicle support diagnostics."""
from primary import sources,OUT,P
import numpy as np,pandas as pd
def main():
    q=pd.read_csv(OUT/'paired_vehicles.csv').query("case=='month'").copy()
    reports=[];eq=[]; counters=[]
    for city,s in sources():
        r=s[(s.air<5)&~s.train].dropna(subset=['y']).merge(q[q.city==city][['bus','qa','qc']],on='bus',validate='m:1')
        r['mo']=r.h.dt.to_period('M')
        res={}
        for label in ('qa','qc'):
            err=r.y-r[label]
            r['excess']=np.maximum(err,0)
            r['event']=err>1.e-10
            r['loss']=.9*r.excess+.1*np.maximum(-err,0)
            a=r.groupby(['bus','mo']).agg(n=('y','size'),t=('y','sum'),allowance=(label,'first'),u=('excess','sum'),h=('event','sum'),truth=('loss','sum'))
            counters.append(a.reset_index().assign(city=city,rule=label)[['city','bus','mo','rule','allowance','n','t','u','h']])
            a['restore']=(a.u-.1*(a.t-a.n*a.allowance))/a.n
            a['naive']=np.maximum(a.t/a.n-a.allowance,0)-.1*(a.t/a.n-a.allowance)
            res[label]=a.assign(interval=a.truth/a.n)[['interval','naive']]
            err=abs(a.restore-a.truth/a.n)
            weighted=a.groupby('bus').apply(lambda d:np.average(d.restore,weights=d.n))
            naive=a.groupby('bus').apply(lambda d:np.average(d.naive,weights=d.n))
            test=q[q.city==city].set_index('bus')
            assert np.allclose(weighted,test.loc[weighted.index,label[-1].upper()],atol=1e-10,rtol=0)
            assert np.allclose(naive,test.loc[naive.index,label[-1].upper()+'m'],atol=1e-10,rtol=0)
            assert int(a.h.sum())==test['hit_'+label[-1].upper()].sum()
            reports.append(dict(city=city,rule=label,blocks=len(a),observations=len(r),hits=a.h.sum(),
              mixed=((a.h>0)&(a.h<a.n)).sum(),max_abs_error=err.max()))
        diff=(res['qc']-res['qa'])
        for bus,v in diff.groupby(level=0):
            j,k=v.mean()
            eq.append(dict(city=city,bus=bus,raw=j,mean=k,reverse=int((j>1e-10 and k< -1e-10) or (k>1e-10 and j< -1e-10))))
    pd.concat(counters).to_csv(OUT/"report_totals.csv",index=False,float_format="%.16g")
    pd.DataFrame(eq).to_csv(OUT/'paired_equal_months.csv',index=False,float_format='%.12g')
    d=pd.DataFrame(reports)
    assert d.max_abs_error.max()<1e-10
    d.to_csv(OUT/'paired_recovery.csv',index=False,float_format='%.8g')
    print(d.to_string(index=False))
    sets={'all':q,'different':q[abs(q.qa-q.qc)>1e-10],'n50':q[q.n>=50],'two_months':q[q.blocks>=2],
      'no_hamburg':q[q.city!='Hamburg'],'electric4':q[q.bus.isin([2111,2114,2123,2151])],
      'no_electric4':q[~q.bus.isin([2111,2114,2123,2151])]}
    a=[]
    for name,x in sets.items():
        a.append(dict(sample=name,vehicles=len(x),records=x.n.sum(),months=x.blocks.sum(),different=(abs(x.qa-x.qc)>1e-10).sum(),
          reverse=x.reverse.sum(),lost=x.lost.sum(),gained=x.gained.sum(),
          both_5pct=((x.reverse>0)&(abs(x.raw)>=.05*x.A)&(abs(x['mean'])>=.05*x.Am)).sum()))
    pd.DataFrame(a).to_csv(OUT/'paired_selection.csv',index=False)
    print(pd.DataFrame(a).to_string(index=False))
    q['group']=np.select([q.qc>q.qa,q.qc<q.qa],['larger','smaller'],default='unchanged')
    print(q.groupby('group')[['lost','gained']].sum())
if __name__=='__main__':main()