"""Observed cold versus all operation, fixed candidates at alternative penalties and sensor channels."""
from replay import OUT, eligible, play, summarize, sources
from primary import hamburg
from pathlib import Path
import numpy as np, pandas as pd, os

def main():
    panel=list(eligible())
    rows=[]
    def record(case,cells):
        cells=pd.DataFrame(cells)
        if cells.empty:return
        for site,d in cells.groupby('city'):
            rows.append(dict(city=site,case=case,**summarize(d)))
    for tau in [.50,.75,.80,.85,.90,.95]:
        for every in [True,False]:
            record(('all_' if every else 'cold_')+str(int(100*tau)),[v for site,b,a,c,_,g in panel for v in play(site,b,a,c,g,'A',every=every,tau=tau)])
    for site,s in sources():
        if site not in ['Hamburg','Goettingen']:continue
        support={b for k,b,*_ in panel if k==site}
        d=s[(s.bus.isin(support))&s.y.notna()].copy()
        if site=='Hamburg':
            u=hamburg()[['bus','h','jump','rise']]
            d=d.merge(u,on=['h','bus'],validate='one_to_one')
            stable=d.y.between(0,12)&(d.jump<=.02+1e-12)&(d.rise<=.02+1e-12)
            seq=[('stable_both',d[stable],'y')]
        else:
            p=Path(os.environ.get("CROSS_RAW","raw"))/'central/omniplus_lines_202312091505.csv'
            u=pd.read_csv(p,parse_dates=['start_time']).rename(columns={'vehicle':'bus','start_time':'h'})
            d=d.merge(u[['bus','h','W_el','W_aux','distance']],on=['h','bus'],validate='one_to_many')
            assert not d.duplicated(['h','bus']).any()
            keep=d.y.between(0,20)&d.distance.between(10,15)&(d.W_el>0)&d.W_aux.between(0,30)
            seq=[(k+field,f,field) for k,f in [('full_',d),('screen_',d[keep])] for field in ['y','W_el','W_aux']]
        for case,z,field in seq:
            cells=[]
            for b,o in z.groupby('bus'):
                t=o[o.train]
                c=t[t.air<5]
                if len(c)<30:continue
                q=[np.quantile(v[field],.9,method='higher') for v in [t,c]]
                cells.extend(play(site,b,*q,o[~o.train].assign(y=o.loc[~o.train,field]),'A'))
            record(case,cells)
    df=pd.DataFrame(rows)
    df.to_csv(OUT/'replay_scope.csv',index=False,float_format='%.12g')
    print(df[df.case.str.endswith('90') | df.case.str.startswith(('full','screen','stable')) | ((df.city=='Hamburg')&df.case.str.startswith('cold'))][['city','case','buses','decisions','n','different','interval_wins','mean_wins','interval_loss','monthly_loss','A_loss','C_loss','gap_pct']].round(5).to_string(index=False))
if __name__=='__main__':main()
