"""Independent delivery checks. Run after rebuilding the tables."""
from pathlib import Path
import math
import pandas as pd
import numpy as np
from choose import decide
from fractions import Fraction as F
base=Path(__file__).resolve().parent
src=base.parent/'results'
read=pd.read_csv
def near(x,y):
    assert math.isclose(x,y,abs_tol=1e-8,rel_tol=0),(x,y)
def pairs(frame):
    return set(zip(frame.bus,frame.month))
dec=read(base/'report/report_decisions.csv')
g=read(base/'grid_all.csv')
a=read(base/'grid_decisions.csv')
assert len(g)==164 and g.bus.nunique()==38 and g.grid_ok.all()
assert (g.count_rule=='undecided').sum()==58 and g.count_new_strict.sum()==41
assert g.need_equal_b.sum()==3 and g.exact_tie.sum()==1
open_cases=pairs(g[g.final_rule=='undecided'])
assert len(open_cases)==14 and open_cases==pairs(a.query("mode=='grid_equal' and status=='opposite'"))
assert len(a.query("mode=='same_support' and status=='opposite'"))==5
assert g.drop_duplicates('bus').n_all.sum()==72203
assert len(dec)==5*262
for row in dec.itertuples():
    chosen=decide(F(str(row.qa)),F(str(row.qc)),row.prior_n,F(str(row.clipped_total)),F(row.ratio))
    near(float(chosen),row.interval)
assert read(base/'precision_summary.csv').missed.sum()==0
cells=read(src/'replay_cells.csv')
assert len(cells)==262 and cells.n.sum()==10098 and cells.bus.notna().all()
assert cells.disagree.sum()==74 and (cells.gap>1e-10).sum()==55
assert (cells.gap< -1e-10).sum()==18
hh=cells[cells.city=='Hamburg']
assert hh.n.sum()==8914 and hh.disagree.sum()==66
assert hh.monthly_hits.sum()==942 and hh.interval_hits.sum()==664
for subset,value in [(hh,3.58299678),(hh[~hh.bus.isin([2111,2114,2123,2151])],2.46)]:
    change=100*np.dot(subset.n,subset.gap)/np.dot(subset.n,subset.monthly_loss)
    assert round(change,2)==round(value,2)
ops=read(base/'ops/output/ops_city.csv')
tab=ops.query("city=='Hamburg' and sample=='main' and channel=='y'").set_index('method')
for cname,percent in [('matched_by_capacity',2.60),('mix_by_capacity',2.94)]:
    near(tab.loc['interval','allowance'],tab.loc[cname,'allowance'])
    assert round((1-tab.loc['interval','loss']/tab.loc[cname,'loss'])*100,2)==percent
m=read(src/'eligibility_support.csv').query("case=='main'")
assert (m.roster.sum(),m.records.sum(),m.eligible.sum(),m[m.eligible>0].test.sum())==(145,2943,122,289)
v=read(src/'distance_vehicles.csv').query("spec=='main' and weight=='km'")
assert (len(v),v.months.sum(),v.records.sum(),v.reversal.sum())==(54,98,50215,34)
near(v.km.sum(),203745)
print("All checks passed for report recovery, 1310 calculator decisions, grid ambiguity, allocation, service and distance.")