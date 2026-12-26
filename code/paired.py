"""Score signed errors before and after averaging on precisely the same records."""
from primary import sources,fitted,OUT
import pandas as pd
import numpy as np
from itertools import combinations
tol=1e-10
def sign(x):
    return int(x>tol)-int(x< -tol)
def stat(y,q,tau,g):
    r=y-q
    pos=np.bincount(g,weights=np.maximum(r,0))
    neg=np.bincount(g,weights=np.maximum(-r,0))
    a=tau*pos+(1-tau)*neg
    b=np.maximum(pos-neg,0)-(1-tau)*(pos-neg)
    gap=np.minimum(pos,neg)
    assert np.max(abs(a-b-gap))<1e-8
    hit=np.bincount(g,weights=(r>tol).astype(float))
    hidden=hit[(pos-neg)<=tol].sum()
    return np.array([a.sum(),b.sum(),gap.sum(),hit.sum(),hidden,(pos-neg>tol).sum()])
def paired(y,qa,qc,tau,g):
    a=stat(y,qa,tau,g)
    c=stat(y,qc,tau,g)
    n=len(y); d=(c[0]-a[0])/n;u=(c[1]-a[1])/n
    assert abs(u-d-(a[2]-c[2])/n)<1e-9
    return dict(n=n,blocks=len(np.unique(g)),A=a[0]/n,C=c[0]/n,Am=a[1]/n,Cm=c[1]/n,
                gap_A=a[2]/n,gap_C=c[2]/n,hit_A=int(a[3]),hit_C=int(c[3]),hidden_A=int(a[4]),hidden_C=int(c[4]),
                above_A=int(a[5]),above_C=int(c[5]),raw=d,mean=u,reverse=int(sign(d)*sign(u)<0),
                lost=int(sign(d)<0 and sign(u)>0),gained=int(sign(d)>0 and sign(u)<0))
def group(h,scale):
    return pd.factorize(h.dt.to_period(scale),sort=True)[0]
def summary(x):
    z=dict(vehicles=len(x),n=x.n.sum(),blocks=x.blocks.sum())
    z.update({k:x[k].sum() for k in ['hit_A','hit_C','hidden_A','hidden_C','above_A','above_C','lost','gained','reverse']})
    z.update({k:np.average(x[k],weights=x.n) for k in ['A','C','Am','Cm','gap_A','gap_C','raw','mean']})
    for k in ['raw','mean']:
        z[k+'_favor_C']=(x[k]<-tol).sum()
        z[k+'_equal']=(abs(x[k])<=tol).sum()
    return z
def main():
    old=pd.read_csv(OUT/'primary_bus.csv').query("case=='main'")
    rows=[];checks=[];models=[];blocks=[];deletes=[]
    for city,df in sources():
        for bus,s in df.dropna(subset=['y']).groupby('bus'):
            t=s[s.train];c=t[t.air<5];e=s[~s.train&(s.air<5)]
            if len(c)<30 or len(e)==0:continue
            base=dict(city=city,bus=bus)
            y=e.y.to_numpy();h=e.h.reset_index(drop=True)
            months=group(h,'M');weeks=group(h,'W');days=group(h,'D')
            for case,tau,g in [('day',.90,days),('week',.90,weeks),('q85',.85,months),('q95',.95,months),('month',.90,months)]:
                qa,qc=[np.quantile(v.y,tau,method='higher') for v in [t,c]]
                a=paired(y,qa,qc,tau,g)
                rows.append(dict(**base,case=case,qa=qa,qc=qc,**a))
            v=old[(old.city==city)&(old.bus==bus)].iloc[0]
            assert abs(a['raw']-v.change)<1e-9 and a['hit_C']==v.cold_hit and a['hit_A']==v.all_hit
            for j in np.unique(g):
                b=g==j
                z=paired(y[b],qa,qc,tau,np.zeros(sum(b),dtype=int))
                blocks.append(dict(**base,date=str(h[b].iloc[0].to_period('M')),**z))
            for scale,idx in [('week',weeks),('date',days),('month',months)]:
                scores=[]
                for j in np.unique(idx):
                    b=idx!=j
                    if not b.any():continue
                    z=paired(y[b],qa,qc,tau,g[b])
                    scores.append(z['lost']-z['gained'])
                checks.append(dict(**base,scale=scale,reverse=a['reverse'],omissions=len(scores),
                   persistent=int(a['reverse'] and scores and all(j==a['lost']-a['gained'] for j in scores) or 0)))
            cand={'all':qa,'cold':qc,**fitted(t,e)}
            for ref,name in combinations(cand,2):
                z=paired(y,cand[ref],cand[name],tau,g)
                models.append(dict(**base,first=ref,second=name,**z))
    x=pd.DataFrame(rows);q=x[x.case=='month'].copy();b=pd.DataFrame(blocks);m=pd.DataFrame(models)
    assert len(q)==77 and q.n.sum()==13341 and len(b)==q.blocks.sum()
    city=[]
    for (name,case),f in x.groupby(['city','case']):
        s=summary(f)
        if case=='month':
            sub=b[b.city==name]
            for col in ['A','C','Am','Cm']:
                assert abs(s[col]-np.average(sub[col],weights=sub.n))<1e-10
            # Reweight the same vehicle-month blocks synchronously across a site.
            mt=sub.assign(diff=(sub['mean']-sub.raw)*sub.n).groupby('date')[['diff','n']].sum().values
            draws=mt[np.random.default_rng(31241).integers(len(mt),size=(10000,len(mt)))].sum(axis=1)
            s['dates']=len(mt)
            s['lower'],s['upper']=np.quantile(draws[:,0]/draws[:,1],[.025,.975])
            for k in f.bus:
                a=f[f.bus!=k]
                deletes.append(dict(city=name,bus=k,**summary(a)))
        city.append(dict(city=name,case=case,**s))
    out=pd.DataFrame(city)
    model=pd.DataFrame([dict(first=i,second=j,**{k:v for k,v in summary(t).items() if k not in ['A','C','Am','Cm','gap_A','gap_C','raw','mean']}) for (i,j),t in m.groupby(['first','second'])])
    for n,z in [('vehicles',x),('sites',out),('omissions',pd.DataFrame(checks)),('models',model),('leave_bus',pd.DataFrame(deletes))]:
        z.to_csv(OUT/('paired_'+n+'.csv'),index=False,float_format='%.12g')
    print(out[out.case=='month'].round(5).to_string(index=False))
    print(x.groupby('case')[['reverse','lost','gained']].sum())
    print(q[q.reverse==1][['city','bus','n','blocks','qa','qc','A','C','Am','Cm','raw','mean']].round(5).to_string(index=False))
    print(pd.DataFrame(checks).groupby('scale').persistent.sum())
    print(model[['first','second','reverse','lost','gained']])
if __name__=='__main__':main()
