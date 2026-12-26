"""Read the released monthly n, T, U, H. Recreate decisions with a single field.
Use --check-source to test against individual intervals with the original input available.
Default uses only the Python standard library. Run after report_analysis.py.
"""
from pathlib import Path
from fractions import Fraction as F
import csv,sys,argparse
from collections import defaultdict
base=Path(__file__).resolve().parent
ap=argparse.ArgumentParser()
ap.add_argument('--s1-root',type=Path,default=base.parent)
ap.add_argument('--check-source',action='store_true')
args=ap.parse_args()
root=args.s1_root.resolve()
def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def write(file,rows):
    with open(base/file,'w',encoding='utf-8',newline='') as f:
        out=csv.DictWriter(f,fieldnames=rows[0]);out.writeheader()
        for row in rows: out.writerow({k:float(v) if type(v)==F else v for k,v in row.items()})
months=defaultdict(lambda:defaultdict(dict))
for r in read(root/'results/report_totals.csv'):
    months[r['city'],r['bus']][r['mo']][r['rule']]=r
raw={}
if args.check_source:
    sys.path.insert(0,str(root/'code'))
    from replay import eligible
    import numpy as np
    for city,bus,qa,qc,train,later in eligible():
        cold=later[later.air<5]
        for date,d in cold.groupby(cold.h.dt.strftime('%Y-%m')):
            y=d.y.to_numpy()
            for q,key in [(qa,'qa'),(qc,'qc')]:
                rr=months[city,str(bus)][date][key]
                assert np.isclose(q,float(rr['allowance']),rtol=0,atol=1e-9)
                assert abs(float(rr['t'])-y.sum())<1e-6 and int(rr['n'])==len(d)
                assert int((y>q+1e-10).sum())==int(rr['h'])
                assert abs(float(rr['u'])-np.maximum(0,y-q).sum())<1e-7
            if qa!=qc:
                raw[city,str(bus),date]=np.clip((y-min(qa,qc))/abs(qa-qc),0,1).sum()
    print('Direct source check, distinct pairs:',len(raw))
lookup={(r['city'],r['bus'],r['month'],int(r['ratio'])):r for r in read(base/'report/report_decisions.csv')}
results=[]; logs=[]
eps=F(1,10**10)
steps=[F(1),F(1,10),F(1,100),F(1,1000),F(0)]
for (city,bus),data in sorted(months.items()):
    hist=[]; N=0; pair=None
    for date,rr in sorted(data.items()):
        A,C=F(rr['qa']['allowance']),F(rr['qc']['allowance'])
        if pair is None: pair=(A,C)
        assert pair==(A,C)
        a,b=sorted((A,C)); width=b-a
        if not width: continue
        n=int(rr['qa']['n'])
        z=abs(F(rr['qa']['u'])-F(rr['qc']['u']))/width
        assert -eps<=z<=n+F(1,10**7)
        if args.check_source: assert abs(raw.pop((city,bus,date))-float(z))<1e-7
        logs.append(dict(city=city,bus=bus,month=date,n=n,qa=A,qc=C,equivalent_count=z))
        if N:
            for ratio in [1,3,4,9,19]:
                d=lookup[city,bus,date,ratio]
                target=F(N,ratio+1)
                def choose(x):
                    gap=(x-target)*width/N
                    return b if gap>eps else a if gap< -eps else A
                exact=choose(sum(hist))
                assert N==int(d['prior_n']) and exact==F(d['interval'])
                for step in steps:
                    # Nearest multiple per monthly report, halves rounded upward.
                    zz=sum((v/step+F(1,2))//1*step for v in hist) if step else sum(hist)
                    err=step*len(hist)/2
                    stable=choose(zz-err)==choose(zz+err)
                    wrong=choose(zz)!=exact
                    assert not (stable and wrong)
                    results.append(dict(city=city,bus=bus,month=date,ratio=ratio,step=step,prior_n=N,
                        past=sum(hist),rounded=zz,radius=err,threshold=target,exact=exact,estimated=choose(zz),
                        needs_check=int(not stable),changed=int(wrong)))
        hist.append(z);N+=n
assert not raw and len(results)==185*25
summary=[]
for ratio in (1,3,4,9,19):
    for step in steps:
        sub=[r for r in results if r['ratio']==ratio and r['step']==step]
        summary.append(dict(ratio=ratio,step=step,decisions=len(sub),flagged=sum(r['needs_check'] for r in sub),
                         changed=sum(r['changed'] for r in sub),missed=sum(r['changed']*(1-r['needs_check']) for r in sub)))
write('precision_details.csv',results);write('precision_summary.csv',summary);write('monthly_field.csv',logs)
for r in summary:
    if r['ratio']==9:print(r)
print('All checks passed',len(logs),len(results))