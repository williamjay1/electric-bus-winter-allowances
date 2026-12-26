"""Separate city level normalized calibration of monthly intensities. Do not mix with short horizon results."""
import re,zipfile,os,hashlib
import pandas as pd,numpy as np
from pathlib import Path
from hu_source import extract
P=Path(__file__).resolve().parents[1]
OUT=P/'results'
R=Path(os.environ.get('CROSS_RAW','raw'))
def hu():
    raw=R/'central'/'budapest.txt'
    if not raw.exists():raw=R/'central'/'Volanbusz_25660_36441_attachment9_20261224.webpdf.txt'
    _,_,data=extract(raw.read_bytes())
    air={}
    for tag in ['202306','202411']:
        raw=(R/'central'/f'JMA_Budapest_12843_{tag}.html').read_text(encoding='utf-8',errors='ignore')
        assert 'BUDAPEST/PESTSZENTLORINC' in raw
        for line in re.findall(r'<tr\b[^>]*>(.*?)</tr>',raw,flags=re.I|re.S):
            fields=' '.join(re.sub('<[^>]*>',' ',line).split()).split()
            if fields and re.fullmatch('202[1-4]-[01][0-9]',fields[0]):
                key=int(fields[0].replace('-',''))
                val=float(fields[1])
                assert key not in air or air[key]==val
                air[key]=val
    rows=[dict(bus=i,m=t,y=a/100,km=b/10,temp=air[t]) for (i,t),(a,b) in data.items()]
    df=pd.DataFrame(rows)
    assert len(df)==1120
    return df[(df.km>0)&(df.y>0)].copy()
def pl():
    path=R/'poland'/'busfleet_all_tables_csv_anonymized.zip'
    assert hashlib.md5(path.read_bytes()).hexdigest()=='f11e419cf476ac1693fd79c62a6c9542'
    z=zipfile.ZipFile(path)
    def get(n):return pd.read_csv(z.open(next(i for i in z.namelist() if '/'+n+'_' in i)))
    d=get('01')
    e=get('02')
    d=d[d.bus_id.isin(e.bus_id)].copy()
    d['month_start']=d.date.str[:7]+'-01'
    keys=['bus_id','month_start']
    sums=d.groupby(keys).mileage_km.agg(km='sum',active=lambda v:(v>0).sum()).reset_index()
    u=e.merge(sums,how='left',on=keys,validate='1:1')
    u=u[(u.km>=100)&(u.active>=2)].copy()
    t=get('20').query("technology=='BEV'")
    a=u.merge(t,on=keys,validate='1:1')
    a['y']=(a.electricity_kwh+a.heating_kwh)/a.km
    a['elec']=a.electricity_kwh/a.km
    assert len(a)==len(u)==len(t)==664
    assert np.allclose(a.y,a.ei_kwh_per_km) and np.allclose(a.km,a.monthly_km)
    a['m']=a.month_start.str[:7].str.replace('-','').astype(int)
    # The source article reports incomplete distance logging in August 2025.
    a=a[a.m!=202508].copy()
    assert len(a)==637
    return a.rename(columns={'bus_id':'bus','mean_temp_c':'temp'})
def panel(df,site,cut,case):
    df=df.copy()
    if case=='electric':df['y']=df.elec
    df['cold']=df.temp<5 if case!='winter' else (df.m%100).isin([1,2,12])
    baseline=df[df.m<cut].groupby('bus').y.median()
    te=df[(df.m>=cut)&df.cold&df.bus.isin(baseline.index)].copy()
    tr=df[(df.m<cut)&df.bus.isin(te.bus)].copy()
    assert baseline.min()>0 and tr.cold.sum()>=30 and not df.duplicated(['m','bus']).any()
    assert (tr.groupby('bus').size()>=6).all()
    tr['ratio']=tr.y/tr.bus.map(baseline)
    r=dict(site=site,case=case,vehicles=te.bus.nunique(),history=len(tr),history_cold=tr.cold.sum(),history_months=tr[tr.cold].m.nunique(),test=len(te),months=te.m.nunique())
    for name,pool in [('A',tr),('C',tr[tr.cold])]:
        ratio=np.quantile(pool.ratio,.9,method='higher')
        r[name+'_multiplier']=ratio
        q=te.bus.map(baseline)*ratio
        b=te.y-q
        te[name+'_loss']=b.clip(lower=0)-.1*b
        te[name+'_hit']=(b.round(10)>0).astype(int)
        te[name+'_q']=q
        r[name+'_loss']=te[name+'_loss'].mean()
        r[name+'_hit']=te[name+'_hit'].sum()
        r[name+'_q']=q.mean()
    te['delta']=te.C_loss-te.A_loss
    r['change']=te.delta.mean()
    r['reduction_pct']=-100*r['change']/r['A_loss']
    a=te.groupby('bus').delta.mean()
    r['lower']=(a< -1e-10).sum()
    r['higher']=(a>1e-10).sum()
    g=te.groupby('m').agg(n=('y','size'),temperature=('temp','mean'),delta=('delta','mean'),all_hits=('A_hit','sum'),cold_hits=('C_hit','sum')).reset_index()
    g['omitted_delta']=(te.delta.sum()-g.delta*g.n)/(len(te)-g.n)
    g['case']=case;g['site']=site
    return r,g
def main():
    a,b=pl(),hu()
    rows=[];months=[]
    for site,df,cut in [('GZM',a,202501),('Budapest',b,202305)]:
        print(site,len(df),df.bus.nunique(),sorted(df.loc[df.temp<5,'m'].unique().tolist()))
        for s in (['main','winter','electric'] if site=='GZM' else ['main','winter']):
            r,g=panel(df,site,cut,s)
            rows.append(r); months.append(g)
    x=pd.DataFrame(rows)
    print(x.round(5).to_string(index=False))
    pd.concat(months).to_csv(OUT/'monthly_dates.csv',index=False,float_format='%.12g')
    x.to_csv(OUT/'monthly_city.csv',index=False,float_format='%.12g')
if __name__=='__main__':main()