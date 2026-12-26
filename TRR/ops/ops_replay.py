"""Paired operating tradeoffs for the cold interval replay, at one site and unit at a time.

Example from the extracted supplement with the ops subdirectory:
    python -B TRR/ops/ops_replay.py --s1 . --out TRR/ops/rebuilt
An optional --go path to the OSF CSV rebuilds the small Goettingen aggregate input.
"""
from pathlib import Path
import argparse
import hashlib

import numpy as np
import pandas as pd

EPS = 1e-10
GO_HASH = '4ec4653ce351658dc97582bf78bab86889d785e175bd4bc7dce75ab7f05a8d86'
METRICS = ['allowance', 'events', 'ties', 'excess', 'unused', 'loss']
KEY = ['city', 'channel', 'sample', 'unit']
MAIN = ['monthly', 'interval', 'A', 'C', 'larger', 'frequency', 'tie_adjusted', 'expanding_cold']


def prepare(d, split, value='y'):
    """Only historical availability sets eligibility. A missing future interval is not a score."""
    assert not d.duplicated(['bus', 'h']).any()
    panels = {}
    for bus, b in d.sort_values('h').dropna(subset=[value]).groupby('bus'):
        train = b[b.h < split]
        cold = train.loc[train.air < 5, value].to_numpy(dtype=float)
        if len(cold) < 30:
            continue
        qa, qc = [np.quantile(y, .9, method='higher') for y in (train[value], cold)]
        later = b[(b.h >= split) & (b.air < 5)]
        months = {m: u[value].to_numpy(dtype=float)
                  for m, u in later.groupby(later.h.dt.strftime('%Y-%m'))}
        panels[bus] = (qa, qc, cold, months)
    return panels


def pick(x, qa, qc, cold, t):
    prior = [v for k, v in x.items() if k < t]
    a = np.concatenate(prior)
    n = len(a)
    def score(y, q):
        r = y - q
        return np.maximum(r, 0) - .1*r
    means = np.array([v.mean() for v in prior])
    weights = np.array([len(v) for v in prior])
    def choose(diff):
        return qc if diff < -EPS else qa
    def calibration(q, tied):
        lo = np.mean(a > q + EPS)
        hi = np.mean(a >= q - EPS) if tied else lo
        return max(0., lo - .1, .1 - hi)
    def freq(tied):
        return choose(calibration(qc, tied) - calibration(qa, tied))
    level = {'monthly': choose(np.average(score(means, qc) - score(means, qa), weights=weights)),
             'interval': choose(np.mean(score(a, qc) - score(a, qa))),
             'A': qa, 'C': qc, 'larger': max(qa, qc), 'frequency': freq(False),
             'tie_adjusted': freq(True),
             'expanding_cold': np.quantile(np.concatenate([cold, a]), .90, method='higher')}
    assert level['interval'] + EPS >= level['monthly']
    return n, level


def calendar(panels, omit_date=None):
    """First build every eligible bus's plan, including those absent in t. No outcome in t used."""
    seq = {b: (qa, qc, cold, {k: v for k, v in m.items() if k != omit_date})
           for b, (qa, qc, cold, m) in panels.items()}
    for t in sorted({k for _, _, _, m in seq.values() for k in m}):
        plan = {b: pick(m, qa, qc, cold, t)
                for b, (qa, qc, cold, m) in seq.items() if any(k < t for k in m)}
        y = {b: seq[b][-1][t] for b in plan if t in seq[b][-1]}
        if y:
            yield t, plan, y


def amounts(obs, q):
    e = obs - q
    a = np.maximum(e, 0).sum()
    b = np.maximum(-e, 0).sum()
    return np.array([q*len(obs), (e > EPS).sum(), (abs(e) <= EPS).sum(), a, b, .9*a+.1*b])


def records(panels, city, channel, unit, sample='main', omit_date=None, capacity=None):
    for t, plan, y in calendar(panels, omit_date):
        delta = {b: p['interval'] - p['monthly'] for b, (n, p) in plan.items()}
        prior_pool = sum(n for n, p in plan.values())
        prior_extra = sum(n*delta[b] for b, (n, p) in plan.items())
        live_shift = prior_extra/prior_pool
        # The next controls are accounting benchmarks only. They use realised exposure counts.
        n_total = sum(len(o) for o in y.values())
        extra = sum(len(o)*delta[b] for b, o in y.items())
        shift = extra/n_total
        room = sum(len(o)*(plan[b][1]['larger'] - plan[b][1]['monthly']) for b, o in y.items())
        share = extra/room if room > EPS else 0.
        assert -EPS <= share <= 1+EPS
        if capacity is not None:
            # Finer accounting groups neutralize differences in the recorded usable capacity.
            strata = {}
            for b, o in y.items():
                group = strata.setdefault(capacity[b], [0, 0., 0.])
                group[0] += len(o)
                group[1] += len(o)*delta[b]
                group[2] += len(o)*(plan[b][1]['larger'] - plan[b][1]['monthly'])
        for b, o in y.items():
            n, p = plan[b]
            choices = p.copy()
            if city == 'Hamburg':
                choices.update(prior_uniform=p['monthly'] + live_shift,
                               matched_uniform=p['monthly'] + shift)
            if capacity is not None:
                count_cap, extra_cap, room_cap = strata[capacity[b]]
                choices['matched_by_capacity'] = p['monthly'] + extra_cap/count_cap
            vals = {k: amounts(o, q) for k, q in choices.items()}
            if city == 'Hamburg':
                vals['matched_mix'] = (1-share)*vals['monthly'] + share*vals['larger']
            if capacity is not None:
                prop = extra_cap/room_cap if room_cap > EPS else 0.
                assert -EPS <= prop <= 1+EPS
                vals['mix_by_capacity'] = (1-prop)*vals['monthly'] + prop*vals['larger']
            for k, v in vals.items():
                yield dict(city=city, channel=channel, unit=unit, sample=sample, month=t,
                           bus=b, n=len(o), prior=n, total=o.sum(), method=k,
                           **dict(zip(METRICS, v)))


def germany(p):
    """Aggregate the verified OSF source without redistributing any trip rows."""
    if hashlib.sha256(p.read_bytes()).hexdigest() != GO_HASH:
        raise ValueError('OSF version mismatch, see S1 README.md for filename and version')
    g = pd.read_csv(p, parse_dates=['start_time']).rename(columns={
        'vehicle': 'bus', 'start_time': 'h', 'mean_temperature': 'air'})
    g['y'] = g.start_SOC - g.end_SOC
    end = g.h + pd.to_timedelta(g.duration_s, unit='s')
    g = g[~g.duplicated(['h', 'bus'], keep=False) & g.start_SOC.between(.0001, 100)
          & g.end_SOC.between(.0001, 100) & g.air.between(-15, 45)
          & g.duration_s.between(2400, 3000)
          & ((end <= '2023-10-01') | (g.h >= '2023-10-01'))].copy()
    assert np.isfinite(g[['y', 'W_el', 'W_aux']].values).all()
    screen = (g.y.between(0, 20) & g.distance.between(10, 15)
              & (g.W_el > 0) & g.W_aux.between(0, 30))
    rows = []
    for sample, v in [('main', g), ('screen', g[screen])]:
        for col, unit in [('y','SOC_pp_trip'), ('W_el','kWh_trip'), ('W_aux','kWh_trip')]:
            panel = prepare(v, '2023-10-01', col)
            rows.extend(records(panel, 'Goettingen', col, unit, sample))
    return pd.DataFrame(rows)


def support(root):
    h = pd.concat([pd.read_parquet(root/'datasets/cohort.parquet'),
                   pd.read_parquet(root/'datasets/additional.parquet').query('bus != 3110')],
                  ignore_index=True)
    z = pd.read_parquet(root/'datasets/zt.parquet').query('eligible')
    f = pd.read_csv(root/'nordic/hours.csv', parse_dates=['h']).rename(columns={'kwh':'y'})
    f = f[(f.bus != 256) & f.air.between(-15,45) & f.valid & (f.year >= 2020)]
    cap = h[['bus','cap']].drop_duplicates()
    assert not cap.bus.duplicated().any() and cap.cap.gt(0).all()
    return cap.set_index('bus').cap.to_dict(), dict(Hamburg=(prepare(h,'2022-10-01'),'SOC_pp_45min'),
                Zurich=(prepare(z,'2022-01-01'),'kWh_45min'),
                Tampere=(prepare(f,'2021-01-01'),'kWh_hour'))


def summarize(cells, group):
    keys = KEY + group + ['method']
    x = cells.groupby(keys, as_index=False, sort=False).agg(
        buses=('bus','nunique'), cells=('bus','size'), dates=('month','nunique'),
        n=('n','sum'), total=('total','sum'), **{k:(k,'sum') for k in METRICS})
    x['rate_pct'] = 100*x.events/x.n
    x['tie_pct'] = 100*x.ties/x.n
    x['mean_y'] = x.total/x.n
    for k in ('allowance','excess','unused','loss'):
        x[k] /= x.n
    np.testing.assert_allclose(x.allowance-x.mean_y, x.unused-x.excess, rtol=0, atol=1e-9)
    np.testing.assert_allclose(x.loss, .9*x.excess+.1*x.unused, rtol=0, atol=1e-9)
    return x.drop(columns='total')


def contrasts(x, group):
    keys = KEY + group
    ref = x[x.method=='interval'].drop(columns=['method','n','cells','dates','buses','mean_y'])
    out = x[x.method!='interval'].merge(ref, on=keys, suffixes=('_ref','_interval'), validate='m:1')
    y = out[keys+['method','buses','cells','dates','n']].copy()
    for k in METRICS + ['rate_pct','tie_pct']:
        y['diff_'+k] = out[k+'_interval'] - out[k+'_ref']
    y['saving_pct'] = np.divide(-100*y.diff_loss, out.loss_ref, out=np.full(len(y), np.nan),
                                 where=out.loss_ref.to_numpy()>EPS)
    y['fixed_choice_break_even_ratio'] = np.divide(y.diff_unused, -y.diff_excess,
        out=np.full(len(y), np.nan), where=(y.diff_excess < -EPS).to_numpy() & (y.diff_unused>EPS).to_numpy())
    return y

def check(cells, total, root):
    a = cells[(cells['sample']=='main') & (cells.channel=='y')]
    r = pd.read_csv(root/'results/replay_cells.csv')
    b = pd.read_csv(root/'results/benchmark_cells.csv')
    keys = ['city','bus','month']
    for k in MAIN:
        q = a[a.method==k]
        original = k in MAIN[:5]
        table = r if original else b[b.method==k]
        m = table.merge(q, on=keys, validate='1:1', suffixes=('_source',''))
        assert len(m)==len(q)==len(table)==262
        assert (m.n_source==m.n).all()
        def verify(left, right):
            np.testing.assert_allclose(left, right, rtol=0, atol=1e-8)
        if original:
            verify(m[k+'_loss'], m.loss/m.n)
            verify(m[k+'_hits'], m.events)
            verify(m[k+'_shortfall'], m.excess/m.n)
            refq = {'A':m.qa,'C':m.qc,'larger':np.maximum(m.qa,m.qc),
                    'interval':m.interval,'monthly':m.monthly}[k]
        else:
            verify(m.score,m.loss/m.n)
            verify(m.hits,m.events)
            refq = m.q
        verify(refq,m.allowance/m.n)
    scope = pd.read_csv(root/'results/replay_scope.csv')
    for row in total[total.method.isin(MAIN[:5])].itertuples():
        case = (('full_' if row.sample=='main' else 'screen_')+row.channel
                if row.city=='Goettingen' else 'cold_90')
        source = scope[(scope.city==row.city)&(scope.case==case)].iloc[0]
        assert source.n==row.n
        for col, orig in [('events','hits'),('excess','shortfall'),('loss','loss')]:
            verify(getattr(row,col), source[row.method+'_'+orig])
    month = summarize(cells[cells.city=='Hamburg'], ['month'])
    for k in ['matched_uniform','matched_mix','matched_by_capacity','mix_by_capacity']:
        verify(month[month.method==k].allowance, month[month.method=='interval'].allowance)
    strata = summarize(cells[cells.city=='Hamburg'], ['month','capacity'])
    for k in ['matched_by_capacity','mix_by_capacity']:
        verify(strata[strata.method==k].allowance, strata[strata.method=='interval'].allowance)
    print('Checks passed for 262 x 8 decisions, all replay_scope primary channels, and matched allowances.')


def write(df, path):
    df.to_csv(path, index=False, float_format='%.16g')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--s1', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--go', type=Path, help='optional original OSF file')
    parser.add_argument('--reports', type=Path, default=Path(__file__).with_name('ops_go_reports.csv'))
    opt = parser.parse_args()
    if opt.out.resolve() in [opt.s1.resolve(), (opt.s1/'results').resolve()]:
        raise ValueError('Choose a distinct output directory')
    opt.out.mkdir(exist_ok=True, parents=True)
    if opt.go:
        go = germany(opt.go)
        write(go,opt.out/'ops_go_reports.csv')
    else:
        go = pd.read_csv(opt.reports, float_precision='round_trip')
    cap, sites = support(opt.s1)
    rows = [v for site, (p, unit) in sites.items()
            for v in records(p,site,'y',unit,capacity=cap if site=='Hamburg' else None)]
    d = pd.concat([pd.DataFrame(rows), go], ignore_index=True)
    d['capacity'] = d.bus.map(cap).where(d.city=='Hamburg')
    assert d.loc[d.city=='Hamburg','capacity'].notna().all()
    x = summarize(d, [])
    check(d, x, opt.s1)
    for name, keys in [('city',[]), ('bus',['bus']), ('month',['month']), ('cells',['bus','month'])]:
        table = summarize(d, keys)
        write(table, opt.out/f'ops_{name}.csv')
        contrast = contrasts(table, keys)
        write(contrast, opt.out/f'ops_{name}_contrasts.csv')
        if name=='city':
            print(table[(table.city.isin(['Hamburg','Goettingen'])) & (table['sample']=='main')]
                [['city','channel','method','n','events','rate_pct','allowance','excess','unused','loss']]
                .round(6).to_string(index=False))
    strata = summarize(d[d.city=='Hamburg'], ['month','capacity'])
    write(strata, opt.out/'ops_capacity_month.csv')
    h, units = sites['Hamburg']
    deletions = []
    for mode in ('bus','calendar'):
        omissions = (sorted({t for _,_,_,m in h.values() for t in m}) if mode=='calendar'
                     else sorted(d[d.city=='Hamburg'].bus.unique()))
        for removed in omissions:
            panel = h if mode=='calendar' else {b:v for b,v in h.items() if b!=removed}
            gone = removed if mode=='calendar' else None
            df = pd.DataFrame(records(panel,'Hamburg','y',units,omit_date=gone,capacity=cap))
            tab = contrasts(summarize(df, []), [])
            deletions.append(tab.assign(delete=mode, removed=str(removed)))
    for (sample,channel), v in go.groupby(['sample','channel']):
        for b in sorted(v.bus.unique()):
            tab = contrasts(summarize(v[v.bus!=b], []), [])
            deletions.append(tab.assign(delete='bus', removed=str(b)))
    delete = pd.concat(deletions,ignore_index=True)
    old = pd.read_csv(opt.s1/'results/replay_delete.csv')
    z = delete[(delete.city=='Hamburg') & (delete.delete=='calendar') & (delete.method=='monthly')]
    v = z.merge(old[old.city=='Hamburg'],left_on='removed',right_on='omitted',validate='1:1')
    assert len(v)==len(z)
    np.testing.assert_allclose(v.diff_loss,-v.gap,rtol=0,atol=1e-9)
    write(delete,opt.out/'ops_deletions.csv')
    print('Omission checks passed against the S1 monthly deletions.')
    print(delete[(delete.city=='Hamburg')].groupby(['delete','method']).saving_pct.agg(['min','max']).round(4))


if __name__ == '__main__':
    main()
