import numpy as np,pandas as pd
def weights(t,rng):
    codes,g=pd.factorize(t.h.dt.to_period('W'))
    return codes,rng.multinomial(len(g),np.repeat(1/len(g),len(g)),size=2000)
def repeat(tr,te,name,rng):
    codes,wt=weights(tr,rng)
    blocks,we=weights(te,rng)
    ok=np.ones(len(wt),dtype=bool)
    sums=np.zeros((len(wt),5))
    for k in sorted(te.bus.unique()):
        m=(te.bus==k).values
        a=we[:,blocks[m]]
        sums[:,0]+=a.sum(axis=1)
        for i in [0,1]:
            sel=np.flatnonzero(((tr.bus==k)&((tr.air<5) if i else True)).values)
            vals=tr.y.values
            idx=sel[np.argsort(vals[sel])]
            c=wt[:,codes[idx]].cumsum(axis=1)
            n=c[:,-1];ok&=n>0
            rank=np.ceil(.9*(n-1)).astype(int)
            pred=vals[idx[(c>rank[:,None]).argmax(axis=1)]]
            d=te.y.values[m][None,:]-pred[:,None]
            sums[:,1+2*i]+=(a*(d>0)).sum(axis=1)
            sums[:,2+2*i]+=(a*(np.maximum(0,d)-.1*d)).sum(axis=1)
    u=sums[ok,1:]/sums[ok,:1]
    row=dict(city=name,valid=ok.sum())
    for i,k in enumerate(['event','loss']):
        for j,t in enumerate([u[:,i],u[:,2+i],u[:,2+i]-u[:,i]]):
            lo,hi=np.quantile(t,[.025,.975])
            row[k+str(j)+'lo']=lo
            row[k+str(j)+'hi']=hi
    return row
