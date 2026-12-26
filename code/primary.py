"""Recreate the comparison from frozen vehicle sources. Local fits only."""
import os,hashlib
import pandas as pd,numpy as np
from pathlib import Path
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import QuantileRegressor
P=Path(__file__).resolve().parents[1]
OUT=P/'results'
def hamburg():
    prefix=pd.read_parquet(P/'datasets/cohort.parquet')
    add=pd.read_parquet(P/'datasets/additional.parquet').query("bus!=3110")
    prefix['panel']=np.where(prefix.group=='electric','electric','matched')
    add['panel']='other'
    assert len(set(add.bus)&set(prefix.bus))==0
    return pd.concat([prefix,add],ignore_index=True)
def sources():
    h=hamburg()
    z=pd.read_parquet(P/'datasets/zt.parquet').query("eligible").copy()
    f=pd.read_csv(P/'nordic/hours.csv',parse_dates=['h']).rename(columns={'kwh':'y'})
    f=f[(f.bus!=256)&f.air.between(-15,45)&f.valid&(f.year>=2020)].copy()
    src=Path(os.environ.get("CROSS_RAW","raw"))/'central/omniplus_lines_202312091505.csv'
    assert hashlib.sha256(src.read_bytes()).hexdigest()=='4ec4653ce351658dc97582bf78bab86889d785e175bd4bc7dce75ab7f05a8d86'
    g=pd.read_csv(src,parse_dates=['start_time']).rename(columns={'vehicle':'bus','start_time':'h','mean_temperature':'air'})
    g['y']=g.start_SOC-g.end_SOC
    end=g.h+pd.to_timedelta(g.duration_s,unit='s')
    g=g[~g.duplicated(['h','bus'],keep=False)&g.start_SOC.between(.0001,100)&g.end_SOC.between(.0001,100)&g.air.between(-15,45)&g.duration_s.between(2400,3000)&((end<='2023-10-01')|(g.h>='2023-10-01'))].copy()
    for city,df,split in [('Hamburg',h,'2022-10-01'),('Goettingen',g,'2023-10-01'),('Zurich',z,'2022-01-01'),('Tampere',f,'2021-01-01')]:
        df=df.copy()
        if city!='Hamburg':df['panel']='index'
        df['train']=df.h<split
        df['city']=city
        df=df[['city','bus','h','air','y','panel','train']].sort_values(['bus','h'])
        assert not df.duplicated(['bus','h']).any()
        yield city,df
def fitted(t,u):
    def features(x):
        return np.stack([np.maximum(5-x.air,0),np.maximum(x.air-22,0)],axis=1)
    lin=QuantileRegressor(quantile=.9,alpha=0,solver='highs').fit(features(t),t.y)
    gb=GradientBoostingRegressor(loss='quantile',alpha=.9,n_estimators=100,learning_rate=.06,
        max_depth=2,min_samples_leaf=35,random_state=2409).fit(t[['air']],t.y)
    return dict(hinge=lin.predict(features(u)).round(6),boost=gb.predict(u[['air']]).round(6))
def evaluate(t,c,e,tau,method,models):
    qA,qC=[np.quantile(d.y,tau,method=method) for d in [t,c]]
    b=e[['h','bus','city','panel','y','air']].copy()
    b['week']=b.h.dt.to_period('W').dt.start_time
    qs=dict(all=qA,cold=qC)
    if models:qs.update(fitted(t,e))
    for k,q in qs.items():
        err=e.y-q
        b[k+'_q']=q
        b[k+'_excess']=err.clip(lower=0)
        b[k+'_loss']=b[k+'_excess']-(1-tau)*err
        b[k+'_hit']=(err>0).astype(int)
        b[k+'_tie']=(err==0).astype(int)
    return b
def score(case,city,b,bus,tau):
    z=dict(case=case,city=city,bus=bus,n=len(b),days=b.h.dt.normalize().nunique(),weeks=b.week.nunique(),mean_y=b.y.mean(),mean_air=b.air.mean())
    for name in ('all','cold','hinge','boost'):
        if name+'_q' not in b:continue
        for what in ('q','loss','excess','hit','tie'):
            col=name+'_'+what
            z[col]=b[col].sum() if what in ('hit','tie') else b[col].mean()
        z[name+'_pct']=100*z[name+'_hit']/len(b)
    z['extra']=z['cold_q']-z['all_q']
    z['relief']=z['all_excess']-z['cold_excess']
    z['change']=z['cold_loss']-z['all_loss']
    z['reduction_pct']=-100*z['change']/z['all_loss'] if z['all_loss']>1e-12 else np.nan
    assert abs(z['change']-((1-tau)*z['extra']-z['relief']))<1e-10
    return z
def weekly(name,b):
    # Draw calendar weeks with the same weights across all vehicles and rules.
    cols=['all_loss','cold_loss','all_hit','cold_hit','all_q','cold_q','all_excess','cold_excess']
    t=b.copy()
    t['n']=1
    w=t.groupby('week')[cols+['n']].sum().values
    ids=np.random.default_rng(31241).integers(len(w),size=(10000,len(w)))
    x=w[ids].sum(axis=1)
    x=x[:,:-1]/x[:,[-1]]
    out=dict(weeks=len(w),city=name)
    for k,a in [('loss',x[:,1]-x[:,0]),('rate',100*(x[:,3]-x[:,2])),('relative',100*(1-x[:,1]/x[:,0])),('extra',x[:,5]-x[:,4]),('relief',x[:,6]-x[:,7])]:
        out[k+'_lo'],out[k+'_hi']=np.quantile(a,[.025,.975])
    return out
def go():
    summaries=[];detail=[];flow=[];interval=[];vectors=[]
    for city,a in sources():
        sets=[]
        for bus,s in a.groupby('bus'):
            u=s.dropna(subset=['y'])
            t=u[u.train];e=u[~u.train]
            tc=t[t.air<5];ec=e[e.air<5]
            keep=len(tc)>=30 and len(ec)>0
            flow.append(dict(city=city,bus=bus,panel=s.panel.iloc[0],train=len(t),traincold=len(tc),later=len(e),cold=len(ec),eligible_cold=((~s.train)&(s.air<5)).sum(),retain=keep))
            if keep:sets.append((bus,t,e))
        for case,tau,cut,method in [('main',.90,5,'higher'),('lower_tail',.85,5,'higher'),('upper_tail',.95,5,'higher'),('linear_order',.9,5,'linear'),('inverted',.9,5,'inverted_cdf'),('shared_range',.9,5,'higher'),('cut8',.9,8,'higher'),('cut0',.9,0,'higher')]:
            values=[]
            for bus,t,e in sets:

                c=t[t.air<cut]
                b=e[e.air<cut]
                if case=='shared_range':b=b[b.air>=0]
                if len(c)<30 or not len(b):continue
                v=evaluate(t,c,b,tau,method,case=='main')
                values.append(v)
            if not values:continue
            u=pd.concat(values,ignore_index=True)
            index=u
            jobs=[(city,index)]
            if city=='Hamburg' and case=='main':
                jobs+=[('Hamburg_electric',u[u.panel=='electric']),('Hamburg_matched',u[u.panel!='other']),('Hamburg_extra',u[u.panel=='other'])]
            for name,b in jobs:
                if not len(b):continue
                if case=='main':interval.append(weekly(name,b))
                rows=[score(case,name,t,k,tau) for k,t in b.groupby('bus')]
                detail.extend(rows)
                d=pd.DataFrame(rows)
                r=score(case,name,b,0,tau)
                r.update(vehicles=len(d),improved=sum(d.change< -1e-10),worse=sum(d.change>1e-10),unchanged=sum(abs(d.change)<=1e-10),
                    equal_loss_change=d.change.mean(),median_relative=d.reduction_pct.median(),equal_all=d.all_loss.mean(),equal_cold=d.cold_loss.mean(),
                    less_events=sum(d.cold_hit<d.all_hit),better_events_worse_loss=sum((d.cold_hit<d.all_hit)&(d.change>1e-10)))
                summaries.append(r)
                if case=='main':
                    for m in ['all','cold','hinge','boost']:
                        vectors.append(dict(city=name,model=m,loss=d[m+'_loss'].dot(d.n)/d.n.sum(),mean_q=d[m+'_q'].dot(d.n)/d.n.sum(),events=d[m+'_hit'].sum(),n=d.n.sum(),improve_vs_all=sum(d[m+'_loss']<d.all_loss-1e-10)))
    assert len(vectors)==len({(d['city'],d['model']) for d in vectors})==28
    for fn,data in [('city',summaries),('bus',detail),('flow',flow),('weeks',interval),('models',vectors)]:
        pd.DataFrame(data).to_csv(OUT/('primary_'+fn+'.csv'),index=False,float_format='%.12g')
    print(pd.DataFrame(summaries).query("case=='main'")[['city','vehicles','n','all_pct','cold_pct','extra','relief','change','reduction_pct','improved','worse','unchanged','median_relative','better_events_worse_loss']].round(4).to_string(index=False))
if __name__=='__main__':go()