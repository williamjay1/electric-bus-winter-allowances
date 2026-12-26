# Sensitivity To Recorded SOC Increments In Hamburg

## Scope And Reproduction

Run `python -B TRR/grid_check.py` from the supplement root after running `python -B TRR/report_analysis.py`. Optional arguments are `--s1-root`, `--decisions` for the path to report_decisions.csv and `--output` for the folder containing the four grid tables. The calculation requires pandas, NumPy and a Parquet engine. It reads `datasets/cohort.parquet`, `datasets/additional.parquet` and `results/report_totals.csv` in the supplement plus the decision table. No network connection is required.

This exploratory check covers the 55 Hamburg decisions on 20 buses where the initial continuous construction gave both strict rankings at a shortfall penalty of 9 to 1. This is a selected subset with shared histories. It provides sensitivity to additional reporting restrictions. The synthetic histograms never enter the observed scores.

For each bus, the script reads available SOC decreases before 1 October 2022 and represents them as integers in units of 0.0001 SOC percentage points. The greatest common divisor of positive successive differences among the sorted distinct observations equals the smallest such difference for every bus. The historical values and relevant subsequent cold observations are all multiples of that increment g. This describes recorded changes in the processed series. Sensor design and measurement accuracy cannot be inferred. The script rechecks the historical 90th percentiles and monthly counts, totals, allowances, strict exceedances and excess sums. All subsequent arithmetic for the synthetic histograms uses integer multiples of g.

## Nested Restrictions

For each report month, every construction retains the number of records, total SOC change and the two counts of strict exceedances. Let a and b denote the smaller and larger fixed allowances. Each synthetic record must lie on the bus grid and within the observed range of its own month.

* `grid_strict` permits all grid points in that interval.
* `grid_equal` also preserves each count of observations equal to a or b.
* `observed_values` adds the condition that each synthetic value was observed on that bus in that month. Repetitions are permitted.
* `same_support` further requires every observed distinct value in that month to appear at least once. Only frequencies can change.

The restrictions describe scalar records. No trip timing, route, charging sequence, weather dependence or battery trajectory is reconstructed. The use of a monthly range or set of recorded values is an additional condition for this sensitivity check. The compact counters alone do not report those quantities.

## Computation

Use K = sum min(max(y − a, 0), b − a) over the earlier cold observations. In grid units, divide free records into low, middle and high categories separated by the two thresholds. The strict test puts a in the low group and b in the middle group. In the other three tests, reserve observations equal to each threshold first. For fixed category counts, only the middle sum varies in the expression for K.

For unrestricted integer grid points within the monthly range, let [L0,L1], [M0,M1] and [U0,U1] be the attainable sum intervals for the three groups. Let T be the sum remaining after reserved observations. All integer sums within each interval are attainable by distributing the target sum as evenly as possible. The attainable endpoints of the middle sum are

    max(M0, T − L1 − U1) and min(M1, T − L0 − U0).

For finite sets of observed values, the algorithm computes the attainable sums for each group by adding one allowed value per record to the preceding set of sums. Bit sets retain exact integer reachability. To keep the entire support, first reserve one copy of each required value beyond the fixed threshold counts. From each end of the reachable middle sums, take the first sum for which the two outer sums can match the remainder. The algorithm reconstructs a histogram at each endpoint and checks all retained quantities. A fixed K from the larger grid set permits immediate reuse of the observed histogram in each narrower set.

As there are no constraints across months in this scalar check, summing the monthly extrema gives attainable extrema for a given history of N observations. The change in historical mean score from a to b is (b − a)/10 − K/N. The two rankings are both possible exactly when

    10 K_min < N(b − a) < 10 K_max.

Every nonzero score difference at these endpoints exceeds the numerical tolerance of 10⁻¹⁰ in magnitude. The code checks the score independently by evaluating both candidate losses on each histogram.

Let H(q) count values strictly above q and E(q) count exact ties. When b − a = g, K = g H(a). When b − a = 2g, K = g [H(a) + H(b) + E(b)]. These identities explain why all 28 cases one step apart and 12 cases two steps apart have a unique K when ties are retained. The test for gaps of three or more steps depends on the records.

## Results And Example

| Restriction | Opposing rankings | Buses with opposing rankings | Unique K | Variable K with fixed ranking |
| --- | ---: | ---: | ---: | ---: |
| grid_strict | 15 | 5 | 29 | 11 |
| grid_equal | 14 | 4 | 40 | 1 |
| observed_values | 8 | 4 | 41 | 6 |
| same_support | 5 | 2 | 42 | 8 |

Each row covers the same 55 decisions. No variable interval ends exactly at the score threshold. Among records with ties retained, there are no opposing rankings for the 39 decisions on the 0.5 point grid, five for the seven on the 0.4 point grid and nine for the nine on the 0.01 point grid. These counts describe the selected cases only.

For the January 2023 decision on bus 1997, a = 5.2, b = 6.8 and g = 0.4 points. The November and December reports contain 57 and 68 observations. Under the same_support restriction their minimum K contributions are 9.6 and 7.2 points and their maxima are 17.6 and 13.6 points. The total K ranges from 16.8 to 31.2 across these endpoints. The cutoff is 20 and the observed K is 22. The changes in mean loss at the endpoints are +0.0256 and −0.0896. All five same_support examples come from buses 1997 and 2151.

## Table Fields

* `grid_steps.csv` contains one row per bus. The fields training_n and training_unique count records and distinct values before the historical cutoff. The fields qa and qc are the historical allowances, step is g in SOC percentage points, gap_steps is (b − a)/g, prior_n counts cold records before that bus's last selected decision and decisions counts selected cases.
* `grid_decisions.csv` gives one row per decision and mode. The month is the evaluation month. The fields prior_n and prior_months refer to earlier cold records and observed cold months. The fields actual_k, minimum_k, maximum_k and cutoff are in SOC points. The fields min_loss_change and max_loss_change give the smallest and largest mean score differences for b relative to a. A negative value favors b. The status field distinguishes opposite strict choices, unique_K, fixed_rank with varying K and boundary for a variable interval touching the cutoff. The fields original_disagreement and original_outcome reproduce observed monthly mean versus interval selection results from report_decisions.csv.
* `grid_summary.csv` counts decisions, buses and the four statuses by mode and increment. The step value ALL combines increments. The field opposite_buses counts unique buses with at least one pair of opposing rankings. The field opposite_mean_diffs counts observed selector disagreements among the cases admitting both rankings.
* `grid_examples.csv` stores synthetic extremal monthly histograms. For each decision select the same bus and mode and all months strictly before the evaluation month. Combine all min rows for one history and all max rows for the other. The suffix _index indicates quantities in units of g. Multiply by step to obtain SOC points. The field index_x_frequency encodes integer grid indices followed by x and the multiplicity, separated by spaces. The fields h_low and h_high give strict counts and observed_equal_low and observed_equal_high give observed tie counts. Only grid_strict can alter those tie counts. The fields min_observed_index and max_observed_index give permitted bounds.
