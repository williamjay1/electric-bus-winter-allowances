"""Chronological comparison of fixed allowances using only monthly counters.

Place this file in S1/TRR/ and run python -B TRR/report_analysis.py from S1,
or pass --s1-root and --output. Standard library only, Python >= 3.10.
Input checks fail loudly. The synthetic examples are information tests only.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction as F
from pathlib import Path

TOL = F(1, 10**10)  # loss per observation and strict hit tolerance in S1
STEP = F(1, 10000)  # numerical margin in illustrative synthetic values only
RATIOS = (1, 3, 4, 9, 19)
CITIES = ("Hamburg", "Goettingen", "Zurich", "Tampere")
UNITS = {c: ("SOC points" if c in CITIES[:2] else "kWh") for c in CITIES}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def near(x, y, msg, tol=F(1, 10**8)):
    require(abs(x - F(y)) <= tol, f"{msg}: {float(x)} vs {y}")


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def save(path, rows):
    def printable(x):
        return format(float(x), ".16g") if isinstance(x, F) else x
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: printable(x) for k, x in row.items()})


def positive(x):
    return max(F(0), x)


def pinball(r, weight):
    # weight is the cost share on unused allowance, 1 - tau.
    return positive(r) - weight*r


def get_groups(raw):
    groups = defaultdict(dict)
    for r in raw:
        key = (r["city"], r["bus"], r["mo"])
        datetime.strptime(key[2], "%Y-%m")
        require(r["city"] in CITIES and r["rule"] in ("qa", "qc"), key)
        require(r["rule"] not in groups[key], f"duplicate row {key}")
        groups[key][r["rule"]] = dict(q=F(r["allowance"]), n=int(r["n"]),
                                      t=F(r["t"]), u=F(r["u"]), h=int(r["h"]))
    bybus = defaultdict(list)
    for (city, bus, month), pair in sorted(groups.items()):
        x, y = pair["qa"], pair["qc"]
        require(x["n"] == y["n"] > 0 and x["t"] == y["t"], "bad shared totals")
        require(min(x["u"], y["u"]) >= 0, "negative excess")
        lo, hi = sorted((x, y), key=lambda e: e["q"])
        n, t, a, b = lo["n"], lo["t"], lo["q"], hi["q"]
        h1, h2 = lo["h"], hi["h"]
        d = b - a
        require(0 <= h2 <= h1 <= n and a > 0, "invalid candidates or counts")
        k = lo["u"]-hi["u"]
        if not d:
            require(h1 == h2 and k == 0, "inconsistent duplicate thresholds")
        else:
            require(d > 2*STEP, "candidates too close for example construction")
        # A report hit uses r>1e-10. A non-hit can add at most TOL.
        require(d*h2 - F(1,10**9) <= k <= d*h1+n*TOL+F(1,10**9),
                "reported excess violates count bounds")
        # If no high hit, K >= T-na-n*tol. If all exceed a, K <= T-na.
        # The correction is per observation. Never use a later group.
        lower = max(d*h2, t-n*a-n*TOL if h2 == 0 else d*h2)
        upper = min(d*h1+(n-h1)*TOL, t-n*a if h1 == n else n*d)
        require(lower-F(1,10**9) <= k <= upper+F(1,10**9),
                f"sum bounds inconsistent for {city} {bus} {month}")
        rec = dict(city=city, bus=bus, month=month, n=n, t=t, qa=x["q"], qc=y["q"],
                   a=a, b=b, h1=h1, h2=h2, k=k, ua=lo["u"], ub=hi["u"],
                   lower=lower, upper=upper, km=positive(t-n*a)-positive(t-n*b))
        bybus[city,bus].append(rec)
    for series in bybus.values():
        require(len({(v['qa'],v['qc']) for v in series}) == 1, "allowances changed")
    return bybus


def witness(g):
    """Two *synthetic* sets of records with equal n, T and two strict hit counts.

    Each uses at most three distinct scalar values. Hold the lower and upper
    category counts fixed. Vary the middle sum subject to the given total.
    This constructs counterexamples, not estimates of hidden bus trajectories.
    """
    a,b,u = g["a"],g["b"],g["h2"]
    l,m = g["n"]-g["h1"],g["h1"]-u
    t = g["t"]
    # For transparent, strictly positive, finite examples only. These are
    # not support assumptions on the observations or on either certificate.
    l0,l1 = l*a/3, l*a
    m0,m1 = m*(a+STEP), m*b
    u0,u1 = u*(b+STEP), u*3*b/2
    lower, upper = max(m0,t-l1-u1), min(m1,t-l0-u0)
    if lower > upper:
        return None
    ans = []
    for side, mid in (("min",lower), ("max",upper)):
        # Split the residual between the other two categories proportionally
        # to their available ranges. Define a zero multiplier if both empty.
        width = (l1-l0)+(u1-u0)
        alpha = (t-mid-l0-u0)/width if width else F(0)
        require(0 <= alpha <= 1, "synthetic history infeasible")
        low = l0+alpha*(l1-l0)
        high = t-mid-low
        pairs = [(count, mass/count if count else F(0))
                 for count,mass in ((l,low),(m,mid),(u,high))]
        require(sum(n*y for n,y in pairs)==t, "synthetic report changed total")
        require(all(a/3 <= y <= 3*b/2 for n,y in pairs if n), "example support")
        for q, h in ((a,g['h1']), (b,g['h2'])):
            for eps in (0,TOL):
                require(sum(n for n,y in pairs if y>q+eps)==h, "changed exceedances")
        k = sum(n*min(b-a,positive(y-a)) for n,y in pairs)
        require(k == mid-m*a+u*(b-a), "example mismatch")
        row = dict(city=g["city"], bus=g["bus"], month=g["month"], side=side,
                   n=l+m+u, total_exact=str(t), a_exact=str(a), b_exact=str(b),
                   h_low=m+u, h_high=u, k_exact=str(k))
        for name,(count,val) in zip(("low","middle","high"), pairs):
            row[name+"_n"] = count
            row[name+"_value_exact"] = str(val) if count else ""
        ans.append((k,row))
    return ans


def compare(k, break_even, n, a,b,qa):
    if k > break_even + n*TOL:
        return b
    if k < break_even - n*TOL:
        return a
    return qa


def strict_choice(low,high,cut,n):
    if high < cut-n*TOL:
        return "small"
    if low > cut+n*TOL:
        return "large"
    return "undecided"


def replay(bybus):
    decisions, examples, records = [], {}, []
    for (site,bus), seq in bybus.items():
        a,b,qa,qc = [seq[0][name] for name in ("a","b","qa","qc")]
        d = b-a
        history = []
        for g in seq:
            if history:
                n = sum(p['n'] for p in history)
                h1,h2 = [sum(p[j] for p in history) for j in ('h1','h2')]
                # Only earlier monthly records are available at selection.
                k,km = [sum(p[j] for p in history) for j in ('k','km')]
                prior_t = sum(p['t'] for p in history)
                lc, uc = d*h2, d*h1+(n-h1)*TOL
                ls, us = [sum(p[j] for p in history) for j in ('lower','upper')]
                for ratio in RATIOS:
                    w = F(1,ratio+1)
                    cut = n*w*d
                    flag = strict_choice(lc,uc,cut,n) if d else "same"
                    flag_t = strict_choice(ls,us,cut,n) if d else "same"
                    edge = int(bool(d) and n in (h1*(ratio+1), h2*(ratio+1)))
                    if d:
                        # Verify that the exact integer test and the tolerance
                        # protected test agree for the released inputs.
                        plain = ("small" if h1*(ratio+1)<n else
                                 "large" if h2*(ratio+1)>n else "undecided")
                        require(plain==flag, "too close to count boundary")
                    I = compare(k,cut,n,a,b,qa)
                    M = compare(km,cut,n,a,b,qa)
                    # Explicitly reconstruct the historical ranking from two
                    # candidate scores independently of the clipped-sum test.
                    du = sum(p['ub']-w*(p['t']-p['n']*b)
                             -p['ua']+w*(p['t']-p['n']*a) for p in history)
                    dm = sum(pinball(p['t']-p['n']*b,w)
                             -pinball(p['t']-p['n']*a,w) for p in history)
                    require(du==cut-k and dm==cut-km, "cumulative loss mismatch")
                    for f in (flag,flag_t):
                        if f in ("small","large"):
                            require((a if f=="small" else b)==I, "bad certification")
                    # Diagnostics for information loss. Use no U in the
                    # construction, only the counts, T and the two thresholds.
                    flip=0
                    kmin=kmax=""
                    if flag == "undecided":
                        pairs = [witness(p) for p in history]
                        if all(pair is not None for pair in pairs):
                            kmin,kmax = [sum(pair[i][0] for pair in pairs) for i in (0,1)]
                            if kmin < cut-n*TOL and kmax > cut+n*TOL:
                                require(flag_t=="undecided" and not edge, "false witness")
                                flip=1
                                for pair in pairs:
                                    for key,row in pair:
                                        examples[site,bus,row['month'],row['side']]=row
                    # Evaluate on the same subsequent records for both choices.
                    def score(choice):
                        u = g["ua"] if choice == a else g["ub"]
                        return (u-w*(g["t"]-g["n"]*choice))/g["n"]
                    i,m = score(I),score(M)
                    A,C = score(qa),score(qc)
                    choice_diff = int(M!=I)
                    result = ("same" if not choice_diff else "win" if m-i>TOL else
                              "loss" if i-m>TOL else "tie")
                    # Carry a single clipped total to disambiguate unresolved
                    # past scores. It must be saved from the initial month.
                    compact = a if flag in ("same","small") else b if flag=="large" else compare(k,cut,n,a,b,qa)
                    require(compact==I, "compact path disagrees")
                    row = dict(city=site,bus=bus,month=g["month"],ratio=ratio,
                               prior_n=n,prior_months=len(history),prior_total=prior_t,
                               qa=qa,qc=qc,a=a,b=b,h_low=h1,h_high=h2,
                               count_rule=flag,boundary=edge,sum_rule=flag_t,
                               witness=flip,witness_min=kmin,witness_max=kmax,
                               clipped_total=k,break_even=cut,mean_clipped_total=km,
                               count_min=lc,count_max=uc,sum_min=ls,sum_max=us,
                               past_tie=int(bool(d) and abs(du)<=n*TOL),
                               interval=I,monthly=M,disagree=choice_diff,n=g["n"],
                               interval_loss=i,monthly_loss=m,A_loss=A,C_loss=C,
                               gap=m-i,outcome=result,unit=UNITS[site])
                    decisions.append(row)
            history.append(g)
            records.append(dict(city=site,bus=bus,month=g["month"],n=g["n"],
                                qa=qa,qc=qc,clipped_total=g["k"],unit=UNITS[site]))
    return decisions, [examples[k] for k in sorted(examples)], records


def summarize(rows,city,ratio):
    counts=Counter(r["count_rule"] for r in rows)
    status=Counter(r["outcome"] for r in rows)
    decision_n=len(rows)
    distinct=decision_n-counts['same']
    cert=counts['small']+counts['large']
    undecided=[r for r in rows if r['count_rule']=='undecided']
    indeterminate=[r for r in undecided if r["witness"]]
    require(len(undecided)+cert==distinct, "wrong partition")
    def buses(sub):
        return len({(r['city'],r['bus']) for r in sub})
    def diff(sub):
        return sum(r["disagree"] for r in sub)
    def score(sub,key):
        return sum(r[key]*r['n'] for r in sub)/sum(r['n'] for r in sub)
    i=m=p=""
    if city!="ALL":
        i=score(rows,'interval_loss')
        m=score(rows,'monthly_loss')
        p=100*(m-i)/m
    out=dict(city=city,ratio=ratio,tau=1-F(1,ratio+1),
             buses=buses(rows),n_decisions=decision_n,records=sum(r["n"] for r in rows),
             same=counts['same'],distinct=distinct,certified=cert,
             cert_small=counts['small'],cert_large=counts['large'],
             undecided=len(undecided),boundary=sum(r["boundary"] for r in undecided),
             sum_cert=sum(r["sum_rule"]!="undecided" for r in undecided),
             witness=len(indeterminate),witness_buses=buses(indeterminate),
             mean_diffs=diff(rows),undecided_diffs=diff(undecided),
             witness_diffs=diff(indeterminate),later_wins=status["win"],
             later_losses=status["loss"],later_ties=status["tie"],
             interval_loss=i,monthly_loss=m,reduction_pct=p,unit=UNITS.get(city,""),
             past_ties=sum(r["past_tie"] for r in rows),
             mean_select_small=sum(r["a"]!=r["b"] and r["monthly"]==r["a"] for r in rows),
             strict_cert_pct=100*F(cert,distinct) if distinct else "")
    for name,sub in (("undecided",undecided),("witness",indeterminate)):
        for cat in ("win","loss","tie"):
            out[f"{name}_{cat}"]=sum(r['outcome']==cat for r in sub)
    return out


def checks(results,bybus,decisions,summary,examples):
    """Match the original individual 9:1 choices and all five city comparisons."""
    require(len(bybus)==77 and sum(map(len,bybus.values()))==339, "group coverage")
    require(sum(p["n"] for seq in bybus.values() for p in seq)==13341, "cold records")
    key=lambda r:(r["city"],r["bus"],r["month"])
    baseline=load(results/"replay_cells.csv")
    lookup={key(r):r for r in baseline}
    require(len(lookup)==len(baseline)==262,"reference keys")
    max_error=F(0)
    for r in decisions:
        if r["ratio"]!=9:
            continue
        base=lookup.pop(key(r))
        require(r["prior_n"]==int(base["prior"]),"changed historical count")
        for fld in ("qa","qc","prior_months","interval","monthly","disagree","n",
                    "interval_loss","monthly_loss","A_loss","C_loss","gap"):
            near(r[fld],base[fld],fld)
            max_error=max(max_error,abs(r[fld]-F(base[fld])))
        for field,clip in (("earlier_interval","clipped_total"),("earlier_mean","mean_clipped_total")):
            sign=1 if r['qc']>=r['qa'] else -1
            near(sign*(r['break_even']-r[clip])/r["prior_n"],base[field],field)
    require(not lookup, "missing reference choices")
    scope=load(results/"replay_scope.csv")
    for s in summary:
        if s['city']=="ALL":
            continue
        case="cold_"+str(int(100*s['tau']))
        ref,=[r for r in scope if r["case"]==case and r["city"]==s["city"]]
        for x,y in (("buses","buses"),("n_decisions","decisions"),("records","n"),
                    ("mean_diffs","different"),("later_wins","interval_wins"),
                    ("later_losses","mean_wins"),("later_ties","different_tie"),
                    ("interval_loss","interval_loss"),("monthly_loss","monthly_loss")):
            near(s[x],ref[y],(case,s["city"],x))
    # Verify both witness histories using the three prototype values and
    # their multiplicities, not the clipping formula used to construct them.
    proto=defaultdict(list)
    for e in examples:
        a,b=F(e['a_exact']),F(e['b_exact'])
        parts=[(e[field+"_n"],F(e[field+"_value_exact"]))
               for field in ('low','middle','high') if e[field+"_n"]]
        require(sum(n for n,v in parts)==e['n'], "witness count")
        require(sum(n*v for n,v in parts)==F(e['total_exact']), "witness total")
        for q,h in ((a,e['h_low']),(b,e['h_high'])):
            require(sum(n for n,v in parts if v>q+TOL)==h,"witness exceedance count")
        proto[e['city'],e['bus'],e['side']].append((e['month'],parts))
    for r in decisions:
        if not r['witness']:
            continue
        for sign,side in ((1,"min"),(-1,"max")):
            cells=[p for date,p in proto[r['city'],r['bus'],side] if date<r['month']]
            require(len(cells)==r["prior_months"],"incomplete witness")
            cost=lambda q:sum(n*pinball(v-q,F(1,r["ratio"]+1))
                              for block in cells for n,v in block)
            require(sign*(cost(r['b'])-cost(r['a']))>r['prior_n']*TOL,
                    "no strict reversal in synthetic histories")
    main,=[s for s in summary if s["city"]=="ALL" and s["ratio"]==9]
    require((main['n_decisions'],main['records'],main['mean_diffs'],
             main['later_wins'],main['later_losses'],main['later_ties'])
            ==(262,10098,74,55,18,1),"S1 reference checks")
    print("Maximum absolute discrepancy in 9:1 reference cells:",float(max_error))
    print("All 20 site by ratio comparisons passed. Verified synthetic pairs:",
          sum(r["witness"] for r in decisions),"across the five ratios.")



def replay_compact(reports,rows):
    """Check all choices using only a longitudinal count and clipped total.

    This reads the serialized compact file. Candidate metadata are fixed.
    The main analysis and hit-based screen are not inputs to this selector.
    """
    refs={(r["city"],r["bus"],r["month"],r["ratio"]):r["interval"] for r in rows}
    states={}
    n_tests=0
    for g in sorted(reports,key=lambda t:(t["city"],t["bus"],t["month"])):
        key=(g["city"],g["bus"])
        qa,qc=F(g["qa"]),F(g["qc"])
        a,b=sorted((qa,qc))
        if key in states:
            n,k,last_qa,last_qc=states[key]
            require((last_qa,last_qc)==(qa,qc),"compact thresholds not fixed")
            for ratio in RATIOS:
                loss_diff=(b-a)/(ratio+1)-k/n
                chosen=qa if abs(loss_diff)<=TOL else b if loss_diff<0 else a
                near(chosen,refs.pop((*key,g["month"],ratio)),"compact choice",TOL)
                n_tests+=1
        else:
            n,k=0,F(0)
        states[key]=n+int(g["n"]),k+F(g["clipped_total"]),qa,qc
    require(not refs, "compact file missed decisions")
    print("Choices reproduced from serialized count and clipped total:",n_tests)


def worked_example(panel):
    """Two hand-checkable artificial samples for bus 368, October 2023."""
    g=panel['Goettingen','368'][0]
    require(g['month']=='2023-10' and g['a']==11 and g['b']==13, "example month")
    examples=[]
    for first,second,expected in (("9.5","11.25","0.15"),("9.125","12.75","-0.15")):
        vals=[F(first)]*8+[F(second)]*2
        require(len(vals)==g["n"] and sum(vals)==g["t"]==F("98.5"),"example total")
        for q,h in ((g['a'],g['h1']),(g['b'],g['h2'])):
            require(sum(v>q for v in vals)==h and q not in vals,"example count")
        k=sum(min(g["b"]-g["a"],positive(v-g["a"])) for v in vals)
        costs=[sum(pinball(v-q,F(1,10)) for v in vals)/g["n"] for q in (g['a'],g['b'])]
        require(costs[1]-costs[0]==F(expected),"example loss")
        examples.append(dict(data_type="synthetic",city=g["city"],bus=g["bus"],month=g["month"],
                             n=g["n"],total=g["t"],a=g["a"],b=g["b"],h_low=g["h1"],
                             h_high=g["h2"],low_n=8,low_value=first,middle_n=2,middle_value=second,
                             clipped_total=k,break_even=F(2),mean_loss_low=costs[0],
                             mean_loss_high=costs[1],difference=costs[1]-costs[0]))
    return examples

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s1-root",type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output",type=Path,default=Path(__file__).resolve().parent/"report")
    args=parser.parse_args()
    src=args.s1_root/"results"
    panel=get_groups(load(src/"report_totals.csv"))
    rows,examples,totals=replay(panel)
    summary=[summarize([r for r in rows if r['ratio']==k and (site=="ALL" or r['city']==site)],site,k)
             for k in RATIOS for site in ("ALL",*CITIES)]
    checks(src,panel,rows,summary,examples)
    args.output.mkdir(parents=True,exist_ok=True)
    for file,items in (("summary",summary),("decisions",rows),("witnesses",examples),
                       ("compact",totals),("example",worked_example(panel))):
        save(args.output/("report_"+file+".csv"),items)
    replay_compact(load(args.output/"report_compact.csv"),rows)
    keys="city ratio n_decisions same distinct certified undecided boundary sum_cert witness mean_diffs undecided_diffs witness_diffs".split()
    print(" ".join(keys))
    for row in summary:
        if row["city"]=="ALL" or row["ratio"]==9:
            print(" ".join(str(row[k]) for k in keys))


if __name__=="__main__":
    main()

