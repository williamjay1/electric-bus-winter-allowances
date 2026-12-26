"""Audit grid based classification on every Hamburg decision with a < b.

Run python -B TRR/grid_all.py after TRR/report_analysis.py from the supplement
root. Requires pandas, NumPy and a Parquet engine. The grid for each bus comes
from historical records before 1 October 2022. Compatibility is audited on all
available SOC changes, including later ones. That retrospective check never
changes the increment or the observations used to rank the candidates.

One row per decision at 9 to 1. n_train, n_all and grid_ok describe the bus and
repeat across months. Counts, totals and ranking rules use only earlier cold
records from the replay. All SOC quantities in the CSV are percentage points.
The ranking labels small and large denote strict preferences. A certified tie
is resolved in favor of A. A remaining open case is labelled undecided.

count_rule uses d H(b) <= K <= d H(a), with d = b - a. identity_rule keeps
the count rule for gaps greater than two grid steps. For d = g it substitutes
K = g H(a). For d = 2g it substitutes K = g [H(a) + H(b) + E(b)].

grid_rule requires no additional count and raises the lower bound to
d H(b) + g [H(a) - H(b)] for all gaps. final_rule adds the exact count E(b)
for any still undecided two step case, reported by need_equal_b. Other cases
retain grid_rule. count_new_strict and final_new_strict flag strict preferences
newly identified relative to count_rule, before and after this extra count.
Source classifications are retained if the grid check fails. For each tested
grid the script checks every classification against the original records.
"""
from __future__ import annotations

import argparse
from math import gcd
from pathlib import Path
import numpy as np
import pandas as pd

SCALE = 10_000
TOL = 1e-10
STRICT = ("small", "large")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def infer_step(training, records):
    # Train once. Additional records test compatibility only.
    v = sorted(set(training.iy))
    jumps = [b-a for a, b in zip(v, v[1:])]
    if not jumps:
        return 0, "insufficient training values"
    step = gcd(*jumps)
    if step != min(jumps):
        return step, "training gcd differs from minimum spacing"
    if (training.iy % step != 0).any():
        return step, "training grid offset"
    if (records.iy/SCALE-records.y).abs().max() >= TOL:
        return step, "unexpected decimal precision"
    if (records.iy % step != 0).any():
        return step, "off grid observations"
    return step, ""


def rule(lo, hi, n, d):
    # Arguments are integers. The score for b minus that for a equals
    # (n*d - 10*K)/(10*n*SCALE) in SOC points.
    if 10*hi < n*d:
        return "small"
    if 10*lo > n*d:
        return "large"
    if 10*lo == n*d == 10*hi:
        return "tie"
    return "undecided"


def run(root, source, output):
    d = pd.read_csv(source)
    d = d[(d.city == "Hamburg") & (d.ratio == 9) & (d.a < d.b)]
    require(len(d) == 164 and d.bus.nunique() == 38, "unexpected sample")
    require(not d.duplicated(["bus", "month"]).any(), "duplicate decision")
    x = pd.concat([pd.read_parquet(root/"datasets"/f, columns=["bus", "h", "air", "y"])
                   for f in ("cohort.parquet", "additional.parquet")], ignore_index=True)
    x = x[x.bus.isin(d.bus) & x.y.notna()].copy()
    require(not x.duplicated(["bus", "h"]).any(), "duplicate observations")
    x["iy"] = np.rint(SCALE*x.y).astype(int)
    x["month"] = x.h.dt.strftime("%Y-%m")
    x["train"] = x.h < "2022-10-01"
    rows = []
    for bus, sample in d.groupby("bus", sort=True):
        records = x[x.bus == bus]
        training = records[records.train]
        step, reason = infer_step(training, records)
        qa, qc = [np.quantile(v.y, .9, method="higher")
                  for v in (training, training[training.air < 5])]
        require((sample.qa-qa).abs().max() < TOL and (sample.qc-qc).abs().max() < TOL,
                "thresholds differ from historical values")
        a, b = sorted((round(qa*SCALE), round(qc*SCALE)))
        if not reason and (a % step or b % step):
            reason = "candidate off grid"
        span = b-a
        gap = span//step if not reason else None
        for r in sample.itertuples(index=False):
            entry = dict(city=r.city, bus=bus, month=r.month, ratio=r.ratio,
                         n_train=len(training), n_all=len(records), grid_ok=int(not reason),
                         failure=reason, step=step/SCALE if step else None,
                         gap_steps=gap, a=r.a, b=r.b, prior_n=r.prior_n,
                         h_low=r.h_low, h_high=r.h_high, equal_b=None, count_rule=r.count_rule,
                         boundary=r.boundary, actual_k=r.clipped_total, cutoff=r.break_even,
                         grid_lower=None, grid_upper=None, identity_rule=r.count_rule,
                         grid_rule=r.count_rule, need_equal_b=0, final_rule=r.count_rule,
                         count_new_strict=0, final_new_strict=0, exact_tie=0,
                         observed_interval=r.interval)
            if reason:
                rows.append(entry)
                continue
            prior = records[(~records.train) & (records.air < 5) & (records.month < r.month)]
            ys = [int(y) for y in prior.iy]
            n = len(ys)
            ha, hb, eb = sum(y > a for y in ys), sum(y > b for y in ys), ys.count(b)
            k = sum(min(max(y-a, 0), span) for y in ys)
            require(n == r.prior_n and (ha, hb) == (r.h_low, r.h_high),
                    "earlier counts differ")
            require(abs(k/SCALE-r.clipped_total) < TOL and
                    abs(n*span/(10*SCALE)-r.break_even) < TOL, "K or cutoff mismatch")
            original = rule(hb*span, ha*span, n, span)
            require(original == r.count_rule, "strict count rule mismatch")
            exact = rule(k, k, n, span)
            choice = {"small": r.a, "large": r.b, "tie": r.qa}[exact]
            require(abs(choice-r.interval) < TOL, "original interval choice mismatch")
            if exact != "tie":
                require(abs(n*span-10*k)/(10*n*SCALE) > TOL, "numerical near tie")
            lower, upper = hb*span + step*(ha-hb), ha*span
            require(lower <= k <= upper, "observed K outside grid bounds")
            grid = rule(lower, upper, n, span)
            identity = original
            if gap in (1, 2):
                inferred = step*(ha if gap == 1 else ha+hb+eb)
                require(inferred == k, "grid identity failed")
                identity = rule(inferred, inferred, n, span)
            query = grid == "undecided" and gap == 2
            final = identity if query else grid
            for result in (original, identity, grid, final):
                require(result == "undecided" or result == exact, "incorrect preference")
            entry.update(equal_b=eb, grid_lower=lower/SCALE, grid_upper=upper/SCALE,
                         identity_rule=identity, grid_rule=grid, need_equal_b=int(query),
                         final_rule=final, exact_tie=int(final == "tie"),
                         count_new_strict=int(original == "undecided" and grid in STRICT),
                         final_new_strict=int(original == "undecided" and final in STRICT))
            rows.append(entry)
    result = pd.DataFrame(rows)
    output.parent.mkdir(exist_ok=True, parents=True)
    result.to_csv(output, index=False, lineterminator="\n")
    buses = result.drop_duplicates("bus")
    print("Buses", len(buses), "records", buses.n_all.sum(),
          "incompatible buses", (buses.grid_ok == 0).sum())
    groups = result.gap_steps.map(
        lambda v: "unverified" if pd.isna(v) else str(int(v)) if v < 3 else "3+")
    print(result.groupby(groups).agg(
        decisions=("bus", "size"), buses=("bus", "nunique"),
        open_count=("count_rule", lambda s: s.eq("undecided").sum()),
        new_grid=("count_new_strict", "sum"), need_equal_b=("need_equal_b", "sum"),
        new_final=("final_new_strict", "sum"), ties=("exact_tie", "sum"),
        open_final=("final_rule", lambda s: s.eq("undecided").sum())).to_string())
    for col in ("count_rule", "identity_rule", "grid_rule", "final_rule"):
        print(col, result[col].value_counts().to_dict())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    home = Path(__file__).resolve().parent
    p.add_argument("--s1-root", type=Path, default=home.parent)
    p.add_argument("--decisions", type=Path, default=home/"report"/"report_decisions.csv")
    p.add_argument("--output", type=Path, default=home/"grid_all.csv")
    opt = p.parse_args()
    run(opt.s1_root, opt.decisions, opt.output)
