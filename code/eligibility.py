"""Monthly support on the full fixed roster. No raw third party tables exported."""
from pathlib import Path
import numpy as np, pandas as pd, os, hashlib, zipfile
from monthly import pl,hu,OUT,R,P
from primary import sources
def wx():
    w=R/'monthly_weather'
    files=['monatswerte_KL_01691_18570101_20251231_hist.zip','ogd-nbcn_sma_m.csv']
    for fn,sha in zip(files,['3bfb578cdcbdeadb267e40923f4800f9433d5aea03e981ba3d9511e24bd3aa90','1686689adc30e61c200f497f70ec659229fb5dcc90e6c9021001f60ff7871d6c']):
        if hashlib.sha256((w/fn).read_bytes()).hexdigest()!=sha:print('Source version differs, verify the climate series for',fn)
    with zipfile.ZipFile(w/files[0]) as z:
        a=pd.read_csv(z.open(next(i for i in z.namelist() if i.startswith('produkt_'))),sep=';')
    b=pd.read_csv(w/files[1],sep=';')
    assert set(a.STATIONS_ID)=={1691} and set(b.station_abbr)=={'SMA'}
    return dict(Goettingen=pd.Series(a.MO_TT.to_numpy(),index=pd.to_datetime(a.MESS_DATUM_BEGINN,format='%Y%m%d').dt.strftime('%Y-%m')),
           Zurich=pd.Series(b.ths200m0.to_numpy(),index=pd.to_datetime(b.reference_timestamp,format='%d.%m.%Y %H:%M').dt.strftime('%Y-%m')))
def panels():
    air=wx()
    other=pd.read_csv(Path(os.environ['MONTH_OUT'])/'other_months.csv')
    for city,cut in [('Hamburg','2022-10'),('Goettingen','2023-10'),('Zurich','2022-01'),('Tampere','2021-01'),('GZM','2025-01'),('Budapest','2023-05')]:
        if city=='Hamburg':
            u=pd.read_csv(P/'datasets/hamburg_months.csv')
            u['y']=u.energy/u.km
        elif city in ['GZM','Budapest']:
            u=(pl() if city=='GZM' else hu()).rename(columns={'bus':'vehicle','active':'days'})
            if city=='GZM':u['y']=u.elec
            else:u['days']=np.nan
            u['month']=pd.to_datetime(u.m,format='%Y%m').dt.strftime('%Y-%m')
        else:
            u=other[(other.city==city)&(other.is_history|other.is_test)].copy()
            u['temp']=u.station_temp if city=='Tampere' else u.month.map(air[city])
            u['y']=u.energy/u.km
        assert not u.duplicated(['vehicle','month']).any() and u.temp.between(-40,50).all()
        assert u.groupby('month').temp.nunique().max()==1
        yield city,cut,u
def evaluate(city,cut,raw,case):
    raw=raw.copy()
    if city=='Hamburg' and case in ['strict','unfiltered']:
        raw['km']=raw['km_'+case];raw['days']=raw['days_'+case];raw['y']=raw['energy_'+case]/raw.km
    if city=='GZM' and case=='heating':raw['y']=(raw.electricity_kwh+raw.heating_kwh)/raw.km
    cold=raw.temp.lt(8 if case=='eight' else 5)
    if case=='winter':cold=raw.month.str[-2:].isin(['12','01','02'])
    raw['cold']=cold
    ok=(raw.y>0)&(raw.km>=(500 if case=='distance' else 100))
    if city!='Budapest':ok&=raw.days.ge(2)
    if case=='edges':
        if city=='Tampere':ok&=raw.month.ne('2021-02')
        if city=='Goettingen':ok&=raw.month.ne('2022-11')
        if city=='Hamburg':ok&=~raw.month.isin(['2021-09','2023-04'])
        if city=='Zurich':ok&=~raw.month.isin(['2019-04','2022-12'])
    u=raw[ok].copy()
    a=u[u.month<cut];e=u[(u.month>=cut)&u.cold]
    base=a.groupby('vehicle').y.agg(['median','size'])
    base=base.loc[base['size']>=6,'median']
    t=a[a.vehicle.isin(base.index)].copy()
    t['r']=t.y/t.vehicle.map(base)
    c=t[t.cold]
    test=e[e.vehicle.isin(base.index)].copy()
    own=test[test.vehicle.isin(c.vehicle)]
    support=len(c)>=30 and len(test)>0
    z=dict(city=city,case=case,roster=raw.vehicle.nunique(),records=len(u),observed=u.vehicle.nunique(),
      train=len(t),base=len(base),cold_rows=len(c),cold_dates=c.month.nunique(),cold_buses=c.vehicle.nunique(),
      candidate_buses=e.vehicle.nunique(),vehicles=test.vehicle.nunique(),test=len(test),dates=test.month.nunique(),own=own.vehicle.nunique(),
      eligible=test.vehicle.nunique() if support else 0,paired=own.vehicle.nunique() if support else 0,
      test_months=' '.join(sorted(test.month.unique())),cold_months=' '.join(sorted(c.month.unique())))
    if not support:return z
    test['med']=test.vehicle.map(base)
    for k,sub in [('A',t),('C',c)]:
        mult=np.quantile(sub.r,.9,method='higher')
        residual=test.y/test.med-mult
        test[k]=residual.clip(lower=0)-.1*residual
        z[k+'_multi']=mult;z[k+'_hit']=(residual.round(10)>0).sum()
        z[k+'_loss']=test[k].mean()
        z[k+'_natural']=(test[k]*test.med).mean()
    z['reduction']=100*(1-z['C_loss']/z['A_loss'])
    z['natural_reduction']=100*(1-z['C_natural']/z['A_natural'])
    dd=test.groupby('vehicle')[['A','C']].mean()
    z['better']=(dd.C-dd.A< -1e-10).sum()
    z['worse']=(dd.C-dd.A>1e-10).sum()
    return z
def main():
    rows=[];clim={};temps=[];join=[]
    for city,cut,u in panels():
        checks=['main','eight','winter','distance','edges']+(['strict','unfiltered'] if city=='Hamburg' else ['heating'] if city=='GZM' else [])
        for case in checks:rows.append(evaluate(city,cut,u,case))
        clim[city]=u.groupby('month').temp.mean()
    for city,df in sources():
        y=df.dropna(subset=['y']).copy()
        ids=y[y.train&(y.air<5)].groupby('bus').size()
        e=y[~y.train&(y.air<5)&y.bus.isin(ids[ids>=30].index)].copy()
        e['month']=e.h.dt.strftime('%Y-%m')
        e['station']=e.month.map(clim[city])
        assert e.station.notna().all()
        e['noncold']=e.station.ge(5)
        temps.append(dict(city=city,n=len(e),outside=e.noncold.sum(),months=e.month.nunique(),outside_months=e[e.noncold].month.nunique(),
          any_outside=e[e.noncold].bus.nunique(),all_outside=e.groupby('bus').noncold.all().sum()))
        for month,v in e.groupby('month'):
            join.append(dict(city=city,month=month,vehicles=v.bus.nunique(),n=len(v),station=v.station.iloc[0],outside=int(v.noncold.iloc[0])))
    r=pd.DataFrame(rows);out=pd.DataFrame(temps)
    assert r.query('case=="main"').roster.sum()==145 and out.n.sum()==13341
    for name,v in [('support',r),('visibility',out),('calendar',pd.DataFrame(join))]:
        v.to_csv(OUT/('eligibility_'+name+'.csv'),index=False,float_format='%.12g')
    print(r.query("case=='main'").round(5).to_string(index=False))
    print(r.groupby('case')[['vehicles','eligible','paired']].sum())
    print(out.to_string(index=False))
if __name__=='__main__':main()
