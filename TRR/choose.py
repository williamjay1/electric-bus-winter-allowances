"""Reference implementation for one pair of allowances on filtered service.
Python standard library only. Input CSV columns:
series,month,A,C,y
One series must denote exactly one vehicle, meter, interval or trip definition,
temperature rule, unit and allowance version. Preselect relevant cold records.
Use the same precision as the meter. Never include a forecast or a missing value
as a zero. This calculator performs no weather, dispatch or safety assessment.
Default input is a synthetic example. Output gives a choice AFTER each observed
month. Use that choice only for subsequent service.
"""
from pathlib import Path
import argparse, csv
from fractions import Fraction as F
from collections import defaultdict
from datetime import datetime
import sys
def decide(a,c,n,amount,penalty):
    # amount = (b-a)*F in the manuscript. This avoids repeated division.
    width=abs(a-c)
    gap=(amount-width*n/(penalty+1))/n
    if abs(gap)<=F(1,10**10):return a
    return max(a,c) if gap>0 else min(a,c)
def rows(data,penalty):
    agg=defaultdict(lambda:[0,F(0)])
    pairs={}
    for row in data:
        series=row["series"].strip()
        month=datetime.strptime(row["month"],"%Y-%m").strftime("%Y-%m")
        A,C,y=map(F,[row['A'],row['C'],row['y']])
        if not series or pairs.setdefault(series,(A,C))!=(A,C):
            raise ValueError("Give each definition and pair a distinct series identifier.")
        a,b=sorted((A,C))
        x=agg[series,month]
        x[0]+=1
        x[1]+=min(max(y-a,0),b-a)
    history=defaultdict(lambda:[0,F(0)])
    for (series,month),(n,k) in sorted(agg.items()):
        A,C=pairs[series];w=abs(A-C)
        h=history[series];h[0]+=n;h[1]+=k
        yield [series,month,float(A),float(C),n,str(k/w) if w else '',h[0],
               str(h[1]/w) if w else '',float(decide(A,C,*h,penalty))]
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path,nargs='?',default=Path(__file__).with_name('synthetic_demo.csv'))
    ap.add_argument("--ratio",type=F,default=F(9),help="Positive cost of shortfall relative to unused allowance.")
    options=ap.parse_args()
    if options.ratio<=0:ap.error("Positive ratio required")
    out=csv.writer(sys.stdout,lineterminator='\n')
    out.writerow(['series','through','A','C','n','F_month','N','F_cumulative','next_allowance'])
    with options.input.open(encoding='utf-8-sig',newline='') as f:
        out.writerows(rows(csv.DictReader(f),options.ratio))