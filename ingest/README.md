# Hamburg Source Selection

The source is Jablonski, Tepe, Zhao and Jossen, *Analysis and Characterization of the Energy Consumption in an Electric Bus Fleet*, [mediaTUM](https://doi.org/10.14459/2023mp1717359). The source data and evaluation scripts are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The SimSES software carries its own BSD license. These scripts select, validate and summarise the data independently. They do not execute the repository software or open any pickle files.

## Reproduction

Use Python 3.11 or later with requests, numpy and pandas. Supply the parent directory of the raw input directories. The two commands below can be run from this directory. In the example, DATA_ROOT denotes a user chosen data location.

```
python -B expand.py --raw DATA_ROOT --jobs 6
python -B source_checks.py --raw DATA_ROOT
```

The retrieval script uses the published checksums file and reads the CSV header for all 101 buses. It obtains only the 51 eligible main CSV files, verifying the source SHA512 values before writing and again on the final files. Completed inputs are set to read only and existing inputs are never overwritten. The existing ten pilot files are in Hamburg, the 41 additional main files in Hamburg_extended. All filenames in verified.csv are relative to the raw data root. A fresh retrieval uses the same layout. The time of retrieval varies between runs.

The auxiliary binary profile is unnecessary for the main analysis. The integrity script optionally examines the ten pilot binary profiles already on the study machine when available. They are stored beside the pilot CSVs, named busdata_ID_binary.csv. The integrity check can run without these optional files. If present, one_with_positive_speed counts primary records above 3 km/h whose timestamp occurs with flag 1 in the secondary file. The conversion of its integer seconds is performed without a timezone shift. The tally is a consistency check, with no assumption that the auxiliary state has the same timestamp definition as velocity.

## Roster

The 101 main CSV headers in roster.csv are the source inventory. The column scope equals 1 for the exact combinations under study. The verified.csv manifest has 51 main files with 1,993,684,513 bytes, including 1,476,901,864 bytes from the 41 newly added buses. The four target buses are identified by an analysis cutoff. The remaining 47 buses are reference candidates. Eleven buses have a first timestamp on or after October 2022. A header can qualify a vehicle as a candidate even if it supplies no usable observations for a particular weather band or period.

| Manufacturer | Battery | Usable capacity (kWh) | Total | Target IDs |
|---|---|---:|---:|---|
| EVOBUS | LMP | 397 | 33 | 2111, 2114 |
| EVOBUS | NMC | 309 | 12 | 2123 |
| Solaris | NMC | 316 | 6 | 2151 |

The original [evaluation script](https://dataserv.ub.tum.de/public.php/dav/files/m1717359/1_Evaluation_and_Plotting/General_Utility.py) identifies articulated buses by ID at least 3000. The comparison excludes 15 articulated buses and 35 other buses of incompatible usable capacity (20 at 190 kWh, ten at 240 kWh and five at 291 kWh). The [authors' study](https://arxiv.org/pdf/2612.05539) reports installed capacity. The script maps 397 and 291 usable kWh to 441 installed kWh, and 309 and 316 usable kWh to 396 installed kWh. This study uses exact usable capacity. The analysis cutoff dates come from dates_e_heater in the evaluation script. They are configuration labels and provide no instantaneous measure of heater operation.

## Integrity checks

The 51 main CSVs contain 50,748,821 raw rows. The primary timestamps have no explicit offset. There are 4402 excess rows at repeated timestamps and 728 timestamp groups with conflicting nonmissing state of charge. Bus 2111 contributes 360 such groups, all in the repeated local 02 hour on 31 October 2021 before its cutoff. Bus 2144 contributes 363 from 17 January to 9 February 2022. The remaining five conflicts occur on other buses. Ambient temperature is missing on 17,432,232 records and odometer on 17,478,535. All six Solaris files contain values at both negative 30 and positive 54 degrees Celsius. Their physical interpretation cannot be resolved from the header. See source_integrity.csv for file specific checks. These counts describe the source files before any experimental window selection.

The [SimSES binary profile](https://dataserv.ub.tum.de/public.php/dav/files/m1717359/2_Software/SimSES/simses/commons/profile/technical/binary.py) and [vehicle strategy](https://dataserv.ub.tum.de/public.php/dav/files/m1717359/2_Software/SimSES/simses/logic/energy_management/strategy/basic/electric_vehicle_soc.py) describe availability for the simulation. The evaluation utility defines 1 as available and 0 as on the road. None of these definitions provides metered charging power, physical depot location or a heater state. The original evaluation additionally rounds clocks and fills some signals for simulation. A prediction analysis needs its own safeguards to prevent looking ahead.
