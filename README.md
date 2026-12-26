# Electric Bus Fleet Winter Energy Allowance Selection Using Monthly Reports

Replication code and derived data by **Junjie Zhang** ([ORCID](https://orcid.org/0009-0004-8821-4018)).

**Terminology.** The code and some output columns retain the legacy term "interval" for the rule called the **record rule** in the manuscript; interval_loss and interval in those files mean record rule loss and record rule. No calculation changes. The manuscript uses record rule, mean rule, and recorded increment throughout.

This is the replication package. Unzip it to a writable folder. Run the commands below from the folder containing this file. The paper includes the technical appendices. No web access is needed for the report checks. Scripts recreate analysis outputs in this working copy. Keep the original ZIP unchanged.

## 1. Check the main counts without third party libraries

Use Python 3.12 without optimization.

    python -B verify_reports.py
    python -B TRR/report_analysis.py
    python -B TRR/precision.py
    python -B TRR/choose.py

The first command reconstructs the original rankings and later losses from 339 monthly reports. The second checks all five penalty ratios. The third reproduces the reporting precision analysis. The last runs a calculator on two deliberately synthetic histories. Their totals, strict counts and equality counts agree. They require different allowances. These examples have no role in the measured outcomes.

The manuscript uses a fractional count F. Code also stores K = (b − a) F, an equivalent sum in native units. The final field clipped_total in TRR/report/report_compact.csv before the unit stores K. TRR/monthly_field.csv stores F for all 242 months with a distinct pair. Within each reporting definition, sum F and divide by the total number of observations. The larger value wins above 1/(1 + ratio). A score tie uses A. The expected number of decisions is 262 per ratio, including 77 with identical allowances. Sums of vehicle counts across different designs are invalid.

## 2. Run the offline analysis and draw the figures

Run in a fresh virtual environment. The runner includes the quick checks in section 1.

    python -m pip install -r requirements.txt
    python -B run_all.py
    python -B draw_figures.py

After installation, these commands run without network access. The runner repeats the distance comparison, checks measurement increments, reproduces allocation benchmarks and runs TRR/audit.py. It reconstructs allocation decisions in Hamburg, Zurich and Tampere from derived observations and uses the Göttingen aggregates in TRR/ops/ops_go_reports.csv. The plotting command uses the result tables for the three manuscript figures.

## 3. Rebuild from source data

The default run starts from the supplied data and previously fitted candidates. It uses archived monthly screening summaries. It does not repeat the raw trip fit or raw telemetry processing. [Sources.md](Sources.md) explains how to obtain separate inputs and run optional reconstructions. [Screening.md](Screening.md) documents eligibility and overlap. Third party authors, source terms and transformations are listed in [Sources.md](Sources.md), [Hamburg.md](Hamburg.md) and [nordic/README.md](nordic/README.md). No raw Göttingen file, raw Polish fleet archive or Budapest correspondence is redistributed.

## Finding the results

* Table 1 uses retained vehicles in results/primary_flow.csv. The historical comparison uses paired_vehicles.csv, paired_sites.csv and paired_selection.csv. The 2,000 grouping and refitting draws are summarized in aggregation_permutation.csv and aggregation_week_refit.csv.
* Table 2 uses results/replay_summary.csv, case main, tie A. Figure 1 uses report_totals.csv and TRR/report/report_decisions.csv. Figure 2 and Table C1 use the report files. See TRR/report_dictionary.md and TRR/grid_dictionary.md. All witness histories and synthetic examples are algebraic checks, never observations.
* Table 3 uses TRR/ops/output/ops_city.csv, case main, channel y, Hamburg. Figure 3 uses TRR/report/report_summary.csv and TRR/ops/output/ops_month_contrasts.csv. See TRR/ops/README.md. For any reported reduction use 100 times (comparison loss minus record rule loss) divided by comparison loss. The older gap_pct column in results/replay_summary.csv uses a different denominator.
* Table 4 describes the reporting specification. TRR/choose.py accepts a CSV in the same format as TRR/synthetic_demo.csv. One series must have the same unit, duration, temperature filter, vehicle and historical pair throughout. Supply eligible observations only. The output uses fractions for exact sums and makes a choice after each observed month. It does not schedule duties or check charging feasibility.
* Appendix A uses results/measurement_checks.csv, replay_bounds.csv and replay_scope.csv. Table B1 uses eligibility_support.csv, case main. Use monthly_screen.csv, case original, for normalized monthly comparisons and distance_summary.csv, spec main, for the kilometer comparison. Appendix C uses TRR/report and the grid output files. The synthetic rows are separate from the observed trip data.

The code assesses historical choices. The chronological replay was developed after data inspection. It does not estimate savings in electricity, financial costs or service disruptions.
