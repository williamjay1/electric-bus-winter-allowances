# Operating Tradeoffs In The Cold Interval Replay

## Reproduction

Run these commands from the archive root with the packages listed in requirements.txt. The script accepts any paths to the archive root and a dedicated output folder.

```text
python -B TRR/ops/ops_replay.py --s1 . --out TRR/ops/rebuilt
```

This command reconstructs choices from the supplied data for Hamburg, Zurich and Tampere. For Göttingen it recomputes all summaries and contrasts from TRR/ops/ops_go_reports.csv, which contains sums for each combination of bus, month, channel, sample and rule. To reconstruct those choices from the original observations, obtain [version 1 of the Göttingen dataset](https://osf.io/download/qp48j/) as described in [Sources.md](../../Sources.md) and run the following command.

```text
python -B TRR/ops/ops_replay.py --s1 . --out TRR/ops/from_trips --go raw/central/omniplus_lines_202312091505.csv
```

This second command checks the source file digest and also writes ops_go_reports.csv. The optional argument `--reports PATH` selects a different copy of the aggregate input when the original file is absent. The two paths agreed to an absolute tolerance of 1e-10 on the numerical outputs. The script checks all eight primary rules against the 262 existing scored bus months, the primary and screened channel summaries against replay_scope.csv, the Hamburg calendar omissions against replay_delete.csv and equality of the matched allowance totals.

## Observations And Scores

Each row of a summary covers one site, channel, sample and rule. The primary channel y uses the recorded decline in battery state of charge in percentage points per 45 minutes in Hamburg and per trip in Göttingen. Zurich uses kWh per 45 minutes and Tampere uses kWh per hour. In Göttingen the original electrical and auxiliary fields W_el and W_aux each have their own fitted candidates and scores in kWh per trip. The same 702 trips underlie all three main Göttingen channels. Do not add these channels or pool sites. The screen sample additionally restricts distance to 10 through 15 km, decline in charge to 0 through 20 percentage points, W_el to positive values and W_aux to 0 through 30 kWh. This sensitivity conditions on recorded outcomes.

For demand y and allowance q, excess is the positive part of y minus q. Unused allowance is the positive part of q minus y. The reported means include observations with zero excess or zero unused allowance. Loss is 0.9 times excess plus 0.1 times unused allowance. The relative penalty of nine is a scoring convention. Events count observations strictly above q. Ties count observations at q within a tolerance of 1e-10. Event rates depend on the resolution of the original meter. These events identify exceedances of a reference allowance. They do not measure service failures, energy saved or payments.

The preperiod ends before October 2022 in Hamburg, October 2023 in Göttingen, January 2022 in Zurich and January 2021 in Tampere. Each bus needs at least 30 preperiod observations below 5 degrees C. A and C are fixed empirical 90th percentiles over all preperiod observations and cold preperiod observations respectively. Percentile calculations use the higher order statistic. Larger takes the higher of the two values. The first cold evaluation month per bus supplies history for the next observed cold month. Thereafter each decision uses only earlier cold evaluation records on the same bus.

* Monthly chooses A or C by loss on earlier monthly means of cold observations, weighting by their counts. Interval evaluates the same pair on the individual observations. Ties favor A.
* Frequency chooses the candidate with a strict exceedance rate nearest 10 percent. Tie adjusted uses the distance from 10 percent to the interval between strict and inclusive exceedance rates.
* Expanding cold updates the 90th percentile from cold preperiod and earlier cold evaluation records combined.

## Hamburg Allowance Comparisons

Let M and I be the monthly and interval choices for a bus, H the larger candidate and d the difference I minus M. For every scored decision the script verifies that d is nonnegative.

* prior_uniform adds one common increment to M. For each calendar month it uses the mean d over all buses with prior cold evaluation records, weighted by the number of such earlier records. This includes buses absent from the current month. The increment requires both prior choices. It isolates the value of targeting the increments using information available before scoring.
* matched_uniform and matched_by_capacity instead weight d by the realized number of scored observations in the current month. The former uses one common increment each month. The latter uses one per month and recorded usable battery capacity, giving 31 occupied groups over six capacity values. Each group matches the interval rule's total allowance in state of charge points. These retrospective comparisons require current exposure counts. A uniform increment can move a threshold off the original measurement grid or outside the two candidates.
* matched_mix and mix_by_capacity retain the two candidate levels. In the corresponding group, the probability of choosing H in place of M equals the weighted sum of d divided by the weighted sum of H minus M, using the same current exposure weights. Zero room gives probability zero. The script takes the probability weighted average of each outcome evaluated at M and H. This computes exact expectations, including fractional event counts, without sampling or evaluating an interpolated threshold. Matching holds in expectation.

These retrospective controls use recorded availability. They assess how the same aggregate allowance was allocated. Equal totals in battery percentage points do not establish equal electricity use, charging feasibility or economic cost. For identical observations with matched mean allowances the change in mean excess equals the change in mean unused allowance by arithmetic. The two quantities therefore express a single change in loss.

## Reading The Tables

The ops_city, ops_bus, ops_month, ops_cells and ops_capacity_month CSV tables report observation weighted means, counts and rates. Here cells are scored bus months, dates count distinct scoring months, and n counts observations. In the input ops_go_reports.csv, total is summed demand, prior counts earlier cold evaluation observations, and allowance, excess, unused and loss are sums before division by n.

The contrasts compare interval with the named reference. Each diff field subtracts the reference from interval. The field saving_pct gives 100 times the reduction in mean loss divided by reference loss. A negative value indicates higher loss for interval. The fixed_choice_break_even_ratio divides additional unused allowance by the reduction in excess when both are positive. This compares the recorded choices under alternative scoring weights without refitting them.

The deletions table repeats the analysis after omitting each Hamburg bus or each of the seven postperiod calendar months from October 2022 through April 2023. Omitting a month removes it from subsequent history and scoring. Fixed preperiod candidates stay unchanged. All Hamburg group adjustments are recomputed. In Göttingen the rules use only the individual bus history, so a deletion removes that bus's rows before aggregation. These ranges assess sensitivity to the observed sample. They are not confidence intervals.

## Interpretation

Hamburg has 8,914 scored observations on 57 buses in 241 bus months. Moving from monthly to interval reduces the number of strict exceedances from 942 to 664 and mean excess from 0.1020 to 0.0722 percentage points. Mean unused allowance rises from 1.5966 to 1.7741 points. Mean loss falls by 3.58 percent. With monthly capacity groups matched the reduction is 2.60 percent against a common increment and 2.94 percent against the discrete mixture. The expanding cold percentile has 0.14 percent lower loss than interval in this sample.

Göttingen supplies one scoring month on 12 buses. Only three buses change electrical allowances and one changes auxiliary allowances. Compared with monthly, interval reduces electrical loss by 8.97 percent but raises auxiliary loss by 2.92 percent. These results describe the original channels on the same trips and provide limited evidence about other winters.
