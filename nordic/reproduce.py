"""Vehicle specific upper allowances for reported hourly electricity in Tampere."""
from pathlib import Path
import argparse,hashlib
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parent
key=['busId','pvm','klo']
PRIMARY=(1855,1884,1911)
ALL=(256,)+PRIMARY
Y0=pd.Timestamp('2021-01-01')
B=10000
SEED=20261224
W=(pd.Timestamp('2021-02-16')-Y0).days//7+1
DRAW=np.random.default_rng(SEED).multinomial(W,np.full(W,1/W),size=B)

def write(rows,name):
    pd.DataFrame(rows).to_csv(P/(name+'.csv'),index=False,float_format='%.10g')

def read(raw):
    data={}
    for info in pd.read_csv(P/'manifest.csv').itertuples():
        f=raw/info.filename
        assert hashlib.sha256(f.read_bytes()).hexdigest()==info.sha256
        data[info.variable]=pd.read_csv(f)
    a=data['distance']
    b=data['energy']
    assert not any(e.duplicated(key).any() for e in [a,b])
    z=b.merge(a,on=key,validate='one_to_one',suffixes=('_kwh','_km'))
    assert z.busId.isin(ALL).all() and (z.klo%1==0).all()
    assert z[z.busId.isin(PRIMARY)].yksikko.eq('km').all()
    assert z[z.busId.isin(PRIMARY)].nodeId_kwh.isin([1920,2078,2107]).all()
    assert (z.toteutunut-(z.loppulukema-z.alkulukema)).abs().max()<=.011
    z=z.rename(columns={'Summa':'kwh','toteutunut':'km','busId':'bus'})
    z['h']=pd.to_datetime(z.pvm)+pd.to_timedelta(z.klo,unit='h')
    z=z[z.h.dt.year.isin([2019,2020,2021])].sort_values(['bus','h']).reset_index(drop=True)
    z['year']=z.h.dt.year
    z['day']=z.h.dt.normalize()
    z['hour']=z.h.dt.hour
    z['prior_h']=z.groupby('bus').h.diff().dt.total_seconds()/3600
    z['step']=z.alkulukema-z.groupby('bus').loppulukema.shift()
    z['valid']=z.km.between(3,30)&(z.kwh>0)
    z['continuous']=(z.prior_h==1)&(z.step.abs()<=.05+1e-8)&z.groupby('bus').valid.shift(fill_value=False)
    z['first']=~z[z.valid].duplicated(['bus','day']).reindex(z.index,fill_value=True)
    t=pd.read_csv(P/'weather.csv',parse_dates=['utc']).set_index('utc').air
    local=z.h.dt.tz_localize('Europe/Helsinki',ambiguous='NaT',nonexistent='NaT')
    z['air']=local.dt.tz_convert('UTC').dt.tz_localize(None).map(t)
    for k in range(4):z['air'+str(k)]=(z.h-pd.Timedelta(hours=k)).map(t)
    cols=['bus','h','km','kwh','nodeId_kwh','nodeId_km','year','day','hour','prior_h','step','valid','continuous','first','air','air0','air1','air2','air3']
    z=z[cols]
    write(z,'hours')
    return z

def upper(x):return np.quantile(x,.9,method='higher')

def bounds(v,idx):
    den=DRAW@np.bincount(idx,minlength=W)
    num=DRAW@np.bincount(idx,weights=v,minlength=W)
    sample=num[den>0]/den[den>0]
    return np.quantile(sample,[.025,.975])

def evaluate(z,label,year=2020,air='air',buses=PRIMARY,by_distance=False,condition=None,coldtest=True,target='kwh'):
    eligible=z.valid & z.bus.isin(buses) & z[air].between(-15,45)
    if condition is not None:eligible&=condition
    a=z[eligible].copy()
    a['temp']=a[air]
    a['response']=a[target]
    keys=['bus']
    if by_distance:
        a['d_bin']=pd.cut(a.km,[3,8,10,11,12,13,16,31],labels=False,right=False)
        keys+=['d_bin']
    tr=a[a.year==year].copy()
    te=a[(a.year==2021)&((a.temp<5) if coldtest else (a.temp>=5))].copy()
    tab=tr.groupby(keys).response.agg(n_all='size',q_all=upper)
    tab=tab.join(tr[tr.temp<5].groupby(keys).response.agg(n_cold='size',q_cold=upper))
    tab['supported']=tab.n_cold>=30
    u=te.join(tab,on=keys)
    u=u[u.supported.eq(True)].copy()
    tables.append(tab.reset_index().assign(analysis=label,calibration=year))
    if len(u)==0:return
    if label=='main':write(u,'test')
    for bus,v in [('all',u)]+list(u.groupby('bus')):
        w=((v.day-Y0).dt.days//7).to_numpy()
        out=dict(analysis=label,calibration=year,vehicle=bus,sample=len(te) if bus=='all' else int((te.bus==bus).sum()),
            n=len(v),days=v.day.nunique(),weeks=np.unique(w).size,mean_y=v.response.mean(),mean_km=v.km.mean(),
            mean_degC=v.temp.mean(),start=v.day.min(),end=v.day.max())
        values={}
        for fit in ['all','cold']:
            q=v['q_'+fit].to_numpy()
            r=np.round(v.response.to_numpy()-q,9)
            exc=r.clip(min=0)
            values[fit]=dict(q=q,rate=(r>0).astype(float),excess=exc,loss=exc-.1*r)
            out[fit+'_events']=int((r>0).sum())
        values['delta']={k:values['cold'][k]-values['all'][k] for k in values['all']}
        for method,r in values.items():
            for metric,arr in r.items():
                key=method+'_'+metric
                out[key]=arr.mean()
                if out['weeks']>=2:out[key+'_lo'],out[key+'_hi']=bounds(arr,w)
        scores.append(out)


def diagnostics(z):
    """Descriptive checks added after inspecting the initial transfer results."""
    d=z[z.bus.isin(PRIMARY)].copy()
    f=[]
    lag=[]
    segment=[]
    for bus,u in [('all',d)]+list(d.groupby('bus')):
        for year,g in u.groupby('year'):
            driving=g[g.km.between(3,30)]
            positive=driving[driving.kwh>0]
            eligible=positive[positive.air.between(-15,45)]
            cold=eligible[eligible.air<5]
            f.append(dict(vehicle=bus,year=year,paired=len(g),driving=len(driving),positive=len(positive),
                missing_air=positive.air.isna().sum(),below_minus15=(positive.air< -15).sum(),above_45=(positive.air>45).sum(),
                eligible=len(eligible),cold=len(cold),below_minus5=(cold.air< -5).sum(),
                mean_cold_air=cold.air.mean(),mean_cold_km=cold.km.mean(),
                over_50=(eligible.kwh>50).sum(),over_50_first=((eligible.kwh>50)&eligible['first']).sum(),
                first=eligible['first'].sum(),continuous=eligible.continuous.sum()))
            # Compare exactly adjacent readings on identical triples with informative low and high mileage.
            r=g[g.km.between(0,30)].copy()
            km=r.set_index(['bus','h']).km
            for j in [-1,0,1]:
                r[str(j)]=km.reindex(pd.MultiIndex.from_arrays([r.bus,r.h+pd.Timedelta(hours=j)])).to_numpy()
            r=r.dropna(subset=['-1','0','1'])
            e=r.kwh.rank()
            for j in [-1,0,1]:
                lag.append(dict(vehicle=bus,year=year,n=len(r),distance_hour_minus_energy_hour=j,
                                rank_correlation=e.corr(r[str(j)].rank())))
            for start in [-15,-10,-5,0,5]:
                stop=start+5 if start<5 else 46
                b=eligible[eligible.air.between(start,stop,inclusive='left')]
                segment.append(dict(vehicle=bus,year=year,lower=start,upper_exclusive=stop,
                  n=len(b),days=b.day.nunique(),mean_kwh=b.kwh.mean(),mean_km=b.km.mean(),
                  mean_degC=b.air.mean(),q90=upper(b.kwh) if len(b) else np.nan))
    write(f,'flow')
    write(lag,'alignment')
    write(segment,'bands')
    d=d[d.valid & d.air.between(-15,5,inclusive='left')].copy()
    d['bin']=np.floor(d.air/5)*5
    tr=d[d.year==2020]
    te=d[d.year==2021]
    # The table is fixed. Reweight the test rates to the historical joint distribution.
    fit=pd.DataFrame(tables[0]).set_index('bus')
    out=[]
    for width in [5,2,1]:
        g=tr.assign(b=np.floor(tr.air/width)*width)
        h=te.assign(b=np.floor(te.air/width)*width).join(fit[['q_all','q_cold']],on='bus')
        units=['bus','b']
        counts=g.groupby(units).size().rename('training').to_frame()
        counts=counts.join(h.groupby(units).size().rename('testing'))
        for minimum in [1,30]:
            ok=counts[(counts.training>=minimum)&(counts.testing>=1)]
            a=h.join(ok,on=units,how='inner')
            wt=a.training/a.testing
            out.append(dict(bin_width_C=width,min_history=minimum,cells=len(ok),
                training_n=ok.training.sum(),test_n=len(a),ess=wt.sum()**2/(wt@wt),
                observed_all=(a.kwh>a.q_all).mean(),observed_cold=(a.kwh>a.q_cold).mean(),
                weighted_all=np.average(a.kwh>a.q_all,weights=wt),
                weighted_cold=np.average(a.kwh>a.q_cold,weights=wt)))
    write(out,'temperature_support')

def dose_strata(z):
    """Keep 2020 training fixed and assess cold severity bands in 2021."""
    for lo,hi in [(-15,-5),(-5,5),(-15,-10),(-10,-5),(-5,0),(0,5)]:
        evaluate(z,f'test_{lo}_to_lt_{hi}',condition=(z.year==2020)|z.air.between(lo,hi,inclusive='left'))
    evaluate(z,'weekday_daytime',condition=(z.day.dt.weekday<5)&z.hour.between(7,21))
    evaluate(z,'second_half_2020',condition=(z.h>=pd.Timestamp('2020-07-01')))
    evaluate(z,'adjacent_hours',condition=(z.prior_h==1)&(z.step.abs()<=.05+1e-8))
    # A same-hour sample with neighboring distance and energy signals on both sides.
    ok=z.valid & z.continuous & z.groupby('bus').continuous.shift(-1,fill_value=False)
    evaluate(z,'interior_hours',condition=ok)
    # Sensitivity retaining all near-zero energy records during qualifying driving hours.
    evaluate(z.assign(valid=z.km.between(3,30)),'signed_kwh')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--raw',type=Path)
    arg=a.parse_args()
    if arg.raw:
        z=read(arg.raw.resolve())
    else:
        z=pd.read_csv(P/'hours.csv',parse_dates=['day','h'])
    assert len(z)==29829 and not z.duplicated(['bus','h']).any()
    scores=[]
    tables=[]
    evaluate(z,'main')
    evaluate(z,'2019_history',year=2019)
    evaluate(z,'all_four',buses=ALL)
    evaluate(z,'distance',by_distance=True)
    evaluate(z,'distance_8_13',condition=z.km.between(8,13))
    evaluate(z,'no_first',condition=~z['first'])
    evaluate(z,'continuous',condition=z.continuous)
    for k in range(4):evaluate(z,'utc_minus_'+str(k),air='air'+str(k))
    z['perkm']=z.kwh/z.km.where(z.km>0)
    evaluate(z,'kwh_per_km',target='perkm')
    diagnostics(z)
    dose_strata(z)
    write(pd.concat(tables,ignore_index=True),'thresholds')
    write(scores,'scores')
    view=pd.DataFrame(scores)
    print(view[(view.vehicle=='all')|(view.analysis=='main')][['analysis','vehicle','n','days','weeks','all_q','cold_q','all_events','cold_events','all_rate','cold_rate','all_excess','cold_excess','all_loss','cold_loss','delta_loss_lo','delta_loss_hi']].round(5).to_string(index=False))
