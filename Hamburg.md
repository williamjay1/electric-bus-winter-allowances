# Hamburg source data

**Vehicle records.** Sammy Jablonski, Benedikt Tepe, Yuqing Zhao and Andreas Jossen (2023). [Analysis and Characterization of the Energy Consumption in an Electric Bus Fleet - Dataset](https://doi.org/10.14459/2023mp1717359). Technical University of Munich, mediaTUM. The source data use [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original repository includes software with separate terms. The analysis uses the main CSV files and configuration information from the authors' [evaluation utility](https://dataserv.ub.tum.de/public.php/dav/files/m1717359/1_Evaluation_and_Plotting/General_Utility.py). The first stage selects 51 of 101 buses, resolves repeated timestamps by retaining the first record, forms hourly windows and derives predictors and outcomes. See `ingest/README.md`, `ingest/roster.csv` and `ingest/verified.csv` for the selection rules, original URLs, file sizes and SHA512 digests.

**Weather records.** Deutscher Wetterdienst (DWD), Climate Data Center. [Hourly station observations of 2 m air temperature and humidity for Germany, version v24.03](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/DESCRIPTION_obsgermany_climate_hourly_air_temperature_en.pdf), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The study uses the [historical archive for station 01975, Hamburg-Fuhlsbüttel](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/air_temperature/historical/stundenwerte_TU_01975_19490101_20251231_hist.zip) covering 1 January 1949 to 31 December 2025. Product version and archive coverage refer to different dates. The exact archive URL and SHA256 digest appear in `results/weather_source.json`. The script selects the hourly temperature field `TT_TU`, treats −999 as missing and joins observations to the vehicle records at three clock offsets. DWD station metadata specify UTC during this study. The bus timestamps have no explicit offset. Only the sensitivity analyses use the station measurements.

The derived data also include the other 50 vehicles. The combined analysis excludes bus 3110 as a duplicate of 2110. Keep the original credits, licence links and summary of modifications with reused data.

## Rebuild the hourly inputs

To replace the supplied derived files in a clean working copy, set the environment variable HAMBURG_RAW to an empty data directory. If unset, the scripts use a folder called raw under the current directory. Run from the repository root, replacing DATA_ROOT with that same directory.

    python -B ingest/expand.py --raw DATA_ROOT --jobs 6
    python -B ingest/source_checks.py --raw DATA_ROOT
    python -B ingest/all_hamburg.py
    python -B code/get_weather.py
    python -B code/cohort.py
    python -B code/additional.py
    python -B code/identities.py

The optional downloads require network access, approximately 4 GB of source storage and additional temporary space. The [ingest guide](ingest/README.md) describes the initial 51 file subset. The second download adds the remaining 50. The analysis uses the resulting datasets/cohort.parquet and datasets/additional.parquet. Weather files are versioned. Rebuilding the published inputs requires the listed version. The verified source digests appear in ingest/roster.csv and results/weather_source.json.

See [Sources.md](Sources.md) for the monthly and distance comparisons.
