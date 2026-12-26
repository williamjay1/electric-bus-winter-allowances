"""Stand-alone check with the Python standard library. Run from the archive root."""
import csv
from collections import defaultdict, Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'results'
def read(file):
    with (ROOT/file).open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))

def main():
    grouped=defaultdict(lambda:defaultdict(dict))
    for x in read('report_totals.csv'):
        p=(x['city'],x['bus'])
        d=grouped[p][x['mo']]
        assert x['rule'] not in d
        d[x['rule']]=x
    ref={(x['city'],x['bus'],x['month']):x for x in read('replay_cells.csv')}
    counts=Counter()
    for (city,bus),months in grouped.items():
        total,da,db=0,0.,0.
        for date,d in sorted(months.items()):
            # Choose using completed months alone.
            a='qc' if da< -1e-10*total else 'qa'
            b='qc' if db< -1e-10*total else 'qa'
            obs={};avg={}
            for key in ['qa','qc']:
                r=d[key]
                n=int(r['n'])
                v=float(r['t'])-n*float(r['allowance'])
                obs[key]=float(r['u'])-.1*v
                avg[key]=max(0.,v)-.1*v
            assert d['qa']['n']==d['qc']['n'] and d['qa']['t']==d['qc']['t']
            counts['cold']+=n
            counts['groups']+=1
            counts['hits']+=int(d['qc']['h'])
            if float(d['qc']['t'])<=n*float(d['qc']['allowance'])+1e-10:
                counts['hidden']+=int(d['qc']['h'])
            if total:
                target=ref.pop((city,bus,date))
                assert int(target['prior'])==total and int(target['n'])==n
                counts['decisions']+=1
                counts['next']+=n
                for field,k in [('interval',a),('monthly',b)]:
                    assert abs(obs[k]/n-float(target[field+'_loss']))<1e-9
                    assert int(d[k]['h'])==int(target[field+'_hits'])
                    assert abs(float(d[k]['allowance'])-float(target[field]))<1e-9
                    counts[field+'_hits']+=int(d[k]['h'])
                if abs(float(d[a]['allowance'])-float(d[b]['allowance']))>1e-10:
                    counts['different']+=1
                    counts['wins' if obs[b]-obs[a]>1e-10*n else 'losses' if obs[a]-obs[b]>1e-10*n else 'ties']+=1
            total+=n
            da+=obs['qc']-obs['qa'];db+=avg['qc']-avg['qa']
        counts['switches']+=int(abs(da)>1e-10*total and abs(db)>1e-10*total and da*db<0)
    assert not ref and len(grouped)==77
    assert counts==dict(cold=13341,groups=339,hits=1537,hidden=1300,switches=23,decisions=262,next=10098,
                        interval_hits=906,monthly_hits=1283,different=74,wins=55,losses=18,ties=1)
    print("Verified from monthly counters:",dict(counts))
if __name__=='__main__':main()
