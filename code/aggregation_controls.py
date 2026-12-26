"""Descriptive controls. Hold rules fixed for alternate weights, weather and group sizes."""
import numpy as np
import pandas as pd
from replay import OUT, eligible, EPS, loss
from paired import paired,group
from weekdraw import weights
R=2000

def switches(d,u):
    return ((d>EPS)&(u< -EPS)) | ((d< -EPS)&(u>EPS))

def block_refits(items,site):
    # Draw historical and evaluation weeks separately, jointly across vehicles.
    rng=np.random.default_rng(413116)
    tr=pd.concat([t for s,b,qa,qc,t,u in items if s==site],ignore_index=True)
    te=pd.concat([u[u.air<5] for s,b,qa,qc,t,u in items if s==site],ignore_index=True)
    tw,wt=weights(tr,rng)
    ew,we=weights(te,rng)
    total=np.zeros((R,4),int)
    for bus in te.bus.unique():
        sel=te.bus.eq(bus).to_numpy()
        w=we[:,ew[sel]]
        size=w.sum(axis=1)
        usable=size>0
        y=te.y.values[sel]
        month=group(te.h[sel],'M')
        scores=[]
        for c in [False,True]:
            mask=(tr.bus==bus)&((tr.air<5) if c else True)
            ix=np.flatnonzero(mask.values)
            ix=ix[np.argsort(tr.y.values[ix])]
            cs=wt[:,tw[ix]].cumsum(axis=1)
            n=cs[:,-1];usable&=n>0
            rank=np.ceil(.9*(n-1)).astype(int)
            q=tr.y.values[ix[(cs>rank[:,None]).argmax(axis=1)]]
            z=w*(y[None,:]-q[:,None])
            val=loss(z).sum(axis=1)
            summed=sum(loss(z[:,month==j].sum(axis=1)) for j in np.unique(month))
            scores.append(np.c_[val,summed]/np.maximum(size[:,None],1))
        a,b=(scores[1]-scores[0]).T
        total+=np.column_stack((usable,usable&(abs(a)>EPS),usable&switches(a,b),usable&(a< -EPS)&(b>EPS))).astype(int)
    return total

def percentiles(name,v):
    a,b,c=np.quantile(v,[.025,.5,.975])
    return {name+'_lo':a,name+'_median':b,name+'_hi':c}

def main():
    panel=list(eligible());rng=np.random.default_rng(74283)
    controls=[];draws=[];boot=[]
    res={}
    for site,bus,qa,qc,t,f in panel:
        e=f[f.air<5]
        for tag,z,tau in [('cold',e,.9),('mild',f[(f.air>=15)&(f.air<22)],.9),('cost50',e,.50),('cost75',e,.75),('cost80',e,.80),('cost85',e,.85),('cost95',e,.95)]:
            if z.empty: continue
            g=group(z.h,'M');x=z.y.to_numpy()
            a=paired(x,qa,qc,tau,g)
            controls.append(dict(city=site,bus=bus,case=tag,**a))
            if tag!='cold':continue
            # Random permutations are a group size benchmark, not a significance test.
            perm=rng.permuted(np.broadcast_to(x,(R,len(x))),axis=1)
            starts=np.r_[0,np.bincount(g).cumsum()[:-1]]
            avg=np.add.reduceat(perm,starts,axis=1)/np.bincount(g)
            u=np.average(loss(avg-qc)-loss(avg-qa),weights=np.bincount(g),axis=1)
            hidden=(np.add.reduceat((perm>qc+EPS).astype(int),starts,axis=1)*(avg<=qc+EPS)).sum(axis=1)
            res.setdefault(site,np.zeros((R,2),int))
            res[site]+=np.column_stack((switches(a['raw'],u),hidden)).astype(int)
    refits={s:block_refits(panel,s) for s in res}
    for data in [res,refits]: data['all']=sum(data.values())
    for site,(x,y) in [(s,v.T) for s,v in res.items()]:
        draws.append(dict(city=site,**percentiles('reverse',x),**percentiles('hidden',y)))
        n,d,r,l=refits[site].T
        boot.append(dict(city=site,**percentiles('usable',n),**percentiles('different_score',d),**percentiles('reverse',r),**percentiles('lost',l)))
    for fn,rows in [('controls',controls),('permutation',draws),('week_refit',boot)]:
        df=pd.DataFrame(rows)
        df.to_csv(OUT/('aggregation_'+fn+'.csv'),index=False,float_format='%.12g')
        print(df if fn!='controls' else df.groupby(['case','city']).agg(buses=('bus','size'),obs=('n','sum'),reverse=('reverse','sum'),lost=('lost','sum')))
if __name__=='__main__':main()
