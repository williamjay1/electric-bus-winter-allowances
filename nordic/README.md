# Tampere Hourly Electricity Analysis

## Reproduce The Tables

Run the following command in this directory using the environment specified by the package requirements. The analysis uses Python, pandas and NumPy. Reproduction from the supplied data requires no network connection. Run in a writable copy because the script writes its result tables beside the inputs.

```text
python -B reproduce.py
```

The analysis input is `hours.csv`. The output `scores.csv` contains a pooled row and vehicle rows for each comparison. In the main pooled row, the full history allowance is exceeded in 793 of 1,562 hours. The cold history allowance is exceeded in 591. The script also recreates `thresholds.csv`, `test.csv`, `flow.csv`, `alignment.csv`, `bands.csv` and `temperature_support.csv`.

For an optional rebuild, obtain both original CSV files from the City of Tampere records linked below. Extract the two CSV files with the filenames listed in `manifest.csv` into a directory named `raw`. The next command verifies their SHA256 digests and rebuilds `hours.csv` using the supplied FMI series in `weather.csv`. It then reproduces the same analyses.

```text
python -B reproduce.py --raw raw
```

## Source Credits

* City of Tampere. [Ebus distance data](https://etsin.fairdata.fi/dataset/199dff1c-389d-4069-a55d-c2d9e2379a2d/data), URN `urn:nbn:fi:att:c56b50a4-0d45-4642-8579-19c8a4364c5c`. [Metadata](https://metax.fairdata.fi/v3/datasets/199dff1c-389d-4069-a55d-c2d9e2379a2d).
* City of Tampere. [Ebus electricity consumption data from city of Tampere](https://etsin.fairdata.fi/dataset/cbea812a-9093-44c6-8cc9-041770b41c7d/data), URN `urn:nbn:fi:att:aab0e179-8b52-456c-8e4e-5bdc5e1fe728`. [Metadata](https://metax.fairdata.fi/v3/datasets/cbea812a-9093-44c6-8cc9-041770b41c7d).
* Finnish Meteorological Institute (FMI), Open Data. Hourly [average air temperature](https://opendata.fmi.fi/meta?observableProperty=observation&param=TA_PT1H_AVG&language=eng) at station 101124 Tampere Härmälä, 61.46561° N, 23.74678° E. The file `weather_manifest.csv` records the public WFS request for each month, response time, counts and original XML digest. Each response contains the time and value pairs from which `weather.csv` was extracted. The XML includes a retrieval timestamp, so a new response can have a different file digest.

The two City of Tampere datasets and [FMI Open Data](https://en.ilmatieteenlaitos.fi/open-data-licence) use [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). The author of this analysis joined and filtered the original observations, converted timestamps and created derived fields and summary statistics. Retain the source credits, license links and description of changes when reusing the data.

## Measurement And Cohort

The [operating study](https://doi.org/10.3390/app12062762) describes on board monitoring in Section 3, hourly energy data in the data availability statement and heating in Sections 4.2 and 4.3. In 2019 drivers could choose fuel or electric heating. From 2020 electric heating was the default, with automatic fuel assistance reported below −15 °C. Station temperature is a proxy for local conditions. Individual heater states remain unobserved.

The reported hourly electricity series comes from vehicle telemetry. The [Tampere CityIoT signal description](https://github.com/cityiot/electric-bus-data-collector/blob/master/spec.md) describes a cumulative raw energy channel. The released hourly sums do not document each reset or the exact aggregation logic. They combine vehicle loads and cannot be equated to metered charger delivery, net SOC decline or heating alone. Hamburg and Tampere therefore provide separate tests of historical upper allowances on different outcomes.

An inner join on vehicle identifier, date and hour yields 39,660 unique matched hours. Restricting to calendar years 2019 through 16 February 2021 retains 29,829 rows. The primary vehicles are 1855, 1884 and 1911. The source metadata assign kWh to their energy nodes, and their distance records specify km. Vehicle 256 has missing unit labels and appears only in the four vehicle sensitivity analysis. The electricity file supplies no observations for the hybrid drivetrain or diesel identifiers listed in the metadata.

Valid hours require positive consumption and 3 to 30 km. This removes stationary periods and extreme mileage jumps. Use the same rule for calibration and evaluation. Convert the recorded clock to UTC under a Finnish civil time assumption, leaving ambiguous or nonexistent times unmatched. Join by the resulting hour to FMI, using reported temperatures from −15 through 45 °C. The clock interpretation is uncertain, so alternative alignments subtract 0, 1, 2 or 3 hours directly from the recorded hour. Cold denotes below 5 °C.

## Data Dictionary

| Column | Meaning |
|---|---|
| `bus`, `h`, `day`, `hour`, `year` | Vehicle identifier, original hourly timestamp, date, integer clock hour and year. |
| `km`, `kwh` | Source fields `toteutunut` and `Summa`. For vehicle 256 the units are inferred only in the sensitivity analysis. |
| `nodeId_km`, `nodeId_kwh` | Source measurement channels for distance and electricity. |
| `prior_h`, `step` | Elapsed hours since the preceding paired observation and distance counter change from its end to the current start in km. |
| `valid`, `first`, `continuous` | Positive energy with 3 through 30 km, first such hour of the day, and an immediately preceding valid hour with an odometer discontinuity of at most 0.05 km. |
| `air`, `air0` to `air3` | Station temperature in °C using Finnish civil time or the four fixed offsets. Missing matches remain empty. |

## Estimation And Checks

For each vehicle, estimate the empirical 90th percentile using NumPy's higher order statistic, first on all eligible 2020 hours and then on eligible cold 2020 hours. The same test records from 1 January through 16 February 2021 score both allowances. All 1,562 qualifying hours were cold. A further 179 positive driving hours fell below −15 °C. The 2019 calibration is separate because heating control differed.

In `scores.csv`, `all_` and `cold_` refer to the training samples. A `delta_` is the cold estimate minus the all temperature estimate. The `q` value is the average assigned allowance. An event occurs strictly above the allowance. Rates are fractions. With residual r equal to reported electricity minus the allowance, excess averages max(r, 0) across all scored hours and loss averages max(r, 0) − 0.1 × r. The main units are kWh. The `kwh_per_km` exercise uses kWh/km. Intervals use 10,000 paired draws of seven successive calendar blocks beginning 1 January, with a shorter final block and seed 20261224. They condition on the buses and historical thresholds. With only seven test blocks, these intervals are descriptive. Resamples with no scored hours are omitted.

The distance analysis conditions on observed travel using bin edges of 3, 8, 10, 11, 12, 13, 16 and 31 km, including the lower edge. At least 30 cold training hours must support each vehicle and distance cell. This uses realized travel and serves as a retrospective check. The `no_first` and `continuous` comparisons test sensitivity to possible restarts. Two valid test readings exceeded 50 kWh and both occurred in the first eligible driving hour of the day. Excluding first hours leaves 752 and 553 exceedances in 1,459 hours. In `alignment.csv`, rank correlations compare electricity with travel from the preceding, same or following clock hour on common complete triples with 0 through 30 km in each hour. This tests gross misalignment while leaving the exact sensor timing unresolved.

Additional exploratory checks after inspecting the first scores include severity strata, weekdays from 07 through 21, the second half of 2020, adjacent or interior hours, retaining nonpositive readings and reweighting test hours to historical cold temperature and vehicle frequencies. The file `temperature_support.csv` uses vehicle and temperature cells with lower edges at integer multiples of each stated bin width. Both periods must contribute, and the minimum number of historical observations is shown. Each supported test hour receives the historical count divided by the test count for its cell. The `ess` column gives the squared weight sum divided by the sum of squared weights. Hours below −5 °C comprised 155 of 4,020 cold calibration hours and 816 of 1,562 test hours. At temperatures of −5 to below 5 °C, 223 of 746 test hours exceeded the cold allowance, well above the nominal 10% event rate.
