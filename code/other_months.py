"""Aggregate matched energy and distance in the observed services of three cities.
Run from S1 with CROSS_RAW pointing to the three raw folders, or set S1_ROOT.
No calls to external services. Outputs go to MONTH_OUT or the script directory.
"""
from pathlib import Path
import hashlib, os
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
S = Path(os.environ.get("S1_ROOT", next((d for d in [HERE,*HERE.parents] if (d/"results/primary_bus.csv").exists()), Path.cwd())))
RAW = Path(os.environ.get("CROSS_RAW", S/"raw"))
OUT = Path(os.environ.get("MONTH_OUT", HERE))
OUT.mkdir(parents=True,exist_ok=True)
SPLIT = {"Goettingen":"2023-10","Zurich":"2022-01","Tampere":"2021-01"}
START = {"Goettingen":"2022-11","Zurich":"2019-04","Tampere":"2020-01"}
counts = {"Goettingen":15,"Zurich":2,"Tampere":3}
panel = pd.read_csv(S/"results/primary_bus.csv")
ids = {c:panel[(panel["case"]=="main")&(panel.city==c)].bus.to_list() for c in counts}
assert {c:len(set(ids[c])) for c in counts}==counts
K=["vehicle","month"]
def read(f,sha,**kwargs):
    if hashlib.sha256(f.read_bytes()).hexdigest()!=sha:
        raise ValueError(f"Unrecognised input {f.name}")
    return pd.read_csv(f,**kwargs)

def goettingen():
    p=RAW/"central"/"omniplus_lines_202312091505.csv"
    a=read(p,'4ec4653ce351658dc97582bf78bab86889d785e175bd4bc7dce75ab7f05a8d86',parse_dates=['start_time'])
    x=a[a.vehicle.isin(ids["Goettingen"])].sort_values(['vehicle','start_time']).rename(columns={"start_time":"h","W_el":"energy","duration_s":"sec","distance":"km","mean_temperature":"air"})
    x["end"]=x.h+pd.to_timedelta(x.sec,unit="s")
    x["bad_id"]=x.duplicated(["vehicle","h"],keep=False)
    assert x.bad_id.sum()==68 and (x.h.dt.month==x.end.dt.month).all()
    b=x[~x.bad_id]
    assert not (b.groupby("vehicle").end.shift()>b.h).any()
    x["match"]=x.energy.notna()&x.km.gt(0)&~x.bad_id
    x["main"]=x.match&x.sec.between(2400,3000)
    x["strict"]=x.main&x.km.between(10,15)&(x.energy>0)
    x["broad"]=x.match
    return x

def zurich():
    p=RAW/"zurich"/"metaData.csv"
    x=read(p,'7d80ba3c01a9b8875270b45b48f338272ac4731bde0634bfd037ac4b07c1e2d4').rename(columns={"busNumber":"vehicle"})
    x=x[x.vehicle.isin(ids["Zurich"])].sort_values(["vehicle","startTime_unix"])
    for k,j in [("startTime","h"),("endTime","end")]:
        x[j]=pd.to_datetime(x[k+"_unix"],unit="s",utc=True).dt.tz_convert("Europe/Zurich").dt.tz_localize(None)
    assert not (x.groupby("vehicle").endTime_unix.shift()>x.startTime_unix).any()
    x["km"]=x.drivenDistance/1000
    x["energy"]=x.energyConsumption/3.6e6
    x["air"]=x.temperature_ambient_mean-273.15
    x["sec"]=x.endTime_unix-x.startTime_unix
    x["bad_id"]=x.h.dt.month!=x.end.dt.month
    assert x.bad_id.sum()==10
    x["match"]=x.energy.notna()&x.km.gt(0)
    x["main"]=x.match&~x.bad_id
    x["strict"]=x.main
    # Assign missions to departure month, still never let a mission cross the evaluation boundary.
    x["broad"]=x.match&~((x.h<'2022-01-01')&(x.end>='2022-01-01'))
    ck=pd.read_csv(S/'results/zt_missions.csv')
    y=x.merge(ck,left_on="name",right_on="mission",validate="one_to_one",suffixes=("","_check"))
    assert len(y)==len(x)==1409 and (y.kWh-y.energy).abs().max()<0.00021
    assert (y.km_check-y.km).abs().max()<0.000091
    return x

def tampere():
    k=["busId","pvm","klo"]
    tables={r.variable:read(RAW/"nordic"/r.filename,r.sha256) for r in pd.read_csv(S/"nordic/manifest.csv").itertuples()}
    a=tables["distance"].merge(tables["energy"],on=k,how="outer",validate="one_to_one",indicator=True)
    a=a[a.busId.isin(ids["Tampere"])].copy()
    assert a.pvm.eq("1900-01-01").sum()==26
    x=a[a.pvm!="1900-01-01"].rename(columns={"busId":"vehicle","Summa":"energy","toteutunut":"km"}).copy()
    x["h"]=pd.to_datetime(x.pvm)+pd.to_timedelta(x.klo,unit="h")
    assert x.klo.between(0,23).all() and (x.klo%1==0).all()
    assert x.loc[x.km.notna(),"yksikko"].eq("km").all()
    x["sec"]=3600
    x["match"]=x._merge.eq("both")&x.km.notna()&x.energy.notna()
    x["bad_id"]=x.km.gt(30)
    assert x.bad_id.sum()==30 and x.loc[x.bad_id,'pvm'].str.startswith('2020-07').all()
    x["main"]=x.match&x.km.between(3,30)&x.energy.gt(0)
    x["strict"]=x.main
    x["broad"]=x.match&x.km.gt(0)&x.km.le(30)
    weather=pd.read_csv(S/"nordic/weather.csv",parse_dates=["utc"]).set_index("utc").air
    local=x.h.dt.tz_localize("Europe/Helsinki",ambiguous="NaT",nonexistent="NaT")
    x["air"]=local.dt.tz_convert("UTC").dt.tz_localize(None).map(weather)
    m=weather.index.tz_localize("UTC").tz_convert("Europe/Helsinki").strftime("%Y-%m")
    t=weather.groupby(m).agg(station_temp='mean',station_hours='count')
    t=t.loc["2019-01":"2021-02"]
    return x,t

def aggregate(x,city,rule,weather):
    x=x.copy()
    x["month"]=x.h.dt.strftime("%Y-%m")
    x["day"]=x.h.dt.normalize()
    x["unmatched_energy"]=x.energy.where(x.km.isna(),0)
    x["unmatched_km"]=x.km.where(x.energy.isna(),0)
    x["energy_only"]=x.energy.notna()&x.km.isna()
    x["km_only"]=x.km.notna()&x.energy.isna()
    a=x.groupby(K).agg(source_records=("h","size"),source_days=("day","nunique"),matched=("match","sum"),
         flagged=("bad_id","sum"),energy_only=("energy_only","sum"),km_only=("km_only","sum"),
         unmatched_energy=("unmatched_energy","sum"),unmatched_km=("unmatched_km","sum"))
    r=x[x[rule]].copy()
    r["negative"]=r.energy.lt(0)
    r["degree_seconds"]=r.sec*r.air
    r["known_sec"]=r.sec.where(r.air.notna(),0)
    b=r.groupby(K).agg(km=("km","sum"),energy=("energy","sum"),records=("h","size"),days=("day","nunique"),
        hours_s=("sec","sum"),temp_w=("degree_seconds","sum"),valid_s=("known_sec","sum"),negative=("negative","sum"),
        first_day=("day","min"),last_day=("day","max"))
    assert np.isclose(r.energy.sum(),b.energy.sum()) and np.isclose(r.km.sum(),b.km.sum())
    z=a.join(b,how="left").reset_index()
    z["temp"]=z.temp_w/z.valid_s
    z["site_temp"]=z.groupby("month").temp_w.transform("sum")/z.groupby("month").valid_s.transform("sum")
    if city=="Tampere":
        z=z.join(weather,on="month")
    z["weather_fraction"]=z.valid_s/z.hours_s
    z["hours"]=z.hours_s/3600
    z["kwh_per_km"]=z.energy/z.km
    z["city"]=city
    z["variant"]=rule
    z["is_history"]=(z.month>=START[city])&(z.month<SPLIT[city])
    z["is_test"]=z.month>=SPLIT[city]
    z["edge"]=z.month.isin([x.month.min(),x.month.max()])
    for k in ["days","records","negative"]:
        z[k]=z[k].fillna(0).astype(int)
    z["quality"]=z.km.ge(100)&z.days.ge(2)&z.energy.gt(0)
    return z.drop(columns=["temp_w","valid_s","hours_s"])

def write(out,filename):
    out.to_csv(OUT/(filename+".csv"),index=False,float_format="%.12g")

if __name__=="__main__":
    fi,t=tampere()
    data={"Goettingen":goettingen(),"Zurich":zurich(),"Tampere":fi}
    u=pd.concat([aggregate(data[c],c,v,t) for v in ("main","strict","broad") for c in data],ignore_index=True)
    head=["city","vehicle","month","km","energy","temp","days","records","site_temp","station_temp","is_history","is_test","quality"]
    u=u[head+[c for c in u if c not in head]]
    assert not u.duplicated(["city","vehicle","month","variant"]).any()
    write(u[u.variant=="main"],"other_months")
    write(u[u.variant!="main"],"other_variants")
    rows=[]
    for (city,variant),v in u.groupby(["city","variant"]):
        for air in ["temp","site_temp","station_temp","DJF"]:
            if air=="station_temp" and city!="Tampere":continue
            cold=v.month.str[-2:].isin(["12","01","02"]) if air=="DJF" else v[air].lt(5)
            a=v[v.quality&v.is_history]
            d=v[v.quality&v.is_test]
            b=v[v.quality&v.is_history&cold]
            e=v[v.quality&v.is_test&cold]
            rows.append(dict(city=city,variant=variant,air=air,history=len(a),history_vehicles=a.vehicle.nunique(),
              history_cold=len(b),history_cold_months=b.month.nunique(),history_cold_vehicles=b.vehicle.nunique(),
              evaluation=len(d),evaluation_vehicles=d.vehicle.nunique(),evaluation_cold=len(e),evaluation_cold_months=e.month.nunique(),
              evaluation_cold_vehicles=e.vehicle.nunique(),both_cold=len(set(b.vehicle)&set(e.vehicle))))
    support=pd.DataFrame(rows)
    write(support,"other_support")
    print(support[support.variant=="main"].to_string(index=False))
