"""Hamburg grid sensitivity for the 55 continuous synthetic pairs at 9 to 1.

Run python -B TRR/grid_check.py after TRR/report_analysis.py from S1.
No original source files, credentials or network are needed. Requires S1
dependencies pandas, numpy and a parquet engine. All extremizers are synthetic.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from math import gcd
from pathlib import Path
import numpy as np
import pandas as pd

SCALE=10_000
MODES=("grid_strict","grid_equal","observed_values","same_support")


def require(ok,note):
    if not ok:
        raise ValueError(note)


def save(path,rows):
    with path.open("w",encoding="utf-8",newline="") as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def integer(x,scale):
    i=round(x*scale)
    require(abs(i/scale-x)<1e-8,"off grid")
    return int(i)


def clipped(xs,a,b):
    return sum(min(max(y-a,0),b-a) for y in xs)


def report(xs,a,b,ties):
    result=(len(xs),sum(xs),sum(x>a for x in xs),sum(x>b for x in xs))
    if ties:
        result+=(xs.count(a),xs.count(b))
    return result


def distribute(n,t,left,right):
    if n==0:
        require(t==0,"empty category")
        return []
    require(n*left<=t<=n*right,"bad interval sum")
    x,k=divmod(t,n)
    return [x]*(n-k)+[x+1]*k


def grid_extremes(xs,a,b,ties):
    """Integer extrema with each synthetic value inside this month's range."""
    lo,hi=min(xs),max(xs)
    fixed=[x for x in xs if ties and x in (a,b)]
    free=[x for x in xs if not ties or x not in (a,b)]
    l=sum(x<=a for x in free)
    m=sum(a<x<=b for x in free)
    u=sum(x>b for x in free)
    t=sum(free)
    low=(lo,min(a-int(ties),hi))
    mid=(max(lo,a+1),min(b-int(ties),hi))
    high=(max(lo,b+1),hi)
    v0=max(m*mid[0],t-l*low[1]-u*high[1])
    v1=min(m*mid[1],t-l*low[0]-u*high[0])
    require(v0<=v1,"empty middle range")
    ans=[]
    for v in (v0,v1):
        z=max(l*low[0],t-v-u*high[1])
        values=(fixed+distribute(l,z,*low)+distribute(m,v,*mid)
                +distribute(u,t-v-z,*high))
        ans.append(values)
    return ans


class Sums:
    """All possible sums of k draws with replacement on finite support.

    Bit i records whether i is attainable after subtracting the base sum.
    The upper category uses descending offsets to permit a single shift
    and intersection when matching the remaining total.
    """
    def __init__(self,xs,k,sign=1):
        self.sign=sign
        self.k=k
        self.base=(min(xs) if sign==1 else max(xs)) if k else 0
        self.fixed=k*self.base
        self.offsets=sorted(sign*(v-self.base) for v in set(xs)) if k else []
        self.levels=[1]
        for _ in range(k):
            bits=0
            prev=self.levels[-1]
            for w in self.offsets:
                bits|=prev<<w
            self.levels.append(bits)
        self.bits=self.levels[-1]

    def values(self,offset):
        out=[]
        for i in range(self.k-1,-1,-1):
            for v in self.offsets:
                if v<=offset and ((self.levels[i]>>(offset-v))&1):
                    offset-=v
                    out.append(self.base+self.sign*v)
                    break
            else:
                raise ValueError("unreachable sum")
        require(offset==0,"unallocated sum")
        return out


def support_extremes(xs,a,b,keep_all):
    """Exact extrema using only values seen in the corresponding month."""
    fixed=[x for x in xs if x in (a,b)]
    categories=([x for x in xs if x<a],[x for x in xs if a<x<b],[x for x in xs if x>b])
    spaces=[]
    for values,sign in zip(categories,(1,1,-1)):
        must=sorted(set(values)) if keep_all else []
        fixed.extend(must)
        spaces.append(Sums(values,len(values)-len(must),sign))
    lo,mid,hi=spaces
    # low_offset + middle_offset - high_offset = t
    t=sum(xs)-sum(fixed)-sum(s.fixed for s in spaces)
    out=[]
    for side in ("min","max"):
        mask=mid.bits
        while mask:
            i=(mask & -mask).bit_length()-1 if side=="min" else mask.bit_length()-1
            offset=t-i
            # Find low_offset - high_offset == offset.
            ll,hh=max(0,offset),max(0,-offset)
            matches=(lo.bits>>ll)&(hi.bits>>hh)
            if matches:
                j=(matches & -matches).bit_length()-1
                values=fixed+lo.values(j+ll)+mid.values(i)+hi.values(j+hh)
                out.append(values)
                break
            mask^=1<<i
        else:
            raise ValueError("observed month could not be reconstructed")
    return out


def score10(xs,q):
    # Ten times the total score at a shortfall weight of 0.9.
    return sum(9*max(y-q,0)+max(q-y,0) for y in xs)


def month_cases(xs,a,b):
    ref=report(xs,a,b,True)
    obs=clipped(xs,a,b)
    pairs={}
    for mode in MODES:
        ties=mode!="grid_strict"
        if mode.startswith("grid"):
            pair=grid_extremes(xs,a,b,ties)
        elif clipped(pairs["grid_equal"][0],a,b)==clipped(pairs["grid_equal"][1],a,b):
            # All feasible K coincide. The original histogram is a witness.
            pair=(xs,xs)
        else:
            pair=support_extremes(xs,a,b,mode=="same_support")
        for y in pair:
            require(report(y,a,b,ties)==report(xs,a,b,ties),"changed counters")
            require(min(xs)<=min(y)<=max(y)<=max(xs),"out of monthly range")
            if mode=="observed_values":
                require(set(y)<=set(xs),"value outside observed support")
            if mode=="same_support":
                require(set(y)==set(xs),"support changed")
            require(score10(y,b)-score10(y,a)==len(y)*(b-a)-10*clipped(y,a,b),
                    "direct score test failed")
        require(clipped(pair[0],a,b)<=obs<=clipped(pair[1],a,b),"truth out of bounds")
        if pairs:
            parent=pairs[MODES[MODES.index(mode)-1]]
            require(clipped(parent[0],a,b)<=clipped(pair[0],a,b)
                    and clipped(parent[1],a,b)>=clipped(pair[1],a,b),"unnested sets")
        pairs[mode]=pair
    return ref,pairs


def run(root,report_path,out):
    records=pd.read_csv(report_path)
    sample=records[(records.city=="Hamburg")&(records.ratio==9)&(records.witness==1)]
    require(len(sample)==55 and sample.bus.nunique()==20,"wrong sample")
    tables=[pd.read_parquet(root/"datasets"/f,columns=["bus","h","air","y"])
            for f in ("cohort.parquet","additional.parquet")]
    x=pd.concat(tables,ignore_index=True)
    x=x[x.bus.isin(sample.bus)&x.y.notna()].copy()
    require(not x.duplicated(["bus","h"]).any(),"duplicate bus and time")
    x["iy"]=np.rint(SCALE*x.y).astype(int)
    require((x.iy/SCALE-x.y).abs().max()<1e-10,"unexpected precision")
    x["month"]=x.h.dt.strftime("%Y-%m")
    x["history"]=x.h < "2022-10-01"
    src=pd.read_csv(root/"results"/"report_totals.csv")
    src=src[src.city=="Hamburg"].set_index(["bus","mo","rule"])
    levels,decisions,prototypes=[],[],[]
    for bus,block in sample.groupby("bus",sort=True):
        records=x[x.bus==bus]
        training=records[records.history]
        values=sorted(set(int(v) for v in training.iy))
        jumps=[y-x0 for x0,y in zip(values,values[1:])]
        step=gcd(*jumps)
        require(step==min(jumps) and all(v%step==0 for v in values),"unclear origin")
        scale=SCALE/step
        a,b=(integer(block[k].iat[0],scale) for k in ("a","b"))
        require(0<a<b,"thresholds")
        # These quantiles are checked rather than inferred from the witness labels.
        qA,qC=[integer(np.quantile(s.y,.90,method="higher"),scale)
               for s in (training,training[training.air<5])]
        require(sorted((qA,qC))==[a,b],"historical thresholds")
        prior=records[(~records.history)&(records.air<5)&(records.month<block.month.max())]
        require((prior.iy%step==0).all(),"new grid in prior months")
        levels.append(dict(bus=bus,training_n=len(training),training_unique=len(values),
                           step=step/SCALE,qa=qA/scale,qc=qC/scale,gap_steps=b-a,
                           prior_n=len(prior),decisions=len(block)))
        earlier={}
        for month,g in prior.groupby("month"):
            xs=[int(v)//step for v in g.iy]
            for tag,q in (("qa",qA),("qc",qC)):
                r=src.loc[bus,month,tag]
                require(len(xs)==int(r["n"]) and integer(r.t,scale)==sum(xs),"total mismatch")
                require(sum(v>q for v in xs)==int(r.h) and integer(r.allowance,scale)==q,
                        "hit counts or threshold mismatch")
                require(sum(max(v-q,0) for v in xs)==integer(r.u,scale),"excess mismatch")
            ref,pairs=month_cases(xs,a,b)
            earlier[month]=(ref,pairs,clipped(xs,a,b))
            for mode,pair in pairs.items():
                for label,vs in zip(("min","max"),pair):
                    # Histograms use integer grid indices to avoid rounding.
                    freq=" ".join(f"{v}x{n}" for v,n in sorted(Counter(vs).items()))
                    prototypes.append(dict(kind="synthetic extrema",bus=bus,month=month,
                         mode=mode,side=label,step=step/SCALE,a_index=a,b_index=b,
                         n=ref[0],total_index=ref[1],h_low=ref[2],h_high=ref[3],
                         observed_equal_low=ref[4],observed_equal_high=ref[5],
                         min_observed_index=min(xs),max_observed_index=max(xs),
                         k_index=clipped(vs,a,b),index_x_frequency=freq))
        for row in block.itertuples(index=False):
            prev=[item for date,item in earlier.items() if date<row.month]
            n=sum(ref[0] for ref,_,_ in prev)
            require(n==row.prior_n and len(prev)==row.prior_months,"changed history")
            k=sum(k0 for _,_,k0 in prev)
            require(k==integer(row.clipped_total,scale),"changed observed contrast")
            target=n*(b-a)
            for mode in MODES:
                low,high=[sum(clipped(pair[mode][i],a,b) for _,pair,_ in prev)
                          for i in (0,1)]
                require(low<=k<=high,"observed total outside constructed bounds")
                status=("opposite" if 10*low<target<10*high else "unique_K" if low==high
                        else "boundary" if target in (10*low,10*high) else "fixed_rank")
                for i,bound in enumerate((low,high)):
                    direct=sum(score10(pair[mode][i],b)-score10(pair[mode][i],a)
                               for _,pair,_ in prev)
                    require(direct==target-10*bound,"decision score mismatch")
                    if direct:
                        require(abs(direct)/(10*n*scale)>1e-10,"numerical near tie")
                decisions.append(dict(city="Hamburg",bus=bus,month=row.month,mode=mode,
                       step=step/SCALE,a=a/scale,b=b/scale,gap_steps=b-a,prior_n=n,
                       prior_months=len(prev),actual_k=k/scale,minimum_k=low/scale,
                       maximum_k=high/scale,cutoff=target/(10*scale),status=status,
                       min_loss_change=(target-10*high)/(10*n*scale),
                       max_loss_change=(target-10*low)/(10*n*scale),
                       original_disagreement=row.disagree,original_outcome=row.outcome))
    summary=[]
    for mode in MODES:
        r=[d for d in decisions if d["mode"]==mode]
        for q in ("ALL",*sorted({d["step"] for d in r})):
            cells=[d for d in r if q=="ALL" or d["step"]==q]
            labels=Counter(d["status"] for d in cells)
            both=[v for v in cells if v["status"]=="opposite"]
            summary.append(dict(mode=mode,step=q,decisions=len(cells),
                         buses=len({d["bus"] for d in cells}),opposite=len(both),
                         opposite_buses=len({d["bus"] for d in both}),unique_K=labels["unique_K"],
                         fixed_rank=labels["fixed_rank"],boundary=labels["boundary"],
                         opposite_mean_diffs=sum(d["original_disagreement"] for d in both)))
    out.mkdir(exist_ok=True,parents=True)
    for name,rows in (("summary",summary),("decisions",decisions),("steps",levels),
                      ("examples",prototypes)):
        save(out/("grid_"+name+".csv"),rows)
    print(pd.DataFrame(summary).to_string(index=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    home=Path(__file__).resolve().parent
    p.add_argument("--s1-root",type=Path,default=home.parent)
    p.add_argument("--decisions",type=Path,default=home/"report"/"report_decisions.csv")
    p.add_argument("--output",type=Path,default=home)
    opt=p.parse_args()
    run(opt.s1_root,opt.decisions,opt.output)

