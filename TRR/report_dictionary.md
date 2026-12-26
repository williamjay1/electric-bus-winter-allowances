# Monthly Reports For Fixed Winter Allowances

## Reproduction

The Python script uses only the standard library in Python 3.10 or later. Run `python -B TRR/report_analysis.py` from the supplementary root when the script is in its TRR folder. To specify both paths use `python -B TRR/report_analysis.py --s1-root . --output TRR/report`. Existing tables in that output directory with the same five names are regenerated. The analysis reads only three files in the supplementary results folder.

* `report_totals.csv` contains two rows per observed vehicle month with cold operation. Each row has a threshold, a count, a demand total, a positive excess total and a strict exceedance count. The two thresholds are fixed from earlier histories. A is the historical 90th percentile across all temperatures. C is the historical 90th percentile below 5 degrees Celsius.
* `replay_cells.csv` is used exclusively to check the original 9 to 1 choices and outcomes.
* `replay_scope.csv` is used exclusively to check all 20 combinations of site and penalty. This analysis defines reduction as 100 times the difference between monthly and interval selection losses divided by monthly selection loss. The ancillary field gap_pct in the source files uses a different denominator.

All 339 cold vehicle months from 77 buses and 13,341 observations enter the chronological sequence. Each bus needs one month to start. The next 262 decisions on 74 buses cover 10,098 observations. Later cold observations are scored only after the choice. Empty months do not create decisions. The new comparison is exploratory and uses the same service as the original replay. Repeated decisions share histories, buses and weather.

## What The Counters Identify

Write a and b for the smaller and larger fixed allowances, d = b − a, r for the shortfall penalty relative to one unit of unused allowance, and w = 1/(1+r). The quantile score for demand y at allowance q is max(y−q,0) − w(y−q). For a sequence of N earlier cold observations define

    K = sum min(max(y − a, 0), d).
    L(b) − L(a) = w d − K/N.

Thus one running count and one running clipped total per bus suffice to select between two fixed candidates. For a daily or monthly transmission the operator can send increments in these two counters. The candidates must be determined before accumulation. An implementation can stream each observation once. If a detailed report already contains both positive excess totals, subtract the upper threshold total from the lower threshold total to obtain K. A monthly table of means alone cannot supply this increment. K preserves the paired difference at any penalty, not the two individual loss levels. Recovering each level requires the total and the positive excess for each candidate as in the original supplement. A new pair of thresholds requires separate counters or access to the underlying observations. A vehicle in the present experiment switches only between its two original values.

The counter is accumulated from the first month. It cannot be computed retrospectively on demand from the two hit counts. In a system that retains the historical clipped total locally, a central reviewer with the hit counts needs to request the clipped total only if the count test is undecided. The analysis measures decision recovery. It does not measure storage bytes, telemetry costs or reductions in energy use.

### Strict Count Test

Let H(a) and H(b) denote total historical counts above each threshold. With exact strict exceedances each observation above b contributes d and each observation at or below a contributes zero. Consequently

    d H(b) ≤ K ≤ d H(a).

If the upper bound falls below Nwd, the smaller allowance has strictly lower past loss. If the lower bound exceeds Nwd, the larger allowance has strictly lower past loss. Equal allowances are set aside. A count exactly at the cutoff remains undecided by this conservative strict test. Some boundary cases can give a weak preference or allow a decision under a specified tie rule. An undecided flag alone does not establish that the reports are insufficient. For the actual scores the all temperature candidate A is chosen when the absolute mean loss difference is at most 10⁻¹⁰ in source units.

The released counts use y−q > ε with ε = 10⁻¹⁰. Each nonhit at a can add at most ε. Accordingly the implemented upper bound is d H(a) + ε[N−H(a)]. The lower bound is unchanged. For strict certification the code also requires clearance of Nε on the appropriate side of Nwd. These checks yield the same count classifications as integer cross multiplication with exact strict inequalities throughout the five comparisons.

For a monthly group with count n and total T, if there are no upper hits, K for the group is at least T−na−nε. If all observations exceed the lower threshold, K for the group is at most T−na. Intersect these inequalities with each month's count bounds and add the resulting endpoints over earlier months. This gives a sufficient refinement. No claim is made that every remaining decision is ambiguous.

### Synthetic Examples With Identical Reports

For each earlier month the construction fixes n, T, H(a) and H(b) exactly as reported. It creates two artificial scalar histories. In each month use l = n − H(a), m = H(a) − H(b) and u = H(b) values from three respective ranges

    [a/3, a], [a + δ, b], [b + δ, 3b/2], with δ = 0.0001 in the source unit.

These finite positive ranges are a convenient construction for these data. They are not imposed on the observations or required by the strict count test. Let the middle category sum be M. The smallest and largest sums possible in these construction ranges satisfy

    M_min = max(m(a+δ), T − la − 3ub/2).
    M_max = min(mb, T − la/3 − u(b+δ)).

For either endpoint distribute the remaining sum T−M between the low and high categories in proportion to the widths of their feasible sum ranges above their respective minima. Assign equal values within each occupied category. The clipped total then equals M−ma+ud. An empty category contributes zero. The code checks that the counts, total and both strict hit counts match in every earlier month. All input decimal strings are treated as rational numbers for these identities. The strict hit counts are checked with and without the numerical tolerance.

Use all the monthly minima for one history and all the maxima for the other. The code then directly evaluates both historical losses on these artificial records. A successful example requires opposite strict preferences, both beyond the loss tolerance. This proves ambiguity for those monthly counts, totals and two strict hit counts in the scalar model. A failed construction supplies no proof of uniqueness. The artificial values do not reconstruct an actual vehicle, reproduce sensor rounding, enforce route constraints or preserve additional counts of observations exactly equal to a threshold. They never enter observed performance scores.

## Reference Results

At a penalty of 9 to 1 the two thresholds equal one another on 77 occasions. The strict count test decides 121 of the 185 distinct choices. Of the 64 left open, three are on a count boundary. The monthly total resolves another one. For the remaining 60 occasions on 22 buses, the constructed histories produce opposite strict preferences. Of these 60, the observed mean and interval methods disagree on 52. Scoring the next cold records gives 38 wins, 13 losses and one tie for interval selection in those 52 comparisons. The counts describe repeated decisions and must not be interpreted as independent tests.

| Shortfall to unused allowance | Strictly decided | Undecided | Count boundary | Additional decisions from totals | Opposing histories | Mean and interval decisions differ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 to 1 | 179 | 6 | 2 | 0 | 4 | 1 |
| 3 to 1 | 156 | 29 | 2 | 1 | 26 | 18 |
| 4 to 1 | 140 | 45 | 3 | 1 | 41 | 31 |
| 9 to 1 | 121 | 64 | 3 | 1 | 60 | 74 |
| 19 to 1 | 113 | 72 | 2 | 2 | 68 | 104 |

The last column counts differences in all 262 subsequent decisions. It does not count retrospective reversals. The five rows reuse the same observations and fixed candidate values. The checks also re-read the serialized compact file to reconstruct all 262 decisions at each of the five penalties independently of the count test.

For an illustration, the October 2023 report on Göttingen bus 368 has 10 observations totalling 98.5 SOC points. Two observations exceed 11 points and none exceed 13 points. Two synthetic sets, eight observations of 9.5 plus two of 11.25, and eight of 9.125 plus two of 12.75, share that report. Their clipped totals are 0.5 and 3.5. At a penalty of 9 to 1 the break even total is 2. The larger allowance changes mean loss by +0.15 and −0.15 respectively. Neither set is represented as the observed trip data.

## Output Dictionary

### Shared Fields

* `city`, `bus`, `month` give the site, within-site vehicle identifier and year and month of recorded start. `Goettingen` denotes Göttingen. In decision rows the month is the period scored after selection. In compact and synthetic rows it is a reporting month.
* `ratio` is r, `tau` is 1−w. `qa`, `qc` are the fixed allowances. `a`, `b` are those values in ascending order. `unit` is SOC percentage points in Germany or kWh in Zurich and Tampere. The units are specific to each observation length and measurement channel.
* `interval_loss`, `monthly_loss` give mean subsequent interval scores with candidates selected from earlier interval or earlier monthly mean scores. City scores weight every subsequent observation equally. ALL rows pool counts only.

### report_compact.csv

One row per observed cold month and bus. For each fixed pair of candidate values, `n` and `clipped_total` are the two monthly increments. The identifiers, units and candidate metadata are repeated for readability. No later month is used in the decision for the current month.

### report_decisions.csv

One row per vehicle, evaluation month and penalty. These fields refer to earlier cold months only.

* `prior_n`, `prior_months`, `prior_total` give the accumulated records, number of observed months and sum of demand.
* `h_low`, `h_high` are strict counts at the lower and upper thresholds. `count_min`, `count_max` bound K using counts. `sum_min`, `sum_max` use the extra inequalities from monthly totals.
* `count_rule`, `sum_rule` record small, large, undecided or same. `boundary` indicates that a count equals Nw for distinct candidates. `past_tie` marks historical interval scores tied within tolerance for distinct candidates.
* `witness` is one if the two constructed histories give opposing strict choices. `witness_min`, `witness_max` are their respective cumulative clipped totals when the construction is attempted and feasible. These values may be present even when they do not straddle the decision threshold.
* `clipped_total` is K on earlier records, `break_even` is Nwd, and `mean_clipped_total` is the sum of clipped monthly mean excesses weighted by records per month.
* `interval`, `monthly` identify the allowances chosen by each historical score. `disagree` indicates different values.
* The remaining performance fields use the subsequent month. `n` gives its cold observations. `A_loss`, `C_loss` score the two fixed candidates. `gap` is monthly_loss minus interval_loss. `outcome` records same for identical choices or win, loss or tie for interval scoring relative to mean scoring.

### report_summary.csv

One row per city and penalty plus ALL rows. In this table, fields other than scores and percentages are counts unless specified.

* `buses`, `n_decisions`, `records` count vehicles, subsequent vehicle months and observations. `same` and `distinct` partition decisions by candidate equality.
* `certified` counts decisions strictly determined by the two hit counts, comprising `cert_small` and `cert_large`. `strict_cert_pct` uses distinct decisions as denominator. `undecided` counts distinct decisions left by that test.
* `boundary`, `sum_cert`, `witness` count boundary cases, additional decisions strictly determined by monthly totals, and cases with opposite synthetic histories among the undecided. `witness_buses` counts unique buses with any such example.
* `mean_diffs`, `undecided_diffs`, `witness_diffs` count different observed choices overall, in the undecided group and in the opposing history group. `past_ties` counts historical interval score ties with unequal allowances. `mean_select_small` counts smaller allowances chosen from means with distinct candidates.
* `later_wins`, `later_losses`, `later_ties` are subsequent outcomes among disagreements. The fields prefixed by `undecided_` or `witness_` with suffix `win`, `loss` or `tie` give these outcomes in the respective subset. `reduction_pct` gives the relative change against the monthly selection comparator, with positive values for lower interval selection loss.

### report_witnesses.csv

Synthetic records only. Use `city` and `bus` and take every `month` strictly before the chosen decision with each `side` (min or max) separately. Rows are stored once per reporting month and side and reused across penalties and decisions. For each decision with witness equal to one, both complete earlier histories are present. `n`, `total_exact`, `a_exact`, `b_exact`, `h_low` and `h_high` are matched monthly quantities. `k_exact` is the constructed monthly clipped total. Fields with prefixes `low_`, `middle_`, `high_` give the multiplicity (`n`) and repeated value (`value_exact`) of each artificial category. Empty values indicate zero multiplicity. Exact numeric strings are integers or numerator/denominator fractions. Parse them as text or with Python fractions.Fraction to avoid date conversion.

### report_example.csv

The two synthetic examples for Göttingen bus 368 use the same terminology. `data_type` marks each example as synthetic. `total` is the monthly sum. `low_n`, `low_value`, `middle_n` and `middle_value` specify the two sets of repeated values. `mean_loss_low` and `mean_loss_high` give the two candidate losses at 9 to 1. `difference` is the latter minus the former.

